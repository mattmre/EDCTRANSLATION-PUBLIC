# 12 — Security hardening (v1.2.0)

**Product version:** `1.2.0`  
**Audience:** operators and developers moving past local `disabled` auth  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` until real operator packages and a strict
`bhs-run` pass say otherwise

This guide is the **operator stand-up checklist** for secrets hygiene, auth
mode hardening, farm DSN fail-closed behavior, OIDC fail-closed, shell-safe
recipe execution (`shell=False`), browser session cookies, batch path jail,
and **threat boundaries**. It is a how-to for controls already in code — not a
claim that production BHS is 100.

| Document | Role |
|---|---|
| [security-architecture.md](../architecture/security-architecture.md) | Canonical security map: trust model, surfaces, scopes, fail-closed layers |
| [honesty-boundaries.md](../architecture/honesty-boundaries.md) | What evidence may claim; BHS lanes; HARD_BLOCKs |
| [04-oidc-auth.md](04-oidc-auth.md) | Step-by-step `EDC_AUTH_MODE=oidc` + JWKS |
| [auth-security-roadmap.md](../auth-security-roadmap.md) | Implemented vs open auth items, RBAC, tokens |
| [browser-security-evidence.md](../browser-security-evidence.md) | Cookie / CSRF / local Chromium smoke boundary |
| [03-farm-multihost.md](03-farm-multihost.md) | Farm DSN bootstrap and multi-host beds |
| [BHS_STATUS.md](../../BHS_STATUS.md) | Authoritative claimability tip |
| [releases/v1.2.0.md](../releases/v1.2.0.md) | What 1.2.0 includes and refuses to claim |

**Division of labor**

| Doc | Use for |
|---|---|
| **This page** | Operator checklist: env knobs, fail-closed recipes, pre-deploy gates |
| **security-architecture.md** | Why controls exist, surface matrix, audit/secrets model, evidence map |
| **honesty-boundaries.md** | Lane separation, `claimable_100` rules, residual HARD_BLOCKs |

---

## Honesty boundaries (read first)

Hardening controls on a laptop or lab stack prove **product-path security
behavior**. They do **not** authorize production/live claimability. Full rules:
[honesty-boundaries.md](../architecture/honesty-boundaries.md).

| Claim | Status at v1.2.0 |
|---|---|
| `claimable_100=true` / production BHS 100 | **False** without real production or approved-staging packages, required live evidence, and a valid manual review score |
| Corporate IdP tenant / allowlisted mapping | **Operator-gated** — local OIDC is not corporate SSO approval |
| Multi-DGX or multi-node production cluster | **Not claimed** from Docker farm or Helm render |
| Compose defaults as production secrets | **Forbidden** — local placeholder passwords are laptop-only |
| Browser code-flow + PKCE as shipped | **Not implemented** (API bearer JWKS is live; full redirect login is ADR-0001 Option A) |
| Invented production packages | **Forbidden** — empty or fake packages must fail intake |

Local tests, mocked IdPs, and deterministic providers do not raise the
production/live BHS lane. Keep skipped gates explicit with `SKIPPED_GATES:`.
Architecture-level trust model and surface matrix:
[security-architecture.md](../architecture/security-architecture.md).

---

## Threat boundaries

Threat boundaries are the **lines the product enforces** between untrusted
input, credential channels, and privileged action. This section is the operator
view; the canonical map is
[security-architecture.md § Trust model](../architecture/security-architecture.md).

### In scope (product enforces today)

| Boundary | Control |
|---|---|
| Unauthenticated caller → protected API/MCP | Mode-selected middleware; `401` without valid bearer / session when mode ≠ `disabled` |
| Local-only auth → non-local deployment | `deployment_auth_policy_error` → **503**; no silent admin principal |
| Token → principal | OIDC RS256 + `iss`/`aud`/`exp`; HMAC JWT purpose (`access` vs `browser_session`); hashed API tokens |
| Principal → action | Role → scope expansion; per-route and per-MCP-tool scope checks |
| Principal → tenant | Tenant bind; `X-EDC-Tenant-ID` may only **confirm**, not promote (except synthetic local-admin under `disabled`) |
| Browser cookie channel → mutation | `HttpOnly` + `SameSite=Strict` (+ `Secure` outside local); trusted `Origin` + CSRF token |
| Batch filesystem paths | `EDC_TRANSLATION_BATCH_ROOT` jail under protected auth |
| Farm / bootstrap credentials | No embedded default DSN/password; missing secret → exit non-zero |
| Model-cache recipes | `shlex.split` + `subprocess.run(..., shell=False)` — no shell metacharacter injection |
| Secrets in responses / readiness | Secret-safe error details; readiness never echoes DSNs, tokens, or provider keys |
| OCR package | **Contract-only** DocumentBundle / TranslationBundle; no OCR internal imports |

### Out of scope / residual (operator or future)

| Residual | Owner | Honesty label |
|---|---|---|
| Corporate IdP tenant registration + allowlisted role mapping | Operator | HARD_BLOCK (R2 nested under local OIDC DONE) |
| Full OIDC authorization-code + PKCE browser login | Product / ADR-0001 Option A | Not shipped |
| Real LDAP bind/search | Product | `jwt_ldap` retired; structural config only |
| Production secret rotation / legal hold / residency packages | Operator packages | Not raised by local hardening green |
| Multi-node Ready cluster / multi-DGX | Operator infrastructure | Farm is laptop surrogate only |
| Live provider quality under real keys | Operator + `EDC_TRANSLATION_LIVE_SMOKE=1` | HARD_BLOCK (R5) without keys |

```text
  Callers (CLI · API · MCP · Admin UI)
           │  bearer / cookie / (disabled synth only)
           ▼
  Credential channel + middleware + browser Origin/CSRF
           │  Principal(subject, tenant, scopes)
           ▼
  Route / MCP scope + tenant bind
           │
           ▼
  Service · governance · engines · batch path jail
           │
     ┌─────┴─────┬────────────┐
     ▼           ▼            ▼
  Token/audit  Secrets     Provider /
  stores       (env/K8s)   residency gates
