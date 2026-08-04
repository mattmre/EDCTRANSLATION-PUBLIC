# 04 — OIDC Auth (API Bearer / JWKS)

**Product version:** `1.2.0`  
**Audience:** operators and developers enabling external-identity API auth  
**Honesty tier:** T2 laptop-max (`claimable_100` remains **false** without
operator production packages)  
**Status:** product path implemented for **RS256 bearer validation** against
JWKS; browser authorization-code + PKCE is **not** included unless ADR-0001
Option A is accepted and built.

This guide configures `EDC_AUTH_MODE=oidc` for EDC_TRANSLATION. It is the only
mode in `PRODUCTION_AUTH_MODES`. Local HMAC (`standalone_jwt`), static tokens,
and `disabled` remain local/dev-only.

| Companion setup pages | Use when |
|---|---|
| [07-cli-and-api.md](07-cli-and-api.md) | CLI surfaces, HTTP routes, auth headers on curl, OpenAPI notes |
| [12-security-hardening.md](12-security-hardening.md) | Auth-mode matrix, secrets hygiene, fail-closed checklist, cookies/CSRF |

**Code sources (authoritative for this guide):**

| Module | Responsibility |
|---|---|
| [`edc_translation/auth.py`](../../edc_translation/auth.py) | `AuthMode`, `PRODUCTION_AUTH_MODES`, `load_oidc_config_from_env`, `_fetch_jwks_document`, `principal_from_oidc_jwt`, `create_oidc_rs256_token`, `generate_rsa_jwks_pair`, `ROLE_SCOPES`, `deployment_auth_policy_error` |
| [`edc_translation/auth_middleware.py`](../../edc_translation/auth_middleware.py) | `PrincipalAuthMiddleware`, `_principal_from_oidc_authorization` |
| [`edc_translation/deployment_policy.py`](../../edc_translation/deployment_policy.py) | `LOCAL_DEPLOYMENT_ENVIRONMENTS` (`local`, `local-kind`, `dev`, `test`) |
| [`tests/test_oidc_jwks_auth.py`](../../tests/test_oidc_jwks_auth.py) | Product-path unit + API acceptance tests |

---

## TL;DR — local lab OIDC vs corporate IdP

The **same product code path** validates RS256 access tokens against a JWKS
document. What changes between “lab green” and “corporate ready” is ownership
of the IdP, tenants, and evidence — not a second API implementation.

| Layer | What you can claim at v1.2.0 | What you must **not** claim |
|---|---|---|
| **Local OIDC lab** (inline JWKS or lab IdP URL + minted RS256 token) | Product path works: issuer/audience/JWKS enforced; Bearer accepted; fail-closed on bad config | Production BHS 100, `claimable_100`, corporate SSO approval |
| **Corporate IdP** (real issuer, audience, JWKS, tenant/role mapping) | Operator-owned configuration of the **same** API path once IdP is real | Automatic approval from laptop pytest or compose alone |
| **Browser code-flow + PKCE** | Not shipped | “Full OIDC login product” |
| **HTTP status for OIDC** | **401** (no/malformed credential), **403** (tenant/scope), **503** (config/token validation `AuthError`) | **HTTP 501** — OIDC is implemented; middleware does **not** return 501 for this path |

```text
  Local lab JWKS green  ≠  corporate IdP approved  ≠  claimable_100
```

**Honesty boundary:** enabling OIDC on a laptop does **not** raise production
BHS or set `claimable_100: true`. Those require operator production or
approved-staging evidence packages (see [BHS_STATUS.md](../../BHS_STATUS.md)).

---

## What this path is (and is not)

| In scope (v1.2.0) | Out of scope |
|---|---|
| Validate **RS256** access tokens against a JWKS document | Full browser **authorization-code + PKCE** login (redirect / callback / session minting) |
| Enforce **issuer** + **audience** + expiry | Real LDAP bind/search (`jwt_ldap` is retired) |
| Fail closed when JWKS/issuer/audience is missing or bad | Production BHS `claimable_100` from OIDC alone |
| Laptop / local IdP (inline JWKS or JWKS URL) | Corporate tenant registration / allowlisted mapping approval |
| Corporate IdP **API** tokens once operator supplies issuer/audience/JWKS | Automatic PyPI/GHCR or multi-DGX claims |
| Tenant header enforcement (`X-EDC-Tenant-ID`) against token tenant | Treating local OIDC green as `TRANSLATION_AUTH_PROVIDER_EVIDENCE` |
| Bearer header API clients (preferred) | Inventing HTTP **501** “not implemented” for OIDC (the path is live) |

---

