# Help Center

**EDC_TRANSLATION** · product version **1.2.0** · ZRC T2 laptop-max tip ·
`claimable_100: false`

In-repo operator and agent help hub. These pages orient people and agents
without replacing authoritative product identity, BHS status, or certification
evidence. Prefer under-claim when pages disagree with
[BHS_STATUS.md](../../BHS_STATUS.md) or a dated certification report.

| Field | Value |
|---|---|
| Product version | `1.2.0` |
| Honesty tier | T2 laptop-max |
| `claimable_100` | `false` |
| Site entry | [docs/site/help/index.html](../site/help/index.html) |
| Full docs index | [docs/README.md](../README.md) |

---

## Primary help pages

Use Markdown when editing in-repo; use HTML when browsing the polished site
(rebuild with `python scripts/build_docs_site.py`).

| Topic | Markdown | Site HTML | When to use it |
|---|---|---|---|
| **Help hub (this page)** | [index.md](index.md) | [site/help/index.html](../site/help/index.html) | Catalog of help, setup 00–12, architecture, presentations, and status links. |
| **FAQ** | [faq.md](faq.md) | [site/help/faq.html](../site/help/faq.html) | Contracts, production readiness, **1.2.0 vs v1.0.0-draft ceremony**, local/Windows, setup map, Compose, OIDC, farm DSN, **MCP, workers, Kafka, CT2, Helm**, live smoke, BHS, OCR, agents, certification paths, optional extras. |
| **Troubleshooting** | [troubleshooting.md](troubleshooting.md) | [site/help/troubleshooting.html](../site/help/troubleshooting.html) | Symptom\|Cause\|Fix tables: imports, schema validation, auth 401/403, workers, Kafka, Helm render, OpenAPI, wheel/dirty tree, farm DSN, ports, BHS. |
| **Team roles** | [team-roles.md](team-roles.md) | [site/help/team-roles.html](../site/help/team-roles.html) | Who owns agent work vs operator/legal packages, reviews, and release authority. |
| **Glossary** | [glossary.md](glossary.md) | [site/help/glossary.html](../site/help/glossary.html) | Terms: BHS, claimable_100, DocumentBundle, TranslationBundle, farm, OIDC, ZRC, FPV, HARD_BLOCK, lanes. |
| **Decision tree** | [decision-tree.md](decision-tree.md) | [site/help/decision-tree.html](../site/help/decision-tree.html) | Which compose file; when OIDC/farm/live smoke; when `claimable_100` can be true; Helm vs Docker (Mermaid). |
| **Quick reference** | [quick-reference.md](quick-reference.md) | [site/help/quick-reference.html](../site/help/quick-reference.html) | Commands, env vars, ports, schema ids, and honesty one-liners on one screen. |

---

## How to choose a page

| If you need… | Open |
|---|---|
| An answer to a known question | [FAQ](faq.md) |
| A failing command or stack symptom | [Troubleshooting](troubleshooting.md) |
| RACI / who unblocks a HARD_BLOCK | [Team roles](team-roles.md) |
| A definition of a product or honesty term | [Glossary](glossary.md) |
| Compose / OIDC / farm / live smoke / claimability / Helm vs Docker | [Decision tree](decision-tree.md) |
| Copy-paste commands / env / ports | [Quick reference](quick-reference.md) |
| Fresh laptop install path | [Setup overview](../setup/00-overview.md) · [site/setup/](../site/setup/index.html) |
| Architecture / honesty / topology | [Architecture overview](../architecture/overview.md) · [site/architecture/](../site/architecture/index.html) |
| Leadership or workshop decks | [Presentations](../site/presentations/index.html) |
| Agent hard rules and stand-up | [AGENTS.md](../../AGENTS.md) · [site/agents/](../site/agents/index.html) |

---

## Setup series (00–12)

Numbered team stand-up path. Markdown is canonical for edits; Site HTML is the
polished browser view after `python scripts/build_docs_site.py`.

