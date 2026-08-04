# Local development — EDC_TRANSLATION v1.2.0

**Audience:** app engineers, platform operators, and AI agents standing up a
**workstation** for package install, deterministic product smoke, focused
pytest, and an optional local FastAPI process.  
**Product version:** `1.2.0`  
**Honesty tier:** **T2 laptop-max**  
**`claimable_100`:** **`false`** (strict `bhs-run`; no production /
approved_staging packages from local green alone)

This guide is **step 1** of the stand-up map in
[`00-overview.md`](00-overview.md). It is **local application development
only**. Passing local tests does **not** raise production/live BHS and does
**not** make `claimable_100` true.

| Item | Value |
|---|---|
| Python package | `edc_translation` |
| Install / distribution name | `edc-translation` |
| Supported Python | **3.11 – 3.14** (`requires-python = ">=3.11,<3.15"`) |
| Prefer for day-to-day | **3.11** or **3.12** |
| Primary surfaces | package `edc_translation/`, CLI (`edc-translation` / `python -m edc_translation.cli`), scripts under `scripts/`, tests under `tests/` |
| Input contract | `DocumentBundle v1` |
| Output contract | `TranslationBundle v1` |
| OCR boundary | **Contract-only** — do not import OCR package internals |

**Related guides (read after or alongside this page)**

| Need | Document |
|---|---|
| Full agent stand-up phases + return packet | [`docs/agents/standup-checklist.md`](../agents/standup-checklist.md) |
| CLI / HTTP API surface detail | [`07-cli-and-api.md`](07-cli-and-api.md) |
| Validation tiers (P0–P3), FPV, BHS | [`06-validation.md`](06-validation.md) |
| Multi-service Docker stack | [`02-docker-compose.md`](02-docker-compose.md) |
| Symptom tables | [`docs/help/troubleshooting.md`](../help/troubleshooting.md) |
| Agent hard rules | [`AGENTS.md`](../../AGENTS.md) · [`CLAUDE.md`](../../CLAUDE.md) |
| BHS tip state | [`BHS_STATUS.md`](../../BHS_STATUS.md) |
| Release identity | [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) |

Canonical version sources:

- `pyproject.toml` → `[project].version = "1.2.0"`
- `edc_translation/version.py` → `VERSION = "1.2.0"`

---

## Table of contents

