# EDC_TRANSLATION stand-up — team roles

**Product version:** `1.2.0`  
**Honesty tier:** T2 laptop-max  
**claimable_100:** `false` (honest default; strict `bhs-run` non-claimable without real packages + manual review)  
**Audience:** human stand-up and operator handoff after laptop-max T2  
**Related:** `docs/next-session.md`, `BHS_STATUS.md`, `docs/releases/v1.2.0.md`, `docs/operator-unblock-packets.md`, `AGENTS.md`, `docs/agents/standup-checklist.md`, `docs/runbooks/incident_response.md`

This page maps **who owns what**, **who unblocks which HARD_BLOCKs**, a **day-by-day stand-up week**, and the **RACI** for claim path work. It does **not** invent production evidence and does **not** raise BHS.

---

## Non-negotiable: do not invent packages

| Rule | Detail |
|------|--------|
| **Never invent** | Do not create, hand-edit, rebadge, or soft-label local/mock/Docker-farm artifacts as `production` or `approved_staging` evidence packages. |
| **Never force** | Do not set, patch, or document `claimable_100: true` unless a **real** strict `python -m edc_translation.cli bhs-run` manifest reports it **and** a valid independent manual reviewed score exists. |
| **Never substitute** | Empty directories, templates under `docs/evidence-templates/`, dry-run samples, `deterministic_ci` / mock LLM output, and chat assertions are **not** production packages. |
| **Who may drop real packages** | **Operator/legal only** (possession). Platform/SRE may supply env truth feeding packages; agents/QA/Eng run **intake tooling** only. |
| **When in doubt** | Leave residual **HARD_BLOCK** visible with UNBLOCK owner + action. Under-claim. Prefer `claimable_100: false`. |

Agent and human stand-up both treat package invention as a **stop-the-line** integrity failure (see Escalation).

---

## Residual HARD_BLOCK map (external possession)

Agent laptop-max work is **CLEAR**. Remaining claim/production gates need human or corporate possession. Every residual has exactly one **primary UNBLOCK owner**.

| Residual | Missing possession | Primary UNBLOCK owner | Secondary (after possession) | Forbidden substitute |
|----------|--------------------|------------------------|------------------------------|----------------------|
| **R1** | Typed `production` / `approved_staging` evidence packages + path to independent Tier-B score | **Operator/legal** | QA (manual score independence); Eng + AI-agent op (intake / `bhs-run` only) | Invented JSON, rebadged local/mock, hand-edited manifests |
| **R5** | Live provider API keys + spend budget + opt-in smoke authorization | **Operator/legal** (keys/budget) | QA executes smoke; Eng enforces `EDC_TRANSLATION_LIVE_SMOKE=1` + tiny caps | Keys in chat/PR; live calls without opt-in; mock as live quality |
| **Corporate IdP** (nested **R2**) | Real tenant issuer / audience / JWKS (or accepted ADR-0001 alternative) | **Identity** | Eng (product binding after accepted decision); Platform (secret mounts) | Local OIDC RS256/JWKS lab as corporate approval |
| Optional: multi-node / multi-DGX Ready | Real Ready cluster or hardware beyond Docker multi-host farm | **Platform/SRE** | QA (FPV evidence) | Docker farm PASS as multi-DGX |
| Optional: public publish / SPDX / tag | `RELEASE_AUTHORIZED`, license, registry authority | **Operator/legal** | — | Eng/agent self-authorize tag or publish |

**Residual card template** (required when any HARD_BLOCK is cited):

```text
RESIDUAL: <R1|R5|Corporate IdP|multi-node|publish|...>
MISSING: <possession that does not exist yet>
UNBLOCK_OWNER: <role from roster>
UNBLOCK_ACTION: <concrete ask>
AGENT_DOABLE_NOW: <yes/no + what, without inventing packages>
FORBIDDEN_SUBSTITUTE: <what not to fake>
claimable_100: false
```

Do not invent packages, force `claimable_100=true`, or treat local/mock/Docker farm as production BHS.

---

## Role roster (v1.2.0)

| Role | One-line mission | Owns possession of |
|------|------------------|--------------------|
| **Engineering lead** | Architecture, merge readiness, honesty gates, scope discipline | None external; owns **merge/docs honesty** |
| **Platform / SRE** | Environments, farm, observability, rollback, env-class truth | Ready cluster / multi-node hardware (optional residual) |
| **Identity** | Corporate IdP tenant binding; ADR-0001; group→role mapping | Corporate IdP decision + tenant metadata |
| **QA** | Test strategy, live smoke execution, independent manual review | Independent Tier-B process (not packages themselves) |
| **Operator / legal** | Evidence packages, keys, release authority, custody/residency | **R1 packages**, **R5 keys**, **publish/SPDX**, legal approvals |
| **AI-agent operator** | Agent lanes, residual cards, no fabrication, handoff truth | None; owns process hygiene and agent stop-lines |

---

## 1. Engineering lead

### Responsibilities

