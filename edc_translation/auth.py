"""Auth and security primitives for EDC_TRANSLATION.

Modes are selected via ``EDC_AUTH_MODE`` (disabled | static | standalone_jwt |
oidc). Production path is **oidc** (RS256 + JWKS). Middleware in
``auth_middleware`` enforces these modes when configured; local/dev may stay
``disabled`` until operators opt in. Building blocks remain unit-testable
without requiring a live IdP.
"""

from __future__ import annotations

import base64
import binascii
import builtins
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from threading import Lock
from typing import Any

from .deployment_policy import LOCAL_DEPLOYMENT_ENVIRONMENTS


class AuthMode(StrEnum):
    DISABLED = "disabled"
    STATIC = "static"
    STANDALONE_JWT = "standalone_jwt"
    # Historical value retained only so deployments receive an explicit
    # migration error.  It never performed an LDAP bind and is not a supported
    # production or runtime mode.
    JWT_LDAP = "jwt_ldap"
    OIDC = "oidc"


class AuditOutcome(StrEnum):
    SUCCESS = "success"
    DENIED = "denied"
    ERROR = "error"


class AuthError(ValueError):
    """Raised when credentials or authorization data are invalid."""


# OIDC/JWKS is the external-identity production path (laptop IdP or corporate).
# Standalone HMAC JWTs remain local/test only.
PRODUCTION_AUTH_MODES: frozenset[str] = frozenset({AuthMode.OIDC.value})
LOCAL_ONLY_AUTH_MODES = frozenset(
    {
        AuthMode.DISABLED.value,
        AuthMode.STATIC.value,
        AuthMode.STANDALONE_JWT.value,
    }
)
SESSION_JWT_ISSUER = "edc-translation"
SESSION_JWT_AUDIENCE = "edc-translation-admin"
SESSION_JWT_USES = frozenset({"access", "browser_session"})
API_TOKEN_VERSION = 1
API_TOKEN_V1_PREFIX = "edc_v1_"
_API_TOKEN_V1_PATTERN = re.compile(r"^edc_v1_[A-Za-z0-9_-]{43}$")


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)
    scopes: frozenset[str] = field(default_factory=frozenset)
    auth_type: str = "disabled"
    token_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["roles"] = sorted(self.roles)
        payload["scopes"] = sorted(self.scopes)
        return payload


@dataclass(frozen=True)
class ApiTokenRecord:
    token_id: str
    token_hash: str
    tenant_id: str
    scopes: frozenset[str]
    created_by: str
    created_at: int
    expires_at: int | None = None
    revoked_at: int | None = None
    last_used_at: int | None = None
    token_version: int = 0
    lookup_digest: str | None = None
    revision: int = 0

    def is_active(self, now: int | None = None) -> bool:
        current = int(time.time()) if now is None else now
        if self.revoked_at is not None:
            return False
        return self.expires_at is None or self.expires_at > current

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["scopes"] = sorted(self.scopes)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> ApiTokenRecord:
        return cls(
            token_id=str(payload["token_id"]),
            token_hash=str(payload["token_hash"]),
            tenant_id=str(payload["tenant_id"]),
            scopes=frozenset(str(scope) for scope in payload.get("scopes", [])),
            created_by=str(payload["created_by"]),
            created_at=int(payload["created_at"]),
            expires_at=_optional_int(payload.get("expires_at")),
            revoked_at=_optional_int(payload.get("revoked_at")),
            last_used_at=_optional_int(payload.get("last_used_at")),
            token_version=int(payload.get("token_version", 0)),
            lookup_digest=(
                None
                if payload.get("lookup_digest") is None
                else str(payload["lookup_digest"])
            ),
            revision=int(payload.get("revision", 0)),
        )


@dataclass(frozen=True)
class IssuedApiToken:
    plaintext_token: str
    record: ApiTokenRecord


@dataclass(frozen=True)
class AuditEvent:
    event_type: str
    outcome: AuditOutcome
    tenant_id: str
    subject: str
    resource: str
    timestamp: int
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["outcome"] = self.outcome.value
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> AuditEvent:
        return cls(
            event_type=str(payload["event_type"]),
            outcome=AuditOutcome(str(payload["outcome"])),
            tenant_id=str(payload["tenant_id"]),
            subject=str(payload["subject"]),
            resource=str(payload["resource"]),
            timestamp=int(payload["timestamp"]),
            details=dict(payload.get("details", {})),
        )


