# CLI and API — EDC_TRANSLATION v1.2.0

**Product version:** `1.2.0`  
**Audience:** developers and operators using the local CLI and FastAPI surfaces  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` until strict `bhs-run` plus real operator packages and
manual review say otherwise

This page documents the **product CLI**, the **uvicorn HTTP API**, the checked-in
OpenAPI contract, auth headers, HTTP error codes, a minimal honest
`DocumentBundle` request, the in-process Python client, and the OpenAPI check
workflow. It does **not** authorize production BHS 100, multi-DGX readiness,
public registry publication, or live provider quality claims.

| Item | Value |
|---|---|
| Package | `edc_translation` |
| CLI entry | `edc-translation` → `edc_translation.cli:main` |
| Module form | `python -m edc_translation.cli` |
| API app | `edc_translation.api:app` |
| OpenAPI artifact | [`docs/api/openapi.json`](../api/openapi.json) (OpenAPI **3.1.0**, `info.version` **1.2.0**) |
| Client facade | `edc_translation.client.TranslationClient` (**in-process only**) |
| Contracts | Input `DocumentBundle v1` · Output `TranslationBundle v1` |
| Contract field guide | [`docs/agents/contracts.md`](../agents/contracts.md) |
| Schema helpers | `edc_translation.contracts` (`load_schema`, `validate_payload`) |

Related setup pages: [01-local-dev](01-local-dev.md), [04-oidc-auth](04-oidc-auth.md),
[06-validation](06-validation.md), [08-workers-and-queues](08-workers-and-queues.md),
[09-providers-and-engines](09-providers-and-engines.md).

**Contract-first boundary (memorize):**

```text
  DocumentBundle v1  ──►  EDC_TRANSLATION (CLI / API / client / MCP / worker)
  TranslationBundle v1 ◄──
  OCR internals: never import
```

Field-level schema rules, fixtures, and batch-sidecar notes live in
[`docs/agents/contracts.md`](../agents/contracts.md). Prefer the checked-in
fixtures under `tests/fixtures/edc_contracts/` over inventing bundle shapes.

---

## Honesty boundaries

| Claim | Status at v1.2.0 |
|---|---|
| Local CLI translate / submit with `deterministic_ci` or `passthrough` | Supported product wiring; **not** production quality evidence |
| Local API health + job path with `EDC_AUTH_MODE=disabled` | Supported for laptop/dev |
| Checked-in OpenAPI matches app routes/schemas | Enforced by `scripts/generate_openapi.py --check` (+ tests) |
| Interactive Swagger UI at `/docs` | **Disabled** on the running app (`docs_url=None`) |
| Live external provider quality | Opt-in only (`EDC_TRANSLATION_LIVE_SMOKE=1`, tiny inputs) |
| `claimable_100` / production BHS 100 | **False** without operator packages + strict `bhs-run` + manual review |
| Multi-DGX / corporate IdP approval | **Not** claimed by local CLI/API usage |
| `TranslationClient` as remote HTTP client | **No** — in-process service facade only |
| Machine `certified: true` without human review path | **Forbidden** — emission keeps `certified: false` |

OCR stays **contract-only**: consume `DocumentBundle v1`; emit
`TranslationBundle v1`. Do not import OCR package internals. PDF / DOCX / images /
audio are out of scope here; upstream produces DocumentBundle (see
[contracts.md](../agents/contracts.md) § boundary rules).

Authoritative tip state: [`BHS_STATUS.md`](../../BHS_STATUS.md).  
Release include/exclude: [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md).

---

## Prerequisites

From repo root with an editable install (see [01-local-dev](01-local-dev.md)):

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -c "from edc_translation.version import VERSION; print(VERSION)"
# expect: 1.2.0
```

Default local auth:

```bash
# unset or:
export EDC_AUTH_MODE=disabled
```

Keep live smoke off unless intentionally testing a real or local model endpoint:

```bash
# leave unset / 0
# export EDC_TRANSLATION_LIVE_SMOKE=1   # opt-in only; tiny text + token caps
```

Optional job / batch env knobs operators hit often:

| Variable | Role |
|---|---|
| `EDC_AUTH_MODE` | `disabled` \| `static` \| `standalone_jwt` \| `oidc` (`jwt_ldap` is retired → hard error) |
| `EDC_TRANSLATION_JOB_STORE_DIR` | Local JSON job persistence directory |
| `EDC_TRANSLATION_JOB_BACKEND` / Postgres DSN | Durable jobs / farm (see [08-workers-and-queues](08-workers-and-queues.md)) |
| `EDC_TRANSLATION_BATCH_ROOT` | Path jail for text-file batch when set; **required** under protected auth |
| `EDC_TRANSLATION_LIVE_SMOKE` | Opt-in live provider calls (`1`) |
| `EDC_TRANSLATION_BASE_URL` | Sidecar smoke against a running HTTP stack |

---

## CLI (`edc-translation`)

Implementation: [`edc_translation/cli.py`](../../edc_translation/cli.py).  
Console script: `edc-translation` (also `python -m edc_translation.cli`).

The CLI is an **in-process** operator surface over the shared service layer. It
does **not** require a running uvicorn process. Job commands use the configured
local job store (in-memory by default; optional file/Postgres backends via env).

### Help

```bash
edc-translation --help
python -m edc_translation.cli --help
python -m edc_translation.cli translate --help
```

### Main commands (verified against `cli.py`)

