# 10 — Admin UI and browser security (v1.2.0)

**Product version:** `1.2.0`  
**Audience:** operators and developers using the local admin HTML surface and
optional real-browser security smoke  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` until real operator packages, a strict `bhs-run`
pass, and a valid manual reviewed score artifact say otherwise  
**Status:** local admin operator UI and browser session channel are
**implemented**; production RBAC admin UX, durable audit browser, and OIDC
browser authorization-code + PKCE login are **not** claimed

This guide covers **admin UI paths**, how to run them locally, purpose-bound
session JWTs, **provider/source-aware language selectors**, and the
**browser-security smoke** path. It does **not** authorize production/live BHS
100, multi-DGX readiness, corporate IdP browser login, or `claimable_100=true`.

Related material:

| Doc | Role |
|---|---|
| [Browser security validation](../browser-security-evidence.md) | Cookie/CSRF/Chromium evidence boundary |
| [PHASE-09 admin operator evidence](../phase09-admin-evidence.md) | Local admin surface tests (not production) |
| [04 — OIDC Auth](04-oidc-auth.md) | API bearer / JWKS only; **not** browser code-flow |
| [09 — Providers and engines](09-providers-and-engines.md) | Engine ids, live smoke opt-in |
| [12 — Security hardening](12-security-hardening.md) | Cookie flags, trusted origins, CSRF |
| [01 — Local development](01-local-dev.md) | Install and local API |
| [BHS_STATUS.md](../../BHS_STATUS.md) | Authoritative claimability tip |
| [docs/releases/v1.2.0.md](../releases/v1.2.0.md) | What 1.2.0 includes and refuses |

---

## Honesty boundaries (read first)

Admin UI green and local Chromium smoke improve the **local** surface only.
They do **not** raise the production/live BHS lane and do not invent production
or approved-staging packages.

| Claim | Status at v1.2.0 |
|---|---|
| Local admin HTML for operator workflows | **Yes** — served from the API |
| Cookie session + CSRF for browser channel | **Yes** — local / real Chromium exercised |
| Local browser-security smoke evidence | **Yes** — local app + local Chromium only |
| Provider/source-aware language selectors | **Yes** — where a matrix is known; broad otherwise |
| Production/live BHS from admin or browser smoke | **No** |
| `claimable_100=true` from admin UI green | **False** |
| Role-based production admin UX (visibility, denial states) | **Not claimed** |
| Durable immutable production audit browser | **Not claimed** |
| OIDC browser login (authorization-code + PKCE) | **Not implemented** (ADR-0001 Option A) |
| Corporate IdP / approved-staging ingress/TLS proof | **Operator-gated external** |
| Language dropdown = production language certification | **No** — operator aid only |

### What admin / browser smoke **proves**

| Evidence class | Proves |
|---|---|
| `GET /api/v1/translation/admin` under TestClient | Static admin HTML loads; scoped route wiring |
| Phase-09 admin evidence tests | Workflows and page-referenced routes exist; no secret-collection controls |
| Cookie + CSRF unit/API tests | Browser channel contracts under TestClient |
| `scripts/run_browser_security_smoke.py` | Local API + headless Chromium: cookie flags, CSRF mutation, logout, expiry |
| Language catalog API + admin selects | Catalog and matrix-driven narrowing for the **current** provider selection |

### What admin / browser smoke **does not** prove

| Non-claim | Why |
|---|---|
| Production or approved-staging readiness | Local process / local Chromium only |
| Corporate OIDC browser login | Code-flow + PKCE not shipped |
| Ingress / TLS termination behavior | Not exercised by the local smoke |
| Independent production review / BHS 100 | Requires operator packages + strict `bhs-run` + manual score |
| Translation quality or language certification | Dropdowns aid operators; engines decide real pairs |
| Multi-DGX or multi-node K8s production | Wrong unit of measure |

Keep lanes separate: **local ≠ product E2E ≠ production/live**.

---

## Admin UI paths

### HTML pages and static assets

| Asset | Path / route | Auth | Role |
|---|---|---|---|
| Admin operator page | `GET /api/v1/translation/admin` | Protected when auth ≠ `disabled`; needs `audit:read` | Main local operator UI (`edc_translation/static/admin.html`) |
| Admin login / session bootstrap | `GET /admin/login` | Public | One-shot access-token → session cookie (`admin_login.html`) |

Interactive `/docs`, `/redoc`, and `/openapi.json` are **disabled** in every
environment. The admin UI is the browser surface for operators; API clients use
bearer tokens and do **not** use the browser CSRF contract.

### Browser session API

| Method | Path | Role |
|---|---|---|
| `POST` | `/api/v1/translation/session` | Exchange access token (or disabled-mode bootstrap) for HttpOnly `edc_session` |
| `GET` | `/api/v1/translation/session` | Inspect principal + CSRF token (does **not** return the raw session JWT) |
| `DELETE` | `/api/v1/translation/session` | Clear session cookie (logout) |

### Supporting APIs the admin page uses (non-exhaustive)

| Path | Admin use |
|---|---|
| `GET /api/v1/translation/languages` | Language catalog + `provider_language_matrices` |
| `GET /api/v1/translation/engines` | Provider / engine list |
| `POST /api/v1/translation/jobs/text` | Raw text job submission |
| `POST /api/v1/translation/files/batch` | Text-file batch jobs |
| `GET /api/v1/translation/jobs/{job_id}` | Job lookup / status |
| `GET /api/v1/translation/jobs/{job_id}/bundle` | TranslationBundle result |
| `GET /api/v1/translation/bhs/evidence-status` | Local evidence status panel |
| `GET /api/v1/translation/env-discovery` | Variable-**name** discovery only (root-allowlisted) |

Full route inventory: checked-in OpenAPI
[`docs/api/openapi.json`](../api/openapi.json) and
[07 — CLI and API](07-cli-and-api.md). Phase-09 tests assert every endpoint the
admin page references maps to a real FastAPI route.

### Implementation modules

| Module / asset | Role |
|---|---|
| `edc_translation/static/admin.html` | Operator UI |
| `edc_translation/static/admin_login.html` | Session bootstrap page |
| `edc_translation/browser_security.py` | Trusted Origin, CSRF, CSP nonces, security headers |
| `edc_translation/language_catalog.py` | Catalog + provider language matrices |
| `tests/test_browser_security.py` | Cookie/CSRF/header contracts |
| `tests/test_phase09_admin_evidence.py` | Admin surface wiring (local only) |
| `scripts/run_browser_security_smoke.py` | Lifecycle: start local API → Chromium → evidence |
| `scripts/browser_security_smoke.py` | Headless checks (cookie flags, CSRF, logout, expiry) |
| `docs/evidence/v1-browser-security-local.json` | Local-only capture (revision-bound) |

---

## How to run admin locally

### Prerequisites

1. Editable install with dev extras (see [01-local-dev.md](01-local-dev.md)):

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

2. Day-to-day local admin browsing defaults:

| Variable | Local recommendation |
|---|---|
| `EDC_AUTH_MODE` | `disabled` (default) — no bearer required |
| `EDC_DEPLOYMENT_ENV` | `local` (default) |
| `EDC_TRANSLATION_LIVE_SMOKE` | unset / `0` unless intentionally smoking a live model |
| `EDC_TRANSLATION_BATCH_ROOT` | Optional path jail for batch trees; **required** under protected auth |

### Start the API

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

Or via package entrypoints / compose in
[02-docker-compose.md](02-docker-compose.md) (compose defaults also use
`EDC_AUTH_MODE=disabled`).

### Open the admin page (`EDC_AUTH_MODE=disabled`)

1. Browse to `http://127.0.0.1:8080/api/v1/translation/admin`  
   — or open `http://127.0.0.1:8080/admin/login` first; disabled mode accepts a
   non-empty bootstrap token and sets a local marker session cookie.
