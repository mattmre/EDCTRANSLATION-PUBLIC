# ADR-0001: External Identity Integration

## Status

Proposed — operator decision required.

Date: 2026-07-10
Decider: repository operator

## Context

The application supports scoped API tokens, locally signed access JWTs
(`standalone_jwt`), short-lived purpose-bound browser session JWTs, and
**`oidc` API bearer validation** (RS256 against JWKS/issuer/audience via
`principal_from_oidc_jwt` + middleware). The retired configuration name
`jwt_ldap` never performed an LDAP bind and is rejected explicitly.

**Still open under this ADR:** full browser OpenID authorization-code + PKCE
login (discovery, redirect, code exchange, ID-token callback session minting)
and/or LDAP bind (Option B). Laptop JWKS OIDC is a product path for API
access tokens; it is **not** by itself production BHS claimability or
corporate tenant approval.

A public production claim must still bind approved-environment evidence
packages; enabling `EDC_AUTH_MODE=oidc` alone is not claimable_100.

## Decision drivers

- Do not collect directory passwords when a standards-based redirect flow is
  available.
- Validate identity cryptographically; never trust caller-supplied identity
  headers by default.
- Preserve existing tenant, role, scope, audit, session-purpose, and rate-limit
  boundaries.
- Fail closed when discovery, keys, directory TLS, claim mapping, or the
  identity backend is unavailable.
- Support browser administrators and non-browser API clients without treating
  an ID token as a general API bearer token.
- Avoid adding a dependency or accepting its license before operator review.

## Considered options

### Option A — OpenID Connect authorization code flow with PKCE (recommended)

Browser login redirects to an approved OpenID Provider. The callback validates
exact redirect state, PKCE, nonce, issuer, audience, signature, time claims,
and an operator-defined tenant/role mapping before issuing the existing
short-lived browser session JWT. API access tokens are validated separately
against the configured issuer/JWKS and required API audience.

Advantages:

- The application does not receive the user's directory password.
- Works with managed identity platforms and enterprise federation.
- Standards define discovery, signed identity claims, and browser flows.

Costs and risks:

- Requires issuer/client registration, redirect URI, client authentication,
  JWKS rotation/caching, logout/session policy, and claims-mapping decisions.
- Incorrect redirect, token-type, or claims handling can create account or
  tenant confusion.

Required controls:

- Authorization code flow; no implicit or password grant.
- Transaction-specific PKCE, state, and nonce.
- Exact registered redirect URI; no arbitrary post-login redirect.
- Explicit issuer, browser client ID, API audience, and allowed algorithms.
- Bounded JWKS cache with fail-closed refresh and key-rotation tests.
- Allowlisted tenant/group-to-role mapping; unknown values grant no scopes.
- ID tokens accepted only at the callback; API routes require API access
  tokens or the purpose-bound browser cookie.

### Option B — Direct LDAP bind over verified TLS

The application accepts username/password only at a rate-limited login route,
connects to an operator-configured LDAP endpoint with CA verification, locates
the user within a fixed search base, verifies credentials by bind, maps
allowlisted groups, immediately discards the password, and issues the existing
browser session JWT.

Advantages:

- Fits environments without an OIDC provider.
- Can reuse an existing LDAP directory and group structure.

Costs and risks:

- The application handles directory passwords and directory availability.
- Requires LDAP client dependency/license approval, CA and StartTLS/LDAPS
  policy, safe filter escaping, bind/search limits, group semantics, and
  credential-attack controls.
- Does not by itself define a non-browser API-token federation story.

### Option C — Identity-aware reverse proxy with signed token validation

An approved proxy performs OIDC/enterprise login and passes a signed JWT to the
application. The application validates signature, issuer, audience, time, and
mapping claims itself. Unsigned identity headers are rejected.

Advantages:

- Centralizes browser login and may reduce application flow code.
- Can align with an existing platform ingress standard.

Costs and risks:

- Creates a hard deployment dependency and proxy/application configuration
  coupling.
- Header trust or network-bypass mistakes are severe; signed-token validation
  and direct-route isolation remain mandatory.

## Proposed decision

Choose **Option A** unless the intended deployment cannot provide an OpenID
Provider. Option B requires an explicit reason that password handling is
necessary. Option C requires an existing operator-owned identity proxy
standard and proof that the application cannot be reached around it.

This recommendation is not an accepted decision.

## Operator response packet

Complete this block without including secrets:

```text
IDENTITY_OPTION: A_oidc | B_ldap | C_signed_proxy
DECISION_STATUS: accepted | rejected | proposed
DECISION_RECORD_REF: <immutable approved record reference>
DECISION_RECORD_SHA256: <64-hex digest of the approved decision record>
DEPLOYMENT_ENVIRONMENTS: <local, staging, production set>
TENANT_CLAIM_OR_DIRECTORY_ATTRIBUTE: <name>
IDENTITY_MAPPING_OWNER: <team or operator>
IDENTITY_MAPPING_REF: <access-controlled mapping artifact reference>
IDENTITY_MAPPING_SHA256: <64-hex digest; do not paste mapping contents>
UNKNOWN_TENANT_POLICY: reject
UNKNOWN_ROLE_POLICY: no_scopes
IDENTITY_DEPENDENCY_OR_SERVICE: <package/service identifier or no-new-dependency>
DEPENDENCY_LICENSE_APPROVAL_REF: <reviewed approval record reference>
DEPENDENCY_LICENSE_APPROVAL_SHA256: <64-hex digest of approval record>
DEPENDENCY_LICENSE_APPROVAL_STATUS: approved | rejected | pending
DEPENDENCY_LICENSE_APPROVED_BY: <approver identity reference>
DEPENDENCY_LICENSE_APPROVAL_AUTHORITY: <authorized team or governance body>

# Option A
OIDC_ISSUER: <https URL or n/a>
OIDC_BROWSER_CLIENT_ID: <non-secret id or n/a>
OIDC_API_AUDIENCE: <audience or n/a>
OIDC_REDIRECT_URIS: <exact URIs or n/a>
OIDC_SUBJECT_CLAIM: <stable subject claim or n/a>
OIDC_TENANT_CLAIM: <claim or n/a>
OIDC_GROUPS_CLAIM: <claim or n/a>
OIDC_CLIENT_AUTH_METHOD: none_pkce | client_secret_post | private_key_jwt | n/a
OIDC_LOGOUT_POLICY: <local-only or provider end-session policy>
OIDC_ALLOWED_ALGORITHMS: <allowlist or n/a>

# Option B
LDAP_TLS_MODE: ldaps | starttls | n/a
LDAP_HOST_CLASS: <internal DNS class, no credentials>
LDAP_USER_BASE_DN: <non-secret DN or n/a>
LDAP_GROUP_BASE_DN: <non-secret DN or n/a>
LDAP_USER_LOOKUP_ATTRIBUTE: <attribute or n/a>
LDAP_USER_FILTER_TEMPLATE: <escaped template or n/a>
LDAP_GROUP_ATTRIBUTE: <attribute or n/a>
LDAP_SEARCH_BIND_STRATEGY: service_bind_then_user_bind | direct_user_bind | n/a
LDAP_USER_BIND_IDENTITY_TEMPLATE: <escaped DN or UPN template, or n/a>
LDAP_TRUST_SOURCE: <OS trust, mounted CA ref, or n/a>

# Option C
PROXY_TOKEN_ISSUER: <https URL or n/a>
PROXY_TOKEN_AUDIENCE: <audience or n/a>
PROXY_TOKEN_HEADER: <single allowlisted header or n/a>
PROXY_JWKS_OR_DISCOVERY_URL: <https URL or n/a>
PROXY_ALLOWED_ALGORITHMS: <allowlist or n/a>
PROXY_HEADER_STRIPPING_OWNER: <ingress owner or n/a>
TRUSTED_PROXY_HOPS: <exact network boundary or n/a>
DIRECT_APP_NETWORK_ACCESS: denied | n/a
```

The mapping artifact may contain proprietary tenant or group identifiers and
must remain in the approved secret/configuration system. The repository and
Helm values record only its immutable reference and digest. A digest proves
binding, not approval; the owner and accepted decision record remain required.

## Acceptance gates after selection

Common gates for every option:

- Focused unit/integration suite covering success, unknown tenant, unknown
  role/group, backend outage, rate limiting, audit redaction, and fail-closed
  configuration; record the exact `pytest` command and commit SHA.
- Real-browser login, logout, and session-expiry artifact from approved staging.
- Multi-principal tenant-isolation and authorization matrix through actual
  middleware/API routes, with a redacted artifact reference.
- No credentials, tokens, directory entries, or proprietary identifiers in
  readiness responses or logs; run `python scripts/scan_evidence_secrets.py`
  over captured artifacts.
- Updated threat model, deployment-secret references, rollback procedure, and
  operator runbook.

Option A gates:

- Wrong signature/issuer/audience/algorithm, expired/not-yet-valid tokens,
  state/nonce/PKCE/replay failures, exact redirect enforcement, JWKS rotation,
  cache expiry, logout, and ID-token-as-API-bearer rejection.

Option B gates:

- LDAP filter escaping/injection, CA failure, StartTLS downgrade/refusal,
  bind/search time and size limits, invalid credentials, group ambiguity,
  password non-retention, and directory outage/recovery.

Option C gates:

- Unsigned/wrong-signature/wrong-issuer/audience/algorithm tokens, spoofed or
  duplicate identity headers, ingress header stripping, untrusted proxy hops,
  key rotation, and proof that direct application-network bypass is denied.

## Consequences

Until this ADR is accepted, `oidc` remains fail-closed and `jwt_ldap` must not be
used. `standalone_jwt` remains useful for local validation but is not external
identity evidence. The production Helm profile intentionally fails before
rendering unless a selected option is both accepted and implemented. Offline
topology linting uses an explicit `offline-render-nonproof` environment that
cannot satisfy approved-staging or production evidence.

## References

- [OpenID Connect Core 1.0](https://openid.net/specs/openid-connect-core-1_0-18.html)
- [RFC 9700: OAuth 2.0 Security Best Current Practice](https://www.rfc-editor.org/rfc/rfc9700.html)
- [RFC 4511: Lightweight Directory Access Protocol](https://www.rfc-editor.org/rfc/rfc4511.html)