- Own product architecture, merge readiness, and scope discipline for `1.2.0`.
- Keep BHS lanes separate: local tests ≠ product E2E ≠ production/live.
- Prioritize agent-completable work only when external artifacts arrive; otherwise protect residual honesty (`OPEN_DEFER=0`, no soft-DEFER of HARD_BLOCKs).
- Gate PRs with local matrix / brutal-honesty validators; refuse same-session Tier-B self-score.
- Coordinate RACI when a residual spans roles (e.g. R1 intake + manual score).
- **Refuse** any PR, release note, or status doc that invents packages or forces `claimable_100`.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `README.md` | Product overview and local quickstart |
| `BHS_STATUS.md` | Authoritative claim posture |
| `docs/next-session.md` | Block flag and next operator actions |
| `docs/releases/v1.2.0.md` | What 1.2.0 includes / does not claim |
| `docs/planning/2026-07-29-zrc-full-capability-hard-plan.md` | Streams R1–R13 ownership |
| `docs/operator-unblock-packets.md` | What agents must not do alone |
| `docs/conventions/brutal-honesty-rulebook.md` | Scoring honesty rules |
| `AGENTS.md` | Stand-up sequence, hard rules, forbidden claims |

### HARD_BLOCKs this role unblocks

- **None by possession alone.** Engineering lead unblocks **implementation follow-through** after others supply packages/keys/IdP:
  - After R1 packages: run intake + wire evidence paths; **do not fabricate JSON**.
  - After R5 keys: ensure smoke stays opt-in (`EDC_TRANSLATION_LIVE_SMOKE=1`), tiny inputs/token caps.
  - After corporate IdP metadata: land remaining product binding if ADR-0001 decisions require code.

### Success signals

- Tip stays green on local re-verify (see `docs/next-session.md` commands).
- `claimable_100` remains `false` until strict manifest + manual review say otherwise.
- No overclaim language in release notes, PR bodies, or status docs.
- When packages arrive: intake rejects fakes; real packages produce a reviewed `bhs-run` outcome without score invention.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | Clone, venv, `pip install -e ".[dev]"`; read `AGENTS.md`, `BHS_STATUS.md`, `docs/releases/v1.2.0.md` | `list-engines` works; understand `claimable_100=false` |
| **D2** | Contract path: CLI translate + submit-bundle on fixtures; skim schemas | Valid DocumentBundle → TranslationBundle via `deterministic_ci` |
| **D3** | Local gates: ruff, pytest, smoke_pipeline, bhs-run (expect non-claimable) | Green everyday gates; honest bhs-run outcome |
| **D4** | PR policy: brutal-honesty validator path, merge checklist, residual map | Can state R1/R5/IdP owners without inventing unblock |
| **D5** | Shadow a residual handoff (R1 packet or next-session); optional API/OIDC lab | Written residual card with UNBLOCK owner/action |

---

## 2. Platform / SRE

### Responsibilities

- Run and harden environments: local stack, multi-host farm, staging/production K8s (when authorized), observability, backup/restore, rollout/rollback.
- Own cluster/kubeconfig, CNPG/Kafka/KEDA/GitOps/secret-manager runbooks in production-class envs.
- Provide **environment class truth** (`production` / `approved_staging` vs local) in evidence artifacts; **never relabel local as production**.
- Execute multi-node / multi-machine FPV and reclaim drills when hardware or Ready clusters exist.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `docs/local-stack-runbook.md` | Isolated Docker local stack |
| `docs/observability-runbook.md` | Metrics, probes, correlation boundaries |
| `docs/runbooks/upgrade_rollback.md` | Upgrade / fail-closed stop / rollback |
| `docs/runbooks/incident_response.md` | Triage and evidence checklist |
| `docs/runbooks/backup_restore.md` | Backup/restore drills |
| `docs/runbooks/cluster_kubeconfig.md` | Cluster access discipline |
| `docs/runbooks/rollout_smoke_rollback.md` | Rollout smoke |
| `docs/runbooks/translation-farm-ops.md` | Farm operations |
| `docs/runbooks/secret_manager.md` | Secrets surface |
| `docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md` | Fidelity ladder unlocks (R3 multi-node) |

### HARD_BLOCKs this role unblocks

| Residual | Unblock action |
|----------|----------------|
| Optional multi-node / R3-class | Supply Ready multi-node cluster or GPU farm; then FPV `--require-multi-machine` + reclaim |
| Staging/production evidence hosting | Provide env, kubeconfig, durable stores so **Operator/legal** can fill R1 packages (Platform supplies env; Operator/legal owns package **approval**) |
| Hosted CI (if required as evidence) | Billing/spending configuration so Actions can allocate runners |

### Success signals

- Local stack `/readyz` and farm DSN FPV PASS without secret leakage.
- Staging/production probes and backup/restore drills produce typed JSON with correct `environment` and `status`.
- No claim of multi-DGX or production cluster proof from Docker farm alone.
- Incident and upgrade runbooks leave auditable command/output artifacts.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | Local compose/stack from `docs/local-stack-runbook.md`; healthz/readyz | Stack up; secret-safe readiness names only |
| **D2** | Observability + incident_response walkthrough (tabletop) | Know pause/rollback owners; no secrets in logs |
| **D3** | Farm ops / multi-host path (optional DSN if available) | Document whether farm PASS is local-only |
| **D4** | Backup/restore + upgrade_rollback dry-run in lab | Artifacts with correct `environment` class |
| **D5** | Map staging/prod access boundaries; kubeconfig discipline | Clear list of what is **not** production proof yet |

