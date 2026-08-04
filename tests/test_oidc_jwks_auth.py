"""OIDC/JWKS product auth path (laptop IdP)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from edc_translation.auth import (
    AuthError,
    create_oidc_rs256_token,
    generate_rsa_jwks_pair,
    principal_from_oidc_jwt,
    require_production_auth_mode,
)
from edc_translation.api import app


def test_oidc_rs256_roundtrip_and_rejects() -> None:
    pair = generate_rsa_jwks_pair(kid="test-kid")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="alice",
        tenant_id="tenant-a",
    )
    principal = principal_from_oidc_jwt(
        token,
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        jwks=pair["jwks"],
    )
    assert principal.subject == "alice"
    assert principal.tenant_id == "tenant-a"
    assert principal.auth_type == "oidc"
    assert "models:read" in principal.scopes

    with pytest.raises(AuthError, match="issuer"):
        principal_from_oidc_jwt(
            token,
            issuer="https://evil/",
            audience="edc-api",
            jwks=pair["jwks"],
        )
    with pytest.raises(AuthError, match="audience"):
        principal_from_oidc_jwt(
            token,
            issuer="https://idp.test/realms/edc",
            audience="wrong-aud",
            jwks=pair["jwks"],
        )
    expired = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="alice",
        ttl_seconds=1,
        now=1_000_000,
    )
    with pytest.raises(AuthError, match="expired"):
        principal_from_oidc_jwt(
            expired,
            issuer="https://idp.test/realms/edc",
            audience="edc-api",
            jwks=pair["jwks"],
            now=1_000_100,
        )


def test_require_production_auth_mode_accepts_oidc() -> None:
    require_production_auth_mode("oidc")
    with pytest.raises(AuthError):
        require_production_auth_mode("standalone_jwt")


def test_jwks_url_rejects_non_https_schemes() -> None:
    """JWKS URL fetch must not allow file:// or other non-https schemes (SSRF)."""
    from edc_translation.auth import AuthError, _fetch_jwks_document

    for bad in (
        "file:///etc/passwd",
        "http://127.0.0.1:8080/jwks",
        "gopher://evil/",
        "ftp://evil/jwks",
        "",
    ):
        with pytest.raises(AuthError, match="https"):
            _fetch_jwks_document(jwks_json="", jwks_url=bad)


def test_oidc_protocol_scopes_do_not_block_role_map() -> None:
    """Standard OIDC scope claim must not prevent ROLE_SCOPES expansion."""
    pair = generate_rsa_jwks_pair(kid="proto-kid")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="carol",
        tenant_id="tenant-a",
        roles=["translator"],
        scopes=["openid", "profile", "email"],
    )
    principal = principal_from_oidc_jwt(
        token,
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        jwks=pair["jwks"],
    )
    assert "translation:submit" in principal.scopes
    assert "openid" not in principal.scopes
    assert "audit:read" not in principal.scopes


def test_oidc_empty_roles_scopes_get_viewer_defaults() -> None:
    pair = generate_rsa_jwks_pair(kid="realm-kid")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="dave",
        roles=[],
        scopes=[],
    )
    principal = principal_from_oidc_jwt(
        token,
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        jwks=pair["jwks"],
    )
    # Viewer least-privilege defaults when no product scopes/roles.
    assert "models:read" in principal.scopes
    assert "translation:read" in principal.scopes
    assert "audit:read" not in principal.scopes