## Auth modes and deployment boundary

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=local   # or production / staging when deploying for real
```

### Mode matrix

| Mode | Production-capable? | Where allowed | Notes |
|---|---|---|---|
| `oidc` | **Yes** (`PRODUCTION_AUTH_MODES = {oidc}`) | Any deployment env | RS256 + JWKS; fail closed |
| `standalone_jwt` | No | `local` / `local-kind` / `dev` / `test` only | Local/test HMAC only |
| `static` | No | Local/dev/test only | Bootstrap / local hashed tokens |
| `disabled` | No | Local/dev/test only | Dev-only full-admin principal |
| `jwt_ldap` | No (retired) | Rejected always | Explicit migration error (**500**, not 501) |

### Deployment policy (`deployment_auth_policy_error`)

`PrincipalAuthMiddleware` loads:

```text
EDC_AUTH_MODE          (default: disabled)
EDC_DEPLOYMENT_ENV     (default: local)
```

If `EDC_AUTH_MODE` is in `LOCAL_ONLY_AUTH_MODES` **and**
`EDC_DEPLOYMENT_ENV` is **outside**
`LOCAL_DEPLOYMENT_ENVIRONMENTS = {local, local-kind, dev, test}`, the
middleware returns **`503`** with a secret-safe detail such as:

```text
disabled auth is local-only and rejected outside local/dev/test
```

(or the equivalent for `static` / `standalone_jwt`).

**Implications:**

1. Staging/production **must** use `EDC_AUTH_MODE=oidc` (or the process will
   refuse protected routes at the policy boundary).
2. Helm offline renders and non-local compose profiles cannot “accidentally”
   run with `disabled` and look production-safe.
3. `require_production_auth_mode("oidc")` accepts only oidc for production
   evidence paths; `standalone_jwt` raises `AuthError`.

Full hardening checklist (secrets, farm DSN, cookies):  
[12-security-hardening.md](12-security-hardening.md).

---

## Bearer header contract (API clients)

API clients under `EDC_AUTH_MODE=oidc` should send a single Bearer credential.
Route catalog and curl patterns also live in
[07-cli-and-api.md](07-cli-and-api.md) (§ Auth headers).

| Channel | How presented | When used |
|---|---|---|
| **Bearer (preferred)** | `Authorization: Bearer <access_token>` | API / CLI / sidecar clients |
| **Session cookie (fallback)** | Cookie `edc_session=<jwt>` | Only when `Authorization` is **absent**. Under oidc, the cookie value is validated as the **same class of RS256 JWT** against JWKS — not the HMAC `standalone_jwt` browser path |
| **Tenant binding (optional)** | `X-EDC-Tenant-ID: <tenant>` | If present, must equal principal tenant or middleware returns **403** |

### Required request shape (protected route)

```http
GET /api/v1/translation/hardware-profiles HTTP/1.1
Host: 127.0.0.1:8080
Authorization: Bearer eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...
X-EDC-Tenant-ID: standalone
```

```bash
# Prefer Bearer for non-browser clients
curl -sS \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "X-EDC-Tenant-ID: standalone" \
  "${BASE_URL}/api/v1/translation/hardware-profiles"
```

### Rules that match code

1. Prefer `Authorization: Bearer <token>` (`parse_authorization`).
2. Malformed `Authorization` (present but not a usable Bearer selection) →
   **401** `{"detail":"Malformed Authorization header"}`.
3. No bearer and no usable `edc_session` cookie → **401**
   `{"detail":"Authentication required"}`.
4. Do **not** send multiple competing credential schemes; use one Bearer token.
5. Pure Bearer API clients do **not** need browser CSRF headers
   (`X-EDC-CSRF-Token` is for cookie-channel unsafe methods — see
   [12-security-hardening.md](12-security-hardening.md)).
6. Scope checks still run at the route layer after middleware attaches the
   principal (`require_scope` / `require_route_scope` → typically **403**).

---

## HTTP status map (what the code actually returns)

Statuses below are from `PrincipalAuthMiddleware` and route helpers for the
oidc path. **There is no OIDC “not implemented” 501.** The RS256/JWKS path is
product code; misconfiguration and bad tokens fail closed with **503**, not
“not implemented.”

| HTTP | When (oidc mode) | Example `detail` (concept) |
|---|---|---|
| **200** | Valid RS256 token, tenant/scope ok | Route payload |
| **401** | No credential, or malformed `Authorization` | `Authentication required` / `Malformed Authorization header` |
| **403** | Authenticated but `X-EDC-Tenant-ID` ≠ token tenant, or missing route scope | principal tenant cannot access… / lacks required scope |
| **404** | `/docs`, `/redoc`, `/openapi.json` (docs disabled at middleware) | `Not found` |
| **500** | Retired `jwt_ldap` or unsupported `EDC_AUTH_MODE` value | migration / unsupported mode message |
| **503** | Local-only mode outside local/dev/test; missing issuer/audience/JWKS; JWKS fetch failure; invalid/expired token; non-RS256 alg | AuthError text (secret-safe) |
| **501** | **Not used by the OIDC path** | Do not document or invent 501 for “OIDC missing” — it is implemented |

**Fail-closed design note:** invalid tokens and misconfiguration produce
**503** (service cannot authenticate correctly), while **absence** of
credentials produces **401**. The middleware does **not** fall open to
`disabled_auth_principal` when oidc is selected.

---

## Complete environment variable table

Config for oidc is loaded by `load_oidc_config_from_env()` and enforced by
`PrincipalAuthMiddleware` when `EDC_AUTH_MODE=oidc`.

### Core OIDC / auth vars

| Variable | Required when `oidc` | Default | Purpose |
|---|---|---|---|
| `EDC_AUTH_MODE` | yes (`oidc`) | `disabled` | Auth mode selector. Must be `oidc` for this guide. |
| `EDC_DEPLOYMENT_ENV` | recommended | `local` | Deployment boundary. Outside local/dev/test, local-only modes return `503`. Use `production` / `staging` only with real operator intent. |
| `EDC_OIDC_ISSUER` | **yes** | _(empty)_ | Exact token `iss` claim match (e.g. `https://idp.example/realms/edc`). |
| `EDC_OIDC_AUDIENCE` | **yes** | _(empty)_ | Expected token `aud` (string equality or list membership). |
| `EDC_OIDC_JWKS_JSON` | **one of** JWKS sources | _(empty)_ | Inline JWKS JSON object with `keys[]`. Preferred when set — **no network fetch**. |
| `EDC_OIDC_JWKS_URL` | **one of** JWKS sources | _(empty)_ | URL that returns a JWKS document (stdlib fetch, **5s timeout**). Used only when `EDC_OIDC_JWKS_JSON` is empty. |
| `EDC_OIDC_DEFAULT_TENANT` | no | `standalone` | Fallback tenant when token has neither `tenant_id` nor `tid`. |