| # | Topic | Markdown | Site HTML |
|---|---|---|---|
| 00 | Overview / journey map | [00-overview.md](../setup/00-overview.md) | [setup/index.html](../site/setup/index.html) |
| 01 | Local development | [01-local-dev.md](../setup/01-local-dev.md) | [setup/local-dev.html](../site/setup/local-dev.html) |
| 02 | Docker Compose | [02-docker-compose.md](../setup/02-docker-compose.md) | [setup/docker.html](../site/setup/docker.html) |
| 03 | Multi-host farm | [03-farm-multihost.md](../setup/03-farm-multihost.md) | [setup/farm.html](../site/setup/farm.html) |
| 04 | OIDC auth (lab JWKS) | [04-oidc-auth.md](../setup/04-oidc-auth.md) | [setup/oidc.html](../site/setup/oidc.html) |
| 05 | Helm / Kubernetes lab | [05-helm-k8s.md](../setup/05-helm-k8s.md) | [setup/helm.html](../site/setup/helm.html) |
| 06 | Validation gates | [06-validation.md](../setup/06-validation.md) | [setup/validation.html](../site/setup/validation.html) |
| 07 | CLI and API | [07-cli-and-api.md](../setup/07-cli-and-api.md) | [setup/cli-api.html](../site/setup/cli-api.html) |
| 08 | Workers and queues | [08-workers-and-queues.md](../setup/08-workers-and-queues.md) | [setup/workers.html](../site/setup/workers.html) |
| 09 | Providers and engines | [09-providers-and-engines.md](../setup/09-providers-and-engines.md) | [setup/providers.html](../site/setup/providers.html) |
| 10 | Admin and browser | [10-admin-and-browser.md](../setup/10-admin-and-browser.md) | [setup/admin.html](../site/setup/admin.html) |
| 11 | Release and publish | [11-release-and-publish.md](../setup/11-release-and-publish.md) | [setup/release.html](../site/setup/release.html) |
| 12 | Security hardening | [12-security-hardening.md](../setup/12-security-hardening.md) | [setup/security.html](../site/setup/security.html) |

Related runbooks (outside the numbered series):

| Document | Purpose |
|---|---|
| [docs/local-stack-runbook.md](../local-stack-runbook.md) | Docker and process-local stack ports, Postgres/Kafka wiring, smoke checks. |
| [docs/live-provider-setup.md](../live-provider-setup.md) | Opt-in live providers; evidence limits. |
| [docs/auth-security-roadmap.md](../auth-security-roadmap.md) | Auth modes including OIDC RS256/JWKS. |
| [docs/observability-runbook.md](../observability-runbook.md) | Observability guidance. |
| [docs/runbooks/](../runbooks/) | Migrations, upgrade/rollback, incident response, manual review, supply chain. |

---

## Architecture

Markdown sources under [docs/architecture/](../architecture/); polished site under
[site/architecture/](../site/architecture/index.html).

| Topic | Markdown | Site HTML | When to use it |
|---|---|---|---|
| **Overview** | [overview.md](../architecture/overview.md) | [architecture/index.html](../site/architecture/index.html) | Layered product map, surfaces, what 1.2.0 wires and refuses to claim. |
| **Honesty boundaries** | [honesty-boundaries.md](../architecture/honesty-boundaries.md) | [architecture/honesty.html](../site/architecture/honesty.html) | What evidence may claim; HARD_BLOCK residuals; lanes. |
| **Data flow** | [data-flow.md](../architecture/data-flow.md) | [architecture/data-flow.html](../site/architecture/data-flow.html) | Request paths: API, batch, worker claim/complete, multi-host reclaim. |
| **Deployment topology** | [deployment-topology.md](../architecture/deployment-topology.md) | [architecture/deployment.html](../site/architecture/deployment.html) | Supported deploy shapes and what each proves vs must not claim. |
| **Security architecture** | [security-architecture.md](../architecture/security-architecture.md) | [architecture/security.html](../site/architecture/security.html) | Auth modes, secrets, farm/OIDC fail-closed, browser session boundaries. |

---

## Presentations

HTML slide decks for leadership, stand-up workshops, and agent onboarding.
Open in a browser; decks are informational, not production authorization.