---

## 3. Identity

### Responsibilities

- Own corporate IdP tenant selection and binding (issuer, audience, JWKS, client registration, group→role mapping).
- Complete **ADR-0001** decision response (OIDC vs LDAP vs signed proxy) without pasting secrets into PRs/chat.
- Map directory groups to product roles/scopes; fail closed on unknown groups.
- Distinguish **local OIDC RS256/JWKS product path (DONE)** from **corporate tenant approval (HARD_BLOCK)**.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `docs/adr/0001-external-identity-integration.md` | Options + decision template |
| `docs/operator-unblock-packets.md` §2 | Identity decision metadata only |
| `docs/runbooks/auth_provider.md` | Auth provider operations |
| `docs/auth-security-roadmap.md` | Security roadmap context |
| OIDC tests / env | `EDC_AUTH_MODE=oidc` + JWKS env (see release notes) |

### HARD_BLOCKs this role unblocks

| Residual | Unblock action |
|----------|----------------|
| **Corporate IdP** (nested R2) | Provide approved issuer/audience/JWKS (or LDAP bind endpoint + CA policy); complete ADR-0001 as `accepted` with immutable decision refs |
| Browser OpenID code+PKCE (if chosen) | Register redirect URIs, clients, logout policy; hand mapping refs to engineering |

**Do not** paste client secrets, bind passwords, tokens, or private keys into tickets/PRs.

### Success signals

- ADR-0001 decision block filled with status, SHA256 refs, mapping owner — secrets out of band.
- API accepts real corporate tokens against configured JWKS; unknown tenants get no scopes.
- Evidence card can truthfully split `product_oidc=DONE` and `corporate_tenant=DONE` only after live tenant validation.
- Local mock/OIDC laptop path remains available without pretending it is corporate approval.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | Read ADR-0001 + operator-unblock §2; local OIDC lab path | Can explain product OIDC DONE vs corporate HARD_BLOCK |
| **D2** | Run OIDC-focused tests; configure lab JWKS/issuer/audience | Bearer path green in lab; no secrets committed |
| **D3** | Draft decision metadata skeleton (no secrets) | Template fields ready for approver |
| **D4** | Group→role mapping design with Eng/QA (fail-closed unknowns) | Mapping owner + out-of-band ref plan |
| **D5** | If tenant available: bind and validate; else residual card | Corporate path DONE **or** explicit UNBLOCK path |

---

## 4. QA

### Responsibilities

- Own test strategy across unit, contract, local E2E, browser admin matrix, and opt-in live smoke.
- Execute and review smoke/regression after keys or packages land; keep token caps and tiny inputs.
- Protect **independent** manual / Tier-B review process (fresh reviewer; no same-agent self-score).
- Reject artifacts that use mock runtime as production live-smoke or local-staging-candidate as production evidence.
- **Never invent packages** to make intake or bhs-run green.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `docs/live-provider-setup.md` | Opt-in live smoke contract |
| `docs/runbooks/manual_review.md` | Independent review workflow |
| `docs/runbooks/live_smoke_gpu.md` | GPU/runtime smoke expectations |
| `docs/local-stack-runbook.md` | Product wiring stack |
| `docs/evidence-templates/` | Typed artifact shapes (templates ≠ packages) |
| `docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md` | R1 claimability commands |
| Phase 45 packets under `docs/phase45-*` | Manual score independence |

### HARD_BLOCKs this role unblocks

| Residual | Unblock action |
|----------|----------------|
| **R1** (partial) | Produce/validate **manual reviewed score** artifact; confirm independence and freshness gates — **not** the production packages themselves |
| **R5** (execution) | Run tiny live smokes once Operator supplies keys; attach reviewed non-mock runtime evidence |
| Product E2E lane | Supply non-mock local GPU/runtime or approved-provider live-smoke for product lane (still not production BHS alone) |

### Success signals

- Pytest and release smokes green on tip; live suite only when `EDC_TRANSLATION_LIVE_SMOKE=1`.
- Manual score artifact present, reviewed, SHA-bound; freshness check exit 0 when used.
- Live-smoke artifacts show `runtime.mock_runtime=false` (or equivalent) when claiming non-mock.
- Explicit `SKIPPED_GATES:` when a gate was not run — never silent skip.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | Pytest + smoke_pipeline; read BHS lanes and SKIPPED_GATES rule | Local green; can refuse production claims from mocks |
| **D2** | Contract fixtures + evidence templates | Know valid package shapes vs reject cases; templates are not packages |
| **D3** | Manual review runbook + independence rules | Can describe Tier-B freshness / no self-score |
| **D4** | Live-provider setup (docs only until keys); GPU smoke expectations | Checklist ready for R5 when keys land |
| **D5** | Shadow R1 handoff / intake dry-run | Dry-run rejects empty packages; residual card accurate |

---

## 5. Operator / legal

### Responsibilities