| Command | Purpose | Typical flags |
|---|---|---|
| `list-engines` | List provider engines | `--include-routing-diagnostics`, `--source`, `--target`, `--allow-nc-licensed` |
| `smoke-auto-route` | Exit 1 if auto-routing cannot select an engine | `--source`, `--target`, `--allow-nc-licensed` |
| `translate` | Sync translate a DocumentBundle JSON file | `bundle`, `--target` (required), `--provider` / `--engine`, `--out`, `--allow-nc-licensed` |
| `submit-bundle` | Submit DocumentBundle as a local job | `bundle`, `--target`, `--provider` / `--engine` |
| `job-status` | Job status from local job store | `job_id` |
| `get-bundle` | Completed `TranslationBundle` for a job | `job_id`, `--out` |
| `submit-text` | Submit raw text as a job | `text`, `--target`, `--source` (default `auto`), `--provider`, `--source-name` |
| `score-pair` | Score source vs translation text files | `--source`, `--target` file paths, optional language tags |
| `verify-model-bundle` | Validate a local model directory | `model_dir`, `--model-id`, `--tenant`, `--allow-unverified` |
| `evidence-bundle` | Evidence envelope for a job | `job_id` |
| `validate-custody` | Validate custody on a TranslationBundle file | `bundle` path |
| `tenant-policy` | Get/update tenant policy | `tenant_id`, optional `--set-json` |
| `glossaries` | List or upsert glossaries | optional `--upsert-json` |
| `instruction-sets` | List instruction sets | — |
| `model-status` | List validated model statuses | `--tenant` |
| `model-transition` | Approval lifecycle transition | `model_id`, `action`, `--expected-version`, `--reference`, `--reason` |
| `model-rollback` | Atomic rollback to prior approved model | active/rollback model ids + versions + reference/reason |
| `model-transitions` | Append-only transition ledger | optional `model_id`, `--tenant` |
| `review-job` | Record a review decision | `job_id`, `--decision`, `--reviewer`, `--notes` |
| `live-smoke` | **Opt-in** tiny live provider check | `--provider`, `--text`, `--max-tokens` (default 64) |
| `rank-local-models` | Rank local OpenAI-compatible models (tiny probes) | caps via `--max-models` / `--max-tokens` |
| `runtime-readiness` | GPU/runtime probe without loading models | `--provider` |
| `discover-env` | List env file names / variable **names** (no values) | `--root` |
| `recommend-profile` | Host hardware probe → modular profile knobs (ET-C1) | `--intent`, `--override-profile`, `--write-env`, `--no-nvidia-smi` |
| `list-profiles` | List modular hardware profiles (ET-C4) | — |
| `bhs-check` | BHS evidence prerequisites (no score inventing) | — |
| `bhs-run` | Lane-separated BHS rubric (does **not** auto-claim 100) | optional evidence artifact paths, `--out` |

Default `--provider` for translate/submit is **`passthrough`**. For deterministic
local smoke that changes text in a visible, schema-valid way, use
`deterministic_ci` as in the stand-up checklist.

`--engine` is an alias for `--provider` on translate / submit-bundle / submit-text.

### Everyday CLI examples

```bash
# Engines
python -m edc_translation.cli list-engines
python -m edc_translation.cli list-engines \
  --include-routing-diagnostics --source en --target fr

# Fail closed when no engine can auto-route the pair
python -m edc_translation.cli smoke-auto-route --source en --target fr

# Sync translate DocumentBundle → TranslationBundle JSON on stdout
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# Optional file output
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci \
  --out /tmp/translation-bundle.json

# Job path (local store) — capture job_id from JSON
python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
# prints: {"job": {"job_id": "...", "status": "succeeded"|"..." , ...}}
# then:
python -m edc_translation.cli job-status <job_id>
python -m edc_translation.cli get-bundle <job_id> --out /tmp/tb.json
python -m edc_translation.cli evidence-bundle <job_id>

# Raw text job (service builds a DocumentBundle internally)
python -m edc_translation.cli submit-text "Hello world." \
  --target fr --provider deterministic_ci --source en

# Custody check on a TranslationBundle file
python -m edc_translation.cli validate-custody /tmp/tb.json

# Hardware profile recommendation (laptop inventory; not multi-DGX proof)
python -m edc_translation.cli list-profiles
python -m edc_translation.cli recommend-profile --intent solo

# BHS status surface (expect claimable_100 false at T2 without packages)
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# nonzero exit while claimable_100 is false is correct and honest
```

### Live smoke (explicit gate only)

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
# plus provider base URL / keys per docs/live-provider-setup.md
python -m edc_translation.cli live-smoke \
  --provider local_openai_compat \
  --text "Translate this sentence." \
  --max-tokens 64
```

Without the env gate, live provider calls must fail closed. Live green is **not**
production BHS evidence by itself. See
[`docs/live-provider-setup.md`](../live-provider-setup.md).

### CLI exit behavior (operator notes)

| Situation | Typical exit |
|---|---|
| Sync `translate` success | `0` (JSON on stdout or `--out`) |
| Routing failure on `translate` | `1` + structured auto-route error on stderr |
| `submit-bundle` / `submit-text` job not `succeeded` | `1` (still prints job JSON) |
| `job-status` / `get-bundle` unknown id | `1` + message on stderr |
| `smoke-auto-route` no selected engine | `1` |
| `bhs-run` with `claimable_100: false` | **nonzero expected** at T2 without packages |

---

## HTTP API (uvicorn)

Implementation: [`edc_translation/api.py`](../../edc_translation/api.py).  
App object: `edc_translation.api:app` (FastAPI, `version` from
`edc_translation.version.VERSION` → **1.2.0**).

### Start locally

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

| Surface | URL |
|---|---|
| Base | `http://127.0.0.1:8080` |
| Health | `GET /health`, `GET /healthz` |
| Readiness | `GET /readyz` |
| Runtime summary | `GET /api/v1/translation/openapi-summary` (scope `models:read` when auth on) |