1. [Honesty boundaries](#honesty-boundaries)
2. [Prerequisites](#prerequisites)
3. [Python version matrix (3.11–3.14)](#python-version-matrix-311314)
4. [Quickstart — clone, venv, editable install](#quickstart--clone-venv-editable-install)
5. [Verify version is 1.2.0](#verify-version-is-120)
6. [Minimum product smoke (SUCCESS_LOCAL path)](#minimum-product-smoke-success_local-path)
7. [Day-one CLI commands](#day-one-cli-commands)
8. [Local API (uvicorn)](#local-api-uvicorn)
9. [Tests: full suite, slices, single node](#tests-full-suite-slices-single-node)
10. [Lint and typecheck (ruff / mypy)](#lint-and-typecheck-ruff--mypy)
11. [Environment variables (read early)](#environment-variables-read-early)
12. [Optional extras](#optional-extras)
13. [IDE tips](#ide-tips)
14. [Repo map](#repo-map)
15. [Troubleshooting](#troubleshooting)
16. [Honesty / BHS closeout](#honesty--bhs-closeout)
17. [Where to go next](#where-to-go-next)

---

## Honesty boundaries

Treat every item as fail-closed for claims. Local green is **wiring /
implementation** evidence only.

| Claim | Local workstation status |
|---|---|
| Editable install + pytest + deterministic smoke | **Supported** product path |
| `claimable_100: true` / production BHS 100 | **`false`** without operator packages + strict `bhs-run` + manual review |
| Multi-DGX / multi-node production cluster | **Not claimed** from laptop or Docker farm |
| Corporate IdP tenant approval | **Not claimed** from local/lab JWKS |
| Live provider quality | Only behind `EDC_TRANSLATION_LIVE_SMOKE=1` with keys and tiny inputs |
| Mock LLM / `deterministic_ci` / passthrough as production quality | **Wiring only** — not certified translation quality |
| OCR internals in this repo | **Forbidden** — consume `DocumentBundle v1`, emit `TranslationBundle v1` |

Rules of thumb for operators and agents:

- Treat completion claims as false until **runtime evidence** (exit codes,
  HTTP status, artifact paths) backs them.
- Keep skips explicit: `SKIPPED_GATES: <gate-id>: <reason>`.
- Do not invent `production` / `approved_staging` packages or force
  `claimable_100=true`.
- Brutal Honesty Kit **v3.7.1** (compat path `v3.5`):  
  [`docs/conventions/brutal-honesty-rulebook.md`](../conventions/brutal-honesty-rulebook.md).

Full agent handoff template:
[`docs/agents/standup-checklist.md`](../agents/standup-checklist.md) and
[`docs/agents/evidence-emission.md`](../agents/evidence-emission.md).

---

## Prerequisites

Run from a writable clone of this repository. Disk: ~1–2 GiB for a venv and
base tests; plan **≥5 GiB free** if you will also build Docker images later.

| Tool | Requirement | Required for this page? | Notes |
|---|---|---|---|
| **Python** | **3.11–3.14** | **Yes** | Prefer **3.11** or **3.12**. See [matrix](#python-version-matrix-311314). |
| **pip** | Bundled with Python | **Yes** | Always upgrade **inside** the venv after create. |
| **git** | Any recent release | **Yes** (clone / branch) | Already-on-clone agents still record `git rev-parse HEAD`. |
| **curl** or equivalent | Optional | Health probes | PowerShell: `Invoke-RestMethod` / `Invoke-WebRequest`. |
| **Docker** | Engine or Desktop | **No** | Needed only for [`02-docker-compose.md`](02-docker-compose.md). |
| **Helm** | Recent 3.x | **No** | Chart lint/template later (`helm/edc-translation`). |
| **Playwright Chromium** | Browser binary | **No** | Python package is in `[dev]`; binary only for admin/browser tests. |

### Agent / operator preflight (copy-paste)

Linux / macOS / WSL2:

```bash
python3 --version    # need >=3.11,<3.15 (prefer 3.11 or 3.12)
git --version
command -v docker >/dev/null && docker compose version || true
command -v helm >/dev/null && helm version --short || true
```

Windows PowerShell:

```powershell
py -3.11 --version   # or py -3.12 / py -3.13 / py -3.14
git --version
docker compose version  # optional until compose
helm version 2>$null    # optional
```

**Gate:** Python reports `3.11`–`3.14`. If not:
`SKIPPED_GATES: python_interpreter: unsupported_or_missing` and stop required
local path until fixed. See [`docs/help/troubleshooting.md`](../help/troubleshooting.md).

---

## Python version matrix (3.11–3.14)

`pyproject.toml` declares:

```text
requires-python = ">=3.11,<3.15"
```

Classifiers list **3.11, 3.12, 3.13, and 3.14**. Treat those minors as first-class
targets for import and pytest, not experimental forks.

| Version | Role on a laptop | Create venv (Linux/macOS) | Create venv (Windows) |
|---|---|---|---|
| **3.11** | Recommended default; widest wheel / CI familiarity | `python3.11 -m venv .venv` | `py -3.11 -m venv .venv` |
| **3.12** | Excellent everyday alternative | `python3.12 -m venv .venv` | `py -3.12 -m venv .venv` |
| **3.13** | Supported; re-run editable install after upgrades | `python3.13 -m venv .venv` | `py -3.13 -m venv .venv` |
| **3.14** | Supported per packaging metadata; optional extras (CT2, binary deps) may lag on wheels | `python3.14 -m venv .venv` | `py -3.14 -m venv .venv` |
| **&lt; 3.11** | **Unsupported** — install fails | — | — |
| **≥ 3.15** | **Unsupported** until `requires-python` changes | — | — |

Tips:

- One venv per Python version if you multi-version test (for example
  `.venv311`, `.venv312`).
- Always recreate the venv when switching major.minor; do not reuse a 3.11
  venv with a 3.12 binary.
- Optional extras (`ct2`, `postgres`, `kafka`) depend on third-party wheels.
  If a wheel is missing on a new Python, the base package and deterministic
  path still work with `".[dev]"` alone.

Verify the active interpreter:

```bash
# Linux / macOS
python -V
which python

# Windows PowerShell
python -V
where.exe python
```

---

## Quickstart — clone, venv, editable install

Clone the repo (or `cd` into an existing worktree), create a venv, install the
editable package with dev tools, then verify the install.

### Linux / macOS / WSL2

```bash
# If you do not already have a clone:
git clone https://github.com/mattmre/EDC_TRANSLATION.git
cd EDC_TRANSLATION

# Prefer an explicit 3.11 or 3.12 interpreter
python3.11 -m venv .venv
# alternative: python3.12 -m venv .venv

source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If `python3.11` is not on `PATH`, use another interpreter in the 3.11–3.14
range (for example `python3.12` or `python3` after confirming `python3 -V`).

### Windows PowerShell

```powershell
git clone https://github.com/mattmre/EDC_TRANSLATION.git
Set-Location EDC_TRANSLATION

py -3.11 -m venv .venv
# alternative: py -3.12 -m venv .venv

.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If execution policy blocks `Activate.ps1` for the current user only:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Fallback without changing policy (prefix every command with the venv Python):

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m edc_translation.cli list-engines
```

### Confirm the shell is using the venv

```bash
# Linux / macOS — expect .../EDC_TRANSLATION/.venv/bin/python
which python
python -c "import sys; print(sys.prefix)"
```

```powershell
# Windows — expect ...\EDC_TRANSLATION\.venv\Scripts\python.exe
where.exe python
python -c "import sys; print(sys.prefix)"
```

**Always** prefer `python -m pip` over bare `pip` so the active interpreter’s
pip is used.

### What `".[dev]"` installs

From `pyproject.toml`:

| Extra | Pulls in (summary) | When |
|---|---|---|
| *(base)* | `fastapi`, `uvicorn`, `pydantic`, `jsonschema`, `PyYAML` | Product runtime |
| `dev` | `pytest`, `ruff`, `mypy`, `httpx`, `playwright` (Python pkg), `build`, `types-PyYAML` | Everyday development and tests |

Optional later: `".[ct2]"`, `".[postgres]"`, `".[kafka]"` — see
[Optional extras](#optional-extras).

---

## Verify version is 1.2.0

After editable install, confirm **runtime** and **packaging** identity both say
`1.2.0`.

```bash
# Runtime identity used by API, CLI, MCP, workers
python -c "from edc_translation.version import VERSION; print(VERSION)"
# expect: 1.2.0

# Installed distribution metadata (pip / importlib)
python -c "import importlib.metadata as m; print(m.version('edc-translation'))"
# expect: 1.2.0
```

Cross-check packaging metadata without importing the package:

```bash
python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
# expect: 1.2.0
```

Optional git identity stamp (agents should record both):

```bash
git rev-parse HEAD
pwd   # absolute cwd
```

The FastAPI app is constructed with `version=VERSION` from
`edc_translation.version` (see `edc_translation/api.py`). There is no separate
CLI `--version` flag required for local work — the import checks above are the
authoritative product identity probes.

If package metadata and `VERSION` disagree, reinstall editable from the repo
root and ensure you did not install another copy of `edc-translation` into the
same environment.

---

## Minimum product smoke (SUCCESS_LOCAL path)

Run these from the **repo root** with the venv active. This matches the
minimum product path in [`AGENTS.md`](../../AGENTS.md) §3.3 and the required
deterministic phases of
[`docs/agents/standup-checklist.md`](../agents/standup-checklist.md).

```bash
# 1) Engines surface (exit 0)
python -m edc_translation.cli list-engines
# equivalent after console scripts are on PATH:
# edc-translation list-engines

# 2) Sync translate DocumentBundle v1 → TranslationBundle v1 (deterministic)
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# 3) Configured product smoke (reads smoke.config.json; ceiling CLI path)
python scripts/smoke_pipeline.py
```

| Step | Expectation | Evidence lane |
|---|---|---|
| `list-engines` | Exit **0**; prints known engines including deterministic paths | Local wiring |
| `translate … --provider deterministic_ci` | Exit **0**; JSON on stdout validates as `TranslationBundle v1` | Local contract path |
| `smoke_pipeline.py` | Exit **0**; asserts schema-valid TranslationBundle via CLI | Local product smoke |

Optional bash wrapper (Linux / macOS / Git Bash / WSL2 — **not** native PowerShell):

```bash
bash scripts/smoke.sh
```

On Windows PowerShell, prefer `python scripts/smoke_pipeline.py` (same product
path). `scripts/smoke.sh` is a Brutal Honesty Rulebook smoke gate that may run
additional stages; for a single deterministic product path use
`smoke_pipeline.py`.

**Honesty:** deterministic smoke proves **wiring and contracts**, not production
quality, live provider behavior, or `claimable_100`.

If any required step fails: fix the environment or stop with
`overall: FAILED` in agent reports. Do not invent recovery claims.

---

## Day-one CLI commands

Full command inventory, auth headers, OpenAPI, and HTTP job shapes:
[`07-cli-and-api.md`](07-cli-and-api.md).

Default `--provider` for translate/submit is **`passthrough`**. For
deterministic local smoke, pass **`--provider deterministic_ci`** explicitly
(as in the minimum path above). `--engine` is an alias for `--provider`.

### List engines

```bash
python -m edc_translation.cli list-engines
# or:
edc-translation list-engines
```

Optional routing diagnostics:

```bash
python -m edc_translation.cli list-engines \
  --include-routing-diagnostics --source en --target fr
```

### Minimal CLI translate (fixture)

```bash
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

Write output to a file:

```bash
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci \
  --out /tmp/translation-bundle.json
```

### Job-style CLI (local job store)

```bash
python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# then use the printed job_id:
# python -m edc_translation.cli job-status <job_id>
# python -m edc_translation.cli get-bundle <job_id>

python -m edc_translation.cli submit-text "Hello world." \
  --source en --target fr --provider deterministic_ci
```

### Recommend hardware profile (local sizing only)

Probe the host and print a modular SOLO / sidecar / farm recommendation
(ET-C1). This is **local sizing advice**, not multi-DGX or production scale
proof.

```bash
# CPU-friendly inventory (skip nvidia-smi)
python -m edc_translation.cli recommend-profile --intent solo --no-nvidia-smi

# Default intent is solo; include GPU probe when nvidia-smi is available
python -m edc_translation.cli recommend-profile --intent solo

# Peer-app / EDCOMMANDER-style footprint
python -m edc_translation.cli recommend-profile --intent sidecar --no-nvidia-smi

# Force a known profile id (override always wins)
python -m edc_translation.cli recommend-profile \
  --intent solo --override-profile solo-cpu

# Write EDC_TRANSLATION_* knobs to a file (source later if desired)
python -m edc_translation.cli recommend-profile \
  --intent solo --no-nvidia-smi --write-env .env.profile.local
```

Intents include: `solo`, `sidecar`, `farm-small`, `farm-large`, `spark-share`,
`spark-dedicated`. List static modular profiles:

```bash
python -m edc_translation.cli list-profiles
```

### Optional honesty probe (expect non-claimable)

```bash
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# nonzero exit while claimable_100 is false is correct and honest
```

Do **not** treat a non-zero `bhs-run` as a harness crash when the tip is still
T2 non-claimable. See [`06-validation.md`](06-validation.md) and
[`BHS_STATUS.md`](../../BHS_STATUS.md).

### Help

```bash
python -m edc_translation.cli --help
edc-translation --help
```

---

## Local API (uvicorn)

Optional for pure CLI/package work. If skipped:
`SKIPPED_GATES: local_process_api: <reason>`.

```bash
# Auth disabled (default) and live smoke off are correct for first boot
# export EDC_AUTH_MODE=disabled   # or leave unset
# leave EDC_TRANSLATION_LIVE_SMOKE unset / 0

uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

| Surface | URL | Expectation on a fresh deterministic laptop |
|---|---|---|
| API base | `http://127.0.0.1:8080` | App serves with `version=1.2.0` |
| Liveness | `/health`, `/healthz` | Process is up (public even when auth is on) |
| Readiness | `/readyz` | May fail closed when production-style provider runtime / deps are not configured — **expected** for deterministic-only setups |
| Interactive Swagger | `/docs`, `/redoc`, `/openapi.json` | **Disabled** on the running app (`docs_url=None`, `redoc_url=None`, `openapi_url=None`) → **404** |

Canonical OpenAPI artifact (checked-in, not served by default):

- [`docs/api/openapi.json`](../api/openapi.json)
- Drift check: `python scripts/generate_openapi.py --check`
- Runtime summary route: `GET /api/v1/translation/openapi-summary` (see
  [`07-cli-and-api.md`](07-cli-and-api.md))

With `EDC_AUTH_MODE=disabled`, no bearer token is required for API routes.

### Health check examples

Linux / macOS / Git Bash:

```bash
# Liveness (expect JSON with status healthy)
curl -sS http://127.0.0.1:8080/health
# example: {"status":"healthy","service":"edc_translation"}

curl -sS http://127.0.0.1:8080/healthz

# Readiness (may be non-2xx on a mock/deterministic-only laptop — that is OK)
curl -sS -i http://127.0.0.1:8080/readyz

# Pretty-print when jq is installed
curl -sS http://127.0.0.1:8080/health | jq .
```

Windows PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/healthz

# Full status line + body for readiness
Invoke-WebRequest http://127.0.0.1:8080/readyz | Select-Object StatusCode, Content
```

Compose stack uses high ports (`18080` API, `18081` MCP, `18082` mock LLM).
Against compose:

```bash
curl -sS http://127.0.0.1:18080/health
curl -sS -i http://127.0.0.1:18080/readyz
```

See [`02-docker-compose.md`](02-docker-compose.md) and
[`docs/local-stack-runbook.md`](../local-stack-runbook.md).

---

## Tests: full suite, slices, single node

Pytest is configured in `pyproject.toml` (`testpaths = ["tests"]`, verbose
short traceback by default via `addopts = "-v --tb=short"`).

### Focused slice while editing (recommended day-one)

```bash
python -m pytest tests/test_service.py tests/test_api.py tests/test_cli_mcp.py
```

Other useful focused slices:

```bash
# Contracts and deterministic engines
python -m pytest tests/test_contracts.py tests/test_engines.py

# Release identity / packaging
python -m pytest tests/test_release_metadata.py tests/test_packaging_surfaces.py

# Hardware profile recommendation
python -m pytest tests/test_hardware_profiles.py

# Quiet full suite (longer — many phase/evidence modules)
python -m pytest -q
```

### Run a single test (or node id)

Prefer an exact node id so collection stays tight:

```bash
# Single test function in a file
python -m pytest tests/test_api.py::test_health_endpoint -q

# CLI list-engines
python -m pytest tests/test_cli_mcp.py::test_cli_list_engines -q

# Hardware profile CLI path
python -m pytest tests/test_hardware_profiles.py::test_cli_recommend_profile_no_nvidia -q

# Substring match on test names (-k)
python -m pytest tests/test_cli_mcp.py -k "list_engines" -q

# Stop on first failure while iterating
python -m pytest tests/test_service.py -x
```

Windows PowerShell uses the same commands once the venv is active.

### Live tests

Live tests under `tests/live/` stay **opt-in** and must not be enabled casually.
Never enable live provider tests with credentials or paid services unless the
operator explicitly authorizes the run (`EDC_TRANSLATION_LIVE_SMOKE=1`, tiny
inputs, token caps). Guide:
[`docs/live-provider-setup.md`](../live-provider-setup.md).

---

## Lint and typecheck (ruff / mypy)

Dev tools ship in the `[dev]` extra. Everyday contributor gates from
[`CONTRIBUTING.md`](../../CONTRIBUTING.md):

```bash
# Lint (repo root)
python -m ruff check .

# Package-focused lint (smaller blast radius while iterating)
python -m ruff check edc_translation tests

# Typecheck product package + smoke script (as used in release-facing gates)
python -m mypy --no-incremental edc_translation scripts/smoke_pipeline.py
```

Notes:

- Ruff config lives under `[tool.ruff.lint.per-file-ignores]` in `pyproject.toml`
  for known script/fixture exceptions. Prefer fixing new issues over adding
  ignores.
- Mypy ignores missing imports for optional runtime deps (`ctranslate2`,
  `psycopg`, `sentencepiece`, …) so base `[dev]` typecheck does not require
  every extra.
- Clean ruff/mypy on the laptop is **implementation quality**, not production
  BHS evidence.

Release-facing local gate list (when preparing review) — full map in
[`06-validation.md`](06-validation.md):

```bash
python -m ruff check .
python -m mypy --no-incremental edc_translation scripts/smoke_pipeline.py
python scripts/validate_phase_foundation.py
python scripts/smoke_pipeline.py
python -m pytest -q
python -m build
helm lint helm/edc-translation
```

Skip Helm when not installed:
`SKIPPED_GATES: helm_lint: helm_not_on_path`.

---

## Environment variables (read early)

For a first local API/CLI session, **defaults are safe**: leave auth disabled
and live smoke off. Create or copy a local `.env` only when you need
non-defaults. Checked-in comments live in the root [`.env`](../../.env) file —
**do not commit secrets**.

### Core local defaults (day-one)

| Variable | Local default / recommendation | Why it matters |
|---|---|---|
| `EDC_AUTH_MODE` | **`disabled`** (or unset) | Local API and CLI need no bearer token. Other modes: `static`, `standalone_jwt`, `oidc`. Never enable casually. |
| `EDC_TRANSLATION_LIVE_SMOKE` | **`0` / unset** | Live provider network calls are **opt-in**. Set to `1` only for intentional tiny smokes. |
| `EDC_DEPLOYMENT_ENV` | **`local`** (implicit default) | Deployment policy treats `local` / `dev` / `test` / `local-kind` as local-class. |

Optional shell export block for a clean local shell:

```bash
export EDC_AUTH_MODE=disabled
# leave live smoke off:
# unset EDC_TRANSLATION_LIVE_SMOKE
# or: export EDC_TRANSLATION_LIVE_SMOKE=0
```

### Jobs, stores, and queues (optional)

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_JOB_STORE_DIR` | File-backed job persistence instead of pure in-memory. |
| `EDC_TRANSLATION_JOB_BACKEND` | Job backend selector (leave unset for local memory/file; `postgres` with DSN for durable jobs). |
| `EDC_TRANSLATION_POSTGRES_DSN` | Postgres connection string (requires `[postgres]` extra). |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | Multi-host farm queue (later; see farm docs). |
| `EDC_TRANSLATION_QUEUE_BACKEND` | Queue path (`local` / `postgres` / `kafka` depending on setup). |
| `EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS` | Required when queue backend is Kafka (requires `[kafka]` extra). |
| `EDC_TRANSLATION_GOVERNANCE_BACKEND` | Governance store (`local` restricted to local/dev/test environments). |
| `EDC_TRANSLATION_AUTH_STORE_BACKEND` | Auth token/audit store (`json` / `postgres`, …). |
| `EDC_TOKEN_AUDIT_STORE_PATH` | Path for JSON token/audit store when using file-backed auth audit. |
| `EDC_TRANSLATION_MODEL_REGISTRY_BACKEND` | Model registry backend selector. |
| `EDC_TRANSLATION_BATCH_ROOT` | Batch path jail (required confinement under protected auth). |

### Auth (only when deliberately enabling protection)

| Variable | Purpose |
|---|---|
| `EDC_JWT_SECRET` | Symmetric secret for `standalone_jwt` / related JWT paths. |
| `EDC_STATIC_API_TOKEN_HASH` | Hash for static API token mode. |
| `EDC_STATIC_API_TOKEN_TENANT` | Tenant claim for static token (default often `standalone`). |
| `EDC_STATIC_API_TOKEN_SCOPES` | Comma-separated scopes for static token. |
| `EDC_STATIC_API_TOKEN_SUBJECT` | Subject for static token. |
| `EDC_OIDC_ISSUER` / `EDC_OIDC_AUDIENCE` | Required for `EDC_AUTH_MODE=oidc`. |
| `EDC_OIDC_JWKS_JSON` / `EDC_OIDC_JWKS_URL` | JWKS source for OIDC RS256. |
| `EDC_OIDC_DEFAULT_TENANT` | Default tenant when OIDC claims omit one. |
| `EDC_BROWSER_TRUSTED_ORIGINS` | Browser CORS/trusted-origin list when exercising admin browser paths. |
| `EDC_LDAP_*` | Legacy LDAP-oriented knobs in `.env` comments; `jwt_ldap` is retired at the middleware layer. Prefer `static`, `standalone_jwt`, or `oidc`. |

OIDC lab detail: [`04-oidc-auth.md`](04-oidc-auth.md). Local OIDC JWKS is
**not** corporate IdP approval.

### Providers and models (optional / opt-in)

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` | OpenAI-compatible local model base URL. |
| `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` | Comma-separated model ids for the local LLM path. |
| `EDC_TRANSLATION_LOCAL_LLM_API_KEY` | Optional API key for local LLM servers that require one. |
| `OPENROUTER_API_KEY` / `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` | OpenRouter live path. |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` / `EDC_TRANSLATION_GOOGLE_MODEL_ID` | Gemini live path. |
| `EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR` | CT2 Opus model directory (`[ct2]`). |
| `EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR` | CT2 NLLB model directory. |
| `EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR` | CT2 MADLAD model directory. |
| `TRANSLATION_CT2_MODEL_DIR` | Shared / production-style CT2 cache path used by readiness probes. |
| `EDC_TRANSLATION_FASTTEXT_LID_MODEL` | Optional fastText LID model path; otherwise heuristic detector. |
| `EDC_TRANSLATION_CT2_DEVICE` | CT2 device selection (worker / GPU runtime wiring). |
| `EDC_TRANSLATION_MAX_LOADED_MODELS` | Cap concurrent loaded models (also set by `recommend-profile`). |
| `EDC_TRANSLATION_GPU_REQUIRED` | When set, readiness may fail closed without GPU evidence. |
| `CUDA_VISIBLE_DEVICES` | Standard CUDA device mask for GPU-aware probes. |

Live provider procedure (tiny inputs only):
[`docs/live-provider-setup.md`](../live-provider-setup.md).

### Hardware profile knobs (from `recommend-profile`)

`python -m edc_translation.cli recommend-profile` can write a file of knobs such
as:

| Variable | Meaning |
|---|---|
| `EDC_TRANSLATION_PROFILE_ID` | Selected modular profile id (`solo-cpu`, `solo-gpu`, `sidecar`, …). |
| `EDC_TRANSLATION_WORKER_REPLICAS` | Suggested worker replica count. |
| `EDC_TRANSLATION_WORKER_CONCURRENCY` | Worker concurrency knob. |
| `EDC_TRANSLATION_LEASE_TTL_SECONDS` / `EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS` | Lease fencing timers. |
| `EDC_TRANSLATION_BATCH_SPANS` | Batch span sizing hint. |
| `EDC_TRANSLATION_KEDA_ENABLED` / `EDC_TRANSLATION_KEDA_MAX_REPLICAS` | KEDA scale hints (not local proof of KEDA production). |
| `EDC_TRANSLATION_FOOTPRINT_MODE` / `EDC_TRANSLATION_FOOTPRINT_GPU_LIMIT` | Footprint / GPU share hints. |

### BHS evidence paths (operator packages — not for day-one)

These appear in `.env` comments for strict BHS work later. Setting them does
**not** invent packages; empty or fake values must not force `claimable_100`.

| Variable | Purpose |
|---|---|
| `TRANSLATION_CLOUD_RESIDENCY_EVIDENCE` | Path to typed cloud residency evidence artifact. |
| `TRANSLATION_TSA_URL` | Path to typed TSA RFC3161 evidence JSON (name is legacy; not a bare URL). |
| `KUBECONFIG` | Cluster kubeconfig for operator evidence workflows. |
| `PLUGIN_SANDBOX_RUNTIME_PROOF` | Plugin sandbox attestation path. |

Compose topology and ports: [`docs/local-stack-runbook.md`](../local-stack-runbook.md).

---

## Optional extras

Base install (`pip install -e ".[dev]"`) covers FastAPI, uvicorn, pydantic,
jsonschema, pytest, ruff, mypy, httpx, and the Playwright **Python package**.
Extra runtime stacks are optional:

```bash
# CTranslate2 local engines (local_ct2_opus / nllb / madlad)
python -m pip install -e ".[ct2]"

# PostgreSQL job/governance backend (psycopg pool)
python -m pip install -e ".[postgres]"

# Kafka/aiokafka queue path
python -m pip install -e ".[kafka]"

# Combine as needed
python -m pip install -e ".[dev,ct2,postgres,kafka]"
```

| Extra | Pulls in (from `pyproject.toml`) | When you need it |
|---|---|---|
| `dev` | pytest, ruff, mypy, httpx, playwright, build, … | Everyday development and tests |
| `ct2` | `ctranslate2`, `sentencepiece` | Local CT2 adapters; still needs model dirs via env |
| `postgres` | `psycopg[pool,binary]` | Durable job backend / migration drills |
| `kafka` | `aiokafka` | Queue / fanout local experiments |

Optional Docker stack (API + MCP HTTP + mock LLM + Postgres + Redpanda):

```bash
docker compose -f docker-compose.local.yml up --build
```

See [`docs/local-stack-runbook.md`](../local-stack-runbook.md) and
[`02-docker-compose.md`](02-docker-compose.md) for ports (`18080` / `18081` /
`18082`) and fail-closed `/readyz` expectations. If skipped:
`SKIPPED_GATES: docker_compose_local: <reason>`.

---

## IDE tips

### VS Code / Cursor

1. Open the **repo root** (folder that contains `pyproject.toml`).
2. Select the venv interpreter:
   - Linux/macOS: `.venv/bin/python`
   - Windows: `.venv\Scripts\python.exe`
3. Recommended settings (workspace or user) for this project:

```json
{
  "python.defaultInterpreterPath": "${workspaceFolder}/.venv/bin/python",
  "python.testing.pytestEnabled": true,
  "python.testing.unittestEnabled": false,
  "python.testing.pytestArgs": ["tests"],
  "editor.formatOnSave": true,
  "[python]": {
    "editor.codeActionsOnSave": {
      "source.fixAll": "explicit",
      "source.organizeImports": "explicit"
    }
  }
}
```

On Windows, point `python.defaultInterpreterPath` at
`${workspaceFolder}/.venv\Scripts\python.exe` instead.

4. Install the Python extension; optionally enable Ruff and Mypy extensions
   that shell out to the venv binaries (`python -m ruff`, `python -m mypy`).
5. Use the Testing sidebar to run a **single** test after discovery — equivalent
   to `pytest path::node_id`.
6. Launch the API with a debug configuration that uses the venv and module form:

```json
{
  "name": "EDC API",
  "type": "debugpy",
  "request": "launch",
  "module": "uvicorn",
  "args": ["edc_translation.api:app", "--host", "127.0.0.1", "--port", "8080", "--reload"],
  "cwd": "${workspaceFolder}",
  "env": {
    "EDC_AUTH_MODE": "disabled",
    "EDC_TRANSLATION_LIVE_SMOKE": "0"
  }
}
```

### JetBrains PyCharm

1. Settings → Project → Python Interpreter → Add → Existing → select `.venv`.
2. Mark `tests` as the test root if not auto-detected; set pytest as the default
   test runner.
3. Run configurations:
   - **pytest**: target a file or `::` node id.
   - **Module**: `uvicorn` with parameters
     `edc_translation.api:app --host 127.0.0.1 --port 8080 --reload`.
4. Keep working directory = project root so relative fixture paths resolve.

### General editor hygiene

- Prefer absolute imports from `edc_translation.*` as the package already does.
- Do not add OCR package imports; interaction is **contract-only**
  (`DocumentBundle v1` in, `TranslationBundle v1` out).
- Exclude large generated trees (`.venv/`, `dist/`, local job stores, farm
  artifacts) from search and indexing.

---

## Repo map

```text
EDC_TRANSLATION/
  edc_translation/     # product package (api, cli, engines, backends, …)
  scripts/             # smoke_pipeline.py, validators, bootstrap helpers
  tests/               # pytest suite + fixtures (edc_contracts, …)
  tests/fixtures/edc_contracts/
                       # document-bundle-v1.valid.json
                       # translation-bundle-v1.valid.json
  schemas/             # DocumentBundle / TranslationBundle JSON Schema Draft 7
  docs/setup/          # stand-up guides (this file = 01-local-dev)
  docs/api/openapi.json
  helm/                # Kubernetes chart (optional later)
  docker-compose*.yml  # local / prod-oriented compose files
  smoke.config.json    # product smoke ceiling command config
  pyproject.toml       # version, deps, extras, entry points, pytest/ruff/mypy
```

Console entry points declared in `pyproject.toml`:

- `edc-translation` → `edc_translation.cli:main`
- `edc-translation-worker` → `edc_translation.worker:main`
- `edc-translation-mcp` / `edc-translation-mcp-http`
- `edc-translation-data-plane`

Contract helpers: `edc_translation/contracts.py`.  
In-process client: `edc_translation.client`.  
Schemas must stay aligned between checkout `schemas/` and packaged
`edc_translation/schemas/` (enforced by `tests/test_contracts.py`).

---

## Troubleshooting

Broader symptom tables:
[`docs/help/troubleshooting.md`](../help/troubleshooting.md).

### How editable install works here

```bash
python -m pip install -e ".[dev]"
```

- Setuptools (`build-backend = "setuptools.build_meta"`) installs a link so
  imports resolve to the **working tree** under `edc_translation/`.
- Package data includes `edc_translation/schemas/*.json` and
  `edc_translation/static/*.html` — keep those files; do not delete them while
  iterating on contracts.
- After pulling large packaging or `pyproject.toml` changes, re-run the editable
  install rather than assuming the old egg-link is fine.

### Wrong Python version

```text
ERROR: Package 'edc-translation' requires a different Python: ...
```

Use 3.11–3.14 only. Recreate the venv with an explicit interpreter:

```bash
# Linux / macOS
python3.12 -m venv .venv --clear
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

```powershell
# Windows
py -3.12 -m venv .venv --clear
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### Outer / system pip stole the install

Always upgrade and install **inside** the activated venv:

```bash
which python   # Linux/macOS: .../EDC_TRANSLATION/.venv/bin/python
where.exe python   # Windows: ...\EDC_TRANSLATION\.venv\Scripts\python.exe
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e ".[dev]"
```

Prefer `python -m pip` over bare `pip` so you do not hit a system or user-site
pip.

### Editable install not found after `import edc_translation`

- Confirm the venv is active and `sys.prefix` points at `.venv`.
- Re-run `python -m pip install -e ".[dev]"` from the **repo root** (directory
  that contains `pyproject.toml`).
- Avoid nesting another venv or running from a different clone path.
- Check for a conflicting global install:
  `python -m pip show edc-translation` — Location should be this project’s
  `.venv`.

### Stale metadata after version bumps

If `importlib.metadata.version("edc-translation")` lags behind
`edc_translation.version.VERSION` after a tip upgrade:

```bash
python -m pip install -e ".[dev]" --force-reinstall --no-deps
python -m pip install -e ".[dev]"
```

### Shell quoting of extras (zsh and PowerShell)

zsh can treat brackets specially; PowerShell usually accepts double quotes:

```bash
python -m pip install -e '.[dev]'
python -m pip install -e ".[dev,ct2]"
```

```powershell
python -m pip install -e ".[dev]"
python -m pip install -e ".[dev,postgres]"
```

### Windows: `Activate.ps1` blocked

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Fallback without changing policy:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest tests/test_api.py
.\.venv\Scripts\python.exe -m edc_translation.cli list-engines
.\.venv\Scripts\python.exe scripts/smoke_pipeline.py
```

### `ctranslate2` / binary wheels fail

Install base/dev first and only add `[ct2]` when you need it. CT2 wheels are
platform- and Python-version-sensitive; if install fails, local deterministic
engines still work without CT2.

### Postgres / Kafka extras import errors

Missing optional deps raise at the **use** path for most surfaces, not at bare
package import. Install the matching extra and set DSN / bootstrap env vars only
when you intentionally exercise those backends.

### Port already in use

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 18080 --reload
```

Or stop the process bound to `8080`. Compose uses high ports (`18080+`) to
reduce host collisions.

### Live smoke unexpectedly runs

Ensure `EDC_TRANSLATION_LIVE_SMOKE` is unset or `0`. CLI `live-smoke` and related
helpers refuse provider network calls without the opt-in flag.

### `/readyz` not green on a laptop

Expected for deterministic-only and mock-LLM setups when readiness probes
expect production-style provider or dependency configuration. Liveness
(`/health`, `/healthz`) proves the process is up; readiness is fail-closed for
production-style provider and dependency probes. Do not treat a red `/readyz`
on a mock stack as a broken install.

### `/docs` returns 404

By design. Interactive OpenAPI UI is disabled (`docs_url=None`). Use
[`docs/api/openapi.json`](../api/openapi.json) and
[`07-cli-and-api.md`](07-cli-and-api.md).

### Fixture path not found

Always run CLI translate / pytest from the **repo root** so relative paths like
`tests/fixtures/edc_contracts/document-bundle-v1.valid.json` resolve.

### `bhs-run` exits nonzero

At T2 without real production packages this is **honest**. Inspect
`bhs-manifest.json` for `claimable_100: false`. Do not force the flag. See
[`06-validation.md`](06-validation.md).

---

## Honesty / BHS closeout

Local setup success is **implementation evidence** only.

- Focused pytest, `scripts/smoke_pipeline.py`, `list-engines`,
  `recommend-profile`, and a local uvicorn process do **not** authorize a
  production/live BHS increase.
- Strict `bhs-run` still reports **`claimable_100: false`** until reviewed
  operator/legal/production artifacts exist (see `BHS_STATUS.md` and
  `docs/releases/v1.2.0.md`).
- Do not claim BHS 100, production readiness, multi-DGX validation, or public
  v1 publication from a green local workstation alone.
- Keep OCR interaction contract-only: consume `DocumentBundle v1`, emit
  `TranslationBundle v1`; do not import OCR internals.
- Keep skipped gates explicit (`SKIPPED_GATES: ...`) in any operator or agent
  write-up.
- Machine emission keeps `certified: false`. Mock / deterministic engines prove
  **wiring**, not production quality.

### Minimal agent return fields after this page

```text
VERSION: 1.2.0
PATTERN: solo|edit|standup
EVIDENCE_TIER: local
claimable_100: false
bhs_100_claimed: false
OCR_BOUNDARY: contract-only
RUNTIME_PROOF: list-engines + translate deterministic_ci + smoke_pipeline (exit codes)
SKIPPED_GATES:
  - local_process_api: <reason>   # if uvicorn not run
  - docker_compose_local: <reason>
  - live_provider_smoke: no keys / not authorized
```

Full packet template:
[`docs/agents/standup-checklist.md`](../agents/standup-checklist.md) and
[`docs/agents/evidence-emission.md`](../agents/evidence-emission.md).

---

## Where to go next

| Goal | Document |
|---|---|
| CLI + HTTP API deep dive | [`07-cli-and-api.md`](07-cli-and-api.md) |
| Validation gates P0–P3, FPV, BHS | [`06-validation.md`](06-validation.md) |
| Full agent stand-up phases | [`docs/agents/standup-checklist.md`](../agents/standup-checklist.md) |
| Multi-service Docker stack | [`02-docker-compose.md`](02-docker-compose.md) |
| Compose ports / readiness | [`docs/local-stack-runbook.md`](../local-stack-runbook.md) |
| Lab OIDC | [`04-oidc-auth.md`](04-oidc-auth.md) |
| Live providers (opt-in) | [`docs/live-provider-setup.md`](../live-provider-setup.md) |
| Contracts for sidecars | [`docs/agents/contracts.md`](../agents/contracts.md) |
| Tooling map | [`docs/agents/tooling-map.md`](../agents/tooling-map.md) |
| Symptom tables | [`docs/help/troubleshooting.md`](../help/troubleshooting.md) |
| Contributor gates | [`CONTRIBUTING.md`](../../CONTRIBUTING.md) |
| Product overview | [`README.md`](../../README.md) |
| Agent hard rules | [`AGENTS.md`](../../AGENTS.md) |
| BHS truth | [`BHS_STATUS.md`](../../BHS_STATUS.md) |
| Series map | [`00-overview.md`](00-overview.md) |