- Sole authority for production evidence packages, release authorization, license/SPDX, registry/PyPI visibility, and legal retention/residency approvals.
- Supply **R1** typed packages with `environment` ∈ {`production`, `approved_staging`} and `status` ∈ {`passed`, `approved`}.
- Supply **R5** provider keys and spend budget via secret channels (not chat/PR).
- Authorize git tag `v1.2.0`, `RELEASE_AUTHORIZED=true`, and publication only after policy preflight.
- Own custody, retention, residency, and BAA/zero-retention approvals where cloud engines are used.
- **Only this role may drop real R1 packages.** No agent or engineer may invent them.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `docs/operator-unblock-packets.md` | Full operator-only checklist |
| `docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md` | One-pager unlock path |
| `docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md` | R1 package fields + `bhs-run` |
| `docs/releases/v1.2.0.md` | Operator release-test checklist |
| `docs/live-provider-setup.md` | Key env vars (values never committed) |
| Phase 42 / 43 packets | Legal retention and cloud residency |
| `docs/phase30-claimability-exit-criteria.md` | Claimability exit criteria |

### HARD_BLOCKs this role unblocks

| Residual | Unblock action |
|----------|----------------|
| **R1** | Drop real packages + approve manual score path; run or commission `operator_evidence_intake.py` + strict `bhs-run` |
| **R5** | Issue API keys / budgets; set opt-in env for smoke only |
| Release / publish | Set release variables and create authorized tag; choose SPDX and visibility |
| Legal / residency / retention | Approve TSA, custody, residency, disposition artifacts |

### Success signals

- Intake dry-run still rejects empty/fake packages until real ones exist.
- With real packages: manifest `claimable_100: true` **and** valid manual review before any T3 / BHS 100 claim.
- No secrets in git; keys only in secret manager / local session env.
- Publication only when `RELEASE_AUTHORIZED=true` and policy preflight passes.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | OPERATOR_T2PLUS + operator-unblock packets + BHS_STATUS | Know external-only gates; no agent substitute for R1/R5 |
| **D2** | R1 package field requirements + evidence templates | Can list required environment/status fields; will not invent packages |
| **D3** | Secret channels for R5 keys; spend budget policy | Keys path defined **outside** git/chat |
| **D4** | Release checklist (tag, SPDX, visibility, RELEASE_AUTHORIZED) | Preflight list ready; no premature tag |
| **D5** | Legal/residency/retention owners; optional intake dry-run review | Custody owners named; dry-run still non-claimable if no packages |

---

## 6. AI-agent operator

### Responsibilities

- Run coding agents against this repo under brutal-honesty and OCR contract-only rules.
- Keep agents on laptop-max / implementation lanes; stop at external HARD_BLOCKs with UNBLOCK owner/action.
- **Never** instruct agents to invent production packages, raise `claimable_100`, or commit secrets (`.env.zrc`, keys).
- Prefer local gates; live provider calls only with explicit human opt-in flag and tiny caps.
- Maintain handoff truth in `docs/next-session.md` and certification evidence dirs.

### Setup / authority docs

| Doc | Why |
|-----|-----|
| `AGENTS.md` / `CLAUDE.md` | Contract-only OCR, BHS lanes, live smoke opt-in |
| `docs/agents/README.md` | Agent-operator index |
| `docs/agents/standup-checklist.md` | Fresh machine stand-up (phases 0–13) |
| `docs/next-session.md` | CLEAR/BLOCKED and residual list |
| `docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md` | What is already proven |
| `docs/conventions/brutal-honesty-rulebook.md` | No score gaming |
| `commands/bhs-loop.md` / `commands/README.md` | Loop + Tier-B handoff (fresh agent) |
| `docs/grok-machine-handoff-2026-07-14.md` | Machine transfer pattern (historical) |

### HARD_BLOCKs this role unblocks

- **None that require external possession.** AI-agent operator unblocks **agent execution capacity** and process hygiene:
  - Prep R1 handoff packs and reject-tests (already DONE for T2).
  - After humans drop packages/keys: run intake scripts, pytest, smokes, evidence capture **without fabricating results**.
  - Spawn **fresh** sub-agent for Tier-B when operator requests independent review automation — never same-session official score.

### Success signals

- Block flag stays honest: CLEAR for agent work; HARD_BLOCK only on external possession.
- Agents exit with residual cards that include UNBLOCK owner/action.
- No `claimable_100=true` without strict manifest + manual review evidence.
- Live smoke never runs without `EDC_TRANSLATION_LIVE_SMOKE=1`.

### Role onboarding (D1–D5)

| Day | Focus | Exit criteria |
|-----|--------|---------------|
| **D1** | AGENTS.md hard rules + stand-up sequence; agent notes | Can restate claimable_100 / OCR contract-only / live opt-in / no invent packages |
| **D2** | Smoke + translate fixtures with `deterministic_ci` | Product path green; no live calls |
| **D3** | Residual cards practice; next-session + OPERATOR_T2PLUS | Residual always has owner/action |
| **D4** | Communication norms (below); forbidden claim patterns | Review a sample agent PR for overclaim language |
| **D5** | bhs-run + t3 intake dry-run; handoff note | Honest false claimable_100; handoff doc accurate |

---

## Day-by-day team stand-up week (v1.2.0)

Coordinated schedule for a **first joint stand-up week**. Per-role D1–D5 tables above remain the deep track; this section is the **shared calendar**. Product identity throughout: **`1.2.0`**, `claimable_100: false` unless external unblocks land mid-week (they usually will not).