Compose local stack (when used) typically maps API to **`:18080`** — see
[02-docker-compose](02-docker-compose.md) and
[`docs/local-stack-runbook.md`](../local-stack-runbook.md).

With `EDC_AUTH_MODE=disabled` (default), no bearer token is required for API
routes. Health/readiness remain public when auth is enabled.

`/readyz` may return **503** when configured dependencies (Postgres queue/job
backend, Kafka bootstrap, etc.) fail closed, or when the readiness contract
expects a production-style provider runtime that is not configured. A fresh
deterministic laptop with defaults is usually ready; compose “prod-like”
profiles may fail closed on purpose.

### Interactive docs are off by design

The app is constructed with:

- `docs_url=None`
- `redoc_url=None`
- `openapi_url=None`

Requests to `/docs`, `/redoc`, and `/openapi.json` return **404**
(`{"detail":"Not found"}`). Use the checked-in OpenAPI artifact and the summary
route instead of browser Swagger.

---

## OpenAPI contract and check workflow

| Artifact | Role |
|---|---|
| [`docs/api/openapi.json`](../api/openapi.json) | **Canonical checked-in** OpenAPI 3.1.0 document for v1.2.0 |
| `scripts/generate_openapi.py` | Render via `edc_translation.api.app_json()` or `--check` drift |
| `GET /api/v1/translation/openapi-summary` | Runtime list of major endpoints + capability contracts |
| Full field contracts | [`docs/agents/contracts.md`](../agents/contracts.md) (bundles, not every OpenAPI schema) |

### Regenerate and verify

```bash
# Write the canonical artifact from the live FastAPI app model
python scripts/generate_openapi.py
# → prints: docs/api/openapi.json

# Fail closed when checked-in file drifted from app.openapi() / app_json()
python scripts/generate_openapi.py --check
# exit 0 = in sync; nonzero = run generate and commit the artifact

# Version stamp on the artifact
python -c "import json; print(json.load(open('docs/api/openapi.json'))['info']['version'])"
# expect: 1.2.0
```

### Operator workflow when editing routes or request models

1. Change handlers / Pydantic models in `edc_translation/api.py` (or shared
   models they import).
2. Run `python scripts/generate_openapi.py` and review the diff under
   `docs/api/openapi.json`.
3. Run `python scripts/generate_openapi.py --check` (must be green after regen).
4. Exercise the route with `curl` or pytest; do not rely on `/docs`.
5. If the change touches DocumentBundle / TranslationBundle shapes, update
   fixtures and read [contracts.md](../agents/contracts.md) — do **not** invent
   new `schema_version` strings.

There may also be a root-level `docs/openapi.json` snapshot in the tree; the
**release/check surface** for product OpenAPI is **`docs/api/openapi.json`**.
`scripts/generate_openapi.py` dual-writes and dual-checks that mirror when the
default output path is used so the two snapshots cannot silently diverge.

### Security schemes declared in OpenAPI

The generated schema declares:

- **`bearerAuth`** — HTTP bearer (API/session/OIDC access token when a protected
  auth mode is enabled, including `EDC_AUTH_MODE=oidc`). Local-only modes are
  rejected outside local/dev/test.
- **`sessionCookie`** — cookie `edc_session` for browser session channel

Public operations (`/health`, `/healthz`, `/readyz`, `/admin/login`, and session
bootstrap `POST`/`DELETE`) are marked with empty `security: []`. Other
operations list bearer or session cookie. **Middleware still owns the real
enforcement boundary** (`edc_translation/auth_middleware.py`); OpenAPI security
is documentation, not a second auth stack.

---

## Key routes

Scopes below apply when auth is **not** `disabled`. In disabled mode the local
principal receives the union of role scopes for development convenience.

Full path inventory: [`docs/api/openapi.json`](../api/openapi.json) and
`GET /api/v1/translation/openapi-summary`.

### Health and readiness

| Method | Path | Auth | Notes |
|---|---|---|---|
| `GET` | `/health` | Public | `{"status":"healthy","service":"edc_translation"}` |
| `GET` | `/healthz` | Public | Same as `/health` |
| `GET` | `/readyz` | Public | Aggregate readiness; **503** when unavailable |

### Engines, languages, hardware, routing

| Method | Path | Scope | Notes |
|---|---|---|---|
| `GET` | `/api/v1/translation/engines` | `models:read` | Query: `include_routing_diagnostics`, `source_language`, `target_language` |
| `GET` | `/api/v1/translation/languages` | `models:read` | Language catalog |
| `GET` | `/api/v1/translation/hardware-profiles` | `models:read` | Modular profile list (CLI: `list-profiles`) |
| `GET` | `/api/v1/translation/hardware-profiles/recommend` | `models:read` | Host/injected inventory recommendation (CLI: `recommend-profile`) |
| `GET` | `/api/v1/translation/scale-policy` | `models:read` | Multi-machine scale defaults (**not** multi-DGX proof) |
| `GET` | `/api/v1/translation/routing/diagnostics` | `models:read` | Auto-route diagnostics |
| `GET` | `/api/v1/translation/readiness/auto-route` | `models:read` | **503** if no engine can be selected |