### Related (not OIDC-specific, but interact with middleware)

| Variable / header | Used under `oidc`? | Notes |
|---|---|---|
| `Authorization: Bearer …` | yes | Preferred API credential channel |
| `X-EDC-Tenant-ID` (request header) | yes | Optional. If present, must equal principal tenant or middleware returns **403**. |
| `edc_session` (cookie) | yes (fallback) | Used only when `Authorization` is **absent**. Cookie value is validated as an RS256 OIDC JWT against the same JWKS path. Prefer Bearer for API clients. |
| `EDC_JWT_SECRET` | no for oidc | Used by `standalone_jwt` / browser session minting. **Not** consulted when `EDC_AUTH_MODE=oidc`. |
| `EDC_STATIC_API_TOKEN_*` | no for oidc | Static token path; ignored under oidc. |

### Config load rules (fail closed)

1. **Issuer and audience are always required** for oidc mode.
2. Provide **either** `EDC_OIDC_JWKS_JSON` **or** `EDC_OIDC_JWKS_URL`.
3. When **both** are set, **inline JSON wins** (`_fetch_jwks_document` returns
   parsed JSON first and never hits the URL).
4. Missing JWKS or issuer/audience → `AuthError` → middleware **503** (never
   fall open to an admin principal).
5. Only **RS256** RSA JWKs are accepted. Algorithm confusion (`none`, `HS256`,
   etc.) is rejected with `AuthError`.
6. JWKS document must be a JSON **object** with a `keys` array.
7. JWKS URL fetch uses `urllib.request.urlopen(..., timeout=5)` and fails closed
   on network, timeout, or invalid JSON.

### Minimal laptop example (inline JWKS)

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=local
export EDC_OIDC_ISSUER="https://idp.test/realms/edc"
export EDC_OIDC_AUDIENCE="edc-api"
export EDC_OIDC_JWKS_JSON='{"keys":[{"kty":"RSA","kid":"...","use":"sig","alg":"RS256","n":"...","e":"AQAB"}]}'
```

### Corporate-style env via JWKS URL (operator-owned IdP)

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=production   # only with real operator intent
export EDC_OIDC_ISSUER="https://login.corp.example/realms/edc"
export EDC_OIDC_AUDIENCE="edc-translation-api"
export EDC_OIDC_JWKS_URL="https://login.corp.example/realms/edc/protocol/openid-connect/certs"
# optional: export EDC_OIDC_DEFAULT_TENANT="corp-default-tenant"
```

Setting these variables on a laptop with a lab JWKS is still **lab evidence**,
not corporate IdP approval.

---

## Laptop JWKS path vs corporate IdP (nested HARD_BLOCK)

```text
                    ┌─────────────────────────────────────┐
                    │  EDC_AUTH_MODE=oidc                 │
                    │  principal_from_oidc_jwt + middleware│
                    └─────────────────┬───────────────────┘
                                      │
              ┌───────────────────────┴───────────────────────┐
              │                                               │
   ┌──────────▼──────────┐                       ┌────────────▼────────────┐
   │ Laptop / local IdP  │                       │ Corporate IdP           │
   │ (product path DONE) │                       │ (operator-owned)        │
   │                     │                       │                         │
   │ • generate_rsa_     │                       │ • Real issuer + client  │
   │   jwks_pair tests   │                       │ • Real JWKS URL         │
   │ • Keycloak/Dex local│                       │ • Tenant registration   │
   │ • EDC_OIDC_JWKS_JSON│                       │ • Allowlisted roles     │
   │   or local JWKS URL │                       │                         │
   │                     │                       │ Residual: HARD_BLOCK    │
   │ Product proof       │                       │ nested under corporate  │
   │ only — not BHS 100  │                       │ tenant / FE001 approval │
   └─────────────────────┘                       └─────────────────────────┘
```

| Layer | Status in v1.2.0 | Notes |
|---|---|---|
| Product OIDC API path | **DONE** | RS256 + JWKS + issuer/audience; unit + API tests |
| Laptop / mock IdP | **DONE** as product evidence | Local JWKS or container IdP is enough for product proof |
| Corporate tenant IdP | **HARD_BLOCK (nested)** | Needs real issuer, audience, JWKS, and approved tenant/role mapping owned by the operator |
| Browser code-flow + PKCE | **Not implemented** | ADR-0001 **Option A** work if operators require admin browser login |
| `TRANSLATION_AUTH_PROVIDER_EVIDENCE` | **Operator package** | Local OIDC is **not** a substitute (see [auth_provider runbook](../runbooks/auth_provider.md)) |
| `claimable_100` | **false** | Not raised by local or even corporate OIDC alone |

