# Frequently Asked Questions

**Product version:** `1.2.0`  
**Status snapshot:** ZRC T2 laptop-max tip on `main` · `claimable_100: false`

This FAQ answers the questions operators, developers, and agents most often hit
when working in EDC_TRANSLATION. For a short map of help topics, see the
[help center index](index.md). Term definitions: [glossary.md](glossary.md).
Authoritative BHS truth remains [BHS_STATUS.md](../../BHS_STATUS.md).

**Setup journey (team stand-up):**  
[00 overview](../setup/00-overview.md) ·
[01 local dev](../setup/01-local-dev.md) ·
[02 Docker Compose](../setup/02-docker-compose.md) ·
[03 farm multi-host](../setup/03-farm-multihost.md) ·
[04 OIDC](../setup/04-oidc-auth.md) ·
[05 Helm / K8s](../setup/05-helm-k8s.md) ·
[06 validation](../setup/06-validation.md) ·
[07 CLI and API](../setup/07-cli-and-api.md) ·
[08 workers and queues](../setup/08-workers-and-queues.md) ·
[09 providers and engines](../setup/09-providers-and-engines.md) ·
[10 admin and browser](../setup/10-admin-and-browser.md) ·
[11 release and publish](../setup/11-release-and-publish.md) ·
[12 security hardening](../setup/12-security-hardening.md)

---

## Contents