### Translate and jobs

| Method | Path | Scope | Notes |
|---|---|---|---|
| `POST` | `/api/v1/translation/bundles` | `translation:submit` | Sync translate; body `TranslateBundleRequest` → `{"translation_bundle": ...}` |
| `POST` | `/api/v1/translation/jobs` | `translation:submit` | **202** async DocumentBundle job |
| `POST` | `/api/v1/translation/jobs/text` | `translation:submit` | **202** raw text job (`TranslateTextRequest`) |
| `GET` | `/api/v1/translation/jobs` | `translation:read` | List jobs for principal tenant |
| `GET` | `/api/v1/translation/jobs/{job_id}` | `translation:read` | Job status; **404** structured if missing |
| `GET` | `/api/v1/translation/jobs/{job_id}/bundle` | `translation:read` | Completed TranslationBundle |
| `GET` | `/api/v1/translation/jobs/{job_id}/evidence` | `evidence:read` | Evidence envelope |
| `GET` | `/api/v1/translation/jobs/{job_id}/consumption` | (ops) | Job consumption surface |
| `GET` | `/api/v1/translation/jobs/{job_id}/hang` | (ops) | Hang diagnostics |
| `POST` | `/api/v1/translation/jobs/{job_id}/priority` | (ops) | Priority adjustment |
| `POST` | `/api/v1/translation/jobs/{job_id}/resume` | (ops) | Resume path |
| `POST` | `/api/v1/translation/jobs/{job_id}/correct` | (ops) | Correction path |
| `GET` | `/api/v1/translation/jobs/{job_id}/certification` | review/read | Certification state (machine keeps uncertified until review) |
| `POST` | `/api/v1/translation/jobs/{job_id}/reviews` | `reviews:write` | Record review decision |

### Text-file batch (local capability)

Under `/api/v1/translation/files/batch`. Process-local TextFileBatch is a
**local/dev/test** capability; non-local deployments may return **503**.

| Method | Path | Scope | Notes |
|---|---|---|---|
| `POST` | `/api/v1/translation/files/batch` | `translation:submit` | **202** batch job (`TextFileBatchRequest`) |
| `GET` | `/api/v1/translation/files/batch` | `translation:read` | List batch jobs |
| `GET` | `/api/v1/translation/files/batch/{job_id}` | `translation:read` | Batch status |
| `GET` | `/api/v1/translation/files/batch/{job_id}/logs` | `translation:read` | Structured logs (`offset` query) |
| `GET` | `/api/v1/translation/files/batch/{job_id}/logs/text` | `translation:read` | Plain-text log |
| `POST` | `/api/v1/translation/files/batch/{job_id}/logs/save` | `translation:read` | Persist log (path confined) |
| `GET` | `/api/v1/translation/files/batch/{job_id}/outputs` | `translation:read` | Output inventory |

`write_translation_bundles` (default **true**) writes per-file
`TranslationBundle v1` JSON sidecars; `false` still writes text outputs, logs,
and manifest data when configured. See
[contracts.md](../agents/contracts.md) and AGENTS batch notes.

When `EDC_TRANSLATION_BATCH_ROOT` is set, or when auth is protected, source and
output paths must resolve **inside** that root (**400** otherwise). Protected
auth without `EDC_TRANSLATION_BATCH_ROOT` fails closed on batch path fields.

### Governance, quality, models, honesty surfaces

| Method | Path | Scope (typical) | Notes |
|---|---|---|---|
| `POST` | `/api/v1/translation/score-pair` | translate/read family | Quality score helper |
| `POST` | `/api/v1/translation/custody/validate` | evidence family | Validate TranslationBundle custody |
| `GET`/`PUT` | `/api/v1/translation/tenant-policy/{tenant_id}` | `tenant:policy:*` | Policy get/update |
| `GET`/`POST` | `/api/v1/translation/glossaries` | policy/submit family | List / upsert |
| `GET`/`DELETE` | `/api/v1/translation/glossaries/{glossary_id}` | policy family | Get / delete (**204**) |
| `POST` | `.../glossaries/{id}/approve` · `/revoke` | policy write | Approval CAS optional body |
| `GET`/`POST` | `/api/v1/translation/instruction-sets` | policy family | List / create |
| `GET`/`POST` | `/api/v1/translation/models` · `.../validate` | `models:*` | Model list / validate |
| `POST` | `/api/v1/translation/models/{model_id}/lifecycle` | `models:write` | Lifecycle transition |
| `POST` | `/api/v1/translation/models/lifecycle/rollback` | `models:write` | Rollback |
| `GET` | `/api/v1/translation/models/{model_id}/lifecycle/transitions` | `models:read` | Transition ledger |
| `POST` | `/api/v1/translation/live-smoke` | submit family | Opt-in live smoke (env gate) |
| `GET` | `/api/v1/translation/local-model-ranking` | models family | Tiny local ranking probes |
| `GET` | `/api/v1/translation/env-discovery` | models family | Env **names** only |
| `GET` | `/api/v1/translation/bhs/evidence-status` | evidence family | BHS prerequisite surface (no score inventing) |
| `GET` | `/api/v1/translation/reviews` | review family | Review listing |
| `POST`/`GET`/`DELETE` | `/api/v1/translation/session` | bootstrap/public mix | Browser session channel |
| `GET` | `/api/v1/translation/admin` | `audit:read` | Admin HTML (not production proof) |
| `GET` | `/admin/login` | Public | Browser login HTML |
| `GET` | `/api/v1/translation/openapi-summary` | `models:read` | Major endpoint list |

