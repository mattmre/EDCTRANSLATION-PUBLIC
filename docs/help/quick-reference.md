# Quick Reference — EDC_TRANSLATION v1.2.0

One-screen cheat sheet. Run from **repo root** with `.venv` active unless noted.
Prefer `.venv/bin/python` when present.

| Field | Value |
|---|---|
| Product | **1.2.0** · `edc_translation.version.VERSION` |
| Honesty tier | T2 laptop-max |
| `claimable_100` | **false** until strict `bhs-run` **and** real packages **and** manual review |
| Python | `>=3.11,<3.15` (prefer 3.11/3.12) |
| Contracts | in: `document-bundle-v1` · out: `translation-bundle-v1` |

Help: [index](index.md) · [FAQ](faq.md) · [troubleshooting](troubleshooting.md) · [decision tree](decision-tree.md)  
Agents: [AGENTS.md](../../AGENTS.md) · [standup](../agents/standup-checklist.md) · [tooling](../agents/tooling-map.md)  
Status: [BHS_STATUS.md](../../BHS_STATUS.md) · [v1.2.0](../releases/v1.2.0.md)

---

## Setup series 00–12

| # | Doc | Use |
|---|---|---|
| 00 | [overview](../setup/00-overview.md) | Journey map, honesty, RACI, scorecard |
| 01 | [local-dev](../setup/01-local-dev.md) | Venv, install, pytest, CLI, local API |
| 02 | [docker-compose](../setup/02-docker-compose.md) | Compose file map + host ports |
| 03 | [farm-multihost](../setup/03-farm-multihost.md) | Farm DSN, multi-host beds (≠ multi-DGX) |
| 04 | [oidc-auth](../setup/04-oidc-auth.md) | Lab OIDC RS256/JWKS (≠ corporate IdP) |
| 05 | [helm-k8s](../setup/05-helm-k8s.md) | Chart lint/template/lab apply |
| 06 | [validation](../setup/06-validation.md) | Smoke, FPV, SKIPPED_GATES, bhs-run |
| 07 | [cli-and-api](../setup/07-cli-and-api.md) | CLI, OpenAPI, HTTP paths |
| 08 | [workers-and-queues](../setup/08-workers-and-queues.md) | Workers, leases, durable queues |
| 09 | [providers-and-engines](../setup/09-providers-and-engines.md) | Engines, live opt-in, language matrices |
| 10 | [admin-and-browser](../setup/10-admin-and-browser.md) | Admin UI, browser security |
| 11 | [release-and-publish](../setup/11-release-and-publish.md) | Artifacts, operator publish gates |
| 12 | [security-hardening](../setup/12-security-hardening.md) | Secrets, auth fail-closed, farm DSN |

---

## Commands

```bash
# Install
python3.11 -m venv .venv && source .venv/bin/activate
python -m pip install -U pip setuptools wheel && python -m pip install -e ".[dev]"
# optional: ".[dev,postgres,kafka,ct2]"
python -c "from edc_translation.version import VERSION; print(VERSION)"  # 1.2.0

# Smoke (deterministic wiring only — not quality)
python -m edc_translation.cli list-engines
python scripts/smoke_pipeline.py          # or: bash scripts/smoke.sh
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# Local process API (auth disabled by default)
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080 --reload
# GET /health /healthz /readyz

# Everyday gates
python -m ruff check .
python -m mypy --no-incremental edc_translation scripts/smoke_pipeline.py
python scripts/validate_phase_foundation.py
python -m pytest -q

# Compose (pick one stack; see ports)
docker compose -f docker-compose.local.yml up --build
# heavy bootstrap: ./scripts/bootstrap_overnight.sh

# Farm / FPV (laptop only)
python scripts/zrc_bootstrap_env.py && source .env.zrc   # → farm DSN
python scripts/farm_multihost_docker_bed.py
python scripts/multi_machine_scale_sim.py                # sim ≠ multi-DGX
python scripts/full_production_validation.py --skip-slow
# farm required: python scripts/full_production_validation.py --require-multi-machine

# Honesty / intake (expect non-claimable at T2)
python -m edc_translation.cli bhs-run --out bhs-manifest.json
python scripts/t3_intake_dry_run.py
# real packages only: python scripts/operator_evidence_intake.py ...

# Release surfaces (not publish authority)
python scripts/release_artifacts.py check-metadata
python -m build
helm lint helm/edc-translation && helm template edc-translation helm/edc-translation

# Docs site
python scripts/build_docs_site.py   # docs/site/

# Sidecar smoke (optional running stack)
# EDC_TRANSLATION_BASE_URL=http://127.0.0.1:18080 python scripts/sidecar_edcommander_smoke.py
```

Live providers: `export EDC_TRANSLATION_LIVE_SMOKE=1` + keys + **tiny** inputs/token caps.
Deep: [live-provider-setup](../live-provider-setup.md) · [smoke config](../../scripts/smoke.config.json.README.md)

---

## Host ports (compose — all bind `127.0.0.1`)

| Host port | local | single-machine | prod | local-data-plane (default) |
|---|:---:|:---:|:---:|:---:|
| **18080** | API | — | API | — |
| **18081** | MCP | — | — | — |
| **18082** | mock-llm | — | — | — |
| **18083** | — | — | — | API |
| **18084** | — | API | — | — |
| **18181** | — | — | — | outbox health |
| **18182** | — | — | — | worker health |
| **18183** | — | — | — | result-consumer health |
| **15432** | — | — | Postgres | — |
| **15433** | — | — | — | Postgres |
| **15434** | — | Postgres | — | — |
| **19092** | Redpanda | — | — | — |
| **19093** | — | — | — | Redpanda |