@dataclass(frozen=True)
class LdapConfig:
    """Local declaration of LDAP search settings and secret env names.

    This documents the configuration shape and validates it locally. It does
    NOT perform a network LDAP bind; ``ready_for_bind`` only reports whether the
    locally configured structure and referenced secret env vars are present, not
    whether a real directory accepts them.
    """

    url: str
    user_search_base: str
    group_search_base: str
    bind_dn_env: str = "EDC_LDAP_BIND_DN"
    bind_password_env: str = "EDC_LDAP_BIND_PASSWORD"

    def __post_init__(self) -> None:
        for name, value in (
            ("url", self.url),
            ("user_search_base", self.user_search_base),
            ("group_search_base", self.group_search_base),
            ("bind_dn_env", self.bind_dn_env),
            ("bind_password_env", self.bind_password_env),
        ):
            if not value or not str(value).strip():
                raise AuthError(f"LdapConfig.{name} must be a non-empty string")
        if not (self.url.startswith("ldaps://") or self.url.startswith("ldap://")):
            raise AuthError("LdapConfig.url must use an ldap:// or ldaps:// scheme")

    def required_secret_envs(self) -> tuple[str, ...]:
        return (self.bind_dn_env, self.bind_password_env)

    def missing_secret_env(self) -> list[str]:
        return [name for name in self.required_secret_envs() if not os.getenv(name)]

    def ready_for_bind(self) -> bool:
        """Local readiness only: structure is valid and secret envs are set.

        A True result does NOT mean a directory bind will succeed; it means the
        local configuration is structurally complete and the referenced secret
        env vars are populated. Real bind/search remains an external blocker.
        """
        return not self.missing_secret_env()


ROLE_SCOPES: dict[str, frozenset[str]] = {
    "viewer": frozenset(
        {
            "translation:read",
            "evidence:read",
            "models:read",
        }
    ),
    "translator": frozenset(
        {
            "translation:read",
            "translation:submit",
            "evidence:read",
            "models:read",
        }
    ),
    "reviewer": frozenset(
        {
            "translation:read",
            "reviews:write",
            "evidence:read",
            "models:read",
        }
    ),
    "tenant_admin": frozenset(
        {
            "translation:read",
            "translation:submit",
            "reviews:write",
            "tenant:policy:read",
            "tenant:policy:write",
            "tokens:write",
            "audit:read",
            "evidence:read",
            "models:read",
        }
    ),
    "model_admin": frozenset(
        {
            "models:read",
            "models:write",
            "audit:read",
        }
    ),
}

MCP_TOOL_SCOPES: dict[str, str] = {
    "translation_list_engines": "models:read",
    "translation_submit_bundle": "translation:submit",
    "translation_submit_text": "translation:submit",
    "translation_get_job_status": "translation:read",
    "translation_get_bundle": "translation:read",
    "translation_score_pair": "translation:read",
    "translation_validate_model_bundle": "models:write",
    "translation_get_evidence_bundle": "evidence:read",
    "translation_validate_custody": "evidence:read",
    "translation_live_smoke": "models:read",
    "translation_rank_local_models": "models:read",
    "translation_discover_env": "audit:read",
    "translation_bhs_evidence_status": "audit:read",
}


def disabled_auth_principal(tenant_id: str = "standalone") -> Principal:
    scopes = frozenset().union(*ROLE_SCOPES.values())
    return Principal(
        subject="local-dev-disabled-auth",
        tenant_id=tenant_id,
        roles=frozenset({"tenant_admin", "model_admin"}),
        scopes=scopes,
        auth_type=AuthMode.DISABLED.value,
    )


def is_production_auth_mode(mode: str) -> bool:
    return mode.strip().lower() in PRODUCTION_AUTH_MODES


def require_production_auth_mode(mode: str) -> None:
    normalized = mode.strip().lower()
    if normalized == AuthMode.DISABLED.value:
        raise AuthError("disabled auth is dev-only and cannot satisfy production evidence")
    if normalized == AuthMode.JWT_LDAP.value:
        raise AuthError("jwt_ldap is retired: it never performed an LDAP bind")
    if normalized == AuthMode.STANDALONE_JWT.value:
        raise AuthError("standalone_jwt is local/test auth, not external identity")
    if normalized not in PRODUCTION_AUTH_MODES:
        raise AuthError(f"unsupported production auth mode: {mode}")


def deployment_auth_policy_error(mode: str, deployment_environment: str) -> str | None:
    """Return a secret-safe error when a local auth mode escapes local runtime.

    This is the single deployment-boundary policy used by HTTP middleware,
    session bootstrap, and readiness. Helm's offline render environment is
    intentionally non-local, so a rendered manifest cannot become operational.
    """

    normalized_mode = mode.strip().lower() or AuthMode.DISABLED.value
    normalized_environment = deployment_environment.strip().lower() or "local"
    if (
        normalized_mode in LOCAL_ONLY_AUTH_MODES
        and normalized_environment not in LOCAL_DEPLOYMENT_ENVIRONMENTS
    ):
        return (
            f"{normalized_mode} auth is local-only and rejected outside "
            "local/dev/test"
        )
    return None


def require_deployment_auth_policy(mode: str, deployment_environment: str) -> None:
    """Raise when deployment environment and auth mode cannot run together."""

    error = deployment_auth_policy_error(mode, deployment_environment)
    if error is not None:
        raise AuthError(error)


def scopes_for_roles(roles: set[str] | frozenset[str]) -> frozenset[str]:
    scopes: set[str] = set()
    for role in roles:
        scopes.update(ROLE_SCOPES.get(role, frozenset()))
    return frozenset(scopes)