def test_oidc_realm_access_non_dict_does_not_crash() -> None:
    """Non-dict realm_access must not AttributeError (500 risk)."""
    import base64
    import json as _json

    pair = generate_rsa_jwks_pair(kid="bad-realm")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="erin",
        roles=[],
        scopes=["openid"],
    )
    # Rebuild JWT payload with realm_access as a string (malformed IdP claim).
    header_b64, payload_b64, sig_b64 = token.split(".")
    pad = "=" * (-len(payload_b64) % 4)
    payload = _json.loads(base64.urlsafe_b64decode(payload_b64 + pad))
    payload["realm_access"] = "not-a-dict"
    payload.pop("roles", None)
    # Re-sign with create helper by minting clean then only asserting principal
    # path: use principal_from_oidc_jwt on a freshly minted token that includes
    # non-dict via manual RSA sign (reuse create with empty roles).
    # Simpler path: mint empty and inject via principal after verifying
    # realm_access handling with a unit-level call that still verifies signature.
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    private_key = serialization.load_pem_private_key(
        pair["private_key_pem"], password=None
    )

    def _b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    new_payload_b64 = _b64(_json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{new_payload_b64}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    bad_token = f"{header_b64}.{new_payload_b64}.{_b64(signature)}"
    principal = principal_from_oidc_jwt(
        bad_token,
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        jwks=pair["jwks"],
    )
    assert principal.subject == "erin"
    assert "audit:read" not in principal.scopes


def test_api_oidc_mode_accepts_jwks_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    pair = generate_rsa_jwks_pair(kid="api-kid")
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://idp.test/realms/edc")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-api")
    monkeypatch.setenv("EDC_OIDC_JWKS_JSON", json.dumps(pair["jwks"]))
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="bob",
    )
    client = TestClient(app)
    denied = client.get("/api/v1/translation/hardware-profiles")
    assert denied.status_code == 401
    ok = client.get(
        "/api/v1/translation/hardware-profiles",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok.status_code == 200
    assert "profiles" in ok.json()


def test_api_oidc_mode_fail_closed_without_jwks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://idp.test/realms/edc")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-api")
    monkeypatch.delenv("EDC_OIDC_JWKS_JSON", raising=False)
    monkeypatch.delenv("EDC_OIDC_JWKS_URL", raising=False)
    client = TestClient(app)
    # Missing config must not fall open.
    resp = client.get(
        "/api/v1/translation/hardware-profiles",
        headers={"Authorization": "Bearer not-a-token"},
    )
    assert resp.status_code in {401, 503}


def test_rsa_jwk_invalid_base64_is_autherror() -> None:
    """Invalid base64 n/e must become AuthError, not binascii.Error (c08-a01)."""
    from edc_translation.auth import _rsa_public_key_from_jwk

    # Single char "a" is invalid base64url (binascii.Error → incomplete).
    # Note: many garbage strings (e.g. "!!!!") still decode to empty/small
    # integers and hit the short-modulus policy path instead (c12-a12).
    with pytest.raises(AuthError, match="RSA JWK is incomplete"):
        _rsa_public_key_from_jwk(
            {"kty": "RSA", "kid": "x", "n": "a", "e": "AQAB"}
        )


def test_rsa_jwk_degenerate_params_is_autherror() -> None:
    """Short modulus is CWE-326 policy AuthError; other material maps incomplete."""
    import base64

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import rsa

    from edc_translation.auth import _rsa_public_key_from_jwk

    def b64url_uint(n: int) -> str:
        length = max(1, (n.bit_length() + 7) // 8)
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    # n with bit_length < 2048 must surface the modulus policy message (c12-a12),
    # not be swallowed by the ValueError→incomplete wrapper (AuthError⊂ValueError).
    with pytest.raises(AuthError, match="RSA JWK modulus must be at least 2048 bits"):
        _rsa_public_key_from_jwk(
            {
                "kty": "RSA",
                "kid": "x",
                "n": b64url_uint(1),
                "e": b64url_uint(65537),
            }
        )
    with pytest.raises(AuthError, match="RSA JWK modulus must be at least 2048 bits"):
        _rsa_public_key_from_jwk(
            {
                "kty": "RSA",
                "kid": "x",
                "n": b64url_uint(65537),
                "e": b64url_uint(1),
            }
        )
    # Real 1024-bit RSA public material is also short-modulus policy.
    short = rsa.generate_private_key(
        public_exponent=65537, key_size=1024, backend=default_backend()
    )
    sp = short.public_key().public_numbers()
    with pytest.raises(AuthError, match="RSA JWK modulus must be at least 2048 bits"):
        _rsa_public_key_from_jwk(
            {
                "kty": "RSA",
                "kid": "short",
                "use": "sig",
                "alg": "RS256",
                "n": b64url_uint(sp.n),
                "e": b64url_uint(sp.e),
            }
        )
    # ≥2048-bit n with cryptography-rejected e remains incomplete (not modulus).
    strong = rsa.generate_private_key(
        public_exponent=65537, key_size=2048, backend=default_backend()
    )
    npub = strong.public_key().public_numbers()
    with pytest.raises(AuthError, match="RSA JWK is incomplete"):
        _rsa_public_key_from_jwk(
            {
                "kty": "RSA",
                "kid": "x",
                "n": b64url_uint(npub.n),
                "e": b64url_uint(1),
            }
        )


def test_api_oidc_malformed_rsa_jwk_returns_503_not_500(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pinned JWKS with unparseable RSA material must fail closed as 503, not 500."""
    monkeypatch.setenv("EDC_AUTH_MODE", "oidc")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "test")
    monkeypatch.setenv("EDC_OIDC_ISSUER", "https://idp.test/realms/edc")
    monkeypatch.setenv("EDC_OIDC_AUDIENCE", "edc-api")
    monkeypatch.setenv(
        "EDC_OIDC_JWKS_JSON",
        json.dumps(
            {
                "keys": [
                    {
                        "kty": "RSA",
                        "kid": "bad-kid",
                        # Invalid base64url (not empty-decode garbage) → incomplete.
                        "n": "a",
                        "e": "AQAB",
                    }
                ]
            }
        ),
    )
    # Minimal three-segment RS256-shaped token that selects bad-kid.
    import base64

    def b64(obj: dict) -> str:
        return (
            base64.urlsafe_b64encode(json.dumps(obj).encode())
            .rstrip(b"=")
            .decode()
        )

    token = f"{b64({'alg': 'RS256', 'kid': 'bad-kid'})}.{b64({'sub': 'x'})}.e30"
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 503, resp.text
    assert resp.json()["detail"] == "Authentication backend unavailable"


def test_jwks_keys_non_list_is_autherror_not_typeerror() -> None:
    """Non-list JWKS keys must be AuthError (c09-a17), never TypeError."""
    import base64

    from edc_translation.auth import _fetch_jwks_document

    header = (
        base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "kid": "x"}).encode())
        .rstrip(b"=")
        .decode()
    )
    payload = (
        base64.urlsafe_b64encode(json.dumps({"sub": "u"}).encode())
        .rstrip(b"=")
        .decode()
    )
    token = f"{header}.{payload}.e30"

    for keys in (1, True, 3.14, {"kty": "RSA"}, "not-a-list"):
        with pytest.raises(AuthError, match="JWKS keys must be a list"):
            principal_from_oidc_jwt(
                token,
                issuer="https://idp.test/realms/edc",
                audience="edc-api",
                jwks={"keys": keys},
            )
        with pytest.raises(AuthError, match="JWKS keys must be a list"):
            _fetch_jwks_document(
                jwks_json=json.dumps({"keys": keys}),
                jwks_url="",
            )


def test_rsa_jwk_key_ops_must_include_verify() -> None:
    """RFC 7517 key_ops excluding verify rejects for RS256 verify (c11-a08)."""
    from edc_translation.auth import _rsa_public_key_from_jwk

    pair = generate_rsa_jwks_pair(kid="ops-kid")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="ops-user",
    )
    base = pair["jwks"]["keys"][0]

    # Absent key_ops and verify-capable lists remain ACCEPT.
    for ok_ops in (None, ["verify"], ["sign", "verify"]):
        jwk = dict(base)
        if ok_ops is None:
            jwk.pop("key_ops", None)
        else:
            jwk["key_ops"] = ok_ops
        principal = principal_from_oidc_jwt(
            token,
            issuer="https://idp.test/realms/edc",
            audience="edc-api",
            jwks={"keys": [jwk]},
        )
        assert principal.subject == "ops-user"

    # Loader surfaces the precise key_ops policy AuthError.
    for bad_ops in (["encrypt"], ["decrypt"], ["wrapKey"], [], "verify", 1):
        with pytest.raises(AuthError, match="RSA JWK key_ops must include verify"):
            _rsa_public_key_from_jwk({**base, "key_ops": bad_ops})

    # Kid-selected path remaps to client unusable (failed-auth budget parity).
    for bad_ops in (["encrypt"], [], "verify"):
        with pytest.raises(AuthError, match="OIDC JWT selected key is unusable"):
            principal_from_oidc_jwt(
                token,
                issuer="https://idp.test/realms/edc",
                audience="edc-api",
                jwks={"keys": [{**base, "key_ops": bad_ops}]},
            )

    # Conflicting use=sig + encrypt-only key_ops still rejects at the loader.
    with pytest.raises(AuthError, match="RSA JWK key_ops must include verify"):
        _rsa_public_key_from_jwk({**base, "use": "sig", "key_ops": ["encrypt"]})


def test_oidc_kid_selected_unusable_key_is_client_autherror() -> None:
    """Kid matching EC/enc/wrong-alg/key_ops/short-n raises client AuthError."""
    import base64

    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.asymmetric import rsa

    pair = generate_rsa_jwks_pair(kid="rsa-1")
    rsa_jwk = pair["jwks"]["keys"][0]
    short = rsa.generate_private_key(
        public_exponent=65537, key_size=1024, backend=default_backend()
    )
    sp = short.public_key().public_numbers()

    def b64url_uint(n: int) -> str:
        length = max(1, (n.bit_length() + 7) // 8)
        return base64.urlsafe_b64encode(n.to_bytes(length, "big")).rstrip(b"=").decode()

    short_jwk = {
        "kty": "RSA",
        "kid": "short-1",
        "use": "sig",
        "alg": "RS256",
        "n": b64url_uint(sp.n),
        "e": b64url_uint(sp.e),
    }
    jwks = {
        "keys": [
            rsa_jwk,
            {
                "kty": "EC",
                "kid": "ec-1",
                "use": "sig",
                "alg": "ES256",
                "crv": "P-256",
                "x": "AA",
                "y": "BB",
            },
            {**rsa_jwk, "kid": "enc-1", "use": "enc"},
            {**rsa_jwk, "kid": "rs384-1", "alg": "RS384"},
            {**rsa_jwk, "kid": "ops-1", "key_ops": ["encrypt"]},
            short_jwk,
        ]
    }

    def tok(kid: str) -> str:
        header = (
            base64.urlsafe_b64encode(
                json.dumps({"alg": "RS256", "kid": kid}).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        payload = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "sub": "u",
                        "iss": "https://idp.test/realms/edc",
                        "aud": "edc-api",
                        "exp": 9999999999,
                        "iat": 1,
                    }
                ).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        sig = base64.urlsafe_b64encode(b"\x00" * 32).rstrip(b"=").decode()
        return f"{header}.{payload}.{sig}"

    for kid in ("ec-1", "enc-1", "rs384-1", "ops-1", "short-1"):
        with pytest.raises(AuthError, match="OIDC JWT selected key is unusable"):
            principal_from_oidc_jwt(
                tok(kid),
                issuer="https://idp.test/realms/edc",
                audience="edc-api",
                jwks=jwks,
            )

    # Unparseable material on kid-selected key remains backend-plane message.
    # (Empty-decode garbage like "!!!!" is short-modulus policy, not incomplete.)
    bad = {"keys": [{**rsa_jwk, "kid": "bad-n", "n": "a"}]}
    with pytest.raises(AuthError, match="RSA JWK is incomplete"):
        principal_from_oidc_jwt(
            tok("bad-n"),
            issuer="https://idp.test/realms/edc",
            audience="edc-api",
            jwks=bad,
        )

    # No-kid auto-select of EC-only JWKS stays backend-plane (not client remap).
    with pytest.raises(AuthError, match="Only RSA JWKs are supported"):
        header = (
            base64.urlsafe_b64encode(json.dumps({"alg": "RS256"}).encode())
            .rstrip(b"=")
            .decode()
        )
        payload = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {
                        "sub": "u",
                        "iss": "https://idp.test/realms/edc",
                        "aud": "edc-api",
                        "exp": 9999999999,
                        "iat": 1,
                    }
                ).encode()
            )
            .rstrip(b"=")
            .decode()
        )
        sig = base64.urlsafe_b64encode(b"\x00" * 32).rstrip(b"=").decode()
        principal_from_oidc_jwt(
            f"{header}.{payload}.{sig}",
            issuer="https://idp.test/realms/edc",
            audience="edc-api",
            jwks={"keys": [jwks["keys"][1]]},
        )


def test_oidc_jwt_non_ascii_segments_are_autherror_not_unicodeencode() -> None:
    """Non-ASCII compact segments must not raise UnicodeEncodeError (c13-a01).

    Session JWT got an isascii gate in c12-a08; OIDC path still did
    signing_input.encode("ascii") after key selection, so a latin-1 payload
    segment produced an uncaught 500 and skipped the failed-auth budget.
    """
    pair = generate_rsa_jwks_pair(kid="ascii-kid")
    token = create_oidc_rs256_token(
        private_key_pem=pair["private_key_pem"],
        kid=pair["kid"],
        issuer="https://idp.test/realms/edc",
        audience="edc-api",
        subject="alice",
    )
    header, payload, signature = token.split(".", 2)
    non_ascii_payload = f"{header}.{payload}\u00f1.{signature}"
    non_ascii_sig = f"{header}.{payload}.{signature[:8]}\u00f1"
    non_ascii_header = f"{header}\u00f1.{payload}.{signature}"

    for bad in (non_ascii_payload, non_ascii_sig, non_ascii_header):
        with pytest.raises(AuthError, match="OIDC JWT signature encoding is invalid"):
            principal_from_oidc_jwt(
                bad,
                issuer="https://idp.test/realms/edc",
                audience="edc-api",
                jwks=pair["jwks"],
            )