```

**Fail-closed ≠ production proven.** Green local OIDC and farm beds are
product-path evidence. They do not set `claimable_100: true`. See
[honesty-boundaries.md](../architecture/honesty-boundaries.md) and
[security-architecture.md § Fail-closed](../architecture/security-architecture.md).

---

## Production auth modes

Auth is selected with `EDC_AUTH_MODE`. Code constants live in
`edc_translation.auth`:

| Mode | Role | Production-capable? |
|---|---|---|
| `oidc` | RS256 access tokens validated against JWKS + issuer + audience | **Yes** — sole member of `PRODUCTION_AUTH_MODES` |
| `standalone_jwt` | Local/test HMAC JWT + hashed API tokens | **No** — local/test only |
| `static` | Bootstrap / local hashed static API token | **No** — local/bootstrap only |
| `disabled` | Synthetic full-admin principal (`local-dev-disabled-auth`) | **No** — dev convenience only |
| `jwt_ldap` | Retired; never performed an LDAP bind | **No** — rejected with an explicit migration error |

```bash
# Production-class API path (only PRODUCTION_AUTH_MODES member)
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=production   # or staging / approved_staging as used

# Required OIDC knobs (see 04-oidc-auth.md)
export EDC_OIDC_ISSUER="https://login.corp.example/realms/edc"
export EDC_OIDC_AUDIENCE="edc-translation-api"
export EDC_OIDC_JWKS_URL="https://login.corp.example/realms/edc/protocol/openid-connect/certs"
# or: export EDC_OIDC_JWKS_JSON='{"keys":[...]}'
```

Evidence helpers use `require_production_auth_mode("oidc")`. That helper
**rejects** `disabled`, `standalone_jwt`, retired `jwt_ldap`, and any mode not
in `PRODUCTION_AUTH_MODES`. Enabling `oidc` alone still does **not** set
`claimable_100: true`.

Offline production-topology **Helm render** may still use `standalone_jwt` only
with the explicit `offline-render-nonproof` marker; that is shape proof, not
operational production auth.

Full mode and surface matrix:
[security-architecture.md § Auth modes](../architecture/security-architecture.md).

---

## Disabled (and other local) auth rejected outside local/dev/test

Runtime policy is centralized in `deployment_auth_policy_error` /
`require_deployment_auth_policy` (`edc_translation.auth`). Middleware, session
bootstrap, readiness, and MCP HTTP share the same boundary.

**Local deployment environments** (`LOCAL_DEPLOYMENT_ENVIRONMENTS`):

- `local`
- `local-kind`
- `dev`
- `test`

**Local-only auth modes** (`LOCAL_ONLY_AUTH_MODES`):

- `disabled`
- `static`
- `standalone_jwt`

When `EDC_AUTH_MODE` is a local-only mode **and** `EDC_DEPLOYMENT_ENV` is
**outside** the local set (for example `production`, `prod`, `staging`,
`approved_staging`, or any other non-local label):

1. `PrincipalAuthMiddleware` returns **`503`** with a secret-safe detail such as
   `disabled auth is local-only and rejected outside local/dev/test`.
2. `POST /api/v1/translation/session` fails the same policy check before minting
   a cookie.
3. The process does **not** fall open to an admin principal.

```bash
# Will fail closed (503) — never run this combination intentionally
export EDC_DEPLOYMENT_ENV=production
export EDC_AUTH_MODE=disabled
# uvicorn / compose start → protected routes: 503 policy error
```

Compose files in this repo intentionally set `EDC_AUTH_MODE=disabled` for
**laptop** stacks. That is correct only while `EDC_DEPLOYMENT_ENV` stays
local/dev/test. Any production-like deployment profile must switch to `oidc`
(and real secrets) before serving traffic.

---

## Secrets not in git

Hard rule: **never commit real credentials, DSNs with passwords, JWT secrets,
API keys, or IdP client secrets.** Principles and K8s secret-manager shape:
[security-architecture.md § Secrets handling](../architecture/security-architecture.md).

| Artifact | Git? | Notes |
|---|---|---|
| `.env` | **No** (`.gitignore`) | Local overrides; copy from `.env.example` |
| `.env.zrc` | **No** (`.gitignore`) | Farm DSN with password; mode `0600` from bootstrap |
| `.env.example` | Yes | Placeholders only; empty secret fields |
| Compose placeholder passwords | Yes as **local labels** | e.g. `edc_translation_local_only` — laptop disposable only |
| `docs/certification/.../bootstrap/zrc-1-bootstrap-detect.json` | Yes | Detection metadata; **no password** |
| Provider keys (`OPENROUTER_API_KEY`, `GOOGLE_API_KEY`, …) | Env / secret manager only | Live smoke remains opt-in (`EDC_TRANSLATION_LIVE_SMOKE=1`) |

Operator checklist:

1. Copy `.env.example` → `.env` (never reverse the flow into git).
2. Set `EDC_JWT_SECRET` to a high-entropy value for any non-disabled protected
   mode that mints or verifies HMAC session JWTs.
3. Prefer operator secret managers / K8s Secrets for staging and production;
   Helm values must reference secret keys, not inline passwords.
4. Scan PR diffs for `postgresql://…:…@`, private keys, and `EDC_*_PASSWORD`
   values before merge.