### curl examples (auth disabled)

```bash
BASE=http://127.0.0.1:8080

# Health / readiness
curl -sS "$BASE/health"
curl -sS "$BASE/readyz"

# Engines + languages
curl -sS "$BASE/api/v1/translation/engines"
curl -sS "$BASE/api/v1/translation/languages"
curl -sS "$BASE/api/v1/translation/engines?include_routing_diagnostics=true&source_language=en&target_language=fr"

# Hardware recommend (solo intent — laptop inventory only)
curl -sS "$BASE/api/v1/translation/hardware-profiles/recommend?intent=solo"

# Runtime openapi-summary
curl -sS "$BASE/api/v1/translation/openapi-summary"

# Sync translate (DocumentBundle body — build /tmp/translate-request.json below)
curl -sS -X POST "$BASE/api/v1/translation/bundles" \
  -H 'Content-Type: application/json' \
  -d @/tmp/translate-request.json

# Async DocumentBundle job + poll
curl -sS -X POST "$BASE/api/v1/translation/jobs" \
  -H 'Content-Type: application/json' \
  -d @/tmp/translate-request.json
# → {"job":{"job_id":"...","status":"..."}}
JOB_ID=<job_id>
curl -sS "$BASE/api/v1/translation/jobs/$JOB_ID"
curl -sS "$BASE/api/v1/translation/jobs/$JOB_ID/bundle"
curl -sS "$BASE/api/v1/translation/jobs/$JOB_ID/evidence"

# Async raw text job
curl -sS -X POST "$BASE/api/v1/translation/jobs/text" \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Hello world.",
    "source_language": "en",
    "target_language": "fr",
    "provider_id": "deterministic_ci",
    "tenant_id": "standalone"
  }'

# Score pair
curl -sS -X POST "$BASE/api/v1/translation/score-pair" \
  -H 'Content-Type: application/json' \
  -d '{
    "source_text": "Hello world.",
    "translated_text": "[deterministic_ci] Hello world.",
    "source_language": "en",
    "target_language": "fr"
  }'
```

Preferred provider for local wiring checks: **`deterministic_ci`**. API default
`provider_id` is **`passthrough`** (identity-style pass) — fine for shape tests,
less useful as a “something changed” smoke.

---

## Auth headers

Mode is selected by `EDC_AUTH_MODE` (`disabled` | `static` | `standalone_jwt` |
`oidc`). Middleware: [`edc_translation/auth_middleware.py`](../../edc_translation/auth_middleware.py).
Production-class external identity mode is **`oidc` only** — see
[04-oidc-auth](04-oidc-auth.md).

`jwt_ldap` is **retired**. Setting it returns a hard error (HTTP **500** on the
API path) and must not be re-enabled.

### Public paths (no credential)

- `/health`, `/healthz`, `/readyz`
- `/admin/login`
- Session bootstrap: `POST` / `DELETE` `/api/v1/translation/session` (route-level credential handling; not middleware principal resolve)

### Disabled mode (local default)

| Header | Effect |
|---|---|
| *(none)* | Principal `local-dev-disabled-auth` with **union of all `ROLE_SCOPES`** |
| `X-EDC-Tenant-ID` | Optional tenant override for multi-tenant **simulation** only (default tenant `standalone`) |

### Protected modes (`static`, `standalone_jwt`, `oidc`)

| Header / channel | Purpose |
|---|---|
| `Authorization: Bearer <token>` | Required on protected routes (single Bearer credential; malformed → **401**) |
| `X-EDC-Tenant-ID` | Optional; must match principal tenant or request is **403** |
| Cookie `edc_session` | Browser session channel (with CSRF/origin checks for unsafe cookie use) |
| `X-EDC-CSRF-Token` | Required for unsafe browser cookie-channel requests (not for pure bearer API clients) |

Examples when auth is enabled:

```bash
# Static / standalone JWT / OIDC access token
curl -sS http://127.0.0.1:8080/api/v1/translation/engines \
  -H "Authorization: Bearer ${TOKEN}"

# Optional tenant binding check (must match token tenant)
curl -sS http://127.0.0.1:8080/api/v1/translation/jobs \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "X-EDC-Tenant-ID: standalone"

# Missing bearer on protected mode → 401
curl -sS -o /tmp/auth-fail.json -w '%{http_code}\n' \
  http://127.0.0.1:8080/api/v1/translation/engines
# expect: 401 and {"detail":"Authentication required"}
```

### Scopes (role map)

From `ROLE_SCOPES` in `edc_translation/auth.py` (abbreviated):

| Role | Example scopes |
|---|---|
| `viewer` | `translation:read`, `evidence:read`, `models:read` |
| `translator` | above + `translation:submit` |
| `reviewer` | `translation:read`, `reviews:write`, `evidence:read`, `models:read` |
| `tenant_admin` | submit/read + `tenant:policy:*`, `tokens:write`, `audit:read`, … |
| `model_admin` | `models:read`, `models:write`, `audit:read` |

Route guards call `require_route_scope` (for example `translation:submit` on job
submit, `models:read` on engines/hardware). Missing scope → **403**.