| Day | Team theme | All-hands outcome | Role leads (R) | Accountable (A) |
|-----|------------|-------------------|----------------|-----------------|
| **Day 0** (kickoff meeting, 45–60 min) | Residual HARD_BLOCK map + RACI Matrix B | Named human for each residual; no invented packages | All roles present | Eng lead (agenda) |
| **Day 1** | Identity stamp + local product path | Version `1.2.0` confirmed; `list-engines` + deterministic translate green | AI-agent op + Eng | Eng lead |
| **Day 2** | Local gates + contract fixtures | pytest / smoke_pipeline / contract path PASS or explicit FAIL | QA + Eng + AI-agent op | QA (gates), Eng (merge bar) |
| **Day 3** | Stack / farm / env-class truth | Compose or farm status recorded; **local ≠ production** labeled | Platform/SRE | Platform/SRE |
| **Day 4** | Auth + honesty dry-run | Local OIDC lab path known; `bhs-run` + intake dry-run show non-claimable | Identity (OIDC lab) + QA + AI-agent op | Eng lead (honesty) |
| **Day 5** | Residual close + handoff | Residual cards for R1 / R5 / IdP / publish; `next-session` accurate | Operator/legal (possession asks) + AI-agent op (handoff) | Operator/legal (R1/R5 asks), Identity (IdP) |

### Day-by-day detail

#### Day 0 — Kickoff (required before deep work)

1. Read aloud residual HARD_BLOCK map; assign **named** humans to UNBLOCK owners.  
2. Walk RACI Matrix B (R1 packages, R5 keys, IdP, publish) — confirm single **A** per row.  
3. Rehearse forbidden language: no “production ready” from local green; no invent packages.  
4. Point agents at `AGENTS.md` + `docs/agents/standup-checklist.md`.  

#### Day 1 — Product path