2. Prefer **loopback** (`127.0.0.1` / `localhost`). When
   `EDC_BROWSER_TRUSTED_ORIGINS` is unset in local/dev/test, only independently
   parsed loopback origins are trusted; an attacker-controlled `Host` cannot
   expand that fallback.

### Optional: browser session with `standalone_jwt`

For a protected local mode that still supports the cookie channel:

```bash
export EDC_AUTH_MODE=standalone_jwt
export EDC_JWT_SECRET='replace-with-a-long-local-secret'
export EDC_SESSION_TTL_SECONDS=900   # optional; default 900, max 3600
export EDC_BROWSER_TRUSTED_ORIGINS='http://127.0.0.1:8080'
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
```

1. Obtain a short-lived **access** JWT (`token_use=access`) signed with
   `EDC_JWT_SECRET` for a principal that includes `audit:read` (and any other
   scopes the workflows you exercise require). Language catalog load also needs
   `models:read`.
2. Open `http://127.0.0.1:8080/admin/login`.
3. Paste the access token once. The page `POST`s to
   `/api/v1/translation/session` with `credentials: include`, clears the form
   field, and redirects to `/api/v1/translation/admin`.
4. The API **does not** store the original credential in the page; it mints a
   purpose-bound **browser session** JWT into an HttpOnly cookie.