def require_scope(principal: Principal, scope: str) -> None:
    if scope not in principal.scopes:
        raise AuthError(f"principal lacks required scope: {scope}")


def require_tenant(principal: Principal, tenant_id: str) -> None:
    if principal.tenant_id != tenant_id:
        raise AuthError(
            f"principal tenant {principal.tenant_id!r} cannot access {tenant_id!r}"
        )


def require_mcp_tool_scope(principal: Principal, tool_name: str) -> None:
    scope = MCP_TOOL_SCOPES.get(tool_name)
    if scope is None:
        raise AuthError(f"unknown MCP tool for auth mapping: {tool_name}")
    require_scope(principal, scope)


def hash_api_token(token: str, salt: bytes | None = None) -> str:
    token_salt = secrets.token_bytes(16) if salt is None else salt
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        token.encode("utf-8"),
        token_salt,
        210_000,
    )
    return (
        "pbkdf2_sha256$210000$"
        f"{base64.urlsafe_b64encode(token_salt).decode('ascii')}$"
        f"{base64.urlsafe_b64encode(digest).decode('ascii')}"
    )


def verify_api_token(token: str, stored_hash: str) -> bool:
    try:
        algorithm, rounds, salt_b64, digest_b64 = stored_hash.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256" or rounds != "210000":
        return False
    salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
    expected = hash_api_token(token, salt=salt)
    return hmac.compare_digest(expected, stored_hash)


def api_token_v1_lookup_digest(token: str) -> str | None:
    """Return the indexed v1 lookup digest, or None for unsupported formats."""

    if not _API_TOKEN_V1_PATTERN.fullmatch(token):
        return None
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue_api_token(
    *,
    tenant_id: str,
    scopes: set[str] | frozenset[str],
    created_by: str,
    ttl_seconds: int | None = None,
    now: int | None = None,
) -> IssuedApiToken:
    current = int(time.time()) if now is None else now
    token_id = f"tok_{secrets.token_urlsafe(12)}"
    plaintext = f"{API_TOKEN_V1_PREFIX}{secrets.token_urlsafe(32)}"
    record = ApiTokenRecord(
        token_id=token_id,
        token_hash=hash_api_token(plaintext),
        tenant_id=tenant_id,
        scopes=frozenset(scopes),
        created_by=created_by,
        created_at=current,
        expires_at=None if ttl_seconds is None else current + ttl_seconds,
        token_version=API_TOKEN_VERSION,
        lookup_digest=api_token_v1_lookup_digest(plaintext),
    )
    return IssuedApiToken(plaintext_token=plaintext, record=record)


def principal_from_api_token(
    token: str,
    records: list[ApiTokenRecord],
    *,
    now: int | None = None,
) -> Principal:
    for record in records:
        if verify_api_token(token, record.token_hash):
            if not record.is_active(now=now):
                raise AuthError("API token is expired or revoked")
            return Principal(
                subject=record.created_by,
                tenant_id=record.tenant_id,
                scopes=record.scopes,
                auth_type="api_token",
                token_id=record.token_id,
            )
    raise AuthError("API token was not found")