5. Rotate any secret that was ever pasted into chat, tickets, or committed
   history.
6. Keep readiness/error responses free of DSN, token, and key material (already
   product policy — do not bypass in custom probes).

Default compose strings such as `edc_translation_local_only` are **local
placeholders**. Reusing them outside disposable compose networks is a
hardening failure, not a supported production pattern.

---

## Farm DSN fail-closed

Multi-host farm and multi-machine scale beds **do not embed default DB
credentials**. Both scripts fail closed if the admin DSN is missing or empty:

- `scripts/farm_multihost_docker_bed.py`
- `scripts/multi_machine_scale_sim.py`

| Variable | Required | Role |
|---|---|---|
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | **Yes** | Host-side admin DSN (create disposable DB, enqueue, observe queue). **No default.** |

Expected failure when unset:

```text
EDC_TRANSLATION_POSTGRES_FARM_DSN is required (no embedded default credentials)
```

Host DSN uses the published Postgres port (for example `127.0.0.1:15434`).
In-container workers rewrite host → `EDC_TRANSLATION_FARM_PG_HOST` (default
`postgres`) and port → `5432`. Do not put farm DSNs in git; source a gitignored
env file (see bootstrap below).

Farm green is **lease fencing / reclaim** evidence, not multi-DGX or production
HA Postgres proof. Details: [03-farm-multihost.md](03-farm-multihost.md).