Special case: request body `allow_nc_licensed: true` requires
`tenant:policy:write` (and a durable audit write); otherwise **403** / **503** if
audit cannot be recorded.

OIDC fail-closed requirements (issuer, audience, JWKS) are documented in
[04-oidc-auth](04-oidc-auth.md). Enabling OIDC on a laptop is **not** corporate
tenant approval and does **not** set `claimable_100`.

---

## HTTP status codes and error shapes

FastAPI returns `{"detail": ...}` for most failures. `detail` may be a string,
a structured object, or a validation list (422). Job-not-found and auto-route
paths use the shared structured error helpers in
[`edc_translation/errors.py`](../../edc_translation/errors.py).

### Structured error object (J9 baseline)

When present as an object (sometimes nested under `error`):

```json
{
  "code": "translation_job_not_found",
  "message": "translation job not found",
  "retryable": false,
  "correlation_id": "...",
  "job_id": "...",
  "suggested_action": "Verify job_id and tenant scope, then resubmit if needed"
}
```

Optional fields: `work_id`, `details`, and for routing failures
`routing_diagnostics` under a nested `error` object.

Auto-route unavailable code constant: `auto_route_unavailable`.

### Status map (common product paths)

| HTTP | When (examples) |
|---|---|
| **200** | Health, sync translate, GETs that succeed |
| **202** | Async job create (`/jobs`, `/jobs/text`, `/files/batch`) |
| **204** | Glossary delete |
| **400** | Bad path/job id, batch path outside root, some policy/validation ValueErrors (`not approved` …) |
| **401** | Missing/invalid/malformed bearer; browser session auth failures |
| **403** | Wrong tenant header, missing scope, NC override without policy-write |
| **404** | Unknown job / batch job / glossary; also `/docs` and runtime `/openapi.json` (docs disabled) |
| **409** | Idempotency conflict **when the active submit adapter enforces caller keys** (see note below); routing error on some translate paths; model/glossary CAS conflicts; incomplete job bundle |
| **422** | Pydantic request validation (missing required fields, wrong types) |
| **503** | Readiness failure, auto-route unavailable, text-file batch unavailable outside local, auth/JWKS/policy deployment misconfig, NC override audit write failure |

Examples:

```bash
# 404 job — structured detail
curl -sS http://127.0.0.1:8080/api/v1/translation/jobs/does-not-exist
# detail includes code translation_job_not_found

# 422 validation (empty target_language)
curl -sS -X POST http://127.0.0.1:8080/api/v1/translation/jobs/text \
  -H 'Content-Type: application/json' \
  -d '{"text":"hi","target_language":"","provider_id":"deterministic_ci"}'

# 503 auto-route readiness when no engine can be selected for the pair
curl -sS 'http://127.0.0.1:8080/api/v1/translation/readiness/auto-route?source_language=xx&target_language=yy'
```

### Caller `idempotency_key` and HTTP 409 (backend-qualified)

Job create bodies may include optional `idempotency_key`. The API maps
`IdempotencyConflictError` to **409** with:

```json
{"detail": {"code": "idempotency_key_conflict", "message": "idempotency key is already bound to a different request"}}
```

That **409 path is not universal**. Enforcement depends on the active work-queue
adapter (`EDC_TRANSLATION_QUEUE_BACKEND` / outbox wiring):

| Active submit adapter | Caller-key behavior |
|---|---|
| **Local default** (`LocalSynchronousWorkQueue`) | Process-local only: tenant-scoped in-memory map returns the same `job_id` for compatible retries (no re-execute). Conflicting payload → **409**. **Not** durable across process restart, multi-worker, or multi-host. |
| **Kafka + transactional outbox** (`PostgresTransactionalOutboxSubmitQueue`) | Durable tenant-scoped job-id digest + payload compare; compatible retry returns existing job; conflict → **409**. |
| **Plain Postgres submit queue** (`PostgresSubmitWorkQueue`, `QUEUE_BACKEND=postgres` without outbox) | Durable tenant-scoped job-id digest (`trjob_idem_{sha256}`) + work-queue payload compare; compatible retry returns existing job without re-enqueue; conflict → **409**. Same identity helper as outbox. |

Raw caller keys are never persisted in job/queue metadata
(`CALLER_IDEMPOTENCY_METADATA_KEY` is stripped). See also
[`docs/architecture/data-flow.md`](../architecture/data-flow.md) and
[08-workers-and-queues](08-workers-and-queues.md).

---

## Sample DocumentBundle request (minimal honest example)

Bundle field rules, required keys, and custody notes:
[`docs/agents/contracts.md`](../agents/contracts.md).  
Validation helpers: `edc_translation.contracts.validate_payload`.  
Fixtures: `tests/fixtures/edc_contracts/`.

### Request body shape (`TranslateBundleRequest`)

```json
{
  "document_bundle": { },
  "target_language": "fr",
  "provider_id": "deterministic_ci",
  "tenant_id": "standalone",
  "allow_nc_licensed": false,
  "certified": false,
  "glossary_ids": [],
  "instruction_set_id": null,
  "idempotency_key": null
}
```