**`static` auth does not support browser sessions.** Session bootstrap returns
`409` and no cookie is set; use bearer authentication for API clients only.

**`oidc` mode** validates RS256 **API bearer** tokens (see
[04-oidc-auth.md](04-oidc-auth.md)). Browser authorization-code + PKCE login is
**not** part of v1.2.0.

### Protected route scope

When auth is not disabled, `GET /api/v1/translation/admin` requires an
authenticated principal with **`audit:read`**. Anonymous or under-scoped
requests fail closed.

### What the admin page is for

Local operator workflows (not an exhaustive product matrix): text batch jobs,
raw text job submission, job lookup, quality scoring, glossaries, tenant policy,
model validation, live-smoke gating controls, evidence tools, custody
validation, review recording/listing, and hardware/scale panels where the
surface is wired. The page does **not** collect passwords, API keys, or
long-lived secrets into form controls; environment discovery is
variable-name-only and root-allowlisted. Hover help is available on
configurable fields.

Batch text jobs:

- `Bundles=true` — writes per-file `TranslationBundle v1` JSON sidecars
- `Bundles=false` — still writes translated text, logs, and manifest data

---

## Session JWT purpose

The product deliberately separates **API credentials** from **browser cookies**.

| Kind | `token_use` | Typical channel | Purpose |
|---|---|---|---|
| Access JWT | `access` | `Authorization: Bearer` or one-shot session bootstrap | API principal; may be longer-lived (still capped) and is **not** what the browser keeps past login |
| Browser session JWT | `browser_session` | HttpOnly cookie `edc_session` | Short-lived, purpose-bound identity for admin HTML + cookie-authenticated fetches |

Implementation notes (`edc_translation.auth.create_session_jwt` and
`edc_translation.api` session routes):

- **Purpose-bound:** middleware requires `token_use=browser_session` for the
  cookie path and `token_use=access` for bearer JWT validation; cross-use fails.
- **Short-lived:** TTL is bounded (`1..3600` seconds). Session bootstrap uses
  `EDC_SESSION_TTL_SECONDS` (default `900`).
- **HttpOnly + `SameSite=Strict`:** cookie is not readable from page JS; strict
  same-site reduces cross-site state-changing cookie carriage.
- **`Secure` flag:** set outside local/dev/test so loopback HTTP admin still
  works; non-local expects HTTPS-capable deployment.
- **Not a copy of the original credential:** bootstrap validates an access
  token (or local disabled marker) and mints a **new** session JWT with its own
  `jti`.
- **CSRF for cookie mutations:** cookie-authenticated `POST`/`PUT`/`PATCH`/
  `DELETE` require an exact trusted `Origin` **and** `X-EDC-CSRF-Token` bound
  to the current session cookie. Bearer API clients do **not** use this
  browser-only CSRF contract.
