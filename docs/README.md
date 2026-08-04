# Documentation Index

**Product version:** `1.2.0` · **Tier:** T2 laptop-max · **claimable_100:** `false`

## Polished site (HTML)

Open in a browser (no build server required after `python scripts/build_docs_site.py`):

| Page | Path |
|------|------|
| **Home** | [site/index.html](site/index.html) |
| **Team setup** | [site/setup/index.html](site/setup/index.html) |
| **Help center** | [site/help/index.html](site/help/index.html) |
| **AI agents** | [site/agents/index.html](site/agents/index.html) |
| **Architecture** | [site/architecture/index.html](site/architecture/index.html) |
| **Presentations** | [site/presentations/index.html](site/presentations/index.html) |

Rebuild HTML from markdown sources:

```bash
python scripts/build_docs_site.py
```

## Markdown sources (canonical for edits)

| Topic | Path |
|-------|------|
| Team setup (00–12) | [setup/](setup/) — local → compose → farm → OIDC → Helm → validation → CLI/API → workers → providers → admin → release → security |
| Help (FAQ, troubleshooting, roles, glossary, decision tree, quick ref) | [help/](help/) |
| AI agent playbooks | [agents/](agents/) · root [AGENTS.md](../AGENTS.md) |
| Architecture (overview, honesty, data-flow, topology, security) | [architecture/](architecture/) |
| Product release notes | [releases/v1.2.0.md](releases/v1.2.0.md) |
| ZRC T2 certification | [certification/zrc-report-20260729.md](certification/zrc-report-20260729.md) |
| Operator one-pager | [certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md](certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |
| Fidelity ladder | [certification/zrc-evidence-20260729/fidelity-ladder.md](certification/zrc-evidence-20260729/fidelity-ladder.md) |
| BHS truth | [../BHS_STATUS.md](../BHS_STATUS.md) |
| Next session | [next-session.md](next-session.md) |
| OpenAPI | [api/openapi.json](api/openapi.json) |
| ADRs | [adr/README.md](adr/README.md) |
| Live providers | [live-provider-setup.md](live-provider-setup.md) |
| Local stack runbook | [local-stack-runbook.md](local-stack-runbook.md) |
| Upgrade / rollback runbook | [runbooks/upgrade_rollback.md](runbooks/upgrade_rollback.md) |
| Incident response runbook | [runbooks/incident_response.md](runbooks/incident_response.md) |
| Production-test readiness | [aep-remediation/20260730-arch-aep-exhaust/e2e-validation/production-test-readiness/](aep-remediation/20260730-arch-aep-exhaust/e2e-validation/production-test-readiness/) |
| Auth roadmap | [auth-security-roadmap.md](auth-security-roadmap.md) |
| Capability inventory | [v1-input-output-capability-inventory.md](v1-input-output-capability-inventory.md) |
| Conventions / brutal honesty | [conventions/](conventions/) |

## Presentations (HTML decks)

| Deck | File |
|------|------|
| Product overview | [site/presentations/01-product-overview.html](site/presentations/01-product-overview.html) |
| Team stand-up | [site/presentations/02-team-standup.html](site/presentations/02-team-standup.html) |
| AI agents | [site/presentations/03-ai-agents.html](site/presentations/03-ai-agents.html) |
| Architecture | [site/presentations/04-architecture.html](site/presentations/04-architecture.html) |
| Operations | [site/presentations/05-operations.html](site/presentations/05-operations.html) |
| Security & honesty | [site/presentations/06-security-honesty.html](site/presentations/06-security-honesty.html) |

## Historical / campaign artifacts

Dated audits, goal narratives, phase ledgers, and AEP packages remain under
`docs/` and `docs/aep-remediation/`. Their dates and SHAs define the baseline
they describe; prefer the **polished site** and **1.2.0 / ZRC T2** docs for
current stand-up.

| Historical topic | Example entry |
|------------------|---------------|
| Operational validation goals | [goal-narrative-operational-validation-2026-07-28.md](goal-narrative-operational-validation-2026-07-28.md) |
| Operator unblock packets | [operator-unblock-packets.md](operator-unblock-packets.md) |
| Draft public v1 ceremony | [releases/v1.0.0-draft.md](releases/v1.0.0-draft.md) (still operator-gated; product number is **1.2.0**) |
| ARCH-AEP packages | [aep-remediation/](aep-remediation/) |