If the DSN is unset during validation campaigns:

```text
SKIPPED_GATES: farm_multihost_dsn: not_configured
```

---

## Bootstrap password policy (fail closed, no invent)

“Bootstrap password policy” in this product means: **never invent or hardcode
database passwords for farm or ZRC bootstrap**. It is not a complexity regex
for end-user passwords; it is a fail-closed secret acquisition rule.

`scripts/zrc_bootstrap_env.py`:

1. Detects Docker + a running edc/postgres container.
2. Resolves password only from:
   - `ZRC_PG_PASSWORD` (preferred explicit env), **or**
   - `POSTGRES_PASSWORD` read from the **running container** env (local laptop).
3. If neither is available → exit non-zero with a JSON error; **does not invent
   credentials**.
4. Writes gitignored `.env.zrc` (mode `0600`) exporting
   `EDC_TRANSLATION_POSTGRES_FARM_DSN` and farm network knobs.
5. Writes detection JSON under certification bootstrap paths **without** the
   password.

```bash
cd /path/to/EDC_TRANSLATION

# Optional if docker inspect cannot read POSTGRES_PASSWORD:
# export ZRC_PG_PASSWORD='…'

python scripts/zrc_bootstrap_env.py
# → .env.zrc (gitignored, 0600)
# → docs/certification/zrc-evidence-20260729/bootstrap/zrc-1-bootstrap-detect.json

set -a && source .env.zrc && set +a
```

Compose may still ship **local-only** default password labels for disposable
stacks. Production and approved-staging must supply secrets from the operator
secret path; missing farm/bootstrap secrets fail closed rather than soft-default
to a shared password.

Related CHANGELOG note for 1.2.0: farm DSN and bootstrap password fail closed
without env/container secrets.

---

## OIDC fail-closed

When `EDC_AUTH_MODE=oidc`, the API **never** falls open to a disabled-admin
principal. Operator steps: [04-oidc-auth.md](04-oidc-auth.md). Architecture:
[security-architecture.md](../architecture/security-architecture.md).

| Condition | Behavior |
|---|---|
| Missing `EDC_OIDC_ISSUER` or `EDC_OIDC_AUDIENCE` | Fail closed (`503` / config error) |
| Neither `EDC_OIDC_JWKS_JSON` nor `EDC_OIDC_JWKS_URL` | Fail closed |
| JWKS URL fetch network/JSON error | Fail closed |
| Wrong `iss` / `aud`, expired `exp`, future `iat` beyond skew | Reject token |
| Algorithm confusion (`none`, HS*) | Reject — **RS256 only** |
| Missing `Authorization` bearer and no valid session cookie | `401 Authentication required` |
| `X-EDC-Tenant-ID` mismatch with principal tenant | `403` |
| Postgres auth backend configured but down | Fail closed (`503`) — no weaker-auth fallback |