| Deck | Path |
|---|---|
| **Index** | [site/presentations/index.html](../site/presentations/index.html) |
| 01 · Product overview | [01-product-overview.html](../site/presentations/01-product-overview.html) |
| 02 · Team stand-up | [02-team-standup.html](../site/presentations/02-team-standup.html) |
| 03 · AI agents | [03-ai-agents.html](../site/presentations/03-ai-agents.html) |
| 04 · Architecture | [04-architecture.html](../site/presentations/04-architecture.html) |
| 05 · Operations | [05-operations.html](../site/presentations/05-operations.html) |
| 06 · Security & honesty | [06-security-honesty.html](../site/presentations/06-security-honesty.html) |

---

## Polished site (HTML)

Open in a browser (no server required after a docs build):

```bash
python scripts/build_docs_site.py
```

### Section hubs

| Section | Path |
|---|---|
| **Home** | [site/index.html](../site/index.html) |
| **Help center (this hub)** | [site/help/index.html](../site/help/index.html) |
| **Team setup** | [site/setup/index.html](../site/setup/index.html) |
| **AI agents** | [site/agents/index.html](../site/agents/index.html) |
| **Architecture** | [site/architecture/index.html](../site/architecture/index.html) |
| **Presentations** | [site/presentations/index.html](../site/presentations/index.html) |

### Help pages

| Page | Path |
|---|---|
| FAQ | [site/help/faq.html](../site/help/faq.html) |
| Troubleshooting | [site/help/troubleshooting.html](../site/help/troubleshooting.html) |
| Team roles | [site/help/team-roles.html](../site/help/team-roles.html) |
| Glossary | [site/help/glossary.html](../site/help/glossary.html) |
| Decision tree | [site/help/decision-tree.html](../site/help/decision-tree.html) |
| Quick reference | [site/help/quick-reference.html](../site/help/quick-reference.html) |

### Setup pages (00–12)

| # | Path |
|---|---|
| 00 Overview | [site/setup/index.html](../site/setup/index.html) |
| 01 Local development | [site/setup/local-dev.html](../site/setup/local-dev.html) |
| 02 Docker Compose | [site/setup/docker.html](../site/setup/docker.html) |
| 03 Multi-host farm | [site/setup/farm.html](../site/setup/farm.html) |
| 04 OIDC auth | [site/setup/oidc.html](../site/setup/oidc.html) |
| 05 Helm / Kubernetes | [site/setup/helm.html](../site/setup/helm.html) |
| 06 Validation | [site/setup/validation.html](../site/setup/validation.html) |
| 07 CLI and API | [site/setup/cli-api.html](../site/setup/cli-api.html) |
| 08 Workers and queues | [site/setup/workers.html](../site/setup/workers.html) |
| 09 Providers and engines | [site/setup/providers.html](../site/setup/providers.html) |
| 10 Admin and browser | [site/setup/admin.html](../site/setup/admin.html) |
| 11 Release and publish | [site/setup/release.html](../site/setup/release.html) |
| 12 Security hardening | [site/setup/security.html](../site/setup/security.html) |

### Architecture pages

| Page | Path |
|---|---|
| Overview | [site/architecture/index.html](../site/architecture/index.html) |
| Honesty boundaries | [site/architecture/honesty.html](../site/architecture/honesty.html) |
| Data flow | [site/architecture/data-flow.html](../site/architecture/data-flow.html) |
| Deployment topology | [site/architecture/deployment.html](../site/architecture/deployment.html) |
| Security architecture | [site/architecture/security.html](../site/architecture/security.html) |

### Agent pages

| Page | Path |
|---|---|
| Agents index | [site/agents/index.html](../site/agents/index.html) |
| Contracts | [site/agents/contracts.html](../site/agents/contracts.html) |
| Stand-up | [site/agents/standup.html](../site/agents/standup.html) |
| Tooling map | [site/agents/tooling.html](../site/agents/tooling.html) |
| Extensions / sidecars | [site/agents/extensions.html](../site/agents/extensions.html) |

### Presentation decks

| Deck | Path |
|---|---|
| Index | [site/presentations/index.html](../site/presentations/index.html) |
| 01 Product overview | [site/presentations/01-product-overview.html](../site/presentations/01-product-overview.html) |
| 02 Team stand-up | [site/presentations/02-team-standup.html](../site/presentations/02-team-standup.html) |
| 03 AI agents | [site/presentations/03-ai-agents.html](../site/presentations/03-ai-agents.html) |
| 04 Architecture | [site/presentations/04-architecture.html](../site/presentations/04-architecture.html) |
| 05 Operations | [site/presentations/05-operations.html](../site/presentations/05-operations.html) |
| 06 Security & honesty | [site/presentations/06-security-honesty.html](../site/presentations/06-security-honesty.html) |

