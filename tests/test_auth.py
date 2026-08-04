from __future__ import annotations

import base64
import hashlib
import hmac
import json

import pytest

from edc_translation.auth import (
    API_TOKEN_V1_PREFIX,
    API_TOKEN_VERSION,
    AuditOutcome,
    AuthError,
    InMemoryAuditSink,
    JsonTokenAuditStore,
    LdapConfig,
    Principal,
    audit_event,
    api_token_v1_lookup_digest,
    create_session_jwt,
    deployment_auth_policy_error,
    disabled_auth_principal,
    hash_api_token,
    issue_api_token,
    is_production_auth_mode,
    principal_from_api_token,
    principal_from_session_jwt,
    require_production_auth_mode,
    require_mcp_tool_scope,
    require_deployment_auth_policy,
    require_scope,
    require_tenant,
    scopes_for_roles,
    verify_api_token,
)


def _resign_jwt_claim(
    token: str,
    *,
    secret: str,
    claim: str,
    value,
) -> str:
    encoded_header, encoded_payload, _ = token.split(".", 2)
    padded_payload = encoded_payload + "=" * (-len(encoded_payload) % 4)
    payload = json.loads(base64.urlsafe_b64decode(padded_payload).decode("utf-8"))
    payload[claim] = value
    changed_payload = base64.urlsafe_b64encode(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii").rstrip("=")
    signing_input = f"{encoded_header}.{changed_payload}"
    signature = base64.urlsafe_b64encode(
        hmac.new(
            secret.encode("utf-8"),
            signing_input.encode("ascii"),
            hashlib.sha256,
        ).digest()
    ).decode("ascii").rstrip("=")
    return f"{signing_input}.{signature}"


def test_api_token_hash_does_not_store_plaintext_and_verifies():
    token = "edc_example_token"
    stored_hash = hash_api_token(token)

    assert token not in stored_hash
    assert verify_api_token(token, stored_hash) is True
    assert verify_api_token("wrong-token", stored_hash) is False


def test_issue_api_token_binds_tenant_scopes_and_expiry():
    issued = issue_api_token(
        tenant_id="tenant-a",
        scopes={"translation:submit"},
        created_by="alice",
        ttl_seconds=60,
        now=100,
    )

    principal = principal_from_api_token(
        issued.plaintext_token,
        [issued.record],
        now=120,
    )

    assert principal.subject == "alice"
    assert principal.tenant_id == "tenant-a"
    assert principal.scopes == frozenset({"translation:submit"})
    assert principal.token_id == issued.record.token_id
    assert issued.plaintext_token.startswith(API_TOKEN_V1_PREFIX)
    assert issued.record.token_version == API_TOKEN_VERSION
    assert issued.record.lookup_digest == hashlib.sha256(
        issued.plaintext_token.encode("utf-8")
    ).hexdigest()
    assert api_token_v1_lookup_digest(issued.plaintext_token) == (
        issued.record.lookup_digest
    )
    assert issued.plaintext_token not in issued.record.lookup_digest

    with pytest.raises(AuthError, match="expired or revoked"):
        principal_from_api_token(issued.plaintext_token, [issued.record], now=161)


@pytest.mark.parametrize(
    "token",
    ["", "edc_legacy_token", "edc_v2_" + "a" * 43, "edc_v1_short"],
)
def test_v1_lookup_rejects_unsupported_token_formats(token):
    assert api_token_v1_lookup_digest(token) is None


def test_json_token_audit_store_persists_hash_revocation_and_audit(tmp_path):
    store_path = tmp_path / "security-store.json"
    store = JsonTokenAuditStore(store_path)
    issued = issue_api_token(
        tenant_id="tenant-a",
        scopes={"translation:submit"},
        created_by="alice",
        ttl_seconds=300,
        now=100,
    )

    store.save_token(issued.record)
    principal = store.principal_from_token(issued.plaintext_token, now=120)
    raw = store_path.read_text(encoding="utf-8")

    assert issued.plaintext_token not in raw
    assert principal.tenant_id == "tenant-a"
    assert store.list_tokens()[0].last_used_at == 120
    assert store.list_audit_events(event_type="api_token.used")[0].resource == (
        issued.record.token_id
    )

    store.revoke_token(issued.record.token_id, principal=principal, now=130)

    with pytest.raises(AuthError, match="expired or revoked"):
        store.principal_from_token(issued.plaintext_token, now=140)
    assert store.list_tokens()[0].revoked_at == 130
    assert store.list_audit_events(event_type="api_token.revoked")
    assert store.list_audit_events(event_type="api_token.denied")


def test_json_token_store_rejects_duplicate_identity(tmp_path):
    store = JsonTokenAuditStore(tmp_path / "security-store.json")
    issued = issue_api_token(
        tenant_id="tenant-a", scopes=set(), created_by="alice", now=100
    )

    store.save_token(issued.record)
    with pytest.raises(AuthError, match="identity already exists"):
        store.save_token(issued.record)


def test_jwt_session_round_trip_and_expiry():
    principal = Principal(
        subject="alice",
        tenant_id="tenant-a",
        roles=frozenset({"translator"}),
        scopes=scopes_for_roles(frozenset({"translator"})),
        auth_type="ldap",
    )

    token = create_session_jwt(
        principal,
        secret="test-secret",
        ttl_seconds=60,
        now=100,
    )
    parsed = principal_from_session_jwt(token, secret="test-secret", now=120)

    assert parsed.subject == "alice"
    assert parsed.tenant_id == "tenant-a"
    assert "translation:submit" in parsed.scopes
    assert parsed.auth_type == "jwt:access"

    with pytest.raises(AuthError, match="expired"):
        principal_from_session_jwt(token, secret="test-secret", now=161)

    with pytest.raises(AuthError, match="signature"):
        principal_from_session_jwt(token, secret="wrong-secret", now=120)


def test_browser_session_jwt_is_short_lived_and_purpose_bound():
    principal = Principal(
        subject="browser-user",
        tenant_id="tenant-a",
        scopes=frozenset({"audit:read"}),
    )
    token = create_session_jwt(
        principal,
        secret="test-secret",
        ttl_seconds=900,
        now=100,
        token_use="browser_session",
    )

    parsed = principal_from_session_jwt(
        token,
        secret="test-secret",
        now=120,
        required_token_use="browser_session",
    )
    assert parsed.auth_type == "jwt:browser_session"
    assert parsed.token_id

    with pytest.raises(AuthError, match="not valid for access"):
        principal_from_session_jwt(
            token,
            secret="test-secret",
            now=120,
            required_token_use="access",
        )

    with pytest.raises(AuthError, match="ttl_seconds"):
        create_session_jwt(
            principal,
            secret="test-secret",
            ttl_seconds=3601,
        )


@pytest.mark.parametrize(
    ("claim", "value", "message"),
    [
        ("iss", "other-service", "issuer"),
        ("aud", "other-audience", "audience"),
        ("nbf", 121, "not active"),
        ("jti", "", "identity claims"),
        ("exp", 3701, "lifetime"),
        ("iat", [], "claims are incomplete"),
    ],
)
def test_session_jwt_rejects_invalid_security_claims(claim, value, message):
    token = create_session_jwt(
        Principal(subject="alice", tenant_id="tenant-a"),
        secret="test-secret",
        ttl_seconds=900,
        now=100,
        token_use="browser_session",
    )
    tampered = _resign_jwt_claim(
        token,
        secret="test-secret",
        claim=claim,
        value=value,
    )

    with pytest.raises(AuthError, match=message):
        principal_from_session_jwt(
            tampered,
            secret="test-secret",
            now=120,
            required_token_use="browser_session",
        )


def test_session_jwt_non_ascii_segments_are_autherror_not_typeerror():
    """Non-ASCII compact segments must not raise TypeError (c12-a08 500 oracle)."""

    principal = Principal(subject="alice", tenant_id="tenant-a")
    token = create_session_jwt(
        principal,
        secret="test-secret",
        ttl_seconds=900,
        now=100,
        token_use="access",
    )
    header, payload, signature = token.split(".", 2)
    non_ascii_sig = f"{header}.{payload}.{signature[:8]}\u00f1"
    non_ascii_payload = f"{header}.{payload}\u00f1.{signature}"

    for bad in (non_ascii_sig, non_ascii_payload):
        with pytest.raises(AuthError, match="signature verification failed"):
            principal_from_session_jwt(
                bad,
                secret="test-secret",
                now=120,
                required_token_use="access",
            )


def test_scope_and_tenant_authorization_checks():
    principal = Principal(
        subject="alice",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:read"}),
    )

    require_scope(principal, "translation:read")
    require_tenant(principal, "tenant-a")

    with pytest.raises(AuthError, match="scope"):
        require_scope(principal, "translation:submit")
    with pytest.raises(AuthError, match="cannot access"):
        require_tenant(principal, "tenant-b")


def test_disabled_auth_principal_is_local_admin_shape():
    principal = disabled_auth_principal()

    assert principal.auth_type == "disabled"
    assert principal.tenant_id == "standalone"
    assert "translation:submit" in principal.scopes
    assert "tokens:write" in principal.scopes


def test_disabled_auth_is_rejected_for_production_mode():
    assert is_production_auth_mode("standalone_jwt") is False
    assert is_production_auth_mode("oidc") is True
    assert is_production_auth_mode("disabled") is False

    with pytest.raises(AuthError, match="local/test auth"):
        require_production_auth_mode("standalone_jwt")
    with pytest.raises(AuthError, match="never performed an LDAP bind"):
        require_production_auth_mode("jwt_ldap")
    with pytest.raises(AuthError, match="dev-only"):
        require_production_auth_mode("disabled")
    with pytest.raises(AuthError, match="unsupported"):
        require_production_auth_mode("unknown")
    # OIDC is the implemented production-capable external identity mode.
    require_production_auth_mode("oidc")


@pytest.mark.parametrize("mode", ["disabled", "static", "standalone_jwt"])
@pytest.mark.parametrize("environment", ["local", "local-kind", "dev", "test"])
def test_local_auth_modes_are_limited_to_exact_local_environments(
    mode: str, environment: str
):
    assert deployment_auth_policy_error(mode, environment) is None
    require_deployment_auth_policy(mode, environment)


@pytest.mark.parametrize("mode", ["disabled", "static", "standalone_jwt"])
@pytest.mark.parametrize(
    "environment",
    ["staging", "approved_staging", "production", "offline-render-nonproof"],
)
def test_local_auth_modes_fail_closed_in_every_nonlocal_environment(
    mode: str, environment: str
):
    assert "local-only" in str(deployment_auth_policy_error(mode, environment))
    with pytest.raises(AuthError, match="local-only"):
        require_deployment_auth_policy(mode, environment)


def test_mcp_tools_require_mapped_scopes():
    submitter = Principal(
        subject="svc",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:submit"}),
    )
    viewer = Principal(
        subject="svc",
        tenant_id="tenant-a",
        scopes=frozenset({"translation:read"}),
    )

    require_mcp_tool_scope(submitter, "translation_submit_text")

    with pytest.raises(AuthError, match="scope"):
        require_mcp_tool_scope(viewer, "translation_submit_text")
    with pytest.raises(AuthError, match="unknown MCP tool"):
        require_mcp_tool_scope(submitter, "missing_tool")


def test_audit_sink_records_and_filters_events():
    sink = InMemoryAuditSink()
    principal = Principal(subject="alice", tenant_id="tenant-a")
    event = audit_event(
        event_type="job.submitted",
        outcome=AuditOutcome.SUCCESS,
        principal=principal,
        resource="trjob_1",
        details={"provider_id": "deterministic_ci"},
        now=100,
    )

    sink.record(event)

    assert sink.list_events(tenant_id="tenant-a") == [event]
    assert sink.list_events(event_type="job.submitted") == [event]
    assert sink.list_events(tenant_id="tenant-b") == []
    assert event.to_dict()["outcome"] == "success"


def test_ldap_config_reports_missing_secret_env(monkeypatch):
    monkeypatch.delenv("EDC_LDAP_BIND_DN", raising=False)
    monkeypatch.setenv("EDC_LDAP_BIND_PASSWORD", "secret")
    config = LdapConfig(
        url="ldaps://ldap.example.test",
        user_search_base="ou=users,dc=example,dc=test",
        group_search_base="ou=groups,dc=example,dc=test",
    )

    assert config.missing_secret_env() == ["EDC_LDAP_BIND_DN"]


def test_ldap_config_rejects_empty_structural_fields():
    with pytest.raises(AuthError):
        LdapConfig(
            url="ldaps://ldap.example.test",
            user_search_base="",
            group_search_base="ou=groups,dc=example,dc=test",
        )


def test_ldap_config_rejects_non_ldap_url_scheme():
    with pytest.raises(AuthError):
        LdapConfig(
            url="https://ldap.example.test",
            user_search_base="ou=users,dc=example,dc=test",
            group_search_base="ou=groups,dc=example,dc=test",
        )


def test_ldap_config_ready_for_bind_is_local_only(monkeypatch):
    config = LdapConfig(
        url="ldaps://ldap.example.test",
        user_search_base="ou=users,dc=example,dc=test",
        group_search_base="ou=groups,dc=example,dc=test",
    )
    monkeypatch.delenv("EDC_LDAP_BIND_DN", raising=False)
    monkeypatch.delenv("EDC_LDAP_BIND_PASSWORD", raising=False)
    assert config.ready_for_bind() is False

    monkeypatch.setenv("EDC_LDAP_BIND_DN", "cn=svc,dc=example,dc=test")
    monkeypatch.setenv("EDC_LDAP_BIND_PASSWORD", "secret")
    # Local readiness only: secrets are present and structure is valid. This does
    # NOT assert a real directory bind will succeed.
    assert config.ready_for_bind() is True
    assert config.required_secret_envs() == (
        "EDC_LDAP_BIND_DN",
        "EDC_LDAP_BIND_PASSWORD",
    )