Config load: `load_oidc_config_from_env()`. Validation:
`principal_from_oidc_jwt` via `PrincipalAuthMiddleware`. Focused tests:
`pytest tests/test_oidc_jwks_auth.py` and middleware coverage in
`tests/test_auth_middleware.py`.

**Nested honesty residual:** the same product path serves laptop IdP and
corporate IdP tokens. Corporate tenant registration, allowlisted role mapping,
and FE001-class approvals remain operator-owned HARD_BLOCKs. Local OIDC green ≠
corporate approved ≠ `claimable_100`. See
[honesty-boundaries.md](../architecture/honesty-boundaries.md).

---

## Batch path jail (`EDC_TRANSLATION_BATCH_ROOT`)

Under protected auth modes, batch filesystem jobs must stay inside an explicit
root. Unconfined batch paths are a fail-closed security gate, not a soft
warning.

| Rule | Behavior |
|---|---|
| Protected auth + batch | Require `EDC_TRANSLATION_BATCH_ROOT` |
| Path outside root | Reject (`400`) |
| Path escapes via `..` / symlink tricks | Reject when resolved outside root |
| Auth `disabled` (local only) | Jail optional for laptop convenience; still recommended |

```bash
export EDC_TRANSLATION_BATCH_ROOT="/var/lib/edc/batch"
# batch input/output trees must resolve under this root
```

Do not disable the jail for “convenience” in staging or production. Extension
and agent notes:
[docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md).

---

## Shell-safe model-cache recipes (`shell=False`)

Model-cache recipe validation **must not** execute recipe strings through a
shell. 1.2.0 hardens this in `scripts/verify_model_cache_recipe.py`:

1. Expand only known `CACHE_PATH` placeholders
   (`${CACHE_PATH}`, `$CACHE_PATH`, `%CACHE_PATH%`).
2. Split into argv with `shlex.split` via `_recipe_command_argv`.
3. Run download and verification with `subprocess.run(..., shell=False, ...)`.

Effects:

- Metacharacters in recipe strings cannot inject extra shell commands.
- Empty commands after expansion fail closed.
- Timeouts bound network-ish reproduce work.

Operators writing R42 / model-cache manifests should keep commands as simple
argv-friendly forms (no unquoted pipes/redirection that depend on `shell=True`).
Prefer explicit tool + flags; let the verifier expand `CACHE_PATH` only.

**Anti-pattern (forbidden in recipe harnesses):**

```python
# BAD — command injection surface
subprocess.run(recipe_string, shell=True)

# GOOD — product path
subprocess.run(argv_list, shell=False, check=True, timeout=…)
```

Repo agents treat `shell=True` in recipe/harness paths as a security
anti-pattern (AST-detectable). See
[docs/agents/anti-patterns.md](../agents/anti-patterns.md).

This is a **supply-chain / recipe execution** control. It is not a substitute
for image SBOM, signature, or production residency evidence.

---

## Session cookies (browser channel)

Admin browser sessions use a purpose-bound cookie, separate from API bearer
tokens. Full browser control detail:
[security-architecture.md](../architecture/security-architecture.md) and
[browser-security-evidence.md](../browser-security-evidence.md).

| Property | Value |
|---|---|
| Cookie name | `edc_session` (`SESSION_COOKIE_NAME`) |
| Endpoint | `POST /api/v1/translation/session` (body: `{"token": "..."}`) |
| Clear | `DELETE /api/v1/translation/session` |
| Flags | `HttpOnly=true`, `SameSite=Strict`, `path=/` |
| `Secure` | **On** outside `local` / `local-kind` / `dev` / `test` |
| TTL | `EDC_SESSION_TTL_SECONDS` (default **900**) when minting JWT sessions |
| Token use | Minted cookie JWT uses `token_use="browser_session"`; access tokens use `"access"` |
| Cache | `Cache-Control: no-store` on set/clear/read |