| Field | Notes |
|---|---|
| `document_bundle` | Full `DocumentBundle v1` object (validated against schema) |
| `target_language` | Required non-empty BCP-47-ish tag (e.g. `fr`) |
| `provider_id` | Default in code is `passthrough`; use `deterministic_ci` for local smoke |
| `tenant_id` | Default `standalone`; under protected auth bound to principal (not free-form cross-tenant) |
| `certified` | Machine emission keeps certification false without human review path |
| `glossary_ids` / `instruction_set_id` | Optional governance attachments |
| `idempotency_key` | Optional on job routes for safe retries. **HTTP 409** on conflicting reuse when the active submit adapter enforces keys (local process-local map; plain Postgres submit durable digest; Kafka/outbox durable digest). Local is process-local only — see § Caller `idempotency_key` and HTTP 409 |
| `allow_nc_licensed` | Requires `tenant:policy:write` when true |

### Raw text job body (`TranslateTextRequest`)

```json
{
  "text": "Hello world.",
  "source_language": "en",
  "target_language": "fr",
  "source_name": "raw-text.txt",
  "provider_id": "deterministic_ci",
  "tenant_id": "standalone"
}
```

The service normalizes text into a DocumentBundle internally — callers still
must not invent parallel schema versions. See
[contracts.md](../agents/contracts.md) § boundary rules.

### Text-file batch body (`TextFileBatchRequest`) highlights

```json
{
  "source_path": "/path/inside/batch/root/in",
  "output_dir": "/path/inside/batch/root/out",
  "target_language": "fr",
  "source_language": "auto",
  "provider_id": "deterministic_ci",
  "recursive": true,
  "file_extensions": [".txt"],
  "write_translation_bundles": true,
  "write_manifest": true,
  "continue_on_error": true
}
```

### Minimal valid `document_bundle`

Prefer the checked-in fixture for real runs:

[`tests/fixtures/edc_contracts/document-bundle-v1.valid.json`](../../tests/fixtures/edc_contracts/document-bundle-v1.valid.json)

Schemas (checkout must match packaged resources; enforced by tests):

- `schemas/document-bundle-v1.schema.json`
- `edc_translation/schemas/document-bundle-v1.schema.json`
- same pair for `translation-bundle-v1`

Illustrative minimal object (structure only; use the fixture for CI-grade
hashes and full fields — details in
[contracts.md](../agents/contracts.md)):

```json
{
  "schema_version": "document-bundle-v1",
  "document_id": "doc-local-001",
  "source_file_name": "hello.txt",
  "source_file_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "source_ocr_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "pages": [
    {
      "page_number": 1,
      "text": "Hello world.",
      "span_ids": ["p1-s1"]
    }
  ],
  "spans": [
    {
      "span_id": "p1-s1",
      "page_number": 1,
      "text": "Hello world.",
      "bbox": [10.0, 20.0, 150.0, 40.0],
      "bboxes": [[10.0, 20.0, 150.0, 40.0]],
      "language": "en",
      "confidence": 0.99
    }
  ],
  "language_metadata": {
    "primary_language": "en",
    "detected_languages": ["en"],
    "source": "operator-example"
  },
  "ocr_engine_metadata": {
    "engine_id": "external.ocr.example",
    "engine_version": "n/a"
  },
  "custody_chain_head": "custody-head-local-001",
  "artifact_manifest": {
    "artifacts": [
      {
        "artifact_id": "source_file",
        "artifact_type": "source_file",
        "path": "hello.txt",
        "sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
      },
      {
        "artifact_id": "ocr_text",
        "artifact_type": "ocr_text",
        "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        "mime_type": "text/plain"
      }
    ]
  }
}
```

### Build a POST body from the fixture

```bash
python - <<'PY'
import json
from pathlib import Path
bundle = json.loads(
    Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text()
)
req = {
    "document_bundle": bundle,
    "target_language": "fr",
    "provider_id": "deterministic_ci",
    "tenant_id": "standalone",
}
Path("/tmp/translate-request.json").write_text(json.dumps(req), encoding="utf-8")
print("wrote /tmp/translate-request.json")
PY

curl -sS -X POST http://127.0.0.1:8080/api/v1/translation/bundles \
  -H 'Content-Type: application/json' \
  -d @/tmp/translate-request.json | head -c 500
echo
```

Successful sync response shape:

```json
{
  "translation_bundle": {
    "schema_version": "translation-bundle-v1",
    "...": "..."
  }
}
```

Async job create response shape (**202**):

```json
{
  "job": {
    "job_id": "...",
    "status": "succeeded"
  }
}
```

Exact job fields depend on backend and status; poll `GET .../jobs/{job_id}`
until complete, then fetch `.../bundle`. Deterministic providers prove **wiring
and schema**, not production translation quality. Full TranslationBundle field
rules: [contracts.md](../agents/contracts.md).

---

## Python client facade

Module: [`edc_translation/client.py`](../../edc_translation/client.py).

`TranslationClient` is an **in-process** facade over the same service layer as
the CLI. It is **not** an HTTP REST client (no base URL / bearer wiring). Use it
from scripts, notebooks, or tests that already import the package.

There is **no** `client.translate(...)` sync helper — sync DocumentBundle
translation is CLI `translate` or HTTP `POST /bundles`. The client job path is
`submit_bundle` / `submit_text` (+ status/bundle getters).