- **Logout / clear:** `DELETE /api/v1/translation/session` clears the cookie.
- **Inspect without leaking the secret:** `GET /api/v1/translation/session`
  returns principal identity and a CSRF token when a session cookie is present;
  it does not return the raw session JWT.

Do **not** paste long-lived API tokens into `localStorage` or page JS. Use the
login exchange path.

---

## Browser security configuration

| Variable | When required | Meaning |
|---|---|---|
| `EDC_BROWSER_TRUSTED_ORIGINS` | **Mandatory** outside `local` / `local-kind` / `dev` / `test` | Comma-separated absolute HTTP(S) origins (no path/query/fragment) |
| `EDC_JWT_SECRET` | Required for signed session JWTs (`standalone_jwt` / non-disabled bootstrap) | HMAC secret for session and access JWTs |
| `EDC_SESSION_TTL_SECONDS` | Optional | Browser session lifetime in seconds (default `900`) |
| `EDC_DEPLOYMENT_ENV` | Affects policy | Non-local requires HTTPS trusted origins; HSTS on non-local responses |

Rules of note:

- Non-local trusted origins must be **HTTPS**.
- The app does **not** trust `Forwarded` / `X-Forwarded-*` when deciding browser
  security readiness.
- `/readyz` fails closed when browser security config is missing or invalid
  outside local environments.
- Admin HTML responses use **per-response CSP nonces** for trusted inline
  assets, plus standard anti-sniffing, framing, referrer, and related headers.

Details and evidence boundary:
[`docs/browser-security-evidence.md`](../browser-security-evidence.md) ·
hardening checklist: [12-security-hardening.md](12-security-hardening.md).

---

## Language selectors (provider- and source-aware)

Admin language selectors are **provider- and source-aware where a matrix is
known** (same product rule as root `CLAUDE.md` / `AGENTS.md`). Catalog and
matrices come from `GET /api/v1/translation/languages`
(`edc_translation.language_catalog`). The admin page requires `models:read` to
load the catalog; without that scope, language-dependent actions stay disabled.

### Catalog surface

| Behavior | Detail |
|---|---|
| Catalog surface | Common tags plus **204 FLORES/NLLB** script-qualified tags; about **339** selectable source entries including `auto` |
| Free-form tags | Catalog is not a hard API limit; engines decide real pair support |
| Discovery API | `GET /api/v1/translation/languages` returns `languages`, `provider_capabilities`, `provider_language_matrices`, and `equivalent_codes` |
| Source-aware targets | Defaults toward English; narrows to the matching code family for the selected source (e.g. common tags for `fr`, FLORES/NLLB for `fra_Latn`) |
| `auto` source | Allowed for detection on text/batch paths; **target** must be concrete — `auto` as target fails closed |

### Provider awareness (admin selects)

When the operator changes `provider_id` (or source language), the page rebuilds
source/target options from that provider's matrix entry:

| Provider / family | Matrix posture | Admin select behavior |
|---|---|---|
| `passthrough` | Known, same-language | Target constrained to match source |
| `local_ct2_opus` (configured pairs) | Known pair list from model metadata / dir name | Concrete pairs (e.g. `et → en`) |
| `local_ct2_opus` (no pair metadata) | Broad until configured | Source-code-family filter; not a certified matrix |
| `local_ct2_nllb` | FLORES/NLLB many-to-many | FLORES/NLLB source/target lists |
| `deterministic_ci` / `stub` | Test-any catalog | Full catalog for wiring smoke |
| LLM / MADLAD / some local families | **Broad** (`known_matrix: false`) | Full catalog until a configured model publishes a tighter matrix |

Broader engine ranges (fastText LID 176, NLLB-200, MADLAD-400-family when
approved and configured) can exceed any single dropdown. Treat the admin list as
an **operator aid**, not as production language certification.

Related engine detail: [09-providers-and-engines.md](09-providers-and-engines.md).

---

## Browser security smoke

### Unit / API path (no Chromium)

```bash
python -m pytest tests/test_browser_security.py tests/test_phase09_admin_evidence.py -q
```

These prove cookie/CSRF/header contracts and admin surface wiring under
TestClient. They are **not** production ingress/TLS or IdP evidence.