### Mode support

| `EDC_AUTH_MODE` | Session bootstrap |
|---|---|
| `disabled` | Accepts any non-empty body token; sets marker cookie `local-disabled-session` (local only; never accepted as a credential in protected modes) |
| `standalone_jwt` | Validates access token, requires `EDC_JWT_SECRET`, mints short-lived `browser_session` JWT into the cookie |
| `static` | **Rejected** (`409`) — bearer-only; no cookie mint |
| `oidc` | Cookie channel can present a purpose-bound session JWT when configured; OIDC middleware also accepts bearer access tokens. Full authorization-code + PKCE browser login is **not** shipped |

### Browser mutation hardening

`BrowserSecurityMiddleware` (`edc_translation.browser_security`):

- Cookie-authenticated **unsafe** methods (POST/PUT/PATCH/DELETE) require:
  - exact trusted `Origin` (`EDC_BROWSER_TRUSTED_ORIGINS` outside local; HTTPS
    required outside local/dev/test), and
  - `X-EDC-CSRF-Token` bound to the current session cookie value.
- Bearer API clients do **not** use this browser-only CSRF contract.
- Interactive `/docs`, `/redoc`, `/openapi.json` are disabled in every
  environment.
- Standard security headers (nosniff, `X-Frame-Options: DENY`, CSP, COOP/CORP,
  HSTS outside local) apply on responses.

`EDC_BROWSER_TRUSTED_ORIGINS` is **required** outside local/dev/test; `/readyz`
fails when the configuration is missing or invalid in non-local deployments.
Local fallback accepts only independently parsed **loopback** origins — Host
header spoofing cannot expand trust.

Evidence boundary for local Chromium smoke:
[browser-security-evidence.md](../browser-security-evidence.md). That artifact
is **not** production IdP or ingress/TLS proof.

---

## Operator hardening checklist

Use this before calling a deployment “auth-hardened” for lab or production-like
profiles. Architecture residual map:
[security-architecture.md § Evidence map](../architecture/security-architecture.md);
claim rules:
[honesty-boundaries.md](../architecture/honesty-boundaries.md).

### Threat boundaries

- [ ] Trust model understood: credential channel → principal → scope/tenant →
      service (no unsigned-header authority)
- [ ] OCR interaction remains contract-only (no OCR internal imports)
- [ ] Residuals (corporate IdP, multi-DGX, packages) left as HARD_BLOCKs, not
      soft-PASS

### Auth mode and deployment env

- [ ] `EDC_DEPLOYMENT_ENV` set deliberately (`local` / `dev` / `test` vs
      `staging` / `production` / `approved_staging`)
- [ ] Production-like env uses `EDC_AUTH_MODE=oidc` only
- [ ] Confirmed that `disabled` / `static` / `standalone_jwt` return **503** when
      env is non-local
- [ ] `jwt_ldap` not used (retired)

### OIDC (when mode is oidc)

- [ ] `EDC_OIDC_ISSUER` and `EDC_OIDC_AUDIENCE` exact match IdP
- [ ] `EDC_OIDC_JWKS_JSON` **or** `EDC_OIDC_JWKS_URL` configured
- [ ] Missing JWKS / bad token paths verified fail-closed
- [ ] Corporate mapping residual tracked until operator approval (if applicable)

### Secrets

- [ ] No real secrets in git (`.env`, `.env.zrc` gitignored)
- [ ] `EDC_JWT_SECRET` set for protected HMAC session paths
- [ ] Compose placeholder passwords not reused outside disposable stacks
- [ ] Provider keys only via env / secret manager; live smoke opt-in
- [ ] Helm/K8s values reference secret names, not inline passwords

### Farm / bootstrap

- [ ] `EDC_TRANSLATION_POSTGRES_FARM_DSN` from env or `.env.zrc`, never embedded
- [ ] Bootstrap fails closed without `ZRC_PG_PASSWORD` / container password
- [ ] No multi-DGX wording for farm results

