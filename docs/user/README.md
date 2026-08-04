# User guide — EDC Translation 1.2.0

**Audience:** application developers, pipeline integrators, operators, review
workflow owners, and platform engineers.  
**Product version:** `1.2.0` · **License:** MIT  
**Honesty:** Local deterministic paths prove **wiring**. Production quality,
corporate IdP, multi-DGX, and BHS `claimable_100` require operator configuration
and evidence outside this guide.

This is the **primary user-facing documentation**. Start here for day-to-day use.
Operator stand-up depth (farm, OIDC lab, Helm, security) remains under
[`docs/setup/`](../setup/00-overview.md). Public mirrors of this tree exclude
internal remediation and evidence packages.

---

## How to navigate

| If you want to… | Read |
|-----------------|------|
| Install and run a first translation in minutes | [01 — Getting started](01-getting-started.md) |
| Understand contracts, jobs, providers, auth | [02 — Concepts](02-concepts-and-architecture.md) |
| Pick a scenario (API app, OCR sidecar, batch, agents…) | [03 — Use cases](03-use-cases.md) |
| Set env vars, auth, stores, rate limits, models | [04 — Configuration](04-configuration-reference.md) |
| Copy-paste CLI / HTTP / client / MCP recipes | [05 — Cookbook](05-api-cli-mcp-cookbook.md) |
| Translate folders at scale with workers/queue | [06 — Batch and scale](06-batch-and-scale.md) |
| Choose solo vs Compose vs Helm vs staging | [07 — Deployment profiles](07-deployment-profiles.md) |
| Fix common failures | [08 — Troubleshooting](08-troubleshooting.md) |
| Staging / production **live testing** checklist | [setup/13-staging-production-test-deploy](../setup/13-staging-production-test-deploy.md) |
| Live provider env (opt-in only) | [live-provider-setup](../live-provider-setup.md) |
| OpenAPI surface | [api/openapi.json](../api/openapi.json) |
| Release identity | [releases/v1.2.0](../releases/v1.2.0.md) |

---

## What this product is (one paragraph)

**EDC Translation** is a **contract-first translation service**. It accepts
`DocumentBundle v1` (or raw text that is normalized into that contract), applies
tenant policy, glossaries, instruction sets, and provider routing, and emits
`TranslationBundle v1` with span identity, quality fields, engine provenance,
and custody hooks. It is **not** an OCR engine and does not own document
layout extraction — OCR systems (for example EDC OCR) produce DocumentBundles
that this service consumes.

---

## Surfaces at a glance

| Surface | Entry | Typical use |
|---------|--------|-------------|
| **CLI** | `edc-translation` / `python -m edc_translation.cli` | Scripts, CI, operator smoke |
| **HTTP API** | `uvicorn edc_translation.api:app` | Apps, sidecars, admin UI |
| **Python client** | `edc_translation.client` | In-process or HTTP client code |
| **MCP stdio / HTTP** | `edc-translation-mcp` / `edc-translation-mcp-http` | Agent tool hosts |
| **Worker** | `edc-translation-worker` | Durable queue drain |
| **Admin UI** | `http://127.0.0.1:8080/admin` (when API is up) | Interactive smoke |
| **Helm / Compose / Ansible** | `helm/`, `docker-compose*.yml`, `ansible/` | Deploy packaging |

---

## Providers you will meet first

| Provider id | Needs credentials? | Role |
|-------------|--------------------|------|
| `deterministic_ci` | No | Repeatable CI / docs / wiring tests |
| `passthrough` | No | Same-language / identity path |
| `local_openai_compat` | Local runtime URL | Ollama, vLLM, llama-server, etc. |
| CT2 family (`ct2_*`) | Local model dirs | Offline GPU/CPU MT models |
| OpenRouter / Gemini | API keys + live smoke gate | Optional cloud probes |

Live cloud and many local model calls require explicit opt-in and tiny caps for
smoke — see [04](04-configuration-reference.md) and
[live-provider-setup](../live-provider-setup.md).

---

## Recommended learning path (half day)

1. [Getting started](01-getting-started.md) — venv, `list-engines`, CLI translate, API.  
2. [Concepts](02-concepts-and-architecture.md) — DocumentBundle / TranslationBundle.  
3. [Use cases](03-use-cases.md) — pick the pattern that matches your product.  
4. [Cookbook](05-api-cli-mcp-cookbook.md) — implement your first integration.  
5. [Configuration](04-configuration-reference.md) + [Deployment](07-deployment-profiles.md) when you leave laptop-only mode.  

---

## Honesty strip (read once)

- **Deterministic output is not production translation quality.**  
- **Compose green is not multi-node production proof.**  
- **Lab OIDC is not corporate IdP approval.**  
- **Docker multi-host farm is not multi-DGX.**  
- **`claimable_100` stays false** until operator production packages, strict
  `bhs-run`, and independent manual review say otherwise.  

You can still **use this product in production testing** with real auth, durable
Postgres, workers, and real models — just keep claims honest.