### Corporate HARD_BLOCK (explicit residual)

Do **not** mark corporate identity closed because:

- `pytest tests/test_oidc_jwks_auth.py` is green, or
- a laptop minted RS256 token works against the API, or
- compose/Helm has `EDC_AUTH_MODE=oidc` with a lab JWKS.

**Unblock requires operator-owned work**, including:

| Residual | Owner | Unblock action |
|---|---|---|
| Real corporate issuer registered | Identity / platform | Provision IdP realm/app; set `EDC_OIDC_ISSUER` to exact `iss` |
| Audience / API client registration | Identity + app | Register API client; set `EDC_OIDC_AUDIENCE` to match access-token `aud` |
| Production JWKS endpoint | Identity | Publish certs URL; set `EDC_OIDC_JWKS_URL` (or pin JWKS via secret as JSON) |
| Tenant / role allowlist mapping | Security + product owner | Document mapping; positive allowlist + unknown-tenant / unknown-role rejections |
| FE001 / browser session policy (if required) | Product + security | ADR-0001 Option A or explicit “API-only” acceptance |
| Auth provider evidence package | Operator | Capture non-mock `production` or `approved_staging` artifact; bind via `TRANSLATION_AUTH_PROVIDER_EVIDENCE` |

Until those residuals are real, treat corporate IdP as a **nested HARD_BLOCK**
under the broader auth-provider production gate. Product code readiness ≠
corporate approval.

Do **not** collapse these layers. Local OIDC green ≠ corporate IdP approved ≠
`claimable_100`.

---

## How middleware resolves principals

When `EDC_AUTH_MODE=oidc`, `PrincipalAuthMiddleware` does the following for
non-public paths:

### Public / bypass paths (no principal required)

| Path / case | Behavior |
|---|---|
| `/health`, `/healthz`, `/readyz` | Always pass through (liveness/readiness) |
| `/admin/login` | Public path |
| `OPTIONS` | Pass through |
| `/docs`, `/redoc`, `/openapi.json` | Always **404** (docs disabled at middleware) |
| `POST`/`DELETE` `/api/v1/translation/session` | Session bootstrap paths skip principal resolution here (route-owned) |

### Protected path flow (`EDC_AUTH_MODE=oidc`)

1. **Deployment policy check** — local-only modes outside local/dev/test →
   `503`.
2. Parse credentials via `parse_authorization`:
   - Prefer `Authorization: Bearer <token>`.
   - If no bearer, fall back to `edc_session` cookie value.
   - Malformed `Authorization` → **401**
     `{"detail":"Malformed Authorization header"}`.
3. No token at all → **401** `{"detail":"Authentication required"}`.
4. `load_oidc_config_from_env()` — missing issuer/audience/JWKS → `AuthError`
   → **503**.
5. `_fetch_jwks_document` — bad JSON / unreachable URL / missing `keys` →
   `AuthError` → **503**.
6. `principal_from_oidc_jwt` — signature, `alg=RS256`, optional `kid` match,
   `iss`, `aud`, `exp`, `iat` skew (≤60s future), non-empty `sub`.
   Validation `AuthError` → **503** (middleware maps all `AuthError` from
   credential resolution to 503; missing token is 401 separately).
7. Attach `Principal` with `auth_type="oidc"`.
8. If `X-EDC-Tenant-ID` is present, `require_tenant` must match principal
   tenant — else **403**.
9. Route handlers still enforce scopes via `require_scope` / route policy
   (scope failures typically surface as **403** at the route layer).

### Accepted token claims

| Claim | Behavior |
|---|---|
| `sub` | Required subject (non-empty) |
| `iss` | Must equal `EDC_OIDC_ISSUER` (exact string) |
| `aud` | String equality **or** list membership for `EDC_OIDC_AUDIENCE` |
| `exp` | Required; `exp <= now` rejected as expired |
| `iat` | Optional (defaults to `now` if absent); future beyond **60s** skew rejected |
| `tenant_id` or `tid` | Tenant binding; else `EDC_OIDC_DEFAULT_TENANT` (default `standalone`) |
| `roles` or `realm_access.roles` | Optional; used for scope derivation via `ROLE_SCOPES` |
| `scopes` or space-delimited `scope` | Optional; if empty and roles present, scopes come from `ROLE_SCOPES`; if still empty → default read scopes `models:read`, `jobs:read`, `audit:read` |
| `jti` / `sid` | Optional token id for audit (`token_id`; falls back to `sub`) |
| JWT header `alg` | Must be **`RS256`** only |
| JWT header `kid` | Optional; if present must match a JWK in JWKS; if absent, first JWK is used |

### Role → scope map (`ROLE_SCOPES`)

| Role | Scopes |
|---|---|
| `viewer` | `translation:read`, `evidence:read`, `models:read` |
| `translator` | `translation:read`, `translation:submit`, `evidence:read`, `models:read` |
| `reviewer` | `translation:read`, `reviews:write`, `evidence:read`, `models:read` |
| `tenant_admin` | `translation:read`, `translation:submit`, `reviews:write`, `tenant:policy:read`, `tenant:policy:write`, `tokens:write`, `audit:read`, `evidence:read`, `models:read` |
| `model_admin` | `models:read`, `models:write`, `audit:read` |