---

## Product and status

| Document | Purpose |
|---|---|
| [README.md](../../README.md) | System blueprint, quickstart, providers, batch and language surfaces. |
| [CHANGELOG.md](../../CHANGELOG.md) | Release notes; 1.2.0 and unreleased deltas. |
| [docs/releases/v1.2.0.md](../releases/v1.2.0.md) | Product identity, inclusions, and non-claims for 1.2.0. |
| [docs/releases/v1.0.0-draft.md](../releases/v1.0.0-draft.md) | Public-v1 ceremony checklist only (NOT RELEASED; product number is 1.2.0). |
| [BHS_STATUS.md](../../BHS_STATUS.md) | Authoritative BHS posture; lanes and claimability. |
| [docs/next-session.md](../next-session.md) | Current handoff and next external unlocks. |
| [docs/architecture/honesty-boundaries.md](../architecture/honesty-boundaries.md) | What evidence may claim and what it may not. |

---

## Certification and honesty

| Document | Purpose |
|---|---|
| [docs/certification/zrc-report-20260729.md](../certification/zrc-report-20260729.md) | ZRC T2 residual closeout report. |
| [docs/certification/zrc-evidence-20260729/](../certification/zrc-evidence-20260729/) | ZRC evidence tree (FPV, OIDC, multi-machine, T2-plus). |
| [OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | Operator unlock one-pager for T3 path. |
| [fidelity-ladder.md](../certification/zrc-evidence-20260729/fidelity-ladder.md) | Fidelity ladder / mechanism map. |
| [docs/conventions/brutal-honesty-rulebook.md](../conventions/brutal-honesty-rulebook.md) | Brutal Honesty Kit rulebook (v3.7.1). |
| [docs/evidence-templates/](../evidence-templates/) | Typed templates for real operator packages. |

---

## Contracts, agents, and contribution

| Document | Purpose |
|---|---|
| `schemas/document-bundle-v1.schema.json` | DocumentBundle v1 input schema. |
| `schemas/translation-bundle-v1.schema.json` | TranslationBundle v1 output schema. |
| [docs/agents/contracts.md](../agents/contracts.md) | Contract-first agent guide (in / out, validation, sidecars). |
| [docs/agents/standup-checklist.md](../agents/standup-checklist.md) | Fresh machine / clean clone stand-up. |
| [docs/agents/extension-sidecar-guide.md](../agents/extension-sidecar-guide.md) | Building consumers / sidecars. |
| [docs/agents/tooling-map.md](../agents/tooling-map.md) | Scripts, CLI entrypoints, validation tools. |
| [docs/agents/evidence-emission.md](../agents/evidence-emission.md) | SKIPPED_GATES, closeout packet, fidelity ladder. |
| [AGENTS.md](../../AGENTS.md) | Root agent hard rules, stand-up, extension boundaries. |
| [CLAUDE.md](../../CLAUDE.md) | Compact agent notes: evidence, OCR contract, BHS lanes, live smoke. |
| [CONTRIBUTING.md](../../CONTRIBUTING.md) | Dev setup, required local gates, PR rules. |
| [docs/README.md](../README.md) | Full documentation index. |

---

## Honest defaults

- **Version 1.2.0** is product identity for a validated laptop-max tip, not a
  production BHS 100 claim.
- **OCR interaction is contract-only:** DocumentBundle in, TranslationBundle out.
- **Live provider calls** stay opt-in behind `EDC_TRANSLATION_LIVE_SMOKE=1`.
- **Farm multi-machine proof** needs `EDC_TRANSLATION_POSTGRES_FARM_DSN`.
- **OIDC** uses `EDC_AUTH_MODE=oidc` with issuer, audience, and JWKS; corporate
  tenant approval remains external.
- **`claimable_100`** is only true after strict `bhs-run` reports it **and** a
  manual reviewed score artifact exists. Local pytest and mocks do not raise
  production/live BHS.

If a help page conflicts with `BHS_STATUS.md` or a dated certification report,
prefer the status and certification surfaces for claim posture.