### Batch path jail

- [ ] `EDC_TRANSLATION_BATCH_ROOT` set under protected auth
- [ ] Paths outside root rejected in a quick negative probe

### Browser sessions (admin)

- [ ] Cookie flags understood (`HttpOnly`, `SameSite=Strict`, `Secure` outside local)
- [ ] `EDC_BROWSER_TRUSTED_ORIGINS` set for non-local
- [ ] CSRF header required for cookie-channel mutations
- [ ] No claim of full OIDC browser code-flow unless Option A is implemented

### Recipes / supply chain local controls

- [ ] Model-cache recipe verification uses `shell=False` path
- [ ] Recipe commands stay argv-safe (no `shell=True` dependency)

### Honesty

- [ ] `claimable_100` remains `false` unless strict `bhs-run` + real packages +
      manual review say otherwise
- [ ] Roadmap open items (real LDAP, durable production token store attestation,
      corporate mapping, legal/residency packages) not marked complete without
      evidence
- [ ] `SKIPPED_GATES:` recorded for any gate not run

---

## Quick verification commands

```bash
# Local product smoke (auth may stay disabled under EDC_DEPLOYMENT_ENV=local)
python -m edc_translation.cli list-engines
python scripts/smoke_pipeline.py

# OIDC product path unit/API tests
pytest tests/test_oidc_jwks_auth.py tests/test_auth_middleware.py -q

# Browser security focused tests / optional real Chromium smoke
pytest tests/test_browser_security.py -q
# python scripts/run_browser_security_smoke.py   # needs Playwright Chromium

# Farm DSN must be present or beds fail closed
# set -a && source .env.zrc && set +a
# python scripts/farm_multihost_docker_bed.py

# Model-cache recipe path (shell=False verifier)
# python scripts/verify_model_cache_recipe.py --help

# Honest claimability tip (expect claimable_100 false at T2 without packages)
python -m edc_translation.cli bhs-run --out bhs-manifest.json
```

---

## Related code entry points

| Path | Role |
|---|---|
| `edc_translation/auth.py` | Modes, `PRODUCTION_AUTH_MODES`, deployment policy, OIDC helpers, session JWT mint/verify |
| `edc_translation/auth_middleware.py` | `PrincipalAuthMiddleware`, `SESSION_COOKIE_NAME`, bearer/cookie resolution |
| `edc_translation/browser_security.py` | Origin trust, CSRF binding, security headers |
| `edc_translation/api.py` | `POST/DELETE/GET /api/v1/translation/session` |
| `edc_translation/deployment_policy.py` | `LOCAL_DEPLOYMENT_ENVIRONMENTS`, governance local bootstrap rules |
| `edc_translation/dependency_readiness.py` | Secret-safe dependency / identity probes |
| `scripts/zrc_bootstrap_env.py` | Farm DSN bootstrap without secrets in git |
| `scripts/verify_model_cache_recipe.py` | `shell=False` recipe download/verify |
| `scripts/farm_multihost_docker_bed.py` | Farm bed requiring `EDC_TRANSLATION_POSTGRES_FARM_DSN` |
| `scripts/multi_machine_scale_sim.py` | Scale sim; same farm DSN fail-closed rule |

---

## Version stamp

| Field | Value |
|---|---|
| Product version | **1.2.0** |
| Document | Setup #12 — security hardening checklist |
| Companion architecture | [security-architecture.md](../architecture/security-architecture.md) |
| Companion honesty | [honesty-boundaries.md](../architecture/honesty-boundaries.md) |
| Production auth mode | **`oidc`** (RS256 + JWKS) |
| `claimable_100` | **false** until strict `bhs-run` + real packages + manual review |

*Document scope: security hardening checklist for EDC_TRANSLATION v1.2.0 stand-up.
Does not authorize production BHS 100, public publication, multi-DGX claims, or
corporate IdP approval.*
