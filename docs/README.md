# Documentation Index

**Product version:** `1.2.0` · **License:** MIT · **claimable_100:** `false`
without operator production packages and independent manual review.

---

## Users — start here

| Guide | Path |
|-------|------|
| **User guide hub** | [**user/README.md**](user/README.md) |
| Getting started (install, first translate, API) | [user/01-getting-started.md](user/01-getting-started.md) |
| Concepts (DocumentBundle / TranslationBundle, jobs, auth) | [user/02-concepts-and-architecture.md](user/02-concepts-and-architecture.md) |
| Use cases (OCR sidecar, batch, agents, farm, air-gap, …) | [user/03-use-cases.md](user/03-use-cases.md) |
| Configuration reference (env, providers, rate limits) | [user/04-configuration-reference.md](user/04-configuration-reference.md) |
| API / CLI / MCP cookbook | [user/05-api-cli-mcp-cookbook.md](user/05-api-cli-mcp-cookbook.md) |
| Batch and scale (100k-doc style campaigns) | [user/06-batch-and-scale.md](user/06-batch-and-scale.md) |
| Deployment profiles (solo → Compose → Helm) | [user/07-deployment-profiles.md](user/07-deployment-profiles.md) |
| Troubleshooting | [user/08-troubleshooting.md](user/08-troubleshooting.md) |
| Staging / production **live testing** | [setup/13-staging-production-test-deploy.md](setup/13-staging-production-test-deploy.md) |
| Live provider opt-in | [live-provider-setup.md](live-provider-setup.md) |
| OpenAPI | [api/openapi.json](api/openapi.json) |
| Release notes | [releases/v1.2.0.md](releases/v1.2.0.md) |

---

## Operators — deeper stand-up series

| Topic | Path |
|-------|------|
| Setup overview (map) | [setup/00-overview.md](setup/00-overview.md) |
| Local dev | [setup/01-local-dev.md](setup/01-local-dev.md) |
| Docker Compose | [setup/02-docker-compose.md](setup/02-docker-compose.md) |
| Multi-host farm | [setup/03-farm-multihost.md](setup/03-farm-multihost.md) |
| OIDC auth | [setup/04-oidc-auth.md](setup/04-oidc-auth.md) |
| Helm / k8s | [setup/05-helm-k8s.md](setup/05-helm-k8s.md) |
| Validation gates | [setup/06-validation.md](setup/06-validation.md) |
| CLI and API | [setup/07-cli-and-api.md](setup/07-cli-and-api.md) |
| Workers and queues | [setup/08-workers-and-queues.md](setup/08-workers-and-queues.md) |
| Providers and engines | [setup/09-providers-and-engines.md](setup/09-providers-and-engines.md) |
| Admin and browser | [setup/10-admin-and-browser.md](setup/10-admin-and-browser.md) |
| Release and publish | [setup/11-release-and-publish.md](setup/11-release-and-publish.md) |
| Security hardening | [setup/12-security-hardening.md](setup/12-security-hardening.md) |

Help center: [help/](help/) (FAQ, glossary, decision tree, roles, troubleshooting).

Runbooks: [runbooks/](runbooks/) · ADRs: [adr/](adr/).

---

## Public product docs (numbered suite)

When present in the public mirror, the numbered guides complement the user hub:

| Doc | Topic |
|-----|--------|
| `docs/00-SYSTEM-BLUEPRINT.md` | System blueprint |
| `docs/02-QUICKSTART-5-MINUTE-SUCCESS.md` | Short quickstart |
| `docs/04-USE-CASES.md` | Use-case index |
| `docs/06-CONFIGURATION-REFERENCE.md` | Compact config tables |
| `docs/API-REFERENCE.md` | API overview |

Prefer **`docs/user/`** when both exist — it is the most complete user path for
1.2.0.

---

## HTML site (optional rebuild)

```bash
python scripts/build_docs_site.py
```

| Page | Path |
|------|------|
| Home | [site/index.html](site/index.html) |
| Setup | [site/setup/index.html](site/setup/index.html) |
| Help | [site/help/index.html](site/help/index.html) |

Some checkouts omit `docs/site/` until the builder is run.

---

## Honesty

Local deterministic paths, Compose, Helm templates, and unit tests prove
**product wiring**. They do not by themselves prove production BHS 100,
corporate IdP approval, multi-DGX, or auto-publish to public registries.
