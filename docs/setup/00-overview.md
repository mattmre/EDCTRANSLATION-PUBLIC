# Setup overview — EDC_TRANSLATION v1.2.0

**Audience:** team leads, platform operators, app engineers, identity owners, and
QA standing up the product on a laptop, small lab farm, or local cluster
profile.  
**Product version:** `1.2.0`  
**Evidence tier:** **T2 laptop-max**  
**`claimable_100`:** **`false`** — remains false without real operator packages,
a strict `bhs-run` pass with `claimable_100: true`, **and** a valid manual
reviewed score artifact. Local pytest, compose, farm sims, and Helm renders do
**not** flip this flag.

This page is the **map for a team stand-up**. It does **not** authorize
production BHS claims, multi-DGX readiness, corporate IdP tenant approval, or
public registry publication.

| You need… | Go to |
|---|---|
| **End-user get started / use cases / cookbook** | **[docs/user/README.md](../user/README.md)** (preferred for app developers) |
| How to read this series | [How to use this series](#how-to-use-this-series) |
| Fresh machine / clean clone command path | [01-local-dev.md](01-local-dev.md) · [standup checklist](../agents/standup-checklist.md) |
| Local stack with Docker | [02-docker-compose.md](02-docker-compose.md) |
| Multi-host Docker farm / scale beds | [03-farm-multihost.md](03-farm-multihost.md) |
| Lab OIDC RS256 / JWKS bearer | [04-oidc-auth.md](04-oidc-auth.md) |
| Helm chart lint / template / lab apply | [05-helm-k8s.md](05-helm-k8s.md) |
| Gates, smoke, FPV, honesty review | [06-validation.md](06-validation.md) |
| CLI / HTTP API / client patterns | [07-cli-and-api.md](07-cli-and-api.md) |
| Workers, leases, durable queues | [08-workers-and-queues.md](08-workers-and-queues.md) |
| Engines, providers, live smoke | [09-providers-and-engines.md](09-providers-and-engines.md) |
| Admin UI / browser paths | [10-admin-and-browser.md](10-admin-and-browser.md) |
| Release identity / publish gates | [11-release-and-publish.md](11-release-and-publish.md) |
| Security hardening / secrets | [12-security-hardening.md](12-security-hardening.md) |
| Authoritative claimability truth | [BHS_STATUS.md](../../BHS_STATUS.md) |
| What 1.2.0 includes / refuses | [docs/releases/v1.2.0.md](../releases/v1.2.0.md) |
| Terms, paths, architecture | [glossary](../help/glossary.md) · [decision tree](../help/decision-tree.md) · [architecture](../architecture/overview.md) · [agents hub](../agents/README.md) |

---

## Table of contents

1. [What this product is](#what-this-product-is)
2. [Honesty boundaries (read first)](#honesty-boundaries-read-first)
3. [Version and tier snapshot](#version-and-tier-snapshot)
4. [Anti-goals](#anti-goals)
5. [How to use this series](#how-to-use-this-series)
6. [Setup series index (00–12)](#setup-series-index-0012)
7. [Journey map](#journey-map)
8. [Decision tree — which path when](#decision-tree--which-path-when)
9. [Roles and RACI](#roles-and-raci)
10. [Time estimates — stand-up days 0–5](#time-estimates--stand-up-days-05)
11. [Success scorecard](#success-scorecard)
12. [Where to go next](#where-to-go-next)

---

## What this product is

EDC_TRANSLATION is the **contract-first translation half** of the EDC split:

1. **Consume** `DocumentBundle v1` (OCR or any contract-compliant producer).
2. **Route / translate** under governance, auth, and provider policy.
3. **Emit** `TranslationBundle v1` (plus job/API/CLI/MCP surfaces and evidence).

OCR extraction and OCR custody live in `EDC_OCR`. This repo does **not** own OCR
internals. Interaction is **contract-only** — never import OCR package modules
or custody paths.

| Boundary | Contract | Schema locations | Meaning |
|---|---|---|---|
| Input | `DocumentBundle v1` | `schemas/document-bundle-v1.schema.json`, `edc_translation/schemas/` | Normalized document units from OCR or another producer |
| Output | `TranslationBundle v1` | `schemas/translation-bundle-v1.schema.json`, `edc_translation/schemas/` | Governed translation result with provenance and quality fields |
| OCR | External | — | Consume bundles only; do **not** import OCR package internals or custody paths |

Helpers: `edc_translation/contracts.py` (`validate_payload`, known schema set).  
Fixtures: `tests/fixtures/edc_contracts/`.  
Agent contract detail: [docs/agents/contracts.md](../agents/contracts.md).  
System map: [docs/architecture/overview.md](../architecture/overview.md).

### Product surfaces you may stand up

| Surface | Typical local entry | Notes |
|---|---|---|
| CLI | `python -m edc_translation.cli` / `edc-translation` | Translate, submit-bundle, list-engines, bhs-run — see [07](07-cli-and-api.md) |
| HTTP API | `uvicorn edc_translation.api:app` or compose API | Health/ready endpoints; auth mode env-driven — see [07](07-cli-and-api.md) |
| MCP tools | compose MCP port / product MCP surface | Lab wiring; not production claim by itself — [mcp-agent](../agents/mcp-agent.md) |
| Workers | compose worker services | Durable queue path when Postgres configured — see [08](08-workers-and-queues.md) |
| Admin | product admin surface (when enabled) | Browser tests may need Playwright Chromium — see [10](10-admin-and-browser.md) |
| Optional data plane | Postgres, Kafka/Redpanda, CT2, LLM providers | Extras and fail-closed env; live models opt-in — see [09](09-providers-and-engines.md) |

Default local validation uses **contract fixtures** and **deterministic**
providers (`deterministic_ci`). Live external providers remain opt-in behind
`EDC_TRANSLATION_LIVE_SMOKE=1` with **tiny inputs** and token caps. See
[docs/live-provider-setup.md](../live-provider-setup.md) and
[09-providers-and-engines.md](09-providers-and-engines.md).

### Canonical identity links

- [docs/releases/v1.2.0.md](../releases/v1.2.0.md) — include / exclude list
- [BHS_STATUS.md](../../BHS_STATUS.md) — claimability tip state
- [docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) — T2-plus unlock path only
- [AGENTS.md](../../AGENTS.md) / [CLAUDE.md](../../CLAUDE.md) — hard agent rules
- [docs/agents/README.md](../agents/README.md) — agent-operator documentation hub
- [docs/help/glossary.md](../help/glossary.md) — shared terminology
- [docs/architecture/overview.md](../architecture/overview.md) — system architecture

---

## Honesty boundaries (read first)

> **Hard posture for v1.2.0 stand-ups**  
> - `claimable_100` = **`false`** until strict `bhs-run` reports true **and** a
>   valid manual reviewed score exists.  
> - Multi-host Docker farm / multi-machine **sim** ≠ multi-DGX ≠ multi-node K8s
>   production cluster proof.  
> - OCR is **contract-only** (`DocumentBundle v1` in → `TranslationBundle v1` out).  
> - Live provider calls are **opt-in** (`EDC_TRANSLATION_LIVE_SMOKE=1`) with tiny
>   inputs — wiring green ≠ quality certification.  
> - Do **not** invent production / approved-staging packages to green intake.

Team stand-ups must keep the following claims **false or out of scope** unless
**real** operator packages and independent review change the record. Local green
is not production green. Terms such as “BHS”, “claimable_100”, and “farm” are
defined in [docs/help/glossary.md](../help/glossary.md).

| Claim | Status at v1.2.0 |
|---|---|
| Multi-DGX or multi-node production cluster proof | **Not claimed** — multi-host Docker farm and Helm assets are **not** multi-DGX production evidence |
| `claimable_100=true` / production BHS 100 | **False** without real production or approved-staging packages, live evidence where required, strict `bhs-run`, and a valid manual review score |
| Invented BHS / operator packages | **Forbidden** — empty or fake packages must fail intake; do not force claim flags |
| OCR as an in-repo subsystem | **No** — OCR is external and contract-only (`DocumentBundle v1` in) |
| Corporate IdP tenant approval | **Operator-gated** — local OIDC JWKS is **not** corporate SSO approval |
| Public PyPI / GHCR marketing release | **Operator-gated** — version number is product identity, not publication authority (`RELEASE_AUTHORIZED`) |
| Live provider quality certification | **Not claimed** without keys, opt-in smoke, and review artifacts |
| Hosted CI green as sole production proof | **Not sufficient** — CI is implementation evidence, not production/live lane |

**Rules of thumb**

- Treat completion claims as false until **runtime evidence** backs them
  (exit codes, HTTP status, artifact paths — not doc prose).
- Keep skipped gates explicit: `SKIPPED_GATES: <gate-id>: <reason>`.
- Do **not** claim BHS 100 from unit tests, mocks, deterministic engines, or
  Helm renders alone.
- A non-zero `bhs-run` while `claimable_100` is false is **honest**, not a
  harness crash.
- Brutal Honesty Kit: rulebook
  [`docs/conventions/brutal-honesty-rulebook.md`](../conventions/brutal-honesty-rulebook.md);
  kit index [`docs/conventions/brutal-honesty-kit/`](../conventions/brutal-honesty-kit/);
  installed release **v3.7.1** (compat path `v3.5`).

If a checklist item cannot be proven at runtime, leave it unclaimed. Evidence
emission templates: [docs/agents/evidence-emission.md](../agents/evidence-emission.md).

---

## Version and tier snapshot

| Field | Value |
|---|---|
| Product version | `1.2.0` |
| Runtime identity | `edc_translation.version.VERSION` |
| Suggested tag (operator only) | `v1.2.0` |
| Validated honesty tier | **T2 laptop-max** |
| T2-plus materials | Fidelity ladder + T3 intake dry-run (unlock path only) |
| `claimable_100` | **`false`** |
| Publication / tag / registry | Operator authority only (`RELEASE_AUTHORIZED`) |
| Python | `>=3.11,<3.15` (prefer 3.11 or 3.12) |

### What 1.2.0 includes for stand-up work

- Contract path: `DocumentBundle v1` → `TranslationBundle v1`
- Multi-host Docker farm + multi-machine scale beds + opt-in chaos reclaim
- Local OIDC RS256/JWKS API bearer auth
- Full production-validation harness (farm DSN when configured)
- ZRC T2 evidence packages; T2-plus ladder + T3 intake dry-run materials
- Fail-closed secrets / DSN / bootstrap patterns
- Shipped setup series **00–12** (core stand-up **01–06**, ops deep-dives **07–12**)

### What 1.2.0 does **not** claim

- Production BHS 100 / `claimable_100=true`
- Multi-DGX or multi-node K8s Ready as production cluster proof
- Corporate IdP tenant approval
- Live provider quality without keys
- Automatic PyPI / GHCR / public marketing publication

Full include / exclude list:
[docs/releases/v1.2.0.md](../releases/v1.2.0.md).

---

## Anti-goals

These are **explicit non-goals** for a normal team stand-up. Do not schedule or
claim them as stand-up day outcomes.

| Anti-goal | Why it is out of scope |
|---|---|
| Force `claimable_100=true` | Requires real production/approved-staging packages + strict `bhs-run` + manual reviewed score — not laptop mocks |
| Invent production / approved-staging / manual-score JSON packages | Fake packages are forbidden and must fail intake |
| Label Docker multi-host farm as “multi-DGX validated” | Farm is adaptive multi-VM stand-in on lab Docker networks |
| Treat Helm `values-production.yaml` render as production Ready | Templates ≠ live multi-node cluster proof |
| Claim corporate SSO / tenant IdP approval from local JWKS | Lab OIDC proves RS256 validation wiring only |
| Run unbounded live LLM spend “to prove quality” | Live smoke is opt-in, tiny input, budgeted (`EDC_TRANSLATION_LIVE_SMOKE=1`) |
| Import OCR internals or reimplement OCR in this repo | Contract-only boundary |
| Auto-publish to PyPI/GHCR from green pytest | Publication is operator-gated ([11](11-release-and-publish.md)) |
| Soft-DEFER a HARD_BLOCK without owner and unblock action | Honesty kit: residual blocks stay visible |
| Use historical OCR-remediation BHS tables as this product’s official score | See [BHS_STATUS.md](../../BHS_STATUS.md) tip state for current truth |

---

## How to use this series

The series is **two layers**:

| Layer | Numbers | Purpose |
|---|---|---|
| **Core stand-up** | **01–06** | Get a honest T2 laptop-max path green (or skip with `SKIPPED_GATES`) |
| **Ops deep-dives** | **07–12** | Optional after core: surfaces, queues, providers, admin, release, security |

Read **this page (00)** first for honesty and path choice. Then pick a track
below. Do not treat later numbers as higher claimability — **07–12 deepen ops;
they do not unlock production packages or multi-DGX**.

### Day-by-day reading order (recommended team stand-up)

| Day | Read | Do | Optional deepen |
|---|---|---|---|
| **0** | This page + [standup-checklist](../agents/standup-checklist.md) Phase 0 + [glossary](../help/glossary.md) skim | Name roles; preflight Python/git/Docker; start `SKIPPED_GATES` log | [decision-tree](../help/decision-tree.md) if path is unclear |
| **1** | [01-local-dev.md](01-local-dev.md) | Venv, `pip install -e ".[dev]"`, pytest slice, deterministic CLI / `smoke_pipeline.py` | [07](07-cli-and-api.md) for CLI/API flags while debugging |
| **2** | [02-docker-compose.md](02-docker-compose.md) | Compose local healthy; API `/health` / `/healthz` | [08](08-workers-and-queues.md) if workers/Postgres jobs are in scope |
| **3** | [03](03-farm-multihost.md) and/or [04](04-oidc-auth.md) **or skip** | Farm beds **or** `SKIPPED_GATES: farm_…`; OIDC accept/reject **or** skip | [12](12-security-hardening.md) when hardening secrets/auth together with OIDC |
| **4** | [05](05-helm-k8s.md) optional + start [06](06-validation.md) | `helm lint` / `helm template`; lab apply only if owned | [11](11-release-and-publish.md) if packaging identity is in the checkpoint |
| **5** | [06-validation.md](06-validation.md) + scorecard on this page | Required scorecard rows; honesty closeout; residual HARD_BLOCKs | [09](09-providers-and-engines.md) only if budgeted live smoke; [10](10-admin-and-browser.md) if admin UI is in scope |

### Compressed reading orders

| Goal | Read in order | Skip (with notes) |
|---|---|---|
| **Minimum viable stand-up** | 00 → 01 → 06 (core rows) | 02–05, 07–12 unless something fails |
| **Recommended team stand-up** | 00 → 01 → 02 → 06 (+ scorecard) | 03–05 unless required; skim 07–08 as needed |
| **Full lab advanced** | 00 → 01–06 in path order → optional 07–12 by topic | Nothing required beyond what the scorecard needs; every skip explicit |
| **Agent / sidecar consumer** | 00 honesty → [agents README](../agents/README.md) → [contracts](../agents/contracts.md) → 01 smoke → 07 API/client | Farm/Helm unless integrating those surfaces |
| **Security review** | 00 honesty → 04 → 12 → 06 honesty scorecard | Do not claim corporate IdP from lab JWKS |
| **Release packaging review** | 00 → 06 P2 surfaces → 11 | No auto-publish; `RELEASE_AUTHORIZED` only |

### Role-based reading order

| Role | Must read | Then as needed |
|---|---|---|
| **Lead** | 00 (honesty, RACI, scorecard), [releases/v1.2.0](../releases/v1.2.0.md), [BHS_STATUS](../../BHS_STATUS.md) | 06 closeout; [OPERATOR_T2PLUS](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) only with real packages |
| **App** | 00 → 01 → 07; contracts via [agents/contracts](../agents/contracts.md) | 02, 08, 09 for stack/providers; 10 for admin |
| **Platform** | 00 → 02 → 03 → 05 → 08 → 12 | 04 when wiring auth into compose/farm; 06 for gate commands |
| **Identity** | 00 honesty → 04 → 12 (auth sections) | 06 for OIDC test commands; never equate lab JWKS with tenant IdP |
| **QA** | 00 scorecard → 06 → [troubleshooting](../help/troubleshooting.md) | 01–05 for repro; 09–10 for provider/admin smoke; [evidence-emission](../agents/evidence-emission.md) |
| **Release / legal** | 00 anti-goals → 11 → 06 P2 | 12 for supply-chain/hardening notes |
| **AI agents** | [AGENTS.md](../../AGENTS.md) → [agents README](../agents/README.md) → 00 honesty → 01/06 | Extension: [extension-sidecar-guide](../agents/extension-sidecar-guide.md); tooling: [tooling-map](../agents/tooling-map.md) |

### Reading rules

1. **Honesty first** — if a later guide seems to imply production readiness, the
   callouts on this page win: `claimable_100=false` at T2 laptop-max.
2. **Core before deep-dive** — run 01 (and usually 02) smoke before spending
   hours in 08–12.
3. **Smallest path** — use the [decision tree](#decision-tree--which-path-when)
   and [docs/help/decision-tree.md](../help/decision-tree.md); do not run farm
   or Helm “because the table has a row.”
4. **Record skips** — deferred optional paths are success only when listed under
   `SKIPPED_GATES:`.

---

## Setup series index (00–12)

Work **top-down**. Later stages depend on earlier smoke green. Paths below are
relative to `docs/setup/`. **All of 00–12 are shipped** — none are reserved
placeholders.

### Full series (00–12) — all shipped

| # | Document | Status | Owner focus | Outcome |
|---|---|---|---|---|
| 00 | [00-overview.md](00-overview.md) (this page) | **Shipped** | Lead / all | Map, honesty, how-to-use, decision tree, RACI, scorecard |
| 01 | [01-local-dev.md](01-local-dev.md) | **Shipped** | App + platform | Venv, editable install, pytest, CLI, deterministic smoke, local API |
| 02 | [02-docker-compose.md](02-docker-compose.md) | **Shipped** | Platform | Compose stacks healthy; API reachable; local-only secrets fail closed when missing |
| 03 | [03-farm-multihost.md](03-farm-multihost.md) | **Shipped** | Platform + app | Multi-host farm lease fencing; optional farm Postgres DSN; scale/reclaim beds |
| 04 | [04-oidc-auth.md](04-oidc-auth.md) | **Shipped** | Identity + app | Local OIDC RS256/JWKS bearer; rejects unauthenticated calls when mode is `oidc` |
| 05 | [05-helm-k8s.md](05-helm-k8s.md) | **Shipped** | Platform | Chart lint/template/lab apply; **not** multi-node production Ready proof |
| 06 | [06-validation.md](06-validation.md) | **Shipped** | QA + all | Smoke, FPV/harness gates, explicit `SKIPPED_GATES`, no invented claim packages |
| 07 | [07-cli-and-api.md](07-cli-and-api.md) | **Shipped** | App + agents | CLI surface, OpenAPI/HTTP API, client patterns, auth headers |
| 08 | [08-workers-and-queues.md](08-workers-and-queues.md) | **Shipped** | Platform + app | Workers, leases, durable queues, reclaim, job lifecycle |
| 09 | [09-providers-and-engines.md](09-providers-and-engines.md) | **Shipped** | App + ML | Engines, providers, language matrices, live smoke opt-in |
| 10 | [10-admin-and-browser.md](10-admin-and-browser.md) | **Shipped** | App + QA | Admin UI, browser paths, language selectors, operator clicks |
| 11 | [11-release-and-publish.md](11-release-and-publish.md) | **Shipped** | Release + legal | Version identity, artifacts, SPDX/operator gates, no auto-publish |
| 12 | [12-security-hardening.md](12-security-hardening.md) | **Shipped** | Security + platform | Secrets, auth hardening, farm DSN fail-closed, threat boundaries |

Related agent/operator material outside this numbered series:

| Doc | Role |
|---|---|
| [docs/agents/README.md](../agents/README.md) | Agent-operator index |
| [docs/agents/standup-checklist.md](../agents/standup-checklist.md) | Command-level fresh-clone checklist |
| [docs/agents/contracts.md](../agents/contracts.md) | Contract field detail |
| [docs/agents/tooling-map.md](../agents/tooling-map.md) | scripts/, CLI, validators map |
| [docs/agents/mcp-agent.md](../agents/mcp-agent.md) | MCP stdio/HTTP tool surface |
| [docs/agents/evidence-emission.md](../agents/evidence-emission.md) | SKIPPED_GATES and closeout templates |
| [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md) | Building consumers / sidecars |
| [docs/help/glossary.md](../help/glossary.md) | Shared terminology |
| [docs/help/decision-tree.md](../help/decision-tree.md) | Choose compose / OIDC / farm / claim path |
| [docs/help/troubleshooting.md](../help/troubleshooting.md) | Failure recovery |
| [docs/help/team-roles.md](../help/team-roles.md) | Role definitions beyond stand-up RACI |
| [docs/local-stack-runbook.md](../local-stack-runbook.md) | Deeper compose local stack notes |
| [docs/architecture/overview.md](../architecture/overview.md) | System architecture |
| [docs/live-provider-setup.md](../live-provider-setup.md) | Opt-in live provider smoke |
| [OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | Operator T2+ residual unlock one-pager |

---

## Journey map

Work top-down. Stop on a failed gate; record skips instead of inventing passes.
Core path is **01 → (optional 02–05) → 06**. After core validation, **optional
ops paths 07–12** deepen surfaces without raising claimability.

```mermaid
flowchart TD
  start([Team stand-up kickoff]) --> honesty[Read honesty boundaries<br/>claimable_100 = false]
  honesty --> d0[Day 0: roles, hosts, access]
  d0 --> local[01 Local dev<br/>venv + editable install]
  local --> smoke1[Deterministic smoke<br/>list-engines + CLI translate]
  smoke1 --> branch{Need containerized<br/>stack or farm?}

  branch -->|No — laptop app only| valCore[06 Validation core<br/>pytest + smoke_pipeline]
  branch -->|Yes — local stack| compose[02 Docker Compose<br/>API healthy]
  compose --> farmQ{Need multi-host<br/>lease / scale beds?}
  farmQ -->|No| oidcQ
  farmQ -->|Yes| farm[03 Farm multi-host<br/>FARM_DSN required]
  farm --> oidcQ{Need API bearer<br/>auth in lab?}

  oidcQ -->|No — auth disabled lab| helmQ
  oidcQ -->|Yes| oidc[04 OIDC JWKS<br/>local issuer only]
  oidc --> helmQ{Need chart / kind<br/>lab profile?}

  helmQ -->|No| valFull[06 Validation report<br/>SKIPPED_GATES explicit]
  helmQ -->|Yes| helm[05 Helm lint/template<br/>optional lab apply]
  helm --> valFull
  valCore --> valFull

  valFull --> scorecard[Success scorecard<br/>required rows green]
  scorecard --> done([Stand-up complete<br/>T2 laptop-max honest])
  scorecard -.->|Only with real packages| t2plus[OPERATOR_T2PLUS unlock<br/>not invent packages]

  scorecard --> opsQ{Need ops deep-dives<br/>after core?}
  opsQ -->|No| done
  opsQ -->|Yes — surfaces| cliapi[07 CLI and API]
  opsQ -->|Yes — jobs| workers[08 Workers and queues]
  opsQ -->|Yes — models| providers[09 Providers and engines<br/>live smoke opt-in]
  opsQ -->|Yes — UI| admin[10 Admin and browser]
  opsQ -->|Yes — packaging| release[11 Release and publish<br/>operator gates only]
  opsQ -->|Yes — harden| security[12 Security hardening]

  cliapi --> opsNote[Still claimable_100 false<br/>multi-host ≠ multi-DGX]
  workers --> opsNote
  providers --> opsNote
  admin --> opsNote
  release --> opsNote
  security --> opsNote
  opsNote --> done

  style honesty fill:#3d1f1f,stroke:#c44,color:#fff
  style done fill:#1f3d2a,stroke:#3a8,color:#fff
  style t2plus fill:#2a2a1f,stroke:#aa8,color:#fff
  style opsNote fill:#3d1f1f,stroke:#c44,color:#fff
  style providers fill:#2a2a1f,stroke:#aa8,color:#fff
```

### Journey table (owners and outcomes)

| Step | Document | Owner focus | Outcome |
|---|---|---|---|
| Core 1 | [01-local-dev.md](01-local-dev.md) | App + platform | Editable install, unit/integration tests, CLI `list-engines`, deterministic smoke |
| Core 2 | [02-docker-compose.md](02-docker-compose.md) | Platform | Compose stack healthy; API reachable; local-only secrets fail closed when missing |
| Core 3 | [03-farm-multihost.md](03-farm-multihost.md) | Platform + app | Multi-host farm lease fencing; optional farm Postgres DSN; scale/reclaim beds when requested |
| Core 4 | [04-oidc-auth.md](04-oidc-auth.md) | Identity + app | Local OIDC RS256/JWKS bearer path; API rejects unauthenticated calls when mode is `oidc` |
| Core 5 | [05-helm-k8s.md](05-helm-k8s.md) | Platform | Chart templates/render for lab profiles; **not** multi-node production Ready proof |
| Core 6 | [06-validation.md](06-validation.md) | QA + all | Smoke pass, FPV/harness gates, explicit `SKIPPED_GATES`, no invented claim packages |
| Opt 7 | [07-cli-and-api.md](07-cli-and-api.md) | App + agents | CLI, OpenAPI/HTTP, client/auth header patterns documented and exercised |
| Opt 8 | [08-workers-and-queues.md](08-workers-and-queues.md) | Platform + app | Worker process, lease/reclaim, durable job lifecycle understood |
| Opt 9 | [09-providers-and-engines.md](09-providers-and-engines.md) | App + ML | Engine inventory; live smoke only with opt-in flag and tiny inputs |
| Opt 10 | [10-admin-and-browser.md](10-admin-and-browser.md) | App + QA | Admin UI and browser security paths exercised when in scope |
| Opt 11 | [11-release-and-publish.md](11-release-and-publish.md) | Release + legal | Version/artifact identity; publish remains operator-gated |
| Opt 12 | [12-security-hardening.md](12-security-hardening.md) | Security + platform | Secrets, auth, farm DSN fail-closed; threat boundaries listed |

Operator unlock path **after** laptop-max validation (production packages, live
keys, corporate issuer, multi-node cluster) lives in
[OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md).
That document is an unlock path, not a license to invent packages. Completing
**07–12** does **not** substitute for those operator packages.

---

## Decision tree — which path when

Use the smallest path that matches the question you must answer. Escalating
topology does **not** escalate claimability by itself. For longer trees, see
[docs/help/decision-tree.md](../help/decision-tree.md).

```mermaid
flowchart TD
  q1{Primary goal this week?}
  q1 -->|Develop package / fix bugs| pathLocal[01 Local dev only<br/>pytest + smoke_pipeline]
  q1 -->|Exercise API/MCP/worker wiring| pathCompose[02 Compose local or single-machine]
  q1 -->|Prove multi-host lease fencing| pathFarm[03 Farm + FARM_DSN]
  q1 -->|Prove lab bearer auth| pathOidc[04 OIDC + 01 or 02]
  q1 -->|Package for lab cluster| pathHelm[05 Helm after 01 smoke green]
  q1 -->|Gate a stand-up checkpoint| pathVal[06 Validation always]
  q1 -->|CLI/API/client integration| pathCli[07 after 01 smoke]
  q1 -->|Durable jobs / reclaim| pathW[08 after 02 or 03]
  q1 -->|Engine matrix / live sample| pathP[09 + live-provider-setup<br/>opt-in only]
  q1 -->|Admin UI / browser| pathA[10 after API healthy]
  q1 -->|Release identity / artifacts| pathR[11 + operator authority]
  q1 -->|Secrets / auth hardening| pathS[12 with 04]

  pathLocal --> claimNote[claimable_100 still false]
  pathCompose --> claimNote
  pathFarm --> claimNote
  pathOidc --> claimNote
  pathHelm --> claimNote
  pathVal --> claimNote
  pathCli --> claimNote
  pathW --> claimNote
  pathP --> claimNote
  pathA --> claimNote
  pathR --> claimNote
  pathS --> claimNote

  style claimNote fill:#3d1f1f,stroke:#c44,color:#fff
```

### Path chooser matrix

| Situation | Prefer | Skip or defer | Does **not** prove |
|---|---|---|---|
| First day on a clean laptop | **01** local-dev | Farm, Helm, live keys | Production readiness |
| Need HTTP API + mock LLM without k8s | **02** `docker-compose.local.yml` | Farm, production values | Multi-tenant auth hardening (compose often `EDC_AUTH_MODE=disabled`) |
| Need durable Postgres job path on one host | **02** single-machine compose · **08** for worker detail | Multi-DGX language | HA production Postgres |
| Need Kafka/outbox local integration | **02** `local-data-plane` compose · **08** | Claiming production data-plane | Hosted Kafka cluster ops |
| Need ≥2 hostnames lease fencing / reclaim | **03** farm multi-host | Calling it multi-DGX | Bare-metal multi-node cluster |
| Need multi-machine scale sim | **03** + scale scripts | Production autoscaler proof | KEDA production metrics lane |
| Need API reject/accept with RS256 tokens | **04** OIDC · **12** for hardening | Browser auth-code/PKCE (not in v1.2.0 path) | Corporate IdP tenant approval |
| Need chart version/image alignment check | **05** helm lint/template | Applying `values-production` without gates | Multi-node Ready cluster |
| Need kind/Desktop disposable profile | **05** kind-local values | Release-tag marketing | Chart = production proof |
| Closing stand-up with evidence | **06** validation always | Inventing packages to green `bhs-run` | `claimable_100=true` on T2 laptop alone |
| CLI flags, OpenAPI, Python client | **07** after 01 smoke | Treating docs as live auth proof | Production quality |
| Engine inventory / language matrices | **09** | Uncapped live spend | Official production quality score |
| Live model quality sample | **09** + [live-provider-setup](../live-provider-setup.md); `EDC_TRANSLATION_LIVE_SMOKE=1` | Running without budget | Certified quality without keys and review |
| Admin UI / browser security | **10** after API healthy | Skipping honesty scorecard | Corporate browser SSO |
| Version / SPDX / publish gates | **11** | Auto-publish from green pytest | Public release without `RELEASE_AUTHORIZED` |
| Secrets, DSN fail-closed, threat model | **12** | Softening fail-closed for convenience | Multi-DGX or tenant IdP approval |
| Real production packages exist | [OPERATOR_T2PLUS](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | Dry-run only if packages are fake | Laptop farm as production evidence |

### Local vs Compose vs Farm vs Helm (one screen)

| Dimension | Local (01) | Compose (02) | Farm (03) | Helm (05) |
|---|---|---|---|---|
| **Best for** | Fast feedback, unit tests, CLI contracts | Integrated API/worker/MCP on one machine | Shared-queue fencing across Docker hostnames | Manifest packaging / lab cluster profiles |
| **Min tools** | Python 3.11+, git | + Docker Compose | + Docker network + Postgres DSN | + Helm (+ kind optional) |
| **Auth default** | Often disabled for dev | Often `disabled` in compose files | Independent of farm bed | Profile-dependent; production values fail closed |
| **Typical time to first green** | 15–45 min | 30–90 min | 1–3 h (DSN + beds) | 30–120 min (template); longer for apply |
| **Honesty ceiling** | T2 local product path | Local/product E2E wiring | Multi-host farm evidence (not multi-DGX) | Render/lab apply evidence (not prod Ready) |
| **claimable_100** | false | false | false | false |

Deep-dives **07–12** sit on top of these topologies; they inherit the same
`claimable_100: false` ceiling unless operator packages and strict review
change [BHS_STATUS.md](../../BHS_STATUS.md).

---

## Roles and RACI

Assign clear owners **before day one**. Overlap is fine; silence is not.
Broader role notes: [docs/help/team-roles.md](../help/team-roles.md).

### Role definitions

| Role | Responsibility during stand-up |
|---|---|
| **Platform** | Host prerequisites, Docker/Compose, optional farm DSN, Helm/lab cluster access, secret plumbing that fails closed |
| **App** | Package install, API/CLI/worker config, provider routing defaults, deterministic and optional CT2 paths |
| **Identity** | Local OIDC issuer/audience/JWKS for lab; document what is *not* corporate IdP approval |
| **QA** | Smoke and harness execution, evidence capture, residual HARD_BLOCK tracking, refusal of false BHS claims |
| **Lead** (optional) | Checkpoint facilitation, scorecard sign-off, escalations to operator for packages/publish |

### RACI for stand-up checkpoints

*(A = accountable, R = responsible, C = consulted, I = informed)*

| Checkpoint | Platform | App | Identity | QA | Lead |
|---|---|---|---|---|---|
| Local install + pytest | C | **A/R** | I | C | I |
| Deterministic product smoke | C | **A/R** | I | **R** | I |
| Compose smoke | **A/R** | C | I | **R** | I |
| Farm multi-host (optional DSN) | **A/R** | C | I | **R** | C |
| Local OIDC bearer | C | **R** | **A/R** | C | I |
| Helm template / lab apply | **A/R** | C | I | C | C |
| Validation report + honesty review | C | C | C | **A/R** | **A** |
| Refuse invented packages / multi-DGX wording | C | C | C | **A/R** | **A** |
| Live smoke budget (if any) | C | **R** | I | **R** | **A** |
| Operator T2-plus package intake | I | C | C | **R** | **A** (with operator) |
| CLI/API client patterns (07) | C | **A/R** | C | C | I |
| Workers / queues (08) | **A/R** | **R** | I | C | I |
| Providers / engines (09) | C | **A/R** | I | **R** | C |
| Admin / browser (10) | C | **A/R** | C | **R** | I |
| Release / publish gates (11) | C | C | I | C | **A** (with operator) |
| Security hardening (12) | **A/R** | C | **R** | C | C |

### Minimal staffing note

A single engineer can wear App + QA for a laptop-only stand-up (01 + 06). Add
Platform when Compose/Farm/Helm is in scope. Add Identity when enabling
`EDC_AUTH_MODE=oidc`. Do not skip the honesty review row even on a one-person
team.

---

## Time estimates — stand-up days 0–5

Estimates assume one competent engineer per role, a modern laptop, Docker
already installed when needed, and **no** production package work. Times are
**elapsed wall-clock for a focused stand-up**, not calendar guarantees.
Adjust for corporate laptop lockdown, slow clones, and missing Docker rights.

| Day | Focus | Primary docs | Typical elapsed | Exit signal |
|---|---|---|---|---|
| **Day 0** | Access, roles, honesty read, host preflight | This page; [standup-checklist](../agents/standup-checklist.md) Phase 0; [glossary](../help/glossary.md) | **0.5–2 h** | Roles named; Python/git/Docker presence known; `SKIPPED_GATES` log started |
| **Day 1** | Local install, tests, deterministic smoke | [01-local-dev.md](01-local-dev.md) | **2–6 h** | `pip install -e ".[dev]"` works; focused pytest green; `list-engines` + CLI translate or `smoke_pipeline.py` pass |
| **Day 2** | Compose stack (recommended) | [02-docker-compose.md](02-docker-compose.md) | **2–6 h** | Chosen compose project healthy; API health endpoints respond; secrets hygiene understood |
| **Day 3** | Optional farm +/or OIDC | [03-farm-multihost.md](03-farm-multihost.md), [04-oidc-auth.md](04-oidc-auth.md) | **3–8 h** (or **skip** with explicit skip notes) | Farm beds pass **or** `SKIPPED_GATES: farm`; OIDC accept/reject **or** `SKIPPED_GATES: oidc` |
| **Day 4** | Optional Helm lab + deeper gates | [05-helm-k8s.md](05-helm-k8s.md), [06-validation.md](06-validation.md) | **2–6 h** | `helm lint` / `helm template` green; optional kind apply recorded as lab-only |
| **Day 5** | Validation report, scorecard, honesty close | [06-validation.md](06-validation.md), this scorecard | **2–4 h** | Required scorecard rows green; residual blocks listed; **no** false `claimable_100` |

Optional **post-core** deep-dives (not required for stand-up success) typically
add **0.5–2 h each** when scoped: 07 CLI/API, 08 workers, 09 providers (longer
if live keys), 10 admin, 11 release review, 12 security pass.

### Compressed paths

| Path | Days | Contents |
|---|---|---|
| **Minimum viable stand-up** | 0–1 (+ partial 5) | Honesty + 01 local-dev + core 06 smoke/pytest |
| **Recommended team stand-up** | 0–2 + 5 | Above + 02 compose + full 06 report |
| **Full lab advanced** | 0–5 | All of 01–06 that apply; every skip explicit |
| **Full lab + ops deep-dives** | 0–5 + optional half-days | Above + selected 07–12 by role; claimability unchanged |

### Time sinks to budget

| Risk | Extra time | Mitigation |
|---|---|---|
| Python version outside 3.11–3.14 | +1–4 h | Install supported interpreter first |
| Docker not permitted on host | Blocks 02/03 | Stay on 01 + unit path; record skip |
| Farm DSN missing | Blocks 03 | Fail-closed is correct; do not embed passwords |
| Live provider curiosity | Unbounded | Keep `EDC_TRANSLATION_LIVE_SMOKE` off unless budgeted; see [09](09-providers-and-engines.md) |
| Treating `bhs-run` non-zero as product failure | Confusion | Expected while `claimable_100` is false without packages |
| Reading 07–12 before 01 smoke | Wasted days | Core path first; deep-dives after |

---

## Success scorecard

A stand-up is **successful** when the **required** rows are true and recorded.
It is **not** successful merely because the version string is `1.2.0`.

Score each row: **PASS** / **FAIL** / **SKIP** (with reason in
`SKIPPED_GATES:`).

### Required (minimum honest stand-up)

| ID | Criterion | Pass signal | Fail / anti-pattern |
|---|---|---|---|
| R1 | Product identity known | `edc_translation.version.VERSION == "1.2.0"`; release note open | Wrong version, silent fork identity |
| R2 | Local product smoke | `scripts/smoke_pipeline.py` and/or deterministic CLI `DocumentBundle v1` → `TranslationBundle v1` exits 0; command, host, git SHA recorded | “It should work” without runtime output |
| R3 | Honesty posture | `claimable_100` remains **false** unless strict `bhs-run` + real packages + manual review return true | Forced claim flags; invented packages |
| R4 | No multi-DGX wording | Farm/compose/helm results described as lab/farm/template only | “Multi-DGX validated” from Docker farm |
| R5 | OCR boundary | Contract-only language; no OCR internal imports | Coupling to OCR private modules |
| R6 | Roles named | At least App + QA (or one person explicitly dual-hatted) | No owner for honesty review |
| R7 | Journey step named | Completed at least **01 + 06**; compose strongly recommended | Random partial install with no map step |
| R8 | Skips explicit | Any deferred gate listed under `SKIPPED_GATES:` | Silent omission of farm/OIDC/helm |

### Recommended (strong team stand-up)

| ID | Criterion | Pass signal | Non-claim |
|---|---|---|---|
| C1 | Compose healthy | Documented compose file up; API health/ready OK | Not production multi-tenant auth |
| C2 | Focused pytest slice | Release metadata / OIDC / scale controller tests as in [06](06-validation.md) | Not full production suite proof alone |
| C3 | Validation report filed | Commands + outcomes captured for the team | Not public release authority |

### Optional lab advanced

| ID | Criterion | Pass signal | Non-claim |
|---|---|---|---|
| O1 | Farm DSN | Multi-host farm exercises succeed with `EDC_TRANSLATION_POSTGRES_FARM_DSN` | Not production HA Postgres proof; **not multi-DGX** |
| O2 | Local OIDC | `EDC_AUTH_MODE=oidc` accepts valid lab tokens and rejects bad/missing | Not corporate IdP tenant approval |
| O3 | Helm / K8s lab | Chart renders or applies on an agreed lab profile | Not multi-node Ready production cluster |
| O4 | Live provider smoke | Opt-in flag set, tiny input, budget approved | Not quality certification without keys and review |
| O5 | FPV multi-machine lane | FPV with `--require-multi-machine` when DSN configured | Not multi-DGX |
| O6 | T3 intake dry-run | `python scripts/t3_intake_dry_run.py` behaves honestly | Still **not** real production packages |
| O7 | CLI/API deep-dive | [07](07-cli-and-api.md) patterns exercised on local or compose API | Not production quality |
| O8 | Workers / queues | [08](08-workers-and-queues.md) durable path green when DSN present | Not multi-DGX job plane |
| O9 | Admin / browser | [10](10-admin-and-browser.md) smoke when UI in scope | Not corporate browser SSO |
| O10 | Security hardening pass | [12](12-security-hardening.md) checklist reviewed for lab profile | Not production pen-test certification |

### Honesty scorecard (must all stay honest)

| ID | Statement | Required value at T2 laptop-max |
|---|---|---|
| H1 | `claimable_100` | **`false`** |
| H2 | Multi-DGX claimed? | **No** |
| H3 | Production packages invented? | **No** |
| H4 | Local green raised production/live BHS? | **No** |
| H5 | Public publish authorized solely by stand-up? | **No** |
| H6 | OCR treated as contract-only? | **Yes** |
| H7 | Live smoke only behind opt-in flag? | **Yes** (or live smoke not run) |

### Example stand-up closeout block

Copy and fill:

```text
EDC_TRANSLATION stand-up closeout
product_version: 1.2.0
git_sha: <sha>
hosts: <names>
roles: platform=… app=… identity=… qa=…
journey_completed: 01,02,06   # example; add 07–12 only if exercised
required_scorecard: R1-R8 PASS
recommended: C1-C3 …
optional: O1 SKIP | O2 PASS | O7 … | …
SKIPPED_GATES: farm_multihost (no DSN); helm_apply (template only); live_provider_smoke (no keys)
claimable_100: false
multi_dgx_claimed: false
ocr_boundary: contract-only
live_smoke_opt_in: not_run | EDC_TRANSLATION_LIVE_SMOKE=1 with tiny input
evidence_paths:
  - <path-to-smoke-log-or-notes>
honesty_reviewer: <name>
```

Full agent return packet shape:
[docs/agents/evidence-emission.md](../agents/evidence-emission.md).

### Explicit non-goals for stand-up day (recap)

- Raising production/live BHS or forcing `claimable_100=true`
- Inventing production, approved-staging, or manual-score packages
- Claiming multi-DGX, corporate SSO, or public release authority
- Importing or reimplementing OCR inside this repo
- Treating completion of **07–12** as production claimability

---

## Where to go next

1. **How to read the series:** [How to use this series](#how-to-use-this-series).  
2. **Start implementation:** [01-local-dev.md](01-local-dev.md).  
3. **Command-level agent path:** [docs/agents/standup-checklist.md](../agents/standup-checklist.md).  
4. **Agent hub:** [docs/agents/README.md](../agents/README.md).  
5. **Architecture map:** [docs/architecture/overview.md](../architecture/overview.md).  
6. **Terms / path choice:** [glossary](../help/glossary.md) ·
   [decision-tree](../help/decision-tree.md).  
7. **Keep open:** [docs/releases/v1.2.0.md](../releases/v1.2.0.md) for include/exclude
   and operator release-test checklist.  
8. **Close with gates:** [06-validation.md](06-validation.md).  
9. **Ops deep-dives after core:** [07](07-cli-and-api.md) · [08](08-workers-and-queues.md)
   · [09](09-providers-and-engines.md) · [10](10-admin-and-browser.md) ·
   [11](11-release-and-publish.md) · [12](12-security-hardening.md).  
10. **Unlock only with real packages:**
    [OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md)
    — never invent packages.  
11. **Track claimability truth:** [BHS_STATUS.md](../../BHS_STATUS.md) at the
    repo root; local green is not production green.  
12. **Hard rules for agents:** [AGENTS.md](../../AGENTS.md),
    [CLAUDE.md](../../CLAUDE.md).

### Quick command anchors (detail in sibling docs)

```bash
# Day 1 anchors — see 01-local-dev.md
python3.11 -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m edc_translation.cli list-engines
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
python scripts/smoke_pipeline.py

# Day 2 anchor — see 02-docker-compose.md
docker compose -f docker-compose.local.yml up --build

# Day 5 honesty — see 06-validation.md / BHS_STATUS.md
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# nonzero while claimable_100 is false is expected without real packages

# Live providers — opt-in only; tiny inputs; see 09 + docs/live-provider-setup.md
# export EDC_TRANSLATION_LIVE_SMOKE=1
```

---

*Document scope: team stand-up overview for EDC_TRANSLATION v1.2.0.*  
*Sibling setup guides **00–12** are all shipped. **01–06** are the core
stand-up path; **07–12** deepen ops (CLI/API, workers, providers, admin,
release, security). Completing deep-dives does **not** invent production
packages, multi-DGX proof, or `claimable_100=true`.*  
*Honesty: `claimable_100=false`; multi-host Docker farm is not multi-DGX;
OCR is contract-only; live smoke is opt-in; Helm/lab is not production cluster
proof.*