```bash
python -c "from edc_translation.version import VERSION; print(VERSION)"  # expect 1.2.0
python -m edc_translation.cli list-engines
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

Exit: contract path green; OCR boundary restated (DocumentBundle in / TranslationBundle out).

#### Day 2 — Local gates

```bash
python -m ruff check .
python -m pytest -q
python scripts/smoke_pipeline.py
```

Exit: green or tracked FAIL with owner; `SKIPPED_GATES` if suite truncated.

#### Day 3 — Stack and farm honesty

- Platform brings up local stack (`docs/local-stack-runbook.md`) or records skip.  
- If farm DSN configured: multi-host bed; else `SKIPPED_GATES: farm_multihost_dsn: not_configured`.  
- Explicit statement: Docker multi-host farm is **not** multi-DGX and **not** production cluster proof.

#### Day 4 — Auth lab + claimability honesty

```bash
python -m edc_translation.cli bhs-run --out bhs-manifest.json
# expect claimable_100 false; non-zero exit while non-claimable is honest
python scripts/t3_intake_dry_run.py
# expect still non-claimable without real production packages
```

Identity demonstrates product OIDC path **or** residual card for corporate IdP.  
**Do not invent packages** to flip dry-run or manifest.

#### Day 5 — Handoff and possession asks

1. Operator/legal: confirm R1 package field checklist and R5 secret channel (no values in chat).  
2. Identity: ADR-0001 metadata status or residual card.  
3. AI-agent op: update `docs/next-session.md` block flag and residual list.  
4. All roles: restate `claimable_100: false` unless real unblocks completed (rare on week 1).

### Stand-up week success bar

| Must be true by Day 5 | Must remain false / unclaimed |
|-----------------------|-------------------------------|
| Product version `1.2.0` | Production live BHS 100 |
| Local product path proven or FAILED with owner | `claimable_100: true` without packages + manual review |
| Residual cards with UNBLOCK owner/action | Multi-DGX from Docker farm |
| No secrets in git/chat | Corporate IdP DONE from lab JWKS alone |
| Intake dry-run still rejects empty packages | Public publish without Operator authority |

---

## Deep RACI (stand-up and claim path)

Legend: **R**esponsible (does the work), **A**ccountable (one neck; yes/no), **C**onsulted (two-way), **I**nformed (one-way).

### RACI rules for this product

1. Exactly **one A** per activity row. Shared A is a process bug — **split the activity** (see co-gate note below).  
2. **R** may be plural when work is parallel (e.g. env evidence vs score artifact); **A** still singular.  
3. Agents and AI-agent operators are often **R** for tooling and **never A** for production packages, keys, release tags, or corporate IdP acceptance.  
4. If a cell would require inventing packages, keys, or tenant secrets, the true **A** is external possession — leave HARD_BLOCK visible.  
5. **Honesty veto:** Engineering lead may refuse merge/docs overclaim; Operator/legal may refuse package approval; QA may refuse independent score. **None may invent** packages or force `claimable_100`.  
6. **Co-gate (not dual-A):** R1 claimability needs **two sequential gates** with different As — packages (Operator/legal) **then** independent score (QA). Both must pass; either may refuse. Do not collapse into one A.

### Matrix A — product delivery and local tip

| Activity | Eng lead | Platform/SRE | Identity | QA | Operator/legal | AI-agent op |
|----------|:--------:|:------------:|:--------:|:--:|:--------------:|:-----------:|
| Product scope / 1.2.0 identity | **A**/R | C | C | C | I | R (docs/code) |
| Merge policy / PR honesty gates | **A**/R | C | C | C | I | R (validators) |
| Everyday local gates (pytest, smoke) | A | C | I | **R** | I | R (automate) |
| Contract CLI translate / submit-bundle | **A**/R | I | I | R | I | R |
| Local stack compose / ports | C | **A**/R | I | C | I | R (scripts) |
| Multi-host farm ops (lab DSN) | C | **A**/R | I | R (evidence) | I | R (automate) |
| Observability / probes | C | **A**/R | I | C | I | C |
| Local OIDC RS256/JWKS product path | C | C | **A**/R | C | I | R (tests) |
| OCR boundary (contract-only) | **A** | I | I | R | I | R (enforce) |
| Agent handoff truth (`next-session`) | C | I | I | C | I | **A**/R |
| Refuse invented packages / forced claimable_100 | **A**/R (merge) | C | C | R (reject fakes) | **R** (only real packages) | R (stop agents) |

### Matrix B — residuals, claimability, release

| Activity | Eng lead | Platform/SRE | Identity | QA | Operator/legal | AI-agent op |
|----------|:--------:|:------------:|:--------:|:--:|:--------------:|:-----------:|
| Corporate IdP tenant selection | C | C | **A**/R | C | C | I |
| ADR-0001 decision metadata | C | C | **A**/R | C | C | I |
| Live provider keys + budget (R5) | C | I | I | C | **A**/R | I |
| Live smoke execution (tiny, opt-in) | C | C | I | **A**/R | C (budget) | R (scripted) |
| Production / approved_staging packages (R1) | C | R (env truth) | C | C | **A**/R | R (intake tooling only) |
| Manual / Tier-B reviewed score | C | I | I | **A**/R | C | R (fresh agent only) |
| Operator evidence intake | C | C | I | C | **A** | R (run scripts) |
| Strict `bhs-run` CLI run | C | C | C | R | C | **R** (or Eng R) — **A** Eng for honesty of reported outcome |
| Claimability decision (publishable claim) | C | C | C | C (score gate) | **A** (packages gate) | I |
| Env class labeling on artifacts | C | **A**/R | I | R | C | R (templates) |
| Multi-node / multi-DGX Ready claim | C | **A**/R | I | R | C | I |
| License / SPDX / visibility | C | C | I | C | **A**/R | I |
| Public tag `v1.2.0` / publish | C | C | I | C | **A**/R | I |
| Custody / residency / retention | C | C | I | C | **A**/R | I |
| Soft-DEFER of HARD_BLOCK | **A** (forbid) | C | C | C | C | R (refuse) |

### Matrix C — incidents and operations

| Activity | Eng lead | Platform/SRE | Identity | QA | Operator/legal | AI-agent op |
|----------|:--------:|:------------:|:--------:|:--:|:--------------:|:-----------:|
| Incident command (org-defined) | C | **A**/R | C | C | C | I |
| Pause deploy / contain | C | **A**/R | I | I | C | I |
| Rollback decision | C | **A**/R | I | C | C | I |
| Auth/token incident (rotate) | C | R | **A** | C | C | I |
| Credential exposure response | C | R | **A**/R | C | **A** (legal notice) | I (no secret paste) |
| Post-incident evidence package | C | **A**/R | C | R | C | R (sanitize capture) |
| Customer/legal notification | I | C | I | I | **A**/R | I |

### How to read co-gates and joint work

| Path | Gate 1 (A) | Gate 2 (A) | Who runs tooling (R) | Claim only if |
|------|------------|------------|----------------------|---------------|
| **R1 → claimable_100** | Operator/legal supplies real packages | QA independent manual score | AI-agent op / Eng run intake + `bhs-run` | Strict manifest `claimable_100: true` **and** valid manual review |
| **R5 → live quality evidence** | Operator/legal supplies keys/budget | QA executes tiny opt-in smoke | Eng enforces flag + caps | Non-mock runtime evidence; still not production BHS alone |
| **Corporate IdP DONE** | Identity accepts ADR-0001 + tenant | Eng lands binding if needed | Platform mounts secrets | Live tenant validation — not lab JWKS alone |

- **Packages without score** or **score without packages** → no publishable claim.  
- **Live smoke:** possession (keys) ≠ execution quality (QA) ≠ product flag policy (Eng).  
- **Intake scripts never create packages** — they validate or reject what Operator/legal drops.

---

## Communication norms (humans ↔ AI agents)

These norms apply to PRs, tickets, chat, agent sessions, and handoff docs. They complement `AGENTS.md` and the brutal-honesty rulebook.

### Shared channel hygiene

| Norm | Practice |
|------|----------|
| **Truth over momentum** | Prefer under-claim. Status language must match `BHS_STATUS.md` and residual cards. |
| **No invent packages** | Never ask or offer to “fill packages,” “make claimable_100,” or rebadge local as production. |
| **No secrets in agent context** | Keys, DSNs, tokens, JWKS private material, client secrets → secret manager or local gitignored env only. Never paste into PR bodies, issue comments, or agent prompts when avoidable. |
| **Artifact over assertion** | Link command + path + exit code. “Looks good” without artifact is not evidence. |
| **Lane labels** | Always name the lane: `local` · `product E2E` · `production/live`. Do not collapse lanes. |
| **SKIPPED_GATES explicit** | If a gate was not run, write `SKIPPED_GATES: ...`. Silent skip is a defect. |
| **Contract-only OCR** | Agents and humans discuss DocumentBundle / TranslationBundle only — no OCR internal imports. |
| **Live opt-in** | Agents must not enable live providers unless a human set `EDC_TRANSLATION_LIVE_SMOKE=1` and confirmed tiny caps. |
| **Residual cards** | Every HARD_BLOCK lists: residual id, missing possession, UNBLOCK owner, unblock action, what remains agent-doable. |

### Prompting and tasking agents

**Do**

- Point at exact paths (`schemas/`, fixtures, runbooks, residual ids R1/R5).
- Constrain scope: “implement X; do not touch claimability; leave HARD_BLOCK visible; do not invent packages.”
- Require exit evidence: pytest, smoke, intake dry-run, or `bhs-run` JSON path.
- Demand forbidden-claim self-check against `AGENTS.md` Forbidden claim patterns.
- Use fresh sessions for independent Tier-B / manual-review automation.

**Do not**

- Ask agents to “mark production ready,” “set claimable_100 true,” or “fill in packages so BHS hits 100.”
- Paste production package contents that include secrets; use redacted field lists.
- Reuse the same agent session that implemented the score as the official Tier-B reviewer.
- Instruct soft-DEFER of a HARD_BLOCK without named owner and action.
- Treat `deterministic_ci` / mock LLM output as quality or production live evidence.

### Agent output contract (minimum)

Every non-trivial agent handoff should include:

1. **What changed** (paths)  
2. **What was run** (commands + result)  
3. **Lane** (local / product / production)  
4. **Residuals** (if any) with UNBLOCK owner/action  
5. **Claims refused** (explicit non-claims if risk of overclaim)  
6. **Secrets check** (none committed / none requested in chat)  
7. **Packages check** (none invented; `claimable_100` still false unless proven)

### Human response to agents

| Agent says | Human does |
|------------|------------|
| Residual HARD_BLOCK with clear owner | Accept and route; do not push agent to invent unblock |
| Green local gates only | Acknowledge local only; do not rebadge as production |
| Requests keys / packages | Operator/legal path; out-of-band |
| Offers invented packages or forced claimable_100 | **Stop-the-line**; Eng lead + Operator/legal |
| Overclaim language in PR | Eng lead rejects; require rewrite citing BHS_STATUS |
| Same-session “official score” | QA rejects; restart with fresh reviewer |

### Preferred async surfaces

| Surface | Use for |
|---------|---------|
| PR description | Scope, gates run, non-claims |
| `docs/next-session.md` | Tip handoff / block flag |
| Certification evidence dirs | Dated artifacts only when real |
| Operator packets | External possession requests |
| Secret manager / break-glass channel | Keys and credentials |

---

## Escalation paths

Escalation is **not** a substitute for possession. If the blocker is external (packages, keys, corporate IdP, release authority), escalate to the possession owner — not to “make the agent try harder” or invent packages.

### Severity guide (stand-up context)

| Level | Meaning | Examples | First response |
|-------|---------|----------|----------------|
| **S0** | Safety / integrity / secret exposure | Keys in git; production data in logs; forced claimable_100; invented packages | Stop; rotate; Eng lead + Operator/legal; revoke commits/tags as needed |
| **S1** | Service down or data path broken (authorized env) | prod/staging unready; bad deploy; auth outage | Platform/SRE incident path; Identity if auth; pause deploys |
| **S2** | Claim / compliance integrity risk | Overclaim in release notes; mock as production evidence | Eng lead + QA refuse claim; Operator/legal if packages involved |
| **S3** | Delivery blocked on residual | Waiting R1/R5/IdP | Residual card → primary unblock owner; no fake workarounds |
| **S4** | Local tip regression | pytest/smoke red on laptop | Eng lead + AI-agent op; fix in agent lane |

### Path by residual / topic

```text
R1 packages missing
  → Operator/legal (A)
  → QA for manual score independence (when packages exist)
  → Eng lead / AI-agent op for intake + bhs-run only after drop
  ↛ Do not invent packages
  ↛ Do not escalate to Platform to “rename” local as production