| Stack | File | Notes |
|---|---|---|
| Dev + mock LLM | `docker-compose.local.yml` | API:18080 MCP:18081 mock:18082; Postgres **not** published |
| S1 durable | `docker-compose.single-machine.yml` | API:18084 Postgres:15434 + worker |
| Prod-like laptop | `docker-compose.prod.yml` | API:18080 Postgres:15432; collides with local API port |
| Data-plane | `docker-compose.local-data-plane.yml` | API:18083 Postgres:15433 Kafka:19093; env overrides `EDC_TRANSLATION_INTEGRATION_*_PORT` |

Process API (no compose): `127.0.0.1:8080`. Health: `/health`, `/healthz`; readiness: `/readyz` (may 503 without deps).  
Jobs: `POST /api/v1/translation/jobs` → poll `GET …/jobs/{id}` → `GET …/jobs/{id}/bundle`. Sync: `POST /api/v1/translation/bundles`.  
Deep: [02-docker-compose](../setup/02-docker-compose.md) · [07-cli-and-api](../setup/07-cli-and-api.md)

---

## Env vars (operators / agents touch most)

| Variable | Role |
|---|---|
| `EDC_AUTH_MODE` | `disabled` \| `static` \| `standalone_jwt` \| `oidc` |
| `EDC_DEPLOYMENT_ENV` | `local` / staging / production — fail-closed with weak auth |
| `EDC_OIDC_ISSUER` / `EDC_OIDC_AUDIENCE` | Required when `oidc` |
| `EDC_OIDC_JWKS_URL` or `EDC_OIDC_JWKS_JSON` | JWKS source (lab ≠ corporate IdP) |
| `EDC_JWT_SECRET` | Required for `standalone_jwt` / session mint |
| `EDC_TRANSLATION_JOB_STORE_DIR` | File job store path |
| `EDC_TRANSLATION_JOB_BACKEND` / Postgres DSN | Durable jobs |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | Multi-host farm queue (**no default**) |
| `EDC_TRANSLATION_BATCH_ROOT` | Batch path jail under protected auth |
| `EDC_TRANSLATION_ENV_DISCOVERY_ROOTS` | Env name scan allowlist |
| `EDC_TRANSLATION_LIVE_SMOKE` | Must be exactly `1` for live model calls |
| `EDC_TRANSLATION_BASE_URL` | Sidecar smoke against a stack |
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` / `_MODEL_IDS` / `_API_KEY` | Local OpenAI-compatible endpoint |
| `EDC_TRANSLATION_LOCAL_DATA_PLANE_SMOKE` | Opt-in data-plane smoke |
| `RELEASE_AUTHORIZED` | Operator-only publish gate |

Compose stacks default `EDC_AUTH_MODE=disabled` and local-only passwords — wiring only.  
Deep: [04-oidc](../setup/04-oidc-auth.md) · [09-providers](../setup/09-providers-and-engines.md) · [12-security](../setup/12-security-hardening.md)

---

## Contracts (schema ids)

| Direction | Schema id | Paths |
|---|---|---|
| Input | `document-bundle-v1` | `schemas/document-bundle-v1.schema.json`, `edc_translation/schemas/` |
| Output | `translation-bundle-v1` | `schemas/translation-bundle-v1.schema.json`, `edc_translation/schemas/` |

Validate via `edc_translation.contracts` (`validate_payload`, `load_schema`).  
Fixtures: `tests/fixtures/edc_contracts/`. OCR is **contract-only** — never import OCR internals.  
Deep: [agents/contracts](../agents/contracts.md)

---

## Honesty one-liners

- **OCR:** consume `DocumentBundle v1` → emit `TranslationBundle v1`; no OCR package imports.
- **Live:** no network model call unless `EDC_TRANSLATION_LIVE_SMOKE=1` + tiny caps.
- **Mock / `deterministic_ci`:** wiring proof only — not production quality or live BHS.
- **Farm:** multi-host Docker / scale **sim** ≠ multi-DGX ≠ multi-node K8s production.
- **OIDC lab JWKS:** not corporate tenant IdP approval.
- **Compose green `/health`:** local product path only; auth disabled on checked-in stacks.
- **`claimable_100`:** false until strict `bhs-run` reports true **and** a valid manual reviewed score exists. Non-zero `bhs-run` at T2 is honest.
- **Packages:** never invent `production` / `approved_staging` evidence; intake fails closed without real dirs.
- **Publish:** no public PyPI/GHCR without operator `RELEASE_AUTHORIZED`.
- **Skips:** record `SKIPPED_GATES: <gate-id>: <reason>`. Under-claim; leave `HARD_BLOCK`s visible.
- **Certification:** machine emission keeps `certified: false`; campaign dirs under `docs/certification/` are not automatic claimability.

Authoritative tip: [BHS_STATUS.md](../../BHS_STATUS.md) · Rulebook: [brutal-honesty](../conventions/brutal-honesty-rulebook.md) (kit v3.7.1 / compat `v3.5`).

---

## Version stamp

```bash
grep -E '^VERSION' edc_translation/version.py   # VERSION = "1.2.0"
python -c "from edc_translation.version import VERSION; print(VERSION)"
```