Helpers `create_oidc_rs256_token` and `generate_rsa_jwks_pair` mint laptop test
tokens only — they are **not** a production IdP.

---

## Sample local JWKS test flow (`generate_rsa_jwks_pair`)

Use this to prove the product path on a laptop **without** a corporate IdP.
Requires an editable install with deps (`cryptography` via package install).
For general API/CLI usage with auth disabled, see
[07-cli-and-api.md](07-cli-and-api.md) and [01-local-dev.md](01-local-dev.md).

### 1) Generate key pair + mint a token

```bash
# From repo root, with venv activated and: python -m pip install -e ".[dev]"
python - <<'PY'
import json
import os
from pathlib import Path

from edc_translation.auth import (
    create_oidc_rs256_token,
    generate_rsa_jwks_pair,
)

ISSUER = "https://idp.test/realms/edc"
AUDIENCE = "edc-api"
KID = "zrc-laptop-1"

pair = generate_rsa_jwks_pair(kid=KID)
token = create_oidc_rs256_token(
    private_key_pem=pair["private_key_pem"],
    kid=pair["kid"],
    issuer=ISSUER,
    audience=AUDIENCE,
    subject="laptop-operator",
    tenant_id="standalone",
    roles=["tenant_admin", "model_admin"],
    ttl_seconds=3600,
)

out = Path("/tmp/edc-oidc-lab")
out.mkdir(parents=True, exist_ok=True)
(out / "jwks.json").write_text(json.dumps(pair["jwks"]), encoding="utf-8")
(out / "token.jwt").write_text(token, encoding="utf-8")
(out / "private.pem").write_bytes(pair["private_key_pem"])

print("JWKS written to", out / "jwks.json")
print("TOKEN written to", out / "token.jwt")
print("KID:", pair["kid"])
print("ISSUER:", ISSUER)
print("AUDIENCE:", AUDIENCE)
# Optional: print first/last chars only — do not paste full tokens into tickets.
print("TOKEN_PREFIX:", token[:24] + "...")
PY
```

`generate_rsa_jwks_pair` returns:

| Key | Meaning |
|---|---|
| `private_key_pem` | PKCS8 PEM private key (sign tokens; **never** ship to the API process as a secret beyond lab use) |
| `kid` | Key id placed on JWK + JWT header (default `zrc-laptop-1`) |
| `jwks` | `{"keys":[{kty,kid,use,alg,n,e}]}` public JWKS for `EDC_OIDC_JWKS_JSON` |

`create_oidc_rs256_token` mints RS256 JWTs with `sub`, `iss`, `aud`, `iat`,
`exp`, `tenant_id`, `roles`, `scopes`, `jti`. Default roles are
`tenant_admin` + `model_admin` with derived scopes.

### 2) Export env for the API process

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=local
export EDC_OIDC_ISSUER="https://idp.test/realms/edc"
export EDC_OIDC_AUDIENCE="edc-api"
export EDC_OIDC_JWKS_JSON="$(cat /tmp/edc-oidc-lab/jwks.json)"
export EDC_OIDC_DEFAULT_TENANT="standalone"
```

### 3) Start the API

```bash
# Direct uvicorn (see also 01-local-dev / 02-docker-compose / 07-cli-and-api)
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
# or compose-mapped :18080 depending on your stack
```

### 4) curl with Bearer — success and expected failures

```bash
export ACCESS_TOKEN="$(cat /tmp/edc-oidc-lab/token.jwt)"
export BASE_URL="http://127.0.0.1:8080"   # or http://127.0.0.1:18080 for compose

# Health remains unauthenticated
curl -sS -o /dev/null -w "health=%{http_code}\n" "${BASE_URL}/healthz"
# expect: health=200

# Protected route — expect 200 with valid token + matching tenant
curl -sS -w "\nhttp_code=%{http_code}\n" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "X-EDC-Tenant-ID: standalone" \
  "${BASE_URL}/api/v1/translation/hardware-profiles"
# expect: http_code=200

# Missing credentials — expect 401 (not 501)
curl -sS -w "\nhttp_code=%{http_code}\n" \
  "${BASE_URL}/api/v1/translation/hardware-profiles"
# expect: http_code=401  body ~ Authentication required

# Malformed Authorization — expect 401
curl -sS -w "\nhttp_code=%{http_code}\n" \
  -H "Authorization: NotBearer junk" \
  "${BASE_URL}/api/v1/translation/hardware-profiles"
# expect: http_code=401  body ~ Malformed Authorization header

# Wrong tenant header — expect 403
curl -sS -w "\nhttp_code=%{http_code}\n" \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "X-EDC-Tenant-ID: other-tenant" \
  "${BASE_URL}/api/v1/translation/hardware-profiles"
# expect: http_code=403

# Expired / wrong-iss token or broken JWKS config — expect 503 (AuthError)
# (mint with ttl_seconds=1 and sleep, or unset EDC_OIDC_JWKS_JSON and restart)
```

### 5) Optional: pure unit verify without HTTP

```bash
python - <<'PY'
import json
from pathlib import Path
from edc_translation.auth import principal_from_oidc_jwt