R5 keys / budget
  → Operator/legal (possession)
  → QA executes smoke under opt-in
  → Eng lead enforces flag + caps
  ↛ Do not put keys in agent chat to “unblock faster”

Corporate IdP
  → Identity (A) via ADR-0001 metadata
  → Eng for product binding after accepted decision
  → Platform for runtime secret mounts
  ↛ Do not treat local JWKS lab as corporate approval

Multi-node / multi-DGX claim
  → Platform/SRE for Ready cluster/hardware
  → QA for FPV evidence
  ↛ Do not escalate farm Docker PASS as multi-DGX

Publish / tag / SPDX
  → Operator/legal only
  ↛ Eng/agent never self-authorize RELEASE_AUTHORIZED

Incident (service)
  → Platform/SRE commander (org process)
  → Identity if auth
  → Operator/legal if legal notice / customer impact
  → See docs/runbooks/incident_response.md

Honesty dispute (score / claim language)
  → Eng lead (merge/docs honesty) + QA (review independence)
  → Operator/legal if packages or public claims
  → Brutal honesty rulebook is the tie-break; under-claim wins
```

### Escalation ladders (people)

Use your org’s real roster; roles below are **function**, not job titles.

| Trigger | L1 (own it) | L2 (if stuck) | L3 (stop-the-line) |
|---------|-------------|---------------|--------------------|
| Local red tip | AI-agent op / Eng | Eng lead | — |
| Farm / stack outage (lab) | Platform/SRE | Eng lead | Operator if shared lab budget |
| Staging/prod outage | Platform/SRE IC | Eng + Identity as needed | Operator/legal (comms) |
| Secret in repo or chat | Discoverer + Platform/Identity rotate | Eng lead purge guidance | Operator/legal disclosure policy |
| Invented packages / false claimable_100 | Discoverer halt | Eng lead + Operator/legal | Freeze release narrative |
| False BHS / claimable language | QA or Eng lead reject | Eng lead + Operator | Freeze release narrative |
| Agent looping on HARD_BLOCK | AI-agent op stop | Eng lead re-scope | Operator if residual needs possession |
| Release authorization conflict | Operator/legal | — | Legal executive (org-defined) |

### Stop-the-line conditions (any role may call)

1. `claimable_100` or BHS 100 asserted without strict `bhs-run` + manual review.  
2. Production/approved_staging labels on local/mock/farm-only artifacts — **including invented packages**.  
3. Live provider calls without `EDC_TRANSLATION_LIVE_SMOKE=1` or beyond tiny caps.  
4. Secrets, tokens, or full DSNs committed or pasted into durable chat.  
5. Soft-DEFER of HARD_BLOCK without UNBLOCK owner and action.  
6. Same-session Tier-B / self-scored official BHS.

**Stop-the-line actions:** halt merge/publish language; open residual or incident; preserve evidence; do not “fix forward” by inventing packages.

### Escalation message template

```text
ESCALATION
level: S0|S1|S2|S3|S4
topic: R1|R5|IdP|incident|honesty|release|invented-packages|other
lane: local|product_e2e|production_live
summary: <one sentence>
evidence: <paths/commands/exit codes>
what we tried: <bullets>
unblock_owner: <role>
unblock_action: <concrete ask>
agent_doable_now: <yes/no + what>
secrets_involved: yes|no (never paste values)
packages_invented: yes|no (if yes → S0)
claims_refused: <list>
```

---

## Cross-role success dashboard (v1.2.0 tip)

| Signal | Expected now | Expected only after unblocks |
|--------|--------------|------------------------------|
| Product version | `1.2.0` | same |
| `claimable_100` | **`false`** | `true` only via strict manifest + manual review + real packages |
| Invented packages | **none** | still none — only real Operator drops |
| Local OIDC product path | DONE | — |
| Corporate IdP | HARD_BLOCK → Identity | Identity supplies tenant |
| Live provider quality | HARD_BLOCK_CREDS | Operator keys + QA smoke |
| Production BHS 100 | not claimed | R1 packages + lanes green |
| Multi-DGX / multi-node Ready | not claimed | Platform Ready cluster/hardware |
| Auto PyPI/GHCR publish | not claimed | Operator release authority |

---

## Forbidden (all roles)

- **Invent or rebadge** local/mock/farm artifacts as `production` / `approved_staging` packages.
- Force or hand-edit `claimable_100: true`.
- Same-session Tier-B / self-assigned official BHS.
- Commit secrets, provider keys, or corporate client credentials.
- Soft-DEFER a HARD_BLOCK without UNBLOCK owner and action.
- Claim multi-DGX or corporate IdP from laptop Docker farm + local JWKS alone.
- Instruct AI agents to bypass honesty, live-opt-in, or OCR contract boundaries.
- Escalate residual possession problems by inventing workarounds that fake evidence.
- Ask Platform to “rename” env class so intake accepts non-production artifacts.

---

## Quick links for first stand-up meeting

1. Status: `BHS_STATUS.md` + `docs/next-session.md`  
2. Operator one-pager: `docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`  
3. Unblock packets: `docs/operator-unblock-packets.md`  
4. This roles map: `docs/help/team-roles.md`  
5. Release identity: `docs/releases/v1.2.0.md`  
6. Agent hard rules: `AGENTS.md`  
7. Agent stand-up phases: `docs/agents/standup-checklist.md`  
8. Incident first path: `docs/runbooks/incident_response.md`  

### Suggested first-meeting agenda (45–60 min) — Day 0

1. Residual HARD_BLOCK map — owners confirm **named humans** (10 min)  
2. Deep RACI walkthrough on Matrix B (R1/R5/IdP/publish) + co-gate rules (15 min)  
3. **Do not invent packages** — one dry-run fail example, one residual card (10 min)  
4. Escalation ladders + stop-the-line conditions (10 min)  
5. Day-by-day team stand-up week commitments (5–10 min)  

---

*Document version aligned to product `1.2.0`. claimable_100 remains false until external R1 packages and independent manual review close under strict bhs-run. Inventing packages is never an acceptable unblock.*