class JsonTokenAuditStore:
    """Small repo-local durable token/audit store for tests and security evidence."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._lock = Lock()

    def save_token(self, record: ApiTokenRecord) -> ApiTokenRecord:
        with self._lock:
            payload = self._load()
            if any(
                str(token.get("token_id")) == record.token_id
                for token in payload["tokens"]
            ):
                raise AuthError(f"API token identity already exists: {record.token_id}")
            payload["tokens"].append(record.to_dict())
            self._save(payload)
        return record

    def list_tokens(self, *, tenant_id: str | None = None) -> list[ApiTokenRecord]:
        with self._lock:
            payload = self._load()
        records = [ApiTokenRecord.from_dict(token) for token in payload["tokens"]]
        if tenant_id is None:
            return records
        return [record for record in records if record.tenant_id == tenant_id]

    def record_audit_event(self, event: AuditEvent) -> AuditEvent:
        with self._lock:
            payload = self._load()
            payload["audit_events"].append(event.to_dict())
            self._save(payload)
        return event

    def list_audit_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> list[AuditEvent]:
        with self._lock:
            payload = self._load()
        events = [AuditEvent.from_dict(event) for event in payload["audit_events"]]
        if tenant_id is not None:
            events = [event for event in events if event.tenant_id == tenant_id]
        if event_type is not None:
            events = [event for event in events if event.event_type == event_type]
        return events

    def revoke_token(
        self,
        token_id: str,
        *,
        principal: Principal,
        now: int | None = None,
    ) -> ApiTokenRecord:
        current = int(time.time()) if now is None else now
        with self._lock:
            payload = self._load()
            records = [ApiTokenRecord.from_dict(token) for token in payload["tokens"]]
            replacement: ApiTokenRecord | None = None
            updated: list[dict[str, Any]] = []
            for record in records:
                if record.token_id == token_id:
                    replacement = replace(
                        record,
                        revoked_at=current,
                        revision=record.revision + 1,
                    )
                    updated.append(replacement.to_dict())
                else:
                    updated.append(record.to_dict())
            if replacement is None:
                raise AuthError(f"API token not found for revocation: {token_id}")
            payload["tokens"] = updated
            payload["audit_events"].append(
                audit_event(
                    event_type="api_token.revoked",
                    outcome=AuditOutcome.SUCCESS,
                    principal=principal,
                    resource=token_id,
                    now=current,
                ).to_dict()
            )
            self._save(payload)
        return replacement

    def principal_from_token(
        self,
        token: str,
        *,
        now: int | None = None,
    ) -> Principal:
        current = int(time.time()) if now is None else now
        with self._lock:
            payload = self._load()
            records = [ApiTokenRecord.from_dict(item) for item in payload["tokens"]]
            for record in records:
                if not verify_api_token(token, record.token_hash):
                    continue
                if not record.is_active(now=current):
                    principal = Principal(
                        subject=record.created_by,
                        tenant_id=record.tenant_id,
                        scopes=record.scopes,
                        auth_type="api_token",
                        token_id=record.token_id,
                    )
                    payload["audit_events"].append(
                        audit_event(
                            event_type="api_token.denied",
                            outcome=AuditOutcome.DENIED,
                            principal=principal,
                            resource=record.token_id,
                            details={"reason": "expired_or_revoked"},
                            now=current,
                        ).to_dict()
                    )
                    self._save(payload)
                    raise AuthError("API token is expired or revoked")
                updated = replace(
                    record,
                    last_used_at=current,
                    revision=record.revision + 1,
                )
                payload["tokens"] = [
                    updated.to_dict() if item.token_id == record.token_id else item.to_dict()
                    for item in records
                ]
                principal = Principal(
                    subject=record.created_by,
                    tenant_id=record.tenant_id,
                    scopes=record.scopes,
                    auth_type="api_token",
                    token_id=record.token_id,
                )
                payload["audit_events"].append(
                    audit_event(
                        event_type="api_token.used",
                        outcome=AuditOutcome.SUCCESS,
                        principal=principal,
                        resource=record.token_id,
                        now=current,
                    ).to_dict()
                )
                self._save(payload)
                return principal
        raise AuthError("API token was not found")

    # Protocol compliance for stores.TokenStore and stores.AuditStore
    # (structural; enables DEFAULT_TOKEN_STORE / DEFAULT_AUDIT_STORE wiring
    #  and uniform use of JsonTokenAuditStore as a durable backend impl)
    def save(self, record: ApiTokenRecord) -> ApiTokenRecord:
        return self.save_token(record)

    def list(self, *, tenant_id: str | None = None) -> list[ApiTokenRecord]:
        return self.list_tokens(tenant_id=tenant_id)

    def get(self, token_id: str) -> ApiTokenRecord:
        for r in self.list_tokens():
            if r.token_id == token_id:
                return r
        raise KeyError(f"API token not found: {token_id}")

    def record(self, event: AuditEvent) -> AuditEvent:
        return self.record_audit_event(event)

    def list_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> builtins.list[AuditEvent]:
        return self.list_audit_events(tenant_id=tenant_id, event_type=event_type)

    def _load(self) -> dict[str, builtins.list[dict[str, Any]]]:
        if not self.path.is_file():
            return {"tokens": [], "audit_events": []}
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        return {
            "tokens": list(payload.get("tokens", [])),
            "audit_events": list(payload.get("audit_events", [])),
        }

    def _save(self, payload: dict[str, builtins.list[dict[str, Any]]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(self.path.suffix + ".tmp")
        tmp_path.write_text(
            json.dumps(payload, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        tmp_path.replace(self.path)


def create_session_jwt(
    principal: Principal,
    *,
    secret: str,
    ttl_seconds: int = 3600,
    now: int | None = None,
    token_use: str = "access",
) -> str:
    if token_use not in SESSION_JWT_USES:
        raise AuthError(f"Unsupported JWT token use: {token_use!r}")
    if ttl_seconds <= 0 or ttl_seconds > 3600:
        raise AuthError("JWT ttl_seconds must be between 1 and 3600")
    current = int(time.time()) if now is None else now
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": principal.subject,
        "tenant_id": principal.tenant_id,
        "roles": sorted(principal.roles),
        "scopes": sorted(principal.scopes),
        "iss": SESSION_JWT_ISSUER,
        "aud": SESSION_JWT_AUDIENCE,
        "iat": current,
        "nbf": current,
        "exp": current + ttl_seconds,
        "token_use": token_use,
        "jti": secrets.token_urlsafe(18),
    }
    signing_input = ".".join((_b64_json(header), _b64_json(payload)))
    signature = _b64_bytes(
        hmac.new(
            secret.encode("utf-8"),
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    return f"{signing_input}.{signature}"


def principal_from_session_jwt(
    token: str,
    *,
    secret: str,
    now: int | None = None,
    required_token_use: str | None = None,
) -> Principal:
    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".", 2)
    except ValueError as exc:
        raise AuthError("JWT must have three segments") from exc
    # JWT compact serialization is base64url (ASCII). Non-ASCII segments make
    # hmac.compare_digest raise TypeError and signing_input.encode("ascii")
    # raise UnicodeEncodeError — both must map to AuthError so middleware returns
    # 401 rather than an uncaught 500 status oracle (c12-a08).
    if not (
        encoded_header.isascii()
        and encoded_payload.isascii()
        and encoded_signature.isascii()
    ):
        raise AuthError("JWT signature verification failed")
    signing_input = f"{encoded_header}.{encoded_payload}"
    expected_signature = _b64_bytes(
        hmac.new(
            secret.encode("utf-8"),
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
    )
    if not hmac.compare_digest(expected_signature, encoded_signature):
        raise AuthError("JWT signature verification failed")
    header = _json_from_b64(encoded_header)
    if header.get("alg") != "HS256":
        raise AuthError("JWT algorithm is not supported")
    payload = _json_from_b64(encoded_payload)
    current = int(time.time()) if now is None else now
    try:
        expires_at = int(payload["exp"])
        issued_at = int(payload["iat"])
        not_before = int(payload["nbf"])
        subject = str(payload["sub"])
        tenant_id = str(payload["tenant_id"])
        token_use = str(payload["token_use"])
        jti = str(payload["jti"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AuthError("JWT claims are incomplete or invalid") from exc
    if payload.get("iss") != SESSION_JWT_ISSUER:
        raise AuthError("JWT issuer is invalid")
    if payload.get("aud") != SESSION_JWT_AUDIENCE:
        raise AuthError("JWT audience is invalid")
    if token_use not in SESSION_JWT_USES:
        raise AuthError("JWT token use is invalid")
    if required_token_use is not None and token_use != required_token_use:
        raise AuthError(f"JWT is not valid for {required_token_use}")
    if not subject or not tenant_id or not jti:
        raise AuthError("JWT identity claims are empty")
    if not_before > current:
        raise AuthError("JWT is not active")
    if issued_at > current + 60:
        raise AuthError("JWT issued-at time is in the future")
    if expires_at <= current:
        raise AuthError("JWT is expired")
    if expires_at <= issued_at or expires_at - issued_at > 3600:
        raise AuthError("JWT lifetime is invalid")
    return Principal(
        subject=subject,
        tenant_id=tenant_id,
        roles=frozenset(str(role) for role in payload.get("roles", [])),
        scopes=frozenset(str(scope) for scope in payload.get("scopes", [])),
        auth_type=f"jwt:{token_use}",
        token_id=jti,
    )


def load_oidc_config_from_env() -> dict[str, str]:
    """Load OIDC runtime config from environment (fail-closed if incomplete)."""

    issuer = os.getenv("EDC_OIDC_ISSUER", "").strip()
    audience = os.getenv("EDC_OIDC_AUDIENCE", "").strip()
    jwks_json = os.getenv("EDC_OIDC_JWKS_JSON", "").strip()
    jwks_url = os.getenv("EDC_OIDC_JWKS_URL", "").strip()
    if not issuer or not audience:
        raise AuthError("EDC_OIDC_ISSUER and EDC_OIDC_AUDIENCE are required for oidc mode")
    if not jwks_json and not jwks_url:
        raise AuthError("EDC_OIDC_JWKS_JSON or EDC_OIDC_JWKS_URL is required for oidc mode")
    return {
        "issuer": issuer,
        "audience": audience,
        "jwks_json": jwks_json,
        "jwks_url": jwks_url,
    }


# Standard OIDC scope names are not product authorization scopes.
OIDC_PROTOCOL_SCOPES = frozenset(
    {
        "openid",
        "profile",
        "email",
        "address",
        "phone",
        "offline_access",
    }
)

# In-process JWKS URL cache: (expires_monotonic, document)
_JWKS_URL_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_JWKS_URL_CACHE_TTL_SECONDS = 300.0


def _fetch_jwks_document(*, jwks_json: str, jwks_url: str) -> dict[str, Any]:
    if jwks_json:
        try:
            doc = json.loads(jwks_json)
        except json.JSONDecodeError as exc:
            raise AuthError("EDC_OIDC_JWKS_JSON is not valid JSON") from exc
        if not isinstance(doc, dict) or "keys" not in doc:
            raise AuthError("JWKS document must be an object with keys[]")
        # Same list gate as URL fetch / principal_from_oidc_jwt (c09-a17 / c10).
        if not isinstance(doc.get("keys"), list):
            raise AuthError("JWKS keys must be a list")
        return doc
    # URL fetch — stdlib only; fail closed on network/HTTP errors.
    # Short TTL cache avoids re-fetching JWKS on every authenticated request.
    # Scheme allowlist: https only (blocks file://, gopher://, and raw SSRF
    # to unexpected schemes). http is rejected even for loopback so operators
    # must pin JWKS via EDC_OIDC_JWKS_JSON for pure-local labs.
    import time as _time
    import urllib.error
    import urllib.parse
    import urllib.request

    try:
        parsed = urllib.parse.urlparse(jwks_url)
    except ValueError as exc:
        raise AuthError("OIDC JWKS URL is unreachable") from exc
    if parsed.scheme.lower() != "https":
        raise AuthError("OIDC JWKS URL must use https")
    if not parsed.netloc:
        raise AuthError("OIDC JWKS URL is missing a host")
    host = (parsed.hostname or "").lower()
    # Block common metadata / link-local destinations even over https.
    if host in {"metadata.google.internal", "metadata"} or host.endswith(
        ".metadata.google.internal"
    ):
        raise AuthError("OIDC JWKS URL host is not allowed")
    if host in {"169.254.169.254", "metadata.azure.com"}:
        raise AuthError("OIDC JWKS URL host is not allowed")

    cached = _JWKS_URL_CACHE.get(jwks_url)
    now_m = _time.monotonic()
    if cached is not None:
        expires_at, doc = cached
        if now_m < expires_at and isinstance(doc, dict) and "keys" in doc:
            return doc

    # Reject redirects so https://evil → file:// or internal hosts cannot land.
    from edc_translation.http_json import open_http_no_redirect
    from urllib.request import Request
    import http.client

    try:
        with open_http_no_redirect(Request(jwks_url, method="GET"), timeout=5) as resp:
            body = resp.read(2_000_001)  # hard cap ~2 MiB
    except (
        urllib.error.URLError,
        TimeoutError,
        ValueError,
        http.client.InvalidURL,
        http.client.HTTPException,
        OSError,
    ) as exc:
        raise AuthError("OIDC JWKS URL is unreachable") from exc
    if len(body) > 2_000_000:
        raise AuthError("OIDC JWKS document exceeds size limit")
    try:
        doc = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthError("OIDC JWKS URL returned invalid JSON") from exc
    if not isinstance(doc, dict) or "keys" not in doc:
        raise AuthError("JWKS document must be an object with keys[]")
    if not isinstance(doc.get("keys"), list):
        raise AuthError("JWKS keys must be a list")
    _JWKS_URL_CACHE[jwks_url] = (now_m + _JWKS_URL_CACHE_TTL_SECONDS, doc)
    return doc


def _rsa_public_key_from_jwk(jwk: dict[str, Any]) -> Any:
    try:
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.backends import default_backend
    except ModuleNotFoundError as exc:
        # cryptography is a declared product dependency (OIDC RS256). Map
        # accidental install gaps to AuthError so middleware returns 503
        # rather than an uncaught 500 (c12-a05).
        raise AuthError("OIDC RSA verification requires cryptography") from exc

    if jwk.get("kty") != "RSA":
        raise AuthError("Only RSA JWKs are supported")
    use = jwk.get("use")
    if use is not None and str(use) != "sig":
        raise AuthError("RSA JWK use must be sig")
    alg = jwk.get("alg")
    if alg is not None and str(alg) != "RS256":
        raise AuthError("RSA JWK alg must be RS256")
    # RFC 7517 key_ops: when present, require list/tuple including "verify"
    # so encryption-only multi-purpose JWKS entries cannot sign-verify (c11-a08).
    key_ops = jwk.get("key_ops")
    if key_ops is not None:
        if not isinstance(key_ops, (list, tuple)):
            raise AuthError("RSA JWK key_ops must include verify")
        if "verify" not in key_ops:
            raise AuthError("RSA JWK key_ops must include verify")
    # Map material parse/construction errors to AuthError so
    # PrincipalAuthMiddleware returns 503 (backend/config) rather than an
    # uncaught 500 (c08-a01). AuthError subclasses ValueError, so the CWE-326
    # short-modulus policy raise MUST stay outside this except — otherwise it
    # is re-wrapped as "RSA JWK is incomplete" and kid-selected short keys
    # skip the failed-auth budget as a backend 503 (c12-a12).
    try:
        n = int.from_bytes(_b64url_decode(str(jwk["n"])), "big")
        e = int.from_bytes(_b64url_decode(str(jwk["e"])), "big")
    except (KeyError, ValueError, TypeError) as exc:
        raise AuthError("RSA JWK is incomplete") from exc
    # Enforce minimum 2048-bit modulus (CWE-326) as a distinct policy AuthError.
    if n.bit_length() < 2048:
        raise AuthError("RSA JWK modulus must be at least 2048 bits")
    try:
        return rsa.RSAPublicNumbers(e, n).public_key(default_backend())
    except (ValueError, TypeError) as exc:
        raise AuthError("RSA JWK is incomplete") from exc


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    try:
        return base64.urlsafe_b64decode(data + pad)
    except binascii.Error as exc:
        # base64 raises binascii.Error (not ValueError) for bad padding/alphabet.
        raise ValueError("invalid base64url") from exc


def principal_from_oidc_jwt(
    token: str,
    *,
    issuer: str,
    audience: str,
    jwks: dict[str, Any],
    now: int | None = None,
) -> Principal:
    """Validate an RS256 OIDC access token against a JWKS document."""

    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from cryptography.exceptions import InvalidSignature
    except ModuleNotFoundError as exc:
        # Defense-in-depth with packaging (c12-a05): accidental install gaps map
        # to AuthError/503 rather than an uncaught ModuleNotFoundError 500.
        # cryptography is also imported inside _rsa_public_key_from_jwk; this
        # wraps the verify-path imports that run first.
        raise AuthError("OIDC RSA verification requires cryptography") from exc

    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".", 2)
    except ValueError as exc:
        raise AuthError("JWT must have three segments") from exc
    # JWT compact serialization is base64url (ASCII). Non-ASCII payload/header
    # segments make signing_input.encode("ascii") raise UnicodeEncodeError —
    # must map to AuthError so middleware returns 401 + failed-auth budget
    # rather than an uncaught 500 status oracle that skips the budget (c13-a01).
    # Parity with principal_from_session_jwt non-ASCII gate (c12-a08).
    if not (
        encoded_header.isascii()
        and encoded_payload.isascii()
        and encoded_signature.isascii()
    ):
        raise AuthError("OIDC JWT signature encoding is invalid")
    header = _json_from_b64(encoded_header)
    alg = header.get("alg")
    if alg != "RS256":
        raise AuthError("OIDC JWT algorithm must be RS256")
    kid = header.get("kid")
    raw_keys = jwks.get("keys")
    if raw_keys is None:
        keys = []
    elif not isinstance(raw_keys, list):
        raise AuthError("JWKS keys must be a list")
    else:
        keys = list(raw_keys)
    if not keys:
        raise AuthError("JWKS has no keys")
    selected: dict[str, Any] | None = None
    if kid:
        for key in keys:
            if isinstance(key, dict) and key.get("kid") == kid:
                selected = key
                break
        if selected is None:
            raise AuthError("OIDC JWT kid not found in JWKS")
    else:
        # Prefer use=sig keys when kid is absent.
        preferred = [
            key
            for key in keys
            if isinstance(key, dict) and key.get("use") in (None, "sig")
        ]
        first = preferred[0] if preferred else keys[0]
        if not isinstance(first, dict):
            raise AuthError("JWKS keys entry is invalid")
        selected = first
    try:
        public_key = _rsa_public_key_from_jwk(selected)
    except AuthError as exc:
        # Kid-selected policy rejects (non-RSA / use≠sig / alg≠RS256 / key_ops /
        # short modulus) are client credential failures: multi-alg IdP JWKS
        # publishes those kids publicly, and treating them as backend 503 skips
        # the failed-auth budget (c10-a01 / c11-a08 / c12-a12). Material
        # incompleteness / auto-selected keys stay backend-plane AuthError.
        if kid and str(exc) in {
            "Only RSA JWKs are supported",
            "RSA JWK use must be sig",
            "RSA JWK alg must be RS256",
            "RSA JWK key_ops must include verify",
            "RSA JWK modulus must be at least 2048 bits",
        }:
            raise AuthError("OIDC JWT selected key is unusable") from exc
        raise
    signing_input = f"{encoded_header}.{encoded_payload}".encode("ascii")
    try:
        signature = _b64url_decode(encoded_signature)
    except ValueError as exc:
        raise AuthError("OIDC JWT signature encoding is invalid") from exc
    try:
        public_key.verify(
            signature,
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except InvalidSignature as exc:
        raise AuthError("OIDC JWT signature verification failed") from exc
    payload = _json_from_b64(encoded_payload)
    current = int(time.time()) if now is None else now
    try:
        expires_at = int(payload["exp"])
        issued_at = int(payload.get("iat", current))
        subject = str(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AuthError("OIDC JWT claims are incomplete or invalid") from exc
    if payload.get("iss") != issuer:
        raise AuthError("OIDC JWT issuer is invalid")
    aud = payload.get("aud")
    if isinstance(aud, list):
        if audience not in [str(a) for a in aud]:
            raise AuthError("OIDC JWT audience is invalid")
    elif str(aud) != audience:
        raise AuthError("OIDC JWT audience is invalid")
    if expires_at <= current:
        raise AuthError("OIDC JWT is expired")
    if issued_at > current + 60:
        raise AuthError("OIDC JWT issued-at time is in the future")
    if not subject:
        raise AuthError("OIDC JWT subject is empty")
    tenant_id = str(
        payload.get("tenant_id")
        or payload.get("tid")
        or os.getenv("EDC_OIDC_DEFAULT_TENANT", "standalone")
    )
    # realm_access must be a dict; non-dict must not 500 the request path.
    roles_raw = payload.get("roles")
    if not roles_raw:
        realm_access = payload.get("realm_access")
        if isinstance(realm_access, dict):
            roles_raw = realm_access.get("roles") or []
        else:
            roles_raw = []
    if isinstance(roles_raw, dict):
        roles_raw = roles_raw.get("roles") or []
    if not isinstance(roles_raw, (list, tuple, set, frozenset)):
        roles_raw = []
    scopes_raw = payload.get("scopes") or payload.get("scope") or []
    if isinstance(scopes_raw, str):
        scopes_raw = [s for s in scopes_raw.split() if s]
    if not isinstance(scopes_raw, (list, tuple, set, frozenset)):
        scopes_raw = []
    roles = frozenset(str(r) for r in roles_raw)
    # Drop OIDC protocol scopes so "openid profile email" does not block role maps.
    scopes = frozenset(
        str(s) for s in scopes_raw if str(s) not in OIDC_PROTOCOL_SCOPES
    )
    if roles:
        scopes = scopes | scopes_for_roles(roles)
    if not scopes:
        # Least-privilege defaults for validated subjects without product scopes/roles.
        # Viewer-class only — never grant audit:read without an explicit role map.
        scopes = ROLE_SCOPES["viewer"]
    token_id = str(payload.get("jti") or payload.get("sid") or subject)
    return Principal(
        subject=subject,
        tenant_id=tenant_id,
        roles=roles,
        scopes=scopes,
        auth_type="oidc",
        token_id=token_id,
    )


def create_oidc_rs256_token(
    *,
    private_key_pem: bytes,
    kid: str,
    issuer: str,
    audience: str,
    subject: str,
    tenant_id: str = "standalone",
    roles: list[str] | None = None,
    scopes: list[str] | None = None,
    ttl_seconds: int = 600,
    now: int | None = None,
) -> str:
    """Mint an RS256 JWT for laptop OIDC tests (not a production IdP)."""

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    current = int(time.time()) if now is None else now
    header = {"alg": "RS256", "typ": "JWT", "kid": kid}
    payload = {
        "sub": subject,
        "iss": issuer,
        "aud": audience,
        "iat": current,
        "exp": current + ttl_seconds,
        "tenant_id": tenant_id,
        # None → lab defaults; explicit [] stays empty so callers can test
        # least-privilege OIDC subjects without product roles/scopes.
        "roles": ["tenant_admin", "model_admin"] if roles is None else list(roles),
        "scopes": (
            sorted(scopes_for_roles({"tenant_admin", "model_admin"}))
            if scopes is None
            else list(scopes)
        ),
        "jti": secrets.token_urlsafe(12),
    }
    signing_input = ".".join((_b64_json(header), _b64_json(payload)))
    signature = private_key.sign(
        signing_input.encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{signing_input}.{_b64_bytes(signature)}"


def generate_rsa_jwks_pair(*, kid: str = "zrc-laptop-1") -> dict[str, Any]:
    """Generate RSA key pair + JWKS for laptop OIDC product path tests."""

    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.backends import default_backend

    private_key = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_numbers = private_key.public_key().public_numbers()

    def _int_b64(val: int) -> str:
        length = (val.bit_length() + 7) // 8
        return base64.urlsafe_b64encode(val.to_bytes(length, "big")).decode("ascii").rstrip("=")

    jwk = {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": _int_b64(public_numbers.n),
        "e": _int_b64(public_numbers.e),
    }
    return {
        "private_key_pem": private_pem,
        "kid": kid,
        "jwks": {"keys": [jwk]},
    }


class InMemoryAuditSink:
    def __init__(self) -> None:
        self._events: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> AuditEvent:
        self._events.append(event)
        return event

    def list_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> list[AuditEvent]:
        events = self._events
        if tenant_id is not None:
            events = [event for event in events if event.tenant_id == tenant_id]
        if event_type is not None:
            events = [event for event in events if event.event_type == event_type]
        return list(events)


def audit_event(
    *,
    event_type: str,
    outcome: AuditOutcome,
    principal: Principal,
    resource: str,
    details: dict[str, Any] | None = None,
    now: int | None = None,
) -> AuditEvent:
    return AuditEvent(
        event_type=event_type,
        outcome=outcome,
        tenant_id=principal.tenant_id,
        subject=principal.subject,
        resource=resource,
        timestamp=int(time.time()) if now is None else now,
        details=details or {},
    )


def _b64_json(payload: dict[str, Any]) -> str:
    return _b64_bytes(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )


def _b64_bytes(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _json_from_b64(payload: str) -> dict[str, Any]:
    """Decode a JWT segment; map all parse failures to client AuthError (401)."""

    try:
        padding = "=" * (-len(payload) % 4)
        raw = base64.urlsafe_b64decode((payload + padding).encode("ascii"))
        doc = json.loads(raw.decode("utf-8"))
    except (
        binascii.Error,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
    ) as exc:
        raise AuthError("JWT segment is not valid base64url JSON") from exc
    if not isinstance(doc, dict):
        raise AuthError("JWT segment must be a JSON object")
    return doc


def _optional_int(value: Any) -> int | None:
    return None if value is None else int(value)