jwks = json.loads(Path("/tmp/edc-oidc-lab/jwks.json").read_text())
token = Path("/tmp/edc-oidc-lab/token.jwt").read_text().strip()
p = principal_from_oidc_jwt(
    token,
    issuer="https://idp.test/realms/edc",
    audience="edc-api",
    jwks=jwks,
)
print(p.subject, p.tenant_id, p.auth_type, sorted(p.scopes)[:5], "...")
PY
```

### 6) Focused automated suite

```bash
pytest tests/test_oidc_jwks_auth.py -q
# Related fail-closed coverage:
# pytest tests/test_auth_middleware.py -q
```

What `tests/test_oidc_jwks_auth.py` covers:

- RS256 mint/verify round-trip via `generate_rsa_jwks_pair` +
  `create_oidc_rs256_token` + `principal_from_oidc_jwt`
- Bad issuer / audience / expired rejection
- `require_production_auth_mode("oidc")` accepts; `standalone_jwt` rejected
- API accepts a JWKS-backed bearer under `EDC_AUTH_MODE=oidc`
- API fails closed without JWKS config (`401` or `503`)

---

## Fail cases table

HTTP statuses below are as implemented by `PrincipalAuthMiddleware` for the
oidc mode path. Route-level scope denials may also return `403`.

| Scenario | Typical HTTP | `detail` / error (concept) | Layer |
|---|---|---|---|
| No `Authorization` and no `edc_session` cookie | **401** | `Authentication required` | middleware |
| Malformed `Authorization` header | **401** | `Malformed Authorization header` | middleware |
| Local-only auth mode outside local/dev/test | **503** | `{mode} auth is local-only and rejected outside local/dev/test` | deployment policy |
| `EDC_AUTH_MODE=jwt_ldap` | **500** | retired / never performed LDAP bind | middleware |
| Unsupported `EDC_AUTH_MODE` | **500** | `Unsupported EDC_AUTH_MODE: …` | middleware |
| Missing `EDC_OIDC_ISSUER` or `EDC_OIDC_AUDIENCE` | **503** | required for oidc mode | `load_oidc_config_from_env` |
| Missing both JWKS JSON and JWKS URL | **503** | JWKS required for oidc mode | `load_oidc_config_from_env` |
| `EDC_OIDC_JWKS_JSON` not valid JSON | **503** | not valid JSON | `_fetch_jwks_document` |
| JWKS missing `keys` / not an object | **503** | must be object with `keys[]` | `_fetch_jwks_document` |
| JWKS URL unreachable / timeout | **503** | JWKS URL is unreachable | `_fetch_jwks_document` |
| JWKS URL invalid JSON | **503** | returned invalid JSON | `_fetch_jwks_document` |
| Empty `keys[]` | **503** | JWKS has no keys | `principal_from_oidc_jwt` |
| JWT not three segments | **503** | JWT must have three segments | validate |
| `alg` ≠ `RS256` (e.g. `none`, `HS256`) | **503** | algorithm must be RS256 | validate |
| `kid` present but not in JWKS | **503** | kid not found in JWKS | validate |
| Non-RSA JWK (`kty` ≠ `RSA`) | **503** | Only RSA JWKs are supported | validate |
| Bad signature | **503** | signature verification failed | validate |
| Wrong `iss` | **503** | issuer is invalid | validate |
| Wrong `aud` (string or list) | **503** | audience is invalid | validate |
| Expired `exp` | **503** | JWT is expired | validate |
| `iat` more than 60s in the future | **503** | issued-at time is in the future | validate |
| Empty `sub` | **503** | subject is empty | validate |
| `X-EDC-Tenant-ID` ≠ token tenant | **403** | principal tenant cannot access … | `require_tenant` |
| Authenticated but missing route scope | **403** (route) | principal lacks required scope | `require_scope` / route |

---

## Troubleshooting

Work top-down: confirm mode → config → credential presentation → claims →
tenant/scope. Do not treat lab green as corporate closeout.

### Quick diagnosis by HTTP status

| You see | Check first | Fix direction |
|---|---|---|
| **401** `Authentication required` | Is `Authorization: Bearer …` set? Is the API the process you exported env for? | Add Bearer; do not expect 501 |
| **401** `Malformed Authorization header` | Header present but not a valid Bearer selection | Use exactly `Authorization: Bearer <token>` (single scheme) |
| **403** with tenant wording | `X-EDC-Tenant-ID` vs token `tenant_id`/`tid` / default tenant | Match header to token tenant, or omit header |
| **403** with scope wording | Role/scopes on token vs route requirement | Mint with `tenant_admin` / required role, or reduce route scope expectations |
| **503** about issuer/audience/JWKS | Env in **API process** (not only your shell) | Set `EDC_OIDC_ISSUER`, `EDC_OIDC_AUDIENCE`, and JWKS JSON or URL; restart API |
| **503** about signature / iss / aud / exp | Token minted for different lab keys or wrong claims | Re-mint with same issuer/audience/JWKS; check clock / `exp` |
| **503** local-only auth rejected | `EDC_AUTH_MODE=disabled|static|standalone_jwt` with non-local `EDC_DEPLOYMENT_ENV` | Use `oidc` for non-local, or keep deployment env local for lab |
| **500** jwt_ldap / unsupported mode | Typo or retired mode | Use `oidc` (or a documented local-only mode under local env) |
| Health **200** but API always **503** | OIDC misconfigured while health bypasses auth | Fix JWKS/issuer/audience; health success does not prove auth config |
| Compose **401** with “I set OIDC in my shell” | Env not injected into the container | Put OIDC vars in compose/service env or use a process you control |

### Common lab mistakes

1. **Private key in API env** — only public JWKS belongs in `EDC_OIDC_JWKS_JSON`.
2. **Issuer/audience mismatch by trailing slash or realm path** — exact string
   match only; re-copy from the token’s `iss`/`aud`.
3. **HS256 or `none` token** — rejected; mint RS256 only.
4. **Stale token after regenerating JWKS** — re-mint after every
   `generate_rsa_jwks_pair` run.
5. **Expecting browser PKCE** — not shipped; use Bearer API tokens for lab proof.
6. **Claiming corporate IdP** after lab curl 200 — record as product/lab evidence
   only; leave corporate residual open.
7. **Documenting HTTP 501 for OIDC** — incorrect; path is implemented
   (401 / 403 / 503 as above).

### Verify config without guessing

```bash
# In the same environment as the API process:
python - <<'PY'
import os
from edc_translation.auth import load_oidc_config_from_env, _fetch_jwks_document