```python
from edc_translation.client import TranslationClient
import json
from pathlib import Path

client = TranslationClient()

engines = client.list_engines()
languages = client.list_languages()

document_bundle = json.loads(
    Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text()
)
job = client.submit_bundle(
    document_bundle,
    target_language="fr",
    provider_id="deterministic_ci",
)
status = client.get_job_status(job["job_id"])
if status.get("status") == "succeeded":
    tb = client.get_bundle(job["job_id"])
    evidence = client.get_evidence_bundle(job["job_id"])
    client.validate_custody(tb)

# Text and optional text-file batch (batch default provider is deterministic_ci)
text_job = client.submit_text(
    "Hello world.",
    target_language="fr",
    source_language="en",
    provider_id="deterministic_ci",
)

# batch_job = client.submit_text_file_batch(
#     source_path="/tmp/batch/in",
#     output_dir="/tmp/batch/out",
#     target_language="fr",
# )
# client.get_text_file_batch_status(batch_job["job_id"])
# client.get_text_file_batch_outputs(batch_job["job_id"])

# Diagnostics / honesty surfaces (local)
client.bhs_evidence_status()
client.bhs_rubric_status()
# client.live_smoke(...)  # only with EDC_TRANSLATION_LIVE_SMOKE=1
```

### Method map (verified against `client.py`)

| Method | Role |
|---|---|
| `list_engines(**kwargs)` | Provider engine list |
| `list_languages()` | Language catalog payload |
| `submit_bundle(document_bundle, *, target_language, provider_id=..., **kwargs)` | Async DocumentBundle job |
| `submit_text(text, *, target_language, source_language="auto", provider_id=..., **kwargs)` | Async text job |
| `submit_text_file_batch(*, source_path, output_dir, target_language, ...)` | Local text-file batch job (default provider `deterministic_ci`) |
| `list_text_file_batches()` | List batch jobs |
| `get_text_file_batch_status` / `_logs` / `_log_text` / `_outputs` | Batch observability |
| `save_text_file_batch_log` | Persist batch log |
| `get_job_status` / `get_bundle` | Translation job status / TranslationBundle |
| `score_pair` | Source vs translation score |
| `validate_model_bundle` | Local model directory validation |
| `get_evidence_bundle` | Job evidence envelope |
| `validate_custody` | TranslationBundle custody check |
| `live_smoke` | Opt-in live provider smoke |
| `rank_local_models` | Tiny local model ranking |
| `discover_env` | Env name discovery (no secret values) |
| `bhs_evidence_status` / `bhs_rubric_status` / `bhs_evidence_manifest` | Honesty surfaces |

For **remote** HTTP consumption against a running API, use plain `httpx`/`curl`
with the routes above (and bearer headers when auth is enabled), or the sidecar
smoke helpers:

- `edc_translation/sidecar_smoke.py`
- `scripts/sidecar_edcommander_smoke.py`

Those hit `/api/v1/translation/jobs/text` (and related) over HTTP and are
contract consumers, not OCR internals. Extension patterns:
[`docs/agents/extension-sidecar-guide.md`](../agents/extension-sidecar-guide.md).

---

## Quick product path checklist

```bash
# 1) Install + version
python -c "from edc_translation.version import VERSION; assert VERSION == '1.2.0'"

# 2) CLI engines + deterministic translate
python -m edc_translation.cli list-engines
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# 3) API
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
# other terminal:
curl -sS http://127.0.0.1:8080/health
curl -sS http://127.0.0.1:8080/api/v1/translation/engines
curl -sS http://127.0.0.1:8080/api/v1/translation/openapi-summary

# 4) OpenAPI artifact present, versioned, and in sync
python -c "import json; print(json.load(open('docs/api/openapi.json'))['info']['version'])"
# expect: 1.2.0
python scripts/generate_openapi.py --check

# 5) Optional smoke script
python scripts/smoke_pipeline.py
```

---

## What this page refuses to claim

- Production readiness or `claimable_100: true` from local CLI/API green
- Live provider quality without keys and `EDC_TRANSLATION_LIVE_SMOKE=1`
- Multi-DGX or multi-node production cluster proof from `recommend-profile` /
  scale-policy routes
- Interactive public OpenAPI browser UI on the running service
- That `TranslationClient` is a network client
- That OpenAPI `security` alone enforces auth (middleware does)
- OCR extraction inside this repo
- Invented DocumentBundle / TranslationBundle `schema_version` values

Authoritative claimability tip: [`BHS_STATUS.md`](../../BHS_STATUS.md).  
Release include/exclude: [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md).  
Agent hard rules: [`AGENTS.md`](../../AGENTS.md) · [`CLAUDE.md`](../../CLAUDE.md).

---

## See also

| Doc | When |
|---|---|
| [01-local-dev.md](01-local-dev.md) | Venv, install, day-one API start |
| [02-docker-compose.md](02-docker-compose.md) | Compose ports and auth-disabled stacks |
| [04-oidc-auth.md](04-oidc-auth.md) | Bearer JWKS / OIDC mode |
| [06-validation.md](06-validation.md) | Smoke, FPV, BHS honesty gates |
| [08-workers-and-queues.md](08-workers-and-queues.md) | Workers, job backends, queues |
| [09-providers-and-engines.md](09-providers-and-engines.md) | Provider matrix and engines |
| [docs/api/openapi.json](../api/openapi.json) | Full route/schema contract |
| [docs/agents/contracts.md](../agents/contracts.md) | DocumentBundle / TranslationBundle fields, batch sidecars, OCR boundary |
| [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md) | HTTP consumers / sidecars |
| [docs/agents/tooling-map.md](../agents/tooling-map.md) | CLI/scripts map |
| [docs/live-provider-setup.md](../live-provider-setup.md) | Opt-in live providers |
| [docs/v1-input-output-capability-inventory.md](../v1-input-output-capability-inventory.md) | Surface inventory |
| [BHS_STATUS.md](../../BHS_STATUS.md) | Claimability tip state |