1. [What is EDC_TRANSLATION?](#what-is-edc_translation)
2. [What are DocumentBundle and TranslationBundle?](#what-are-documentbundle-and-translationbundle)
3. [Is this production ready?](#is-this-production-ready)
4. [What is version 1.2.0?](#what-is-version-120)
5. [How does 1.2.0 relate to the v1.0.0-draft ceremony?](#how-does-120-relate-to-the-v100-draft-ceremony)
6. [How do I run it locally?](#how-do-i-run-it-locally)
7. [How do I run it on Windows?](#how-do-i-run-it-on-windows)
8. [Which setup doc should I open first?](#which-setup-doc-should-i-open-first)
9. [What is the local Docker Compose stack?](#what-is-the-local-docker-compose-stack)
10. [How does OIDC work?](#how-does-oidc-work)
11. [What is the farm DSN?](#what-is-the-farm-dsn)
12. [Multi-host Docker farm vs multi-DGX?](#multi-host-docker-farm-vs-multi-dgx)
13. [What is MCP in this product?](#what-is-mcp-in-this-product)
14. [How do I use the CLI and HTTP API?](#how-do-i-use-the-cli-and-http-api)
15. [What are workers and queue backends?](#what-are-workers-and-queue-backends)
16. [How does Kafka fit in?](#how-does-kafka-fit-in)
17. [Which providers and engines exist?](#which-providers-and-engines-exist)
18. [What is CT2 / CTranslate2 support?](#what-is-ct2--ctranslate2-support)
19. [How do I use the admin UI and browser session?](#how-do-i-use-the-admin-ui-and-browser-session)
20. [How do I use Helm / Kubernetes?](#how-do-i-use-helm--kubernetes)
21. [How do I release or publish?](#how-do-i-release-or-publish)
22. [How do I harden auth and secrets?](#how-do-i-harden-auth-and-secrets)
23. [What is live smoke and how do I run it?](#what-is-live-smoke-and-how-do-i-run-it)
24. [Why is BHS not 100 / why is claimable_100 false?](#why-is-bhs-not-100--why-is-claimable_100-false)
25. [How does this relate to OCR?](#how-does-this-relate-to-ocr)
26. [How should agents use this repository?](#how-should-agents-use-this-repository)
27. [Where does certification evidence live?](#where-does-certification-evidence-live)
28. [What optional install extras exist?](#what-optional-install-extras-exist)
29. [Where else should I look?](#where-else-should-i-look)

---

## What is EDC_TRANSLATION?

EDC_TRANSLATION is a **contract-first** ([glossary](glossary.md#contracts-contract-first))
translation service for the [EDC split](glossary.md#edc-split). It validates
input, routes work through governed provider paths, and returns
provenance-bearing output. Product surfaces include:

| Surface | Entry / module | Typical use |
|---|---|---|
| FastAPI API | `edc_translation.api` | HTTP jobs, admin, health, readiness |
| CLI | `edc-translation` / `python -m edc_translation.cli` | Translate, submit, smoke, BHS helpers |
| MCP-style tools | `edc_translation.mcp`, `mcp_http` | Agent/tool clients (`edc-translation-mcp`, `edc-translation-mcp-http`) |
| Python client | `edc_translation.client` | In-process or HTTP client libraries |
| Worker | `edc_translation.worker` (`edc-translation-worker`) | Durable queue consumption |
| Data plane | `edc_translation.data_plane_daemon` | Outbox / fanout companion processes |
| Admin UI | static admin under the API | Local operator workflows |

OCR extraction and OCR custody stay in `EDC_OCR`. This repo does **not** import
OCR internals. Interaction is **contract-only**
([OCR boundary](glossary.md#ocr-boundary)): **DocumentBundle v1 in**,
**TranslationBundle v1 out**.

See also: [README.md](../../README.md), [docs/setup/00-overview.md](../setup/00-overview.md).

---

## What are DocumentBundle and TranslationBundle?

They are the versioned JSON contracts at the OCR ↔ translation boundary.

| Bundle | Direction | Role | Glossary |
|---|---|---|---|
| **DocumentBundle v1** | Input | OCR (or any contract client) produces a document with pages, spans, hashes, and metadata that translation can consume without reading OCR internals. | [DocumentBundle v1](glossary.md#documentbundle-v1) |
| **TranslationBundle v1** | Output | Translation returns translated spans, engine/provider provenance, and linkage hashes that OCR or downstream consumers can verify. | [TranslationBundle v1](glossary.md#translationbundle-v1) |

Both schemas ship as JSON Schema Draft 7:

- `schemas/document-bundle-v1.schema.json` (also packaged under `edc_translation/schemas/`)
- `schemas/translation-bundle-v1.schema.json`

Schema constants are `document-bundle-v1` and `translation-bundle-v1`. Helpers
live in `edc_translation/contracts.py` (`validate_payload`, known schema set).
Fixtures: `tests/fixtures/edc_contracts/`. Machine emission keeps
[`certified: false`](glossary.md#certified-translationbundle-field) unless a
human review path sets otherwise.

Local CLI and release smoke exercise the real deterministic path from
DocumentBundle to TranslationBundle. For **batch text-file jobs**,
[`Bundles=true`](glossary.md#bundles-batch-flag) writes per-file
`TranslationBundle v1` JSON sidecars; `Bundles=false` still writes text
outputs, logs, and manifest data.

Deep dive for agents: [docs/agents/contracts.md](../agents/contracts.md).  
Setup: [07 CLI and API](../setup/07-cli-and-api.md).

---

## Is this production ready?

**Not as a claimable production [BHS](glossary.md#bhs-brutal-honesty-score) 100 /
public production release.**

Version **1.2.0** is the product identity for the merged **ZRC T2
[laptop-max](glossary.md#laptop-max-t2-laptop-max)** tip (PR #115+). That tier
means the laptop-reachable product path is validated: contracts, API/CLI/MCP/client
surfaces, [multi-host Docker farm](glossary.md#multi-host-docker-network-farm),
multi-machine scale, local OIDC RS256/JWKS, full production validation harness
(when a farm DSN is configured), and the ZRC T2 / T2-plus evidence pack.

It does **not** mean:

- [`claimable_100=true`](glossary.md#claimable-100) on a strict `bhs-run` manifest
- production or [`approved_staging`](glossary.md#approved-staging) evidence packages are present
- [multi-DGX](glossary.md#multi-dgx) or multi-node Kubernetes Ready as production cluster proof
- corporate IdP tenant approval
- live provider quality without operator keys
- automatic PyPI / GHCR / public marketing publication

Treat 1.2.0 as a hardened pre-release product version with strong local and
laptop-max evidence, not as authorization to claim production BHS 100. See
[docs/releases/v1.2.0.md](../releases/v1.2.0.md) and
[BHS_STATUS.md](../../BHS_STATUS.md).

Operator unlock path (packages, live keys, corporate issuer, multi-node
cluster):  
[docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md).

---

## What is version 1.2.0?

`1.2.0` is the product version for the merged ZRC T2 / multi-host farm / local
OIDC tip on `main` (2026-07-30). It supersedes the short-lived `0.2.0-rc.1`
identity used while the number settled. Glossary:
[v1.2.0](glossary.md#v1-2-0).

Canonical version sources that must stay aligned:

| Source | Expect |
|---|---|
| `pyproject.toml` → `[project].version` | `1.2.0` |
| `edc_translation.version.VERSION` | `1.2.0` |
| Helm chart `version` / `appVersion` | `1.2.0` |
| Default image tag (release-shaped values) | `1.2.0` |
| OpenAPI `info.version` (`docs/api/openapi.json`) | `1.2.0` |

**Included (high level):**

- Contract-first DocumentBundle → TranslationBundle product path
- Multi-host Docker farm, multi-machine scale, opt-in chaos reclaim
- Local OIDC RS256/JWKS API bearer auth
- Full production validation harness (farm DSN when configured)
- ZRC T2 evidence, AEP residual packages, T2-plus fidelity ladder, T3 intake dry-run
- Fail-closed secrets/DSN/bootstrap and shell-safe model-cache recipes

**Not claimed by 1.2.0:** production BHS 100, multi-DGX production proof,
corporate IdP approval, live provider quality without keys, auto-publish to
PyPI/GHCR. Local packaging and version alignment do **not** authorize
publication ([RELEASE_AUTHORIZED](glossary.md#release-authorized)).

Canonical notes: [docs/releases/v1.2.0.md](../releases/v1.2.0.md) and
[CHANGELOG.md](../../CHANGELOG.md). Publication (git tag, registry, PyPI,
visibility/license decisions) remains **operator-gated** — see
[11 release and publish](../setup/11-release-and-publish.md).

---

## How does 1.2.0 relate to the v1.0.0-draft ceremony?

These are **different documents with different jobs**. Do not collapse them.

| Artifact | Path | What it is | What it is not |
|---|---|---|---|
| **Product identity 1.2.0** | [docs/releases/v1.2.0.md](../releases/v1.2.0.md) | Numeric product version for the merged laptop-max tip on `main` | A production BHS 100 claim or public-publish authority |
| **Public-v1 ceremony checklist** | [docs/releases/v1.0.0-draft.md](../releases/v1.0.0-draft.md) | Historical / residual **operator checklist** for a future public v1-class release (gates, legal, registry, evidence) | A released version; not the current product number |

Important rules:

1. The **runtime / package / chart product number is `1.2.0`**.
2. `v1.0.0-draft.md` is explicitly **NOT RELEASED**. It is preparation only.
3. Satisfying draft ceremony checkboxes is still **operator-owned** (license,
   visibility, PyPI/GHCR, signing policy, production packages, independent
   manual review). Completing laptop green gates does **not** auto-satisfy the
   draft ceremony.
4. Agents must not retag the product as `1.0.0` or invent “released as v1”
   language from the draft checklist alone.
5. Residual [HARD_BLOCK](glossary.md#hard-block)s that the ceremony still
   depends on (packages, live keys, corporate IdP, multi-node Ready cluster)
   are tracked from [BHS_STATUS.md](../../BHS_STATUS.md) and the ZRC operator
   handoff—not from inventing package files.

In short: **ship identity is 1.2.0; public-v1 ceremony gates remain draft and
operator-gated.** See also the note in
[docs/releases/v1.2.0.md](../releases/v1.2.0.md) that points at the draft for
historical ceremony language.

---

## How do I run it locally?

### Minimal Python path (Linux / macOS)

Python **3.11–3.14** (`requires-python >=3.11,<3.15`). Prefer 3.11 or 3.12:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -c "from edc_translation.version import VERSION; print(VERSION)"  # expect 1.2.0
python -m pytest
python -m edc_translation.cli list-engines
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

Default local auth is `EDC_AUTH_MODE=disabled`. Health endpoints are `/health`,
`/healthz`, and `/readyz`.

Useful CLI smoke:

```bash
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
python -m edc_translation.cli submit-text "Hello world." \
  --source en --target fr --engine deterministic_ci
python scripts/smoke_pipeline.py
# or: bash scripts/smoke.sh
```

### Optional Docker local stack

```bash
docker compose -f docker-compose.local.yml up --build
```

Host ports (isolated): API `127.0.0.1:18080`, MCP HTTP `127.0.0.1:18081`,
mock OpenAI-compatible LLM `127.0.0.1:18082`. Postgres and Redpanda stay
internal to the compose network.

The bundled mock LLM proves product wiring only. It is not approved GPU/runtime
or production live-smoke evidence. Details:
[docs/local-stack-runbook.md](../local-stack-runbook.md) and
[docs/setup/02-docker-compose.md](../setup/02-docker-compose.md).

### Bootstrap

For a fuller local development profile (PostgreSQL, Kafka, CTranslate2,
Chromium, suite, and stack):

```bash
./scripts/bootstrap_overnight.sh
```

Step-by-step stand-up: [docs/setup/01-local-dev.md](../setup/01-local-dev.md),
[docs/agents/standup-checklist.md](../agents/standup-checklist.md).  
CLI/API detail: [07 CLI and API](../setup/07-cli-and-api.md).

---

## How do I run it on Windows?

Windows is a **first-class local development** host for the Python package path.
Use PowerShell (or an equivalent shell) with Python 3.11+.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -c "from edc_translation.version import VERSION; print(VERSION)"
python -m pytest
python -m edc_translation.cli list-engines
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

If execution policy blocks `Activate.ps1` for the current user only:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Live-provider examples in
[docs/live-provider-setup.md](../live-provider-setup.md) use PowerShell env
syntax (`$env:NAME="value"`). Linux/macOS equivalents use `export`.

Docker Compose works on Windows with Docker Desktop / Engine the same way as
on Linux for the checked-in compose files; prefer the default Docker context
and high localhost ports documented in
[docs/local-stack-runbook.md](../local-stack-runbook.md).

Notes and caveats:

- Prefer the **venv interpreter** explicitly if multiple Pythons are installed
  (`.\.venv\Scripts\python.exe -m pytest`).
- Path and line-ending differences are usually fine; keep secrets out of git
  (`.env.zrc` and similar remain local-only).
- Optional Linux-oriented bootstrap (`bootstrap_overnight.sh`) may need WSL or
  Git Bash; the editable install + Compose path does not require that script.
- Text batch encoding paths include Windows ANSI/CP1252 fallbacks in product
  code—still validate with fixtures when changing encoding behavior.

Full local-dev guide (Windows section): [docs/setup/01-local-dev.md](../setup/01-local-dev.md).  
Troubleshooting install issues: [troubleshooting.md](troubleshooting.md).

---

## Which setup doc should I open first?

Work top-down. Later stages depend on earlier smoke being green. The series is
**01–12** after the map at [00-overview](../setup/00-overview.md).

| Step | Document | Outcome |
|---|---|---|
| 1 | [01-local-dev.md](../setup/01-local-dev.md) | Editable install, tests, CLI, deterministic smoke, local API |
| 2 | [02-docker-compose.md](../setup/02-docker-compose.md) | Compose stack healthy; API/MCP reachable |
| 3 | [03-farm-multihost.md](../setup/03-farm-multihost.md) | Multi-host farm lease fencing; optional farm Postgres DSN |
| 4 | [04-oidc-auth.md](../setup/04-oidc-auth.md) | Local OIDC RS256/JWKS bearer path |
| 5 | [05-helm-k8s.md](../setup/05-helm-k8s.md) | Chart lint/template or lab apply—not multi-node production Ready |
| 6 | [06-validation.md](../setup/06-validation.md) | Smoke, FPV/harness, explicit `SKIPPED_GATES`, no invented claim packages |
| 7 | [07-cli-and-api.md](../setup/07-cli-and-api.md) | CLI commands, HTTP routes, OpenAPI artifact, client facade |
| 8 | [08-workers-and-queues.md](../setup/08-workers-and-queues.md) | Worker / data-plane, `local` / `postgres` / `kafka` queues |
| 9 | [09-providers-and-engines.md](../setup/09-providers-and-engines.md) | Engine registry, deterministic vs CT2 vs LLM, live gate |
| 10 | [10-admin-and-browser.md](../setup/10-admin-and-browser.md) | Admin UI, session cookie, browser-security smoke |
| 11 | [11-release-and-publish.md](../setup/11-release-and-publish.md) | Version alignment, wheel/sdist, operator-only publish |
| 12 | [12-security-hardening.md](../setup/12-security-hardening.md) | Auth modes, secrets, farm DSN fail-closed, hardening checklist |

Map and roles: [docs/setup/00-overview.md](../setup/00-overview.md).  
Agent-oriented checklist: [docs/agents/standup-checklist.md](../agents/standup-checklist.md).

---

## What is the local Docker Compose stack?

There are **four** checked-in compose files. None of them are production BHS
evidence.

| File | Purpose (honest) | Topology |
|---|---|---|
| `docker-compose.local.yml` | Dev / product E2E wiring with mock LLM | API + MCP + mock-llm + Postgres + Redpanda (file job store) |
| `docker-compose.single-machine.yml` | Single-host durable path (S1) | API + worker + Postgres |
| `docker-compose.prod.yml` | Production-**like** Docker Desktop validation | API + worker + Postgres; optional external model |
| `docker-compose.local-data-plane.yml` | Local durable data-plane (Postgres + Kafka outbox path) | API + worker + outbox-publisher + result-consumer + Postgres + Redpanda |

All four default to `EDC_AUTH_MODE=disabled`. Local Postgres passwords are
**laptop placeholders**, not vault credentials.

Pick `docker-compose.local.yml` for quick API + MCP + mock wiring. Pick
`single-machine` when you need a durable Postgres job path and a real worker on
one host. Pick `local-data-plane` when exercising Kafka/outbox integration
locally.

Details: [docs/setup/02-docker-compose.md](../setup/02-docker-compose.md),
[docs/local-stack-runbook.md](../local-stack-runbook.md).  
Workers: [08 workers and queues](../setup/08-workers-and-queues.md).

---

## How does OIDC work?

Local and production-class API bearer auth uses **`EDC_AUTH_MODE=oidc`**
([OIDC](glossary.md#oidc), [EDC_AUTH_MODE](glossary.md#edc-auth-mode)).

In OIDC mode the API validates **RS256** bearer access tokens against:

- `EDC_OIDC_ISSUER` (required)
- `EDC_OIDC_AUDIENCE` (required)
- `EDC_OIDC_JWKS_JSON` **or** `EDC_OIDC_JWKS_URL` (one required)

The path fails closed if issuer/audience/JWKS are incomplete, or if the token
algorithm/issuer/audience checks fail. Laptop/local IdP and corporate JWKS both
use this product path; **corporate tenant registration and IdP approval remain
operator-owned**.

Other modes:

| Mode | Notes |
|---|---|
| `disabled` | Local/dev only; no bearer required. |
| `static` | Bootstrap / local hashed static API token; not production-class. |
| `standalone_jwt` | Local/test HMAC JWT and hashed API tokens; not external-identity evidence. |
| `jwt_ldap` | Retired and rejected. |
| `oidc` | Production-class API bearer path (JWKS). Sole member of production auth modes. |

OIDC mode validates API bearer tokens. Full browser authorization-code + PKCE
login is **not implemented** for v1.2.0 and remains optional operator work if
needed. Enabling OIDC alone does **not** raise production/live BHS or make
`claimable_100` true.

Setup guide: [docs/setup/04-oidc-auth.md](../setup/04-oidc-auth.md).  
Hardening checklist: [12 security hardening](../setup/12-security-hardening.md).  
Roadmap / modes: [docs/auth-security-roadmap.md](../auth-security-roadmap.md).  
Common failures: [troubleshooting.md](troubleshooting.md#auth--oidc).

---

## What is the farm DSN?

Multi-host Docker farm beds and full production validation ([FPV](glossary.md#fpv-full-production-validation))
multi-machine lanes need a shared Postgres connection string:

```text
EDC_TRANSLATION_POSTGRES_FARM_DSN
```

See [farm DSN](glossary.md#farm-dsn) /
[EDC_TRANSLATION_POSTGRES_FARM_DSN](glossary.md#edc-translation-postgres-farm-dsn).

Farm scripts **fail closed** if this variable is unset; they do not embed default
production credentials. Local single-machine compose may use a documented local
password path, but that is not a production credential path and must not be
treated as vault integration.

When the farm DSN is configured, FPV can run with
`--require-multi-machine` so the multi-machine lane is exercised rather than
skipped. Without the DSN, multi-machine farm proof is unavailable and related
lanes stay skipped or fail closed by design.

Optional related helpers: `scripts/farm_multihost_docker_bed.py`,
`scripts/full_production_validation.py`, `scripts/zrc_bootstrap_env.py`, and
local env files such as `.env.zrc` (gitignored when present).

Setup guide: [docs/setup/03-farm-multihost.md](../setup/03-farm-multihost.md).  
Troubleshooting: [troubleshooting.md](troubleshooting.md#farm--bootstrap-secrets).

**Honesty note:** multi-host Docker farm ≠ multi-DGX, and ≠ multi-node
Kubernetes production cluster proof. See the next question.

---

## Multi-host Docker farm vs multi-DGX?

These are **different units of measure**. Confusing them is a forbidden
overclaim pattern.

| Label | What it is | What v1.2.0 claims |
|---|---|---|
| **[Multi-host Docker farm](glossary.md#multi-host-docker-network-farm)** | ≥2 worker containers with **distinct Docker network hostnames**, shared Postgres queue, lease fencing, kill/reclaim without double-success (often on one physical laptop) | Supported as **laptop-max / T2** farm evidence when DSN and beds run |
| **[Multi-machine scale sim](glossary.md#multi-machine-multi-machine-scale-sim)** | Scale/chaos reclaim beds over multiple logical workers (often Docker-backed); FPV `--require-multi-machine` when farm DSN is set | Laptop scale evidence only |
| **[Multi-DGX](glossary.md#multi-dgx)** | Multi-node NVIDIA DGX (or equivalent) hardware farm | **Not claimed** by 1.2.0 or Docker farm labels |
| Multi-node K8s Ready cluster | Live multi-node production-class Kubernetes with operators Ready | **Not claimed** from Helm template or single-host kind/lab |

Rules:

1. Green farm lease kill/reclaim is **real product coordination evidence** on a
   laptop. It is **not** multi-DGX validation.
2. Do not relabel `multi_host_docker_network_farm` as multi-DGX in reports, PR
   bodies, or BHS narratives.
3. Helm lint/template and kind/local apply prove packaging or lab shapes, not
   multi-node production Ready.
4. Keep [SKIPPED_GATES](glossary.md#skipped-gates) explicit when farm DSN or
   multi-machine is not configured.

Setup: [03 farm multi-host](../setup/03-farm-multihost.md).  
Validation honesty: [06 validation](../setup/06-validation.md).  
Status: [BHS_STATUS.md](../../BHS_STATUS.md).

---

## What is MCP in this product?

MCP here means an **MCP-style tool surface** for translation workflows—not a
claim of full official MCP SDK conformance or production multi-tenant MCP SaaS.
Glossary: [MCP](glossary.md#mcp-model-context-protocol).

### Surfaces

| Surface | Module / entry | Role |
|---|---|---|
| In-process tools | `edc_translation.mcp` · `edc-translation-mcp` | Deterministic tool inventory + `call_tool` |
| Streamable HTTP subset | `edc_translation.mcp_http` · `edc-translation-mcp-http` | JSON-RPC-style `/mcp` for `initialize`, `ping`, `tools/list`, `tools/call` |
| Compose service | `mcp` in `docker-compose.local.yml` | Host port **18081** (fallback process ports **18181**) |

### Representative tools

- `translation_list_engines`
- `translation_submit_bundle` / `translation_submit_text`
- `translation_get_job_status` / `translation_get_bundle`
- `translation_score_pair`, `translation_validate_model_bundle`
- `translation_get_evidence_bundle`, `translation_validate_custody`
- `translation_live_smoke`, `translation_rank_local_models`
- `translation_discover_env`, `translation_bhs_evidence_status`

Tools enforce scopes (`MCP_TOOL_SCOPES`), tenant binding where applicable, and
fail-closed audit behavior under protected auth modes. Env discovery reports
**variable names and paths only**, never secret values.

### Boundaries (honest)

- Local evidence covers inventory, stateless Streamable HTTP subset, and tool
  execution paths—not full SSE session/resumption or full SDK conformance.
- Legacy `/mcp/tools` and `/mcp/call` remain compatibility routes; outside
  loopback/local they may return **410**.
- Production Helm profiles require verified runtime flags and protected auth;
  template green ≠ production MCP readiness.

Phase note (local evidence, not production claim):
[docs/phase08-mcp-evidence.md](../phase08-mcp-evidence.md).  
Live-smoke MCP names: [docs/live-provider-setup.md](../live-provider-setup.md).  
Sidecar consumers: [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md).

Quick local health (Compose):

```bash
curl -sS http://127.0.0.1:18081/health
```

---

## How do I use the CLI and HTTP API?

Setup deep dive: [07 CLI and API](../setup/07-cli-and-api.md).  
OpenAPI artifact: [`docs/api/openapi.json`](../api/openapi.json).

### CLI (`edc-translation` / `python -m edc_translation.cli`)

The CLI is an **in-process** operator surface over the shared service layer. It
does **not** require a running uvicorn process. Default `--provider` for
translate/submit is `passthrough`; for deterministic local smoke use
`deterministic_ci`.

| Command | Purpose |
|---|---|
| `list-engines` | List provider engines (optional routing diagnostics) |
| `translate` | Sync DocumentBundle JSON → TranslationBundle |
| `submit-bundle` / `submit-text` | Local job path |
| `job-status` / `get-bundle` | Job status and completed bundle |
| `live-smoke` | **Opt-in** tiny live provider check |
| `bhs-run` / `bhs-check` | Lane-separated BHS (does **not** auto-claim 100) |
| `discover-env` | Env **names** / paths only (never secret values) |
| `recommend-profile` / `list-profiles` | Hardware profile helpers (laptop inventory; not multi-DGX) |

```bash
python -m edc_translation.cli list-engines
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

`--engine` is an alias for `--provider` on translate/submit commands.

### HTTP API (`edc_translation.api:app`)

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
```

| Surface | Path / note |
|---|---|
| Health | `GET /health`, `GET /healthz` |
| Readiness | `GET /readyz` (may **503** when durable deps fail closed) |
| Jobs (async) | `POST /api/v1/translation/jobs` → poll status → bundle |
| Bundles (sync where configured) | `POST /api/v1/translation/bundles` |
| Engines | `GET /api/v1/translation/engines` |
| Evidence | `GET /api/v1/translation/jobs/{job_id}/evidence` |
| OpenAPI summary | `GET /api/v1/translation/openapi-summary` |

**Interactive Swagger is off by design:** `docs_url`, `redoc_url`, and
`openapi_url` are `None`. `/docs`, `/redoc`, and `/openapi.json` return **404**.
Use the checked-in OpenAPI file and regenerate with
`python scripts/generate_openapi.py` / `--check`.

Compose maps the API to **`:18080`** on the local stack. With
`EDC_AUTH_MODE=disabled`, no bearer is required; health/ready stay public when
auth is enabled. Python client facade:
`edc_translation.client.TranslationClient`.

**Honesty:** local CLI/API green with deterministic providers is product wiring
evidence only—not production quality, multi-DGX, or `claimable_100`.

---

## What are workers and queue backends?

Workers are the **durable consumption** half of the API/worker split. The API
accepts work; workers pull and process it under queue backends. Glossary:
[worker](glossary.md#worker), [job store / job ledger](glossary.md#job-store-job-ledger).

Setup deep dive: [08 workers and queues](../setup/08-workers-and-queues.md).

| Item | Detail |
|---|---|
| Module / CLI | `edc_translation.worker` · entrypoint `edc-translation-worker` |
| Data plane | `edc-translation-data-plane` (outbox publisher, segment worker, result consumer) |
| Queue backends | `local` (dev), **`postgres`**, **`kafka`** |
| Health | Optional `--health-port` with `/health`, `/readyz`, `/live` |
| Bounded drain | `max_items` / CLI `--max-items` for controlled consumption |
| Compose | Enabled in `docker-compose.single-machine.yml`, `prod.yml`, and data-plane stacks |

Two env knobs are easy to confuse:

| Knob | Owner | Meaning |
|---|---|---|
| `EDC_TRANSLATION_JOB_BACKEND` | API / job repository | Where job rows live (`local`, `postgres`). |
| Worker `--queue-backend` / `EDC_TRANSLATION_QUEUE_BACKEND` | Worker process | How the worker **claims** work: `local`, `postgres`, or `kafka`. |

Common **single-machine durable** path: both sides use Postgres with a shared
`EDC_TRANSLATION_POSTGRES_DSN`. **Local data-plane** path: job ledger still
Postgres; worker transport is Kafka plus outbox/result daemons.

Workers support graceful stop/drain (finish in-flight ack/nack before exit).
Install extras when needed: `".[postgres]"`, `".[kafka]"`. Missing drivers
**fail closed**.

**What workers are not:**

- Not multi-DGX proof by themselves
- Not production BHS evidence without reviewed runtime artifacts
- Not a substitute for schema-valid TranslationBundle output

Local phase evidence (partial): [docs/phase14-worker-evidence.md](../phase14-worker-evidence.md).  
Single-machine durable path: compose section in
[docs/setup/02-docker-compose.md](../setup/02-docker-compose.md).

---

## How does Kafka fit in?

Kafka (or Kafka-compatible Redpanda in local compose) is the **optional
queue/messaging** path for fanout jobs, segments, results, events, and DLQ.
Glossary: [Kafka / Redpanda](glossary.md#kafka-redpanda),
[outbox](glossary.md#outbox-transactional-outbox), [DLQ](glossary.md#dlq-dead-letter-queue).

| Item | Detail |
|---|---|
| Contract id | `translation-kafka-v1` |
| Topics (core) | `translation-jobs`, `translation-segments`, `translation-results`, `translation-events`, `translation-dlq` |
| Python extra | `pip install -e ".[kafka]"` → `aiokafka` |
| Backend module | `edc_translation.kafka_backend` |
| Local broker | Redpanda in `docker-compose.local.yml` / data-plane compose (internal network) |
| Cluster operators | Strimzi / KEDA assets exist as **templates and local evidence**, not automatic production Ready proof |

Behavior that is intentional:

- **Fail closed** when Kafka is selected but `aiokafka` is missing, config is
  invalid, or bootstrap/publish fails—no silent fallback to memory.
- API/MCP processes are **producer-oriented**; workers join consumer groups.
- `InMemoryKafkaTransport` is for **explicit tests only**, not factory default.

Local compose can create topics with `rpk` inside the Redpanda container when
needed (see [docs/local-stack-runbook.md](../local-stack-runbook.md)). Data-plane
compose exercises outbox publisher / result consumer paths. Worker Kafka backend
detail: [08 workers and queues](../setup/08-workers-and-queues.md).

**Honesty:** local envelope/routing tests and Redpanda on a laptop are **not**
Strimzi production evidence, consumer-lag production proof, or multi-broker HA
claims. Phase notes:
[docs/phase16-kafka-evidence.md](../phase16-kafka-evidence.md),
[docs/phase35-strimzi-kafka-evidence.md](../phase35-strimzi-kafka-evidence.md).

---

## Which providers and engines exist?

Setup deep dive: [09 providers and engines](../setup/09-providers-and-engines.md).  
Glossary: [engine](glossary.md#engine-engine-provider),
[provider](glossary.md#provider), [deterministic_ci](glossary.md#deterministic-ci).

**Engine** is the registered backend; **provider** is the CLI/API compatibility
name for the same registry (`--provider` / `--engine`).

| Family | Typical engines | Default local use |
|---|---|---|
| **passthrough / draft** | `passthrough`, `stub`, `deterministic_ci` | CI, contract smoke, stand-up without models |
| **ct2_nmt** | `local_ct2_opus`, `local_ct2_nllb`, `local_ct2_madlad` | Optional NMT when `[ct2]` + model dirs present |
| **llm_local** | `local_openai_compat` | Local OpenAI-compatible runtime; live gate still required for real calls |
| **llm_cloud** | `openrouter_llm`, `google_gemini` | Opt-in live smoke only; default tenant policy blocks cloud for ordinary routing |

```bash
python -m edc_translation.cli list-engines
python -m edc_translation.cli list-engines \
  --include-routing-diagnostics --source en --target fr
```

| Engine | Honest claim |
|---|---|
| `deterministic_ci` | Contract + product path wiring (preferred local smoke) |
| `stub` / `passthrough` | Skeleton / identity plumbing only |
| Docker `mock-llm` / model id `edc-local-smoke` | Product wiring fixture only — **not** approved GPU/runtime smoke |
| Live cloud / local LLM | Opt-in only (`EDC_TRANSLATION_LIVE_SMOKE=1`), tiny inputs |

**Non-claim:** success with deterministic or mock engines is **not** human-quality
translation evidence and does **not** raise production/live BHS or set
`claimable_100=true`. Admin language selectors are provider/source-aware where a
matrix is known; LLM and some local families stay broad until a model publishes a
tighter matrix.

Live detail: [docs/live-provider-setup.md](../live-provider-setup.md).  
Validation: [06 validation](../setup/06-validation.md).

---

## What is CT2 / CTranslate2 support?

CT2 engines are **optional local neural** adapters (Opus, NLLB, Madlad families)
behind explicit model directories and provenance checks. Glossary:
[CT2](glossary.md#ct2-ctranslate2).

| Item | Detail |
|---|---|
| Extra | `pip install -e ".[ct2]"` → `ctranslate2`, `sentencepiece` |
| Engine ids (examples) | `local_ct2_opus`, `local_ct2_nllb`, `local_ct2_madlad` |
| Env vars | `EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR`, `..._NLLB_...`, `..._MADLAD_...` |
| Expected files | `model.bin`, `config.json`, `source.spm`, `target.spm`, `provenance.json` |

Without a configured model directory, CT2 engines appear in metadata but stay
unselected / blocked for real translation. Directory validation can inspect
shape and provenance **without** loading weights or downloading models.

Production-stronger claims additionally need model registry binding, license
review (non-commercial licenses can block production approval), GPU/runtime
smoke, and operator packages—none of which are implied by installing the
`[ct2]` extra alone.

Phase evidence (shape/local only): [docs/phase23-ct2-evidence.md](../phase23-ct2-evidence.md).  
Engine context: [09 providers and engines](../setup/09-providers-and-engines.md).  
List engines after install: `python -m edc_translation.cli list-engines`.

---

## How do I use the admin UI and browser session?

Setup deep dive: [10 admin and browser](../setup/10-admin-and-browser.md).

| Asset | Route / path | Role |
|---|---|---|
| Admin operator page | `GET /api/v1/translation/admin` | Main local operator UI |
| Login / session bootstrap | `GET /admin/login` | Exchange access token for browser session cookie |
| Session API | `POST/GET/DELETE /api/v1/translation/session` | Set, inspect, or clear HttpOnly session |
| Browser security | `edc_translation/browser_security.py` | Trusted Origin, CSRF, CSP nonces, headers |

### Local run (`EDC_AUTH_MODE=disabled`)

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
# open http://127.0.0.1:8080/api/v1/translation/admin
```

Prefer loopback. When `EDC_BROWSER_TRUSTED_ORIGINS` is unset in local/dev/test,
only independently parsed loopback origins are trusted.

### Protected local session (`standalone_jwt`)

Obtain a short-lived access JWT with needed scopes (e.g. `audit:read`), open
`/admin/login`, paste once. The API mints a purpose-bound **browser session**
JWT into an HttpOnly cookie—it does **not** store the original credential in the
page.

| Mode | Browser session |
|---|---|
| `disabled` | Local marker session; open admin directly |
| `standalone_jwt` | Cookie channel after login bootstrap |
| `static` | **No** browser session (`409` on bootstrap); API bearer only |
| `oidc` | API bearer JWKS only; **no** browser authorization-code + PKCE in v1.2.0 |

Admin workflows include text batch jobs, raw text submit, job lookup, scoring,
glossaries, tenant policy, model validation, live-smoke controls, evidence and
custody tools, and review recording. The page does **not** collect passwords or
long-lived API keys into forms. Batch: `Bundles=true` writes per-file
TranslationBundle JSON sidecars.

Browser-security smoke (local Chromium only):
`scripts/run_browser_security_smoke.py`. Local green admin/browser smoke does
**not** raise production/live BHS or invent production packages. Production RBAC
admin UX and durable immutable audit browser are **not claimed**.

Related: [docs/browser-security-evidence.md](../browser-security-evidence.md),
[04 OIDC](../setup/04-oidc-auth.md).

---

## How do I use Helm / Kubernetes?

Chart path: `helm/edc-translation/` · chart / app identity **1.2.0**.  
Glossary: [Helm](glossary.md#helm).

Safe non-mutating checks:

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation
helm template edc-translation-local helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml
# Production-shaped render needs auth + runtime verification flags:
helm template edc-translation-prod helm/edc-translation \
  -f helm/edc-translation/values-production.yaml \
  --set auth.existingSecret=edc-translation-auth \
  --set worker.runtimeAdapterVerified=true \
  --set mcp.runtimeHttpServerVerified=true
```

| Values file | Intent | Claim class |
|---|---|---|
| `values.yaml` | Defaults (API only; worker/MCP/CNPG/Strimzi/KEDA off) | Chart defaults |
| `values-kind-local.yaml` | Laptop kind / Docker Desktop | Local functional only |
| `values-kind-overnight.yaml` | Disposable CR *shapes* for overnight evidence | Not production Ready |
| `values-staging.yaml` | Renderable staging topology | Not production |
| `values-production.yaml` | Full production **topology shape**; fails closed without gates | Shape only until cluster evidence exists |

**`helm template` / `helm lint` prove renderability.** They do not install
operators, schedule GPUs, make ScaledObjects Ready, or raise BHS. They are
**not** multi-DGX or multi-node production cluster proof.

Setup guide: [docs/setup/05-helm-k8s.md](../setup/05-helm-k8s.md).  
Local deploy helper (when you have a cluster context):
`scripts/deploy-to-local-k8s.sh`.

---

## How do I release or publish?

Setup deep dive: [11 release and publish](../setup/11-release-and-publish.md).  
Release identity: [docs/releases/v1.2.0.md](../releases/v1.2.0.md).

Product version **1.2.0** is identity alignment, not publication authority.

| Gate | Tooling | Honest outcome |
|---|---|---|
| Version surfaces aligned | `tests/test_release_metadata.py`, `scripts/release_artifacts.py check-metadata` | `1.2.0` on package / runtime / Helm / OpenAPI / changelog |
| Local wheel/sdist | `release_artifacts.py build` | Source-bound artifacts on a clean revision |
| Isolated install smoke | `release_artifacts.py smoke` | Laptop package path only |
| Metadata ready for public package | `check-metadata` → `ready: true` | Includes operator SPDX license decision |
| Public PyPI / GHCR / marketing | Operator + `RELEASE_AUTHORIZED=true` | **Not** agent-authorized |
| Git tag `v1.2.0` | Operator-only | Agents must not cut the tag |
| `claimable_100` | Strict `bhs-run` + packages + manual review | Packaging alone never lifts claimability |

```bash
python scripts/release_artifacts.py check-metadata
# ready:false until SPDX/license binding is operator-approved is expected
```

Agents must **not** invent a license choice to force metadata ready, invent
production packages, or claim public publish from laptop green packaging.

---

## How do I harden auth and secrets?

Setup deep dive: [12 security hardening](../setup/12-security-hardening.md).  
OIDC step-by-step: [04 OIDC](../setup/04-oidc-auth.md).  
Roadmap: [docs/auth-security-roadmap.md](../auth-security-roadmap.md).

### Auth modes (short)

| Mode | Production-capable? | Notes |
|---|---|---|
| `oidc` | **Yes** (sole production auth mode) | RS256 + issuer + audience + JWKS |
| `standalone_jwt` | No | Local/test HMAC JWT |
| `static` | No | Local/bootstrap API token |
| `disabled` | No | Dev convenience only |
| `jwt_ldap` | No | Retired; rejected |

Local-only modes (`disabled`, `static`, `standalone_jwt`) are **rejected
outside** local deployment environments (`local`, `local-kind`, `dev`, `test`).
Combining `EDC_DEPLOYMENT_ENV=production` with `EDC_AUTH_MODE=disabled` fails
closed (**503**)—do not run that combination intentionally.

### Secrets hygiene

- Never commit real credentials, DSNs with passwords, JWT secrets, API keys, or
  IdP client secrets.
- `.env` / `.env.zrc` stay gitignored; copy from `.env.example` only.
- Compose placeholder passwords are **laptop disposable only**.
- Farm DSN fail-closed: unset `EDC_TRANSLATION_POSTGRES_FARM_DSN` → farm scripts
  do not invent production credentials.
- Live provider keys remain opt-in behind `EDC_TRANSLATION_LIVE_SMOKE=1`.
- Under protected auth, confine batch trees with `EDC_TRANSLATION_BATCH_ROOT`.

### What hardening does **not** claim

Laptop OIDC JWKS, browser session cookies, and secrets hygiene prove **product
path security behavior**. They do **not** by themselves set
`claimable_100=true`, grant corporate IdP tenant approval, prove multi-DGX, or
implement browser code-flow + PKCE (not shipped in v1.2.0).

---

## What is live smoke and how do I run it?

**Live smoke** is the opt-in path that issues a real (or real local runtime)
translation request to a configured provider. It is **defensible E2E wiring /
lane evidence only** unless the full production evidence stack also validates.
Glossary: [live smoke](glossary.md#live-smoke-live-provider),
[EDC_TRANSLATION_LIVE_SMOKE](glossary.md#edc-translation-live-smoke),
[dual-lane](glossary.md#dual-lane).

### Safety contract

- No live provider call unless **`EDC_TRANSLATION_LIVE_SMOKE=1`**.
- Default smoke text is **one short sentence**.
- Output capped at **≤64 tokens** (or provider equivalent); prefer tighter caps
  in scripts (for example `--max-tokens 32`).
- One translation request per selected model/provider in the smoke helper.
- Cloud engines (`llm_cloud`) remain blocked by default tenant policy until
  policy explicitly allows them.
- Docker **`mock-llm`** / model id **`edc-local-smoke`** prove product wiring
  only—they are **not** approved local GPU/runtime smoke evidence.

### Providers and env (summary)

| Provider | Gate + config (names only) |
|---|---|
| Local OpenAI-compatible | `EDC_TRANSLATION_LIVE_SMOKE=1`, `EDC_TRANSLATION_LOCAL_LLM_BASE_URL`, `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` |
| OpenRouter | `EDC_TRANSLATION_LIVE_SMOKE=1`, `OPENROUTER_API_KEY`, optional `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` |
| Gemini | `EDC_TRANSLATION_LIVE_SMOKE=1`, `GEMINI_API_KEY` or `GOOGLE_API_KEY`, optional `EDC_TRANSLATION_GOOGLE_MODEL_ID` |

### Commands

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
# plus provider-specific vars — never commit secrets

python -m edc_translation.cli list-engines
python -m edc_translation.cli live-smoke \
  --provider local_openai_compat --source en --target fr \
  --text "Hello." --max-tokens 32
python -m edc_translation.cli runtime-readiness --provider local_openai_compat
python -m pytest tests/live   # only with gate + keys set
```

Surfaces also include REST (`POST /api/v1/translation/live-smoke`, …), MCP tools
(`translation_live_smoke`, …), and Python client helpers. Full detail:
[docs/live-provider-setup.md](../live-provider-setup.md).  
Engines context: [09 providers and engines](../setup/09-providers-and-engines.md).

### BHS interpretation

A green live smoke can support **product E2E** for that configured provider. It
does **not** by itself raise production/live BHS or set `claimable_100=true`.
Approved local GPU runtime artifacts need real `nvidia-smi` evidence, non-mock
base URL/model ids, and reviewed templates under `docs/evidence-templates/`.

Validation checklist: [docs/setup/06-validation.md](../setup/06-validation.md).

---

## Why is BHS not 100 / why is claimable_100 false?

Brutal Honesty Score ([BHS](glossary.md#bhs-brutal-honesty-score)) is
**lane-separated**. Local tests, mocked providers, Helm templates, and Docker
wiring are real implementation evidence, but they are **not** production or
approved-staging evidence.

[`claimable_100`](glossary.md#claimable-100) is a boolean on strict
[`bhs-run`](glossary.md#bhs-run) (and related guardrails): whether an official
BHS **100** may be claimed. For **v1.2.0 / T2**, this is **`false`**.

Strict `bhs-run` returns `claimable_100: true` only when **all** required
controls and artifacts pass under the strict environment/status rules,
including:

1. Typed production or [`approved_staging`](glossary.md#approved-staging)
   evidence packages with `environment` ∈ {`production`, `approved_staging`} and
   `status` ∈ {`passed`, `approved`}.
2. A reviewed non-mock live runtime smoke (or approved-staging equivalent).
3. A valid **[manual reviewed score](glossary.md#manual-reviewed-score-tier-b-review)**
   artifact.
4. A strict `bhs-run` manifest that actually reports `claimable_100: true`.

Historical or relaxed [`local-staging-candidate`](glossary.md#local-staging-candidate)
artifacts do not satisfy the production/live lane. Agents must not invent
packages, force `claimable_100=true`, or promote local scores into production
claims.

Typical commands (expect non-claimable at T2):

```bash
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# exit nonzero while claimable_100 is false — that is correct and honest
python scripts/t3_intake_dry_run.py
```

Current tip posture (1.2.0 / ZRC T2): **laptop-max validated**,
**`claimable_100: false`**. External HARD_BLOCKs include production packages +
manual score (R1), live provider keys (R5), and corporate IdP tenant approval.
Operator handoff:
[docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md).

Rulebook: [docs/conventions/brutal-honesty-rulebook.md](../conventions/brutal-honesty-rulebook.md)
(kit **v3.7.1**). Status surface: [BHS_STATUS.md](../../BHS_STATUS.md).  
Validation path: [06 validation](../setup/06-validation.md).

---

## How does this relate to OCR?

**Contract-only.** Glossary: [OCR boundary](glossary.md#ocr-boundary),
[DocumentBundle v1](glossary.md#documentbundle-v1),
[TranslationBundle v1](glossary.md#translationbundle-v1),
[EDC split](glossary.md#edc-split).

| Do | Do not |
|---|---|
| Consume `DocumentBundle v1` JSON that validates against the schema | Import OCR package internals, private modules, or OCR custody paths |
| Emit `TranslationBundle v1` | Own PDF / DOCX / image / audio extraction in this repo |
| Call product surfaces (HTTP, CLI, MCP, client) over the documented seam | Couple to OCR code layout or invent parallel schema versions |
| Keep `schema_version` / schema ids as shipped (`document-bundle-v1`, `translation-bundle-v1`) | Invent `schema_version` values for “compatibility” |

OCR extraction, layout, and custody remain in `EDC_OCR` (or an equivalent
contract producer). Translation may be called by OCR over the documented HTTP
seam once health and engines are green; prefer external translation only after
those checks pass. This split keeps the repositories independently testable and
prevents accidental coupling.

Sidecar patterns: [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md).  
Contracts: [docs/agents/contracts.md](../agents/contracts.md).  
CLI/API: [07 CLI and API](../setup/07-cli-and-api.md).

---

## How should agents use this repository?

Start with the root agent contract and the agent-operator guides:

| Doc | Use when |
|---|---|
| [AGENTS.md](../../AGENTS.md) | Hard rules, stand-up, validation, forbidden claims |
| [CLAUDE.md](../../CLAUDE.md) | Compact hard rules for coding agents |
| [docs/agents/README.md](../agents/README.md) | Index of agent-operator guides |
| [docs/agents/standup-checklist.md](../agents/standup-checklist.md) | Fresh clone bring-up |
| [docs/agents/tooling-map.md](../agents/tooling-map.md) | scripts/, CLI, validators |
| [docs/agents/contracts.md](../agents/contracts.md) | Bundle schemas and validation |
| [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md) | Building consumers / sidecars |
| [docs/site/agents/index.html](../site/agents/index.html) | Site-rendered agent entry |

Practical rules:

1. **Evidence before claims.** Treat completion as false until runtime evidence
   backs it. Keep skipped gates explicit (`SKIPPED_GATES:`).
2. **Never claim BHS 100** unless strict `bhs-run` reports
   `claimable_100: true` **and** a manual reviewed score artifact exists.
3. **Keep OCR contract-only** — DocumentBundle in, TranslationBundle out.
4. **Separate BHS lanes.** Local tests and mocked providers do not raise
   production/live BHS.
5. **Live providers are opt-in.** Use `EDC_TRANSLATION_LIVE_SMOKE=1` only with
   operator authorization, tiny inputs, and token caps.
6. **Do not invent operator packages**, production credentials, multi-DGX
   success, or corporate IdP evidence. Hard blocks that require possession stay
   external.
7. Prefer focused tests while editing; before review run the local gates in
   CONTRIBUTING (ruff, mypy, phase/aggregate validators, smoke, pytest, build,
   helm lint as applicable).
8. Follow the installed Brutal Honesty rulebook
   (`docs/conventions/brutal-honesty-rulebook.md`, kit **v3.7.1**).
9. Product identity is **1.2.0**; do not retag as public v1 from the draft
   ceremony checklist alone.

Team ownership boundaries: [team-roles.md](team-roles.md).  
Handoff and next actions: [docs/next-session.md](../next-session.md).  
Glossary of claim terms: [glossary.md](glossary.md).

---

## Where does certification evidence live?

Primary roots under `docs/certification/`:

| Campaign / pack | Path |
|---|---|
| **ZRC T2 (authoritative tip)** | [`docs/certification/zrc-report-20260729.md`](../certification/zrc-report-20260729.md) |
| ZRC evidence tree | [`docs/certification/zrc-evidence-20260729/`](../certification/zrc-evidence-20260729/) |
| Operator T2-plus one-pager | [`OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |
| Fidelity ladder | [`fidelity-ladder.md`](../certification/zrc-evidence-20260729/fidelity-ladder.md) |
| FPV final lanes | [`zrc-evidence-20260729/fpv-final/`](../certification/zrc-evidence-20260729/fpv-final/) |
| R1 operator handoff | [`zrc-r1-operator-handoff.md`](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md) |
| ETM farm pack | [`etm-report-20260728.md`](../certification/etm-report-20260728.md) · `etm-evidence-20260728/` |
| FDS / ZDA historical packs | `fds-evidence-20260729/`, `zda-evidence-20260729/` |
| Full prod validation snapshots | `full-prod-validation-20260729/`, multi-machine sim trees |

Related non-certification but operator-useful trees:

| Tree | Role |
|---|---|
| [BHS_STATUS.md](../../BHS_STATUS.md) | Authoritative claimability / lane posture |
| [`docs/evidence-templates/`](../evidence-templates/) | Typed templates for **real** operator packages |
| [`docs/phase*-*.md`](../) | Historical phase packets; dates define their baseline |
| [`docs/evidence/`](../evidence/) | Captured logs/artifacts where committed (still not inventable packages) |

Agents should **append or bind** real artifacts under certification or
operator-secure paths; they must not fabricate `production` /
`approved_staging` packages to force claimability. Certification campaign packs
are campaign truth—they do not alone flip `claimable_100` without strict
`bhs-run` + manual review.

Glossary: [ZRC](glossary.md#zrc), [FPV](glossary.md#fpv-full-production-validation),
[evidence package](glossary.md#evidence-package-evidence-template).

---

## What optional install extras exist?

Base editable install for development:

```bash
python -m pip install -e ".[dev]"
```

Optional extras (install only when needed):

| Extra | Pulls in | When you need it |
|---|---|---|
| `ct2` | `ctranslate2`, `sentencepiece` | Local CT2 model engines |
| `postgres` | `psycopg[pool,binary]` | Durable Postgres job ledger paths |
| `kafka` | `aiokafka` | Kafka fanout client path |
| `dev` | pytest, ruff, mypy, playwright, build, … | Everyday contribution gates |

Console entry points after install:

| Command | Role |
|---|---|
| `edc-translation` | Main CLI |
| `edc-translation-worker` | Worker process |
| `edc-translation-mcp` | MCP in-process / tool server path |
| `edc-translation-mcp-http` | MCP HTTP wrapper |
| `edc-translation-data-plane` | Data-plane daemon |

Container install profiles (Compose/Helm builds) may use base vs production-like
profiles; see [docs/setup/02-docker-compose.md](../setup/02-docker-compose.md).  
Workers extras: [08 workers and queues](../setup/08-workers-and-queues.md).

---

## Where else should I look?

| Need | Document |
|---|---|
| Product overview & quickstart | [README.md](../../README.md) |
| Help center | [index.md](index.md) |
| Glossary | [glossary.md](glossary.md) |
| Troubleshooting | [troubleshooting.md](troubleshooting.md) |
| Decision tree | [decision-tree.md](decision-tree.md) |
| Quick reference | [quick-reference.md](quick-reference.md) |
| Team roles | [team-roles.md](team-roles.md) |
| Setup map (01–12) | [docs/setup/00-overview.md](../setup/00-overview.md) |
| Local development | [docs/setup/01-local-dev.md](../setup/01-local-dev.md) |
| Docker Compose | [docs/setup/02-docker-compose.md](../setup/02-docker-compose.md) |
| Farm multi-host | [docs/setup/03-farm-multihost.md](../setup/03-farm-multihost.md) |
| OIDC | [docs/setup/04-oidc-auth.md](../setup/04-oidc-auth.md) |
| Helm / K8s | [docs/setup/05-helm-k8s.md](../setup/05-helm-k8s.md) |
| Validation gates | [docs/setup/06-validation.md](../setup/06-validation.md) |
| CLI and API | [docs/setup/07-cli-and-api.md](../setup/07-cli-and-api.md) |
| Workers and queues | [docs/setup/08-workers-and-queues.md](../setup/08-workers-and-queues.md) |
| Providers and engines | [docs/setup/09-providers-and-engines.md](../setup/09-providers-and-engines.md) |
| Admin and browser | [docs/setup/10-admin-and-browser.md](../setup/10-admin-and-browser.md) |
| Release and publish | [docs/setup/11-release-and-publish.md](../setup/11-release-and-publish.md) |
| Security hardening | [docs/setup/12-security-hardening.md](../setup/12-security-hardening.md) |
| Local stack runbook | [docs/local-stack-runbook.md](../local-stack-runbook.md) |
| Live provider setup | [docs/live-provider-setup.md](../live-provider-setup.md) |
| Agent operator index | [docs/agents/README.md](../agents/README.md) |
| Agent hard rules | [AGENTS.md](../../AGENTS.md) |
| Documentation index | [docs/README.md](../README.md) |
| Release identity | [docs/releases/v1.2.0.md](../releases/v1.2.0.md) |
| Public-v1 ceremony (draft only) | [docs/releases/v1.0.0-draft.md](../releases/v1.0.0-draft.md) |
| BHS truth | [BHS_STATUS.md](../../BHS_STATUS.md) |
| Observability | [docs/observability-runbook.md](../observability-runbook.md) |
| Runbooks | [docs/runbooks/](../runbooks/) |

If a page conflicts with `BHS_STATUS.md` or a dated certification report, prefer
the status and certification surfaces for **claim posture**.