print("EDC_AUTH_MODE=", os.getenv("EDC_AUTH_MODE"))
print("EDC_DEPLOYMENT_ENV=", os.getenv("EDC_DEPLOYMENT_ENV", "local"))
cfg = load_oidc_config_from_env()  # raises AuthError if incomplete
print("issuer=", cfg["issuer"])
print("audience=", cfg["audience"])
print("jwks_json_set=", bool(cfg["jwks_json"]))
print("jwks_url_set=", bool(cfg["jwks_url"]))
doc = _fetch_jwks_document(jwks_json=cfg["jwks_json"], jwks_url=cfg["jwks_url"])
print("jwks_key_count=", len(doc.get("keys") or []))
PY
```

If this raises, the API will **503** on protected routes for the same reason.

### Evidence / honesty checklist when something “works”

```text
AUTH_CONTEXT: oidc/lab-jwks          # laptop JWKS mint
# or
AUTH_CONTEXT: oidc/production-idp    # only when corporate issuer is real

claimable_100: false
corporate_idp_claimed: false         # unless operator residuals truly closed
SKIPPED_GATES:
  - corporate_idp: no corporate issuer/JWKS/tenant mapping
```

---

## Production deployment policy notes

### What production-class means here

| Statement | True in v1.2.0? |
|---|---|
| `oidc` is the only member of `PRODUCTION_AUTH_MODES` | **Yes** |
| Local modes are rejected when `EDC_DEPLOYMENT_ENV` ∉ `{local, local-kind, dev, test}` | **Yes** |
| Enabling oidc alone yields `claimable_100: true` | **No** |
| Laptop JWKS proof substitutes for corporate IdP evidence | **No** |
| Helm/compose with oidc env proves multi-DGX or corporate SSO | **No** |
| OIDC returns HTTP 501 because it is “not ready” | **No** — path is implemented |

### Recommended production settings

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=production
export EDC_OIDC_ISSUER="https://login.corp.example/realms/edc"   # exact iss
export EDC_OIDC_AUDIENCE="edc-translation-api"                   # exact aud
export EDC_OIDC_JWKS_URL="https://login.corp.example/realms/edc/protocol/openid-connect/certs"
# Prefer URL for key rotation; pin EDC_OIDC_JWKS_JSON only when rotation is operator-controlled
export EDC_OIDC_DEFAULT_TENANT=""   # optional; set only if IdP omits tenant claims intentionally
```

**Operational guidance:**

1. **Pin issuer and audience exactly** — no prefix matching, no “trust any
   aud”. Token `iss`/`aud` must match env values character-for-character.
2. **Prefer JWKS URL** in long-lived production so IdP rotation works; use
   inline JSON only when the platform cannot reach the IdP or when a signed
   secret pin is required.
3. **Never put private keys** in API env. Only public JWKS belongs in
   `EDC_OIDC_JWKS_JSON`.
4. **Do not use `disabled` / `static` / `standalone_jwt`** outside local/dev/test;
   middleware returns `503` by design.
5. **Tenant mapping** is not auto-discovered from corporate AD/OIDC groups
   beyond claim parsing (`tenant_id`/`tid`/`roles`). Allowlists and evidence
   packages remain operator-owned.
6. **Network path to JWKS URL** must be available from the API process (or use
   inline JSON). Failures are closed (`503`), not open.
7. **Token type:** this product path expects **API access tokens** whose
   audience matches `EDC_OIDC_AUDIENCE`. Do not treat arbitrary ID tokens as
   general API bearers unless deployment design and audience checks explicitly
   allow it.
8. **BHS / claimability:** after corporate IdP is real, still capture
   production or approved-staging evidence per
   [auth_provider runbook](../runbooks/auth_provider.md) and run strict
   `bhs-run`. Local pytest green does not publish claimability.

### Helm / compose caution

- Chart templates and compose files that inject `EDC_AUTH_MODE` are **packaging
  surfaces**, not production proof.