### Real headless Chromium (optional)

Playwright is an optional dev dependency. **Chromium is not auto-downloaded.**
Install only with operator approval:

```bash
python -m pip install playwright   # if not already via .[dev]
python -m playwright install chromium
```

Run the repo-owned lifecycle helper (starts a local API child process, runs the
harness, writes evidence):

```bash
# Prefer a clean checkout; dirty trees refuse revision-bound evidence capture
python scripts/run_browser_security_smoke.py
# optional: --port 8765 --session-ttl 5 --evidence docs/evidence/v1-browser-security-local.json
```

What the harness does:

- Generates an ephemeral `EDC_JWT_SECRET` only in the child-process environment
- Starts/stops a local API on loopback
- Launches **native headless Chromium** (Playwright)
- Opens `/admin/login`, exchanges a short-lived access JWT, lands on admin
- Waits for `networkidle` before DOM inspection/action
- Verifies cookie flags, session identity, CSRF-protected mutation, logout, and
  real expiry
- Closes Chromium in a `finally` block; stores no credential or cookie
- Records source commit, Python/Playwright/Chromium versions, and SHA-256 of
  security-relevant sources when evidence is written

If Playwright or Chromium is missing, the runner exits with a JSON
`blocked_optional_browser_tooling` packet and exact setup commands — it does
**not** silently pass.

### Evidence boundary (mandatory)

`docs/evidence/v1-browser-security-local.json` proves **only**:

- a local application process, and  
- a local Chromium run on that process  

It is **not** evidence of:

- LDAP or corporate OIDC browser login  
- ingress / TLS termination behavior in approved staging or production  
- independent production review  
- BHS production/live score increase or `claimable_100=true`

Those remain external gates after identity and deployment ADR work is accepted
and verified in the approved environment.

If the real browser smoke is skipped:

```text
SKIPPED_GATES: browser_security_chromium: playwright_or_chromium_not_installed
```

---

## Focused validation commands

```bash
# Admin surface still loads under TestClient
python -m pytest tests/test_api.py::test_admin_page_loads -q

# Admin evidence + browser security contracts
python -m pytest tests/test_phase09_admin_evidence.py tests/test_browser_security.py -q

# Optional real browser (operator-approved Chromium)
python scripts/run_browser_security_smoke.py
```

---

## Remaining production blockers (do not soft-close)

Still honest at v1.2.0 (phase-09 posture + browser channel status):

1. Browser session auth, CSRF, logout, and expiry are **locally** implemented and
   can be exercised in real headless Chromium — **not** verified against an
   external IdP or approved-staging ingress/TLS.
2. **Role-based production admin UX** (role-specific visibility, denial states,
   route-level RBAC evidence) is not claimed as complete production UX.
3. A **durable production audit event browser** is not shipped; current tools
   expose local evidence status and allowlisted env name discovery.
4. Live-environment verification of the admin page under production auth, RBAC,
   tenant isolation, and audit-store settings remains operator work.
5. OIDC **browser** authorization-code + PKCE login remains unimplemented
   (ADR-0001 Option A).

Do not soft-DEFER these without an owner and unblock action. Do not force
`claimable_100: true` from admin or browser smoke alone.

---

## Where to go next

1. Local install and API: [01-local-dev.md](01-local-dev.md)  
2. Compose stack (auth disabled by default): [02-docker-compose.md](02-docker-compose.md)  
3. API OIDC bearer: [04-oidc-auth.md](04-oidc-auth.md)  
4. Providers / language matrices: [09-providers-and-engines.md](09-providers-and-engines.md)  
5. Validation honesty: [06-validation.md](06-validation.md)  
6. Security hardening (cookies/CSRF/origins): [12-security-hardening.md](12-security-hardening.md)  
7. BHS tip state: [`BHS_STATUS.md`](../../BHS_STATUS.md)

---

*Document scope: admin UI paths, language selectors, and browser security for
EDC_TRANSLATION v1.2.0. Local green is not production green; do not force
`claimable_100`.*