- Offline `helm template` with non-local env must not become an operational
  deployment with local-only auth.
- See [05-helm-k8s.md](05-helm-k8s.md) for chart notes; do not claim multi-node
  Ready or multi-DGX from template success.
- Secrets and farm DSN hardening: [12-security-hardening.md](12-security-hardening.md).

---

## Browser login (authorization-code + PKCE)

**Not shipped in v1.2.0** as an application-owned code flow.

- API bearer JWKS validation **is** live (not 501).
- Full redirect → PKCE → code exchange → ID-token callback → browser session
  minting remains **ADR-0001 Option A** work if operators require it.
- Under oidc mode, an `edc_session` cookie is only an alternate channel for
  presenting the **same class of RS256 JWT** (when `Authorization` is absent);
  it is not a complete browser login product.

Decision record: [adr/0001-external-identity-integration.md](../adr/0001-external-identity-integration.md).  
Cookie/CSRF notes: [12-security-hardening.md](12-security-hardening.md).

---

## claimable_100 remains false with only local OIDC

| Claim | True? |
|---|---|
| Local OIDC product path implemented | Yes |
| `pytest tests/test_oidc_jwks_auth.py` can pass | Yes (with repo deps) |
| Corporate IdP + tenant mapping approved | Only if operator supplies it (else nested HARD_BLOCK) |
| `TRANSLATION_AUTH_PROVIDER_EVIDENCE` closed | Only with non-mock production/approved-staging package |
| `claimable_100: true` | **No** — not from local OIDC alone |

Strict `python -m edc_translation.cli bhs-run` still reports
`claimable_100: false` until production or approved-staging packages and a
manual reviewed score artifact exist. Local tests and mocked IdP evidence do
not justify a production/live BHS increase.

```bash
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# exit nonzero while claimable_100 is false — that is correct
```

---

## Related documents

| Document | Why |
|---|---|
| [00-overview.md](00-overview.md) | Setup journey map (this is step 4) |
| [01-local-dev.md](01-local-dev.md) | Editable install + local API |
| [02-docker-compose.md](02-docker-compose.md) | Compose ports / local stack |
| [07-cli-and-api.md](07-cli-and-api.md) | CLI, HTTP routes, Bearer/`X-EDC-Tenant-ID` curl patterns, OpenAPI |
| [12-security-hardening.md](12-security-hardening.md) | Auth modes, secrets, OIDC fail-closed checklist, cookies/CSRF |
| [auth-security-roadmap.md](../auth-security-roadmap.md) | Mode table, implemented vs open items |
| [runbooks/auth_provider.md](../runbooks/auth_provider.md) | Production auth-provider evidence package |
| [adr/0001-external-identity-integration.md](../adr/0001-external-identity-integration.md) | Option A/B/C identity decision |
| [BHS_STATUS.md](../../BHS_STATUS.md) | Authoritative claimability truth |
| [releases/v1.2.0.md](../releases/v1.2.0.md) | Product release identity |
| [certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | T2-plus unlock path / R2 corporate row |
| [agents/standup-checklist.md](../agents/standup-checklist.md) | Phase 9 optional OIDC lab checklist |
| `edc_translation/auth.py` | `load_oidc_config_from_env`, `principal_from_oidc_jwt`, helpers |
| `edc_translation/auth_middleware.py` | `_principal_from_oidc_authorization` |

---

## Quick checklist

- [ ] `EDC_AUTH_MODE=oidc`
- [ ] `EDC_DEPLOYMENT_ENV` set intentionally (`local` for lab; non-local only with oidc)
- [ ] `EDC_OIDC_ISSUER` and `EDC_OIDC_AUDIENCE` set to exact IdP values
- [ ] `EDC_OIDC_JWKS_JSON` **or** `EDC_OIDC_JWKS_URL` set
- [ ] Tokens are RS256 with matching `kid` (when present)
- [ ] API clients send `Authorization: Bearer <token>` (prefer over cookie)
- [ ] Laptop flow: `generate_rsa_jwks_pair` → mint → export JWKS → curl Bearer
- [ ] Fail cases checked: no token → **401**; bad config/token → **503**; bad tenant/scope → **403**
- [ ] No invented **501** for OIDC (path is implemented)
- [ ] `pytest tests/test_oidc_jwks_auth.py` green
- [ ] No claim of browser code-flow/PKCE unless Option A is implemented
- [ ] No claim of `claimable_100` from laptop OIDC alone
- [ ] Corporate tenant residual tracked as nested HARD_BLOCK until operator IdP
      and mapping are real
- [ ] Production: no private keys in env; JWKS public only; evidence package
      still required for BHS lanes
- [ ] Cross-checked with [07-cli-and-api.md](07-cli-and-api.md) headers and
      [12-security-hardening.md](12-security-hardening.md) checklist

---

## Version stamp

| Field | Value |
|---|---|
| Product version | **1.2.0** |
| Auth production mode | `oidc` only |
| Laptop JWKS product path | Implemented (RS256 + JWKS bearer) |
| Corporate IdP | Nested **HARD_BLOCK** (operator-owned) |
| OIDC HTTP statuses documented | **401** / **403** / **503** (not **501**) |
| `claimable_100` | **false** until strict bhs-run + real packages + manual review |
