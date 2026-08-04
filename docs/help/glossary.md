# Glossary — EDC_TRANSLATION

**Product version:** `1.2.0`  
**Honesty tier:** **T2 laptop-max** · **`claimable_100: false`**  
**Audience:** operators, developers, QA, and AI agents  
**Authoritative claim posture:** [`BHS_STATUS.md`](../../BHS_STATUS.md)

Alphabetical terms used across product surfaces, certification packs, and agent
rules. Definitions are **honest**: local or surrogate proof is not silently
promoted to production claimability. When a page conflicts with
`BHS_STATUS.md` or a dated certification report, prefer those for claim status.

Related help: [index](index.md) · [faq](faq.md) · [troubleshooting](troubleshooting.md) ·
[team-roles](team-roles.md)

---

## A

### AEP (Architecture / ARCH-AEP)

**Architecture Evidence Protocol** residual audit and remediation cycle used to
find, fix, defer, or **HARD_BLOCK** architecture and product defects. Findings
are tracked by severity (**C**ritical / **H**igh / **M**edium / **L**ow — often
summarized as **CHML**). Packages and cycle summaries live under
`docs/aep-remediation/` and related certification trees (e.g. ZRC AEP clean
packages). A clean residual (`AEP_OPEN_CHML=0`) improves implementation hygiene
and supports T1/T2 campaign status; it does **not** by itself make
`claimable_100` true or invent production packages.

### approved_staging

Strict evidence **environment** class accepted by production/live BHS gates
alongside `production`. Typed JSON packages must set
`environment` ∈ {`production`, `approved_staging`} and
`status` ∈ {`passed`, `approved`}. Historical
`local-staging-candidate` artifacts do **not** satisfy the strict production
lane.

### ARCH-AEP

See **AEP**. “Arch-AEP” labels residual architecture audits and related
validators used in release-facing local gates.

### Argo CD / GitOps

Deployment packaging assets under `gitops/` (and related Helm/Ansible) for
operator-managed sync. Rendered or template-only GitOps material is packaging
evidence, not a live multi-cluster production proof by itself.

---

## B

### BHS (Brutal Honesty Score)

Lane-separated assurance score and evidence system. Lanes are kept separate:

| Lane | What it can mean | What it does not mean alone |
|---|---|---|
| **Local BHS** | Unit/integration tests, mocks, deterministic engines, local packaging | Production readiness or official 100 |
| **Product E2E** | Deployed local/stack product path evidence | Production/live lane closure |
| **Production/live BHS** | Operator/legal packages, real env class, live smoke, manual review | Inventable from chat or unit tests |

Authoritative tip narrative: [`BHS_STATUS.md`](../../BHS_STATUS.md). Numeric
historical tables in that file may be planning baselines; do not treat them as
a current independent official 100 claim for this repo.

### BHS_OFFICIAL

Official / ledger-facing BHS figure used in release governance. Must not be
self-lifted from local pytest alone. Honest lift requires external Tier-B
adjudication and matching artifacts.

### bhs-run

Strict CLI claimability runner:

```bash
python -m edc_translation.cli bhs-run --out bhs-manifest.json
```

Consumes typed evidence (local, product E2E, and production/live packages when
present) and emits a manifest that includes **`claimable_100`**. Implementation:
`edc_translation/bhs_evidence.py` and related CLI wiring.

Honest defaults for **v1.2.0 / T2**:

- Exit is often **nonzero** while `claimable_100` is false — that is **correct**,
  not a harness crash.
- Do **not** force `claimable_100: true` in manifests, docs, or PR bodies.
- Local pytest green, mocks, Helm templates, and Docker farm alone never make
  this command report claimable 100.
- Official BHS **100** also needs a valid **manual reviewed score** (Tier-B), not
  agent self-assessment.

### Brutal Honesty Kit (BHK)

Installed honesty rulebook and kit for completion claims, evidence gates, and
overclaim rejection. In this repo: **v3.7.1** public index under
`docs/conventions/brutal-honesty-kit/`; rulebook
`docs/conventions/brutal-honesty-rulebook.md`; compatibility implementation path
recorded as **`v3.5`**. Completion claims are false until runtime evidence backs
them.

### Bundles (batch flag)

Batch text-file job option. **`Bundles=true`** writes per-file
`TranslationBundle v1` JSON sidecars alongside outputs. **`Bundles=false`** still
writes text outputs, logs, and manifest data, without those JSON sidecars.

---

## C

### certified (TranslationBundle field)

Boolean on `TranslationBundle v1`. Machine emission keeps **`certified: false`**.
Do not claim certified output without an attributed human review path.

### CHML

Severity shorthand for open AEP residuals: **C**ritical, **H**igh, **M**edium,
**L**ow. Tip campaigns report `AEP_OPEN_CHML=0` when open product residuals in
that cycle are closed (external HARD_BLOCKs may remain).

### claimable_100

Boolean on the strict **`bhs-run`** manifest (and related guardrails): whether
an official BHS **100** may be claimed. For product **1.2.0** at honesty tier
**T2 laptop-max**, this remains **`false`**.

It may become true only when **all** of the following hold (honest minimum):

1. Typed `production` or `approved_staging` evidence packages with
   `environment` ∈ {`production`, `approved_staging`} and
   `status` ∈ {`passed`, `approved`}.
2. Reviewed non-mock live runtime smoke (or approved-staging equivalent) where
   the rubric requires it.
3. A valid **manual reviewed score** artifact (independent Tier-B review).
4. Strict `bhs-run` itself reports `claimable_100: true`.

**Not sufficient alone:** local pytest, mock LLM, `deterministic_ci`, Helm
template, Docker multi-host farm, multi-machine sim, chat, or agent
self-assessment. Never invent packages to force this flag. See
[`BHS_STATUS.md`](../../BHS_STATUS.md).

### CNPG (CloudNativePG)

Kubernetes operator packaging for PostgreSQL used in durable production-class
topologies. Helm/Ansible/GitOps may reference CNPG; template presence ≠ live
cluster proof.

### contracts / contract-first

Product design: validate against JSON Schema Draft 7 at the boundary. This
service **consumes** `DocumentBundle v1` and **emits** `TranslationBundle v1`.
Helpers: `edc_translation/contracts.py` (`validate_payload`, schema loaders).
Schemas: `schemas/` and packaged `edc_translation/schemas/`.

### custody / custody_chain_head

Integrity and chain-of-custody fields on bundles and related evidence APIs.
`custody_chain_head` ties a document or translation result into the custody
chain. Custody **backend** production proof (object lock, download audit, etc.)
is phase/operator evidence — local custody fields alone are not production BHS
closure.

### CT2 (CTranslate2)

Optional local neural MT runtime (`".[ct2]"` extra). Engines use configured
model directories (`TRANSLATION_CT2_MODEL_DIR` and related settings). Fail-closed
when models/directories are missing or unapproved. CT2 adapters and fake-runtime
tests prove wiring; they do not invent production model provenance.

---

## D

### DEFER / OPEN_DEFER

Residual status: work postponed with tracking. Soft-DEFER of a **HARD_BLOCK**
without an owner and unblock action is forbidden. Tip ZRC status targets
**`OPEN_DEFER=0`** (no open soft defers on laptop-max residuals).

### deterministic_ci

Local **deterministic** translation provider used for CI, smoke, and wiring
proof. Proves the DocumentBundle → TranslationBundle product path, not
production MT quality, live provider approval, or GPU readiness.

### DLQ (dead-letter queue)

Terminal failure sink for queue/Kafka fanout paths when work cannot be completed
or reprocessed under policy. Covered in phase Kafka/outbox evidence; live DLQ
behavior needs a real cluster to claim runtime production closure.

### DocumentBundle v1

**Input** contract for this product (JSON Schema Draft 7; schema id
`document-bundle-v1`). OCR or any contract-compliant producer emits JSON with
document identity, pages, spans, hashes, language and OCR metadata, custody
head, and artifact manifest.

| | |
|---|---|
| Schema | `schemas/document-bundle-v1.schema.json` (packaged twin under `edc_translation/schemas/`) |
| Fixtures | `tests/fixtures/edc_contracts/` |
| Validation | `edc_translation/contracts.py` (`validate_payload`, `load_schema`) |
| `schema_version` | must be `"document-bundle-v1"` — do not invent alternate values |

**EDC_TRANSLATION** validates and **consumes** DocumentBundle; it does **not**
own OCR extraction or import OCR package internals. Boundary:
DocumentBundle in → TranslationBundle out.

### dual-lane

Honesty pattern that separates **mock/deterministic** product lanes from
**live** provider lanes. Live remains blocked or skipped without keys and
`EDC_TRANSLATION_LIVE_SMOKE=1`; dual-lane reports must not present mock as live.

---

## E

### EDC (split)

Product split between **OCR** (`EDC_OCR` or equivalent) and **translation**
(`EDC_TRANSLATION`). Interaction is **contract-only** at DocumentBundle /
TranslationBundle. Do not couple repos via private Python imports.

### EDC_AUTH_MODE

Auth mode env for the API:

| Mode | Role |
|---|---|
| `disabled` | Local/dev; no bearer required |
| `standalone_jwt` | Local/test HMAC JWT and hashed API tokens — not external IdP evidence |
| `oidc` | Production-class RS256 bearer validation via issuer, audience, JWKS |
| `jwt_ldap` | Retired and rejected |

### EDC_TRANSLATION_LIVE_SMOKE

Opt-in gate for real network/provider model calls. Set to `1` only with
operator authorization; use tiny inputs and token caps (default smoke: one short
sentence, ≤64 tokens). Without it, live smoke stays fail-closed or skipped.

### EDC_TRANSLATION_POSTGRES_FARM_DSN

See **farm DSN**.

### engine / engine_provider

Translation backend selection and provenance block on outputs. Families include
deterministic/passthrough, CT2, local OpenAI-compatible, and gated cloud
adapters. `TranslationBundle.engine_provider` records id, family, local/cloud
flags, license, and retention class.

### ETM

**Enterprise / production-grade** certification campaign (e.g.
`docs/certification/etm-report-20260728.md`) covering farm, scale beds, KEDA
drills, sidecar smoke, and related evidence. ETM may report strong
local/product_e2e results while keeping **`production_live=0`** and
**`claimable_100=false`**.

### evidence package / evidence template

Typed JSON (and related) artifacts for BHS, phase acceptance, and operator
intake. Templates: `docs/evidence-templates/`. Real production packages must not
be invented; operators supply them under secure paths for intake + `bhs-run`.

---

## F

### fail-closed

Default safety posture: missing secrets, DSN, JWKS, model dirs, or live keys
cause refusal or skip rather than silent fallback that looks like production
success. Farm beds, OIDC incomplete config, and live smoke policy follow this.

### farm / multi-host Docker farm

Laptop-max **coordination bed**: multiple worker containers (or processes) with
**distinct Docker network hostnames**, a shared Postgres work queue, lease
fencing, and mid-job kill/reclaim without double-success. Adaptive multi-VM
stand-in on **one physical host**. Setup: `docs/setup/03-farm-multihost.md`.
Primary bed script: `scripts/farm_multihost_docker_bed.py`.

Honest labels:

| Claim | Allowed from farm alone? |
|---|---|
| `multi_host_docker_network_farm` evidence | Yes, when bed passes as labeled |
| Multi-host / multi_machine product path | Yes as **farm**, not production cluster |
| Multi-DGX hardware farm | **No** |
| Multi-node production K8s Ready | **No** |

See also **farm DSN**, **multi-host**, **multi_host_docker_network_farm**,
**multi_machine**.

### farm DSN

Shared Postgres connection string for multi-host Docker farm beds and FPV
multi-machine lanes:

```text
EDC_TRANSLATION_POSTGRES_FARM_DSN
```

Required; **no embedded default production credentials**. Scripts fail closed
if unset (`SKIPPED_GATES: farm_multihost_dsn: not_configured` when skipped).
Local single-machine compose passwords are not a vault/production credential
path. Related: `scripts/farm_multihost_docker_bed.py`,
`scripts/full_production_validation.py`, `scripts/zrc_bootstrap_env.py`.

### FDS

**Finalizing deferred sweep** certification pack (DONE vs HARD_BLOCK only). See
`docs/certification/fds-report-20260729.md` and `fds-evidence-20260729/`.

### fidelity ladder

T2-plus operator map that, for each residual which **cannot** fully close on the
laptop, records how far honesty can go without inventing production proof:

| Field | Meaning |
|---|---|
| **MECHANISM** | Real control path in product/ops |
| **SURROGATE** | Best laptop proof already run |
| **EVIDENCE** | Artifact paths (absolute when handoff) |
| **UNBLOCK_INPUT** | What the operator must bring (packages, keys, IdP, cluster, …) |
| **RE_RUN_CMD** | What to re-run after inputs land |
| **CLAIM_UPGRADE** | What may then be claimed (often still not `claimable_100`) |
| **FORBIDDEN** | Overclaims (e.g. Docker farm as multi-DGX) |

Canonical files:
`docs/certification/zrc-evidence-20260729/fidelity-ladder.md` and
`fidelity-ladder.json`; operator one-pager
`OPERATOR_T2PLUS.md`. **Surrogate PASS ≠ production claim.** Part of ZRC
**T2-plus**, not automatic T3.

### FPV (Full Production Validation)

Harness and certification campaign that runs product lanes (API, CLI/MCP, smoke,
scale, KEDA, multi_machine, sidecar, and related) and records pass/skip with
honest labels.

| | |
|---|---|
| Entry | `scripts/full_production_validation.py` |
| Farm-required multi-machine | `--require-multi-machine` with farm DSN set |
| Optional lighter run | `--skip-slow` (still not a production claim) |

FPV **PASS** on laptop-max (including ZRC tip evidence under
`docs/certification/zrc-evidence-20260729/fpv-final/`) is strong **product**
evidence. It does **not** invent production packages, multi-DGX, or set
`claimable_100=true`.

---

## G

### governance

Tenant policy, instruction sets, glossary/routing controls, and related service
layer rules applied consistently across API, CLI, MCP, and client. Local
governance tests prove enforcement wiring, not corporate policy approval.

### glossary (product feature)

Term bank / glossary-hit tracking on translation paths (span-level
`glossary_hits`, optional top-level fields). Distinct from this **help glossary**
document.

---

## H

### HARD_BLOCK

Terminal residual status: cannot be honestly closed without **external**
possession or authority (production packages, live provider keys, corporate
IdP, real multi-node hardware, `RELEASE_AUTHORIZED` publish, etc.).

Rules:

- Must stay **visible** in residual matrices, reports, and agent return packets.
- Must **not** be soft-**DEFER**red without an owner and unblock action.
- Exhaust anti-give-up ladder + document surrogate + fail-closed path before
  declaring HARD_BLOCK.

Illustrative T2 tip HARD_BLOCKs (see ZRC report for authority):

| Residual | External need |
|---|---|
| **R1** | Production / `approved_staging` packages + manual reviewed score |
| **R5** | Live provider API keys (opt-in smoke still required) |
| Corporate IdP | Nested under R2 local OIDC DONE |

### Helm

Kubernetes chart under `helm/edc-translation`. `helm lint` / `helm template` are
packaging gates, not live cluster proof.

---

## I

### IdP (Identity Provider)

External identity system (e.g. corporate Entra/Okta). Local OIDC/JWKS product
path is implemented; **corporate tenant registration and approval** remain
operator-owned HARD_BLOCK (nested under R2).

---

## J

### job store / job ledger

Persistence for translation jobs. Defaults may be process-local memory or
JSON-file (`EDC_TRANSLATION_JOB_STORE_DIR`); optional PostgreSQL for durable
ledgers. Durable production ledger evidence requires real env packages, not
local memory alone.

### JWKS (JSON Web Key Set)

Public keys used to validate **RS256** OIDC access tokens. Supplied via
`EDC_OIDC_JWKS_JSON` or `EDC_OIDC_JWKS_URL` (one required with issuer and
audience when `EDC_AUTH_MODE=oidc`). Incomplete JWKS fails closed. See
**OIDC JWKS**.

---

## K

### Kafka / Redpanda

Optional segment/result/job fanout messaging. Local stack may use Redpanda as a
Kafka-compatible stand-in. Strimzi manages Kafka on Kubernetes. Local compose is
not production multi-AZ Kafka proof.

### KEDA

**Kubernetes Event-driven Autoscaling** — chart/packaging profiles and an FPV
lane for worker scale drills (consumer lag or schedule-driven scale signals).

Honest boundary:

- Laptop/ETM/ZRC evidence may pass a **KEDA lane** using cron triggers, labeled
  Deployments, or other stand-ins on a local/farm path.
- That is **not** automatic proof of “Kafka lag production autoscaling validated”
  on a real multi-node production cluster.
- Template Helm enablement ≠ live scaler observation in a customer cluster.

### kind / k3d

Local multi-node Kubernetes test harnesses. Partial or failed cgroup/setup on a
laptop is documented honestly; amplified Docker multi-host farm may stand in as
surrogate for reclaim behavior (see fidelity ladder **R3**).

---

## L

### laptop-max / T2 laptop-max

Honesty tier for **v1.2.0**: everything reachable and validated on a well-equipped
laptop (contracts, multi-host Docker farm, multi-machine sim, local OIDC/JWKS,
FPV with farm DSN, ZRC T2 / T2-plus pack) without inventing production packages,
multi-DGX, or corporate IdP approval. See **T2**.

### live smoke / live provider

Real network call to a model/provider with keys. Opt-in only
(`EDC_TRANSLATION_LIVE_SMOKE=1`), tiny inputs, token caps. Mock LLM and
`deterministic_ci` are **not** live smoke. Live quality claims without keys are
forbidden.

### local-staging-candidate

Historical relaxed environment label. **No longer** accepted by the strict
production evidence validator for production/live BHS or BHS 100 claims.

---

## M

### manual reviewed score / Tier-B review

Independent human score artifact required for claimability and official BHS
lift. Same-session agent self-score is not Tier-B. Freshness helpers (e.g.
`scripts/check_review_freshness.py`) mirror kit gates; they do not invent
packages.

### MCP (Model Context Protocol)

Product surface exposing translation tools (submit text/bundle, status, engines,
etc.) over MCP-style JSON / HTTP tooling, sharing service-layer auth and policy
with the REST API. Local MCP proves tool wiring; it is not production IdP proof.

### model provenance

Bundle and registry fields (e.g. `weights_sha256`, approval refs) describing
which model ran. Placeholder or “unknown” provenance may be rejected by honesty
validators on real translation paths. Production model provenance packages are
operator/model-ops evidence.

### multi-host

Workers (or nodes) that are **distinct hosts** at the Docker/network identity
layer — different hostnames and host-scoped worker ids — coordinating through a
shared farm queue. In this repo the standard laptop proof is the **multi-host
Docker farm** (see **farm**). Distinct from:

- multi-process workers that all share one hostname, and  
- bare-metal multi-DGX or multi-node production Kubernetes Ready clusters.

### multi_host_docker_network_farm

Evidence label for the **multi-host Docker farm**: ≥2 worker containers with
**distinct Docker network hostnames**, shared Postgres queue, lease fencing, and
kill/reclaim without double-success. Adaptive multi-VM stand-in on one physical
host. **Not** bare-metal multi-DGX, **not** multi-process single-hostname
stand-in, **not** multi-node production K8s Ready by itself. Setup:
`docs/setup/03-farm-multihost.md`.

### multi_machine / multi_machine_scale_sim

Scale simulation across multiple logical machines/workers (often Docker-backed),
including opt-in chaos reclaim (`EDC_TRANSLATION_MM_CHAOS` and related). FPV
`--require-multi-machine` exercises this when farm DSN is set. Still not
multi-DGX production cluster proof.

### multi-DGX

Multi-node NVIDIA DGX (or equivalent) hardware farm. **Not claimed** by v1.2.0
or Docker multi-host evidence. Forbidden overclaim from farm labels.

---

## O

### OCR boundary

**Contract-only** interaction with OCR systems: DocumentBundle in,
TranslationBundle out. Do not import OCR package internals, private modules, or
OCR custody code paths. Binary PDF/DOCX/image OCR is out of scope for this
service.

### OIDC

OpenID Connect **API bearer** auth path (`EDC_AUTH_MODE=oidc`): RS256 access
tokens validated against `EDC_OIDC_ISSUER`, `EDC_OIDC_AUDIENCE`, and JWKS.
Browser authorization-code + PKCE login is optional operator work, not required
for T2 laptop path. Enabling OIDC alone does not raise production/live BHS.
See **OIDC JWKS**.

### OIDC JWKS

Production-class local/lab auth pattern for this product: `EDC_AUTH_MODE=oidc`
plus issuer, audience, and a JWKS source.

| Env | Role |
|---|---|
| `EDC_AUTH_MODE=oidc` | Enable OIDC bearer validation |
| `EDC_OIDC_ISSUER` | Expected token issuer |
| `EDC_OIDC_AUDIENCE` | Expected audience |
| `EDC_OIDC_JWKS_JSON` or `EDC_OIDC_JWKS_URL` | Public key set for RS256 (one required) |

Honest claims:

| Proven when configured | **Not** claimed from lab JWKS alone |
|---|---|
| Product API path validates RS256 OIDC tokens | Corporate tenant IdP registration / SSO approval |
| Fail-closed incomplete JWKS | Production/live BHS 100 |
| ZRC residual R2 local OIDC DONE | Nested corporate IdP HARD_BLOCK closed |

Setup: `docs/setup/04-oidc-auth.md`. Local modes (`disabled`, `static`,
`standalone_jwt`) are not OIDC JWKS evidence. `jwt_ldap` remains rejected.

### OPEN_DEFER

Count of open soft-deferred residuals. ZRC T2 tip targets **`OPEN_DEFER=0`**.

### operator evidence intake

`scripts/operator_evidence_intake.py` — validates operator-supplied production /
manual-review packages against schema and honesty rules before `bhs-run`. Dry-run
without packages: `scripts/t3_intake_dry_run.py` (expect
`claimable_100` still false).

### outbox (transactional outbox)

Pattern linking durable job creation (e.g. Postgres) with reliable publish to
Kafka/queue so messages are not lost on partial failure. Local/outbox phase
evidence ≠ production CNPG+Kafka proof by itself.

---

## P

### passthrough

Engine path that returns source text (or minimal transform) for wiring tests.
Not production translation quality evidence.

### phase (PHASE-NN)

Historical implementation/evidence workstreams (e.g. phase 18 Strimzi/KEDA,
phase 30 claimability). Phase packets under `docs/phase*-*.md` document
acceptance shapes and honesty boundaries; dates define the baseline described.

### product E2E (BHS lane)

Evidence lane for end-to-end product behavior on a deployed/local stack (API,
jobs, engines, custody retrieval, etc.). Strong product E2E does not close
production/live without packages and live/manual artifacts.

### production / production_live

Strict environment class and BHS lane for real production (or
`approved_staging`) typed packages, live runtime smoke, and manual review.
Templates and local stacks must not be relabeled as production.

### provenance

Traceable record of engines, models, custody, and evidence paths on outputs and
packages. Distinct from but related to **model provenance** and custody heads.

### provider

Configured translation backend family (deterministic, CT2, local LLM,
cloud-gated). Admin language selectors may be provider/source-aware where a
matrix is known; broad catalogs remain until a model publishes a tighter matrix.

---

## Q

### quality_scores / quality estimation

`TranslationBundle` quality block (`mean_score`, `below_threshold_count`,
`quality_class`) and related scoring APIs. Deterministic local scores prove
hooks; live quality benchmarks need real artifacts and must not overclaim from
mocks.

---

## R

### R1–R13 (ZRC residuals)

ZRC residual identifiers. At tip (illustrative):

| ID | Honest note |
|---|---|
| **R1** | HARD_BLOCK — production packages + manual score for claimable_100 |
| **R2** | Local OIDC/JWKS DONE; corporate tenant nested HARD_BLOCK |
| **R3** | Laptop-max multi-host/multi-machine DONE; real multi-node K8s optional upgrade |
| **R4** | Farm DSN + multi_machine FPV not skipped |
| **R5** | HARD_BLOCK — live provider keys |
| **R6+** | Scale, KEDA, AEP clean, panels, hygiene, dual-lane, etc. per ZRC report |

Canonical: `docs/certification/zrc-report-20260729.md`.

### readiness probes

`/health`, `/healthz`, `/readyz` (and dependency-aware readiness in later
phases). Fail-closed dependency probes reject “ready” when required backends are
down under production-class policy.

### RELEASE_AUTHORIZED

Operator env/flag required before public tag, registry, or PyPI publish. Agents
must not publish without operator authority. See release notes and CD gates.

### residual matrix

Structured list of campaign residuals and terminal statuses (e.g.
`zrc-residual-matrix-final.json`). Used with fidelity ladder and operator
handoffs.

---

## S

### SBOM / supply chain attestation

Software bill of materials and provenance packaging for release supply-chain
phases. Runtime SBOM/provenance acceptance is operator/build evidence; local
templates alone do not complete production claimability.

### schema_version

Required constant on bundles: `"document-bundle-v1"` or
`"translation-bundle-v1"`. Do not invent alternate schema_version strings.
Not the same as package/product **1.2.0** (see **SEMVER vs product version
1.2.0**).

### SEMVER vs product version 1.2.0

**SemVer** (Semantic Versioning) is the versioning *scheme* for the package:
`MAJOR.MINOR.PATCH` in `pyproject.toml`, runtime
`edc_translation.version.VERSION`, and optional git tag form `v1.2.0`. Release
tooling (`scripts/release_artifacts.py check-tag`, etc.) expects tag alignment
with that package semver.

**Product version 1.2.0** is the **identity of this tip** on `main`: the merged
ZRC T2 / multi-host farm / local OIDC release described in
`docs/releases/v1.2.0.md`. It supersedes the short-lived interim
`0.2.0-rc.1` label.

Do not confuse:

| Concept | Honest meaning at tip |
|---|---|
| Package / product **1.2.0** | Source and runtime identity |
| Git tag `v1.2.0` | Operator-only publish act (`RELEASE_AUTHORIZED`) |
| Honesty tier **T2** | Laptop-max validation state (not a semver field) |
| Contract `schema_version` | `"document-bundle-v1"` / `"translation-bundle-v1"` — **not** product 1.2.0 |
| `claimable_100` | Still **false** until packages + manual review + strict bhs-run |

Advancing the product number does **not** by itself raise BHS or claimability.

### sidecar

1. **Integration pattern:** run EDC_TRANSLATION beside OCR/agent pipelines as a
   contract consumer (API/CLI/MCP/client), not a fork of OCR. Guide:
   `docs/agents/extension-sidecar-guide.md`.  
2. **Batch artifact:** per-file `TranslationBundle v1` JSON next to outputs when
   `Bundles=true`.  
3. **FPV lane:** sidecar smoke (e.g. `scripts/sidecar_edcommander_smoke.py`).

### SKIPPED_GATES

Explicit honesty marker for validation gates that were **not** run or cannot
run under current possession (missing farm DSN, live keys, cluster, operator
packages, billing/CI, etc.).

Agent/operator emission pattern (return packets and closeouts):

```text
SKIPPED_GATES:
  - <gate_id>: <reason>
```

Examples: `farm_multihost_dsn: not_configured`,
`live_provider_smoke: no keys`, `local_process_api: not started`.

Rules: keep skips **visible**; never rewrite a skip as pass; do not hide
HARD_BLOCKs behind soft language. Full syntax and closeout template:
`docs/agents/evidence-emission.md`.

### smoke / smoke_pipeline

Fast product path checks (`scripts/smoke.sh`, `scripts/smoke_pipeline.py`,
release smoke). Prove DocumentBundle → TranslationBundle wiring with
deterministic providers; not live quality or production BHS.

### standalone_jwt

Local/test auth mode using HMAC JWT / hashed API tokens. Useful for protected
local stacks; **not** corporate IdP or OIDC production evidence.

### Strimzi

Kubernetes operator packaging for Kafka. Phase evidence covers fanout/DLQ
templates and runtime packets when a cluster exists; chart render ≠ Ready Kafka
production.

### surrogate

Best-available laptop or stand-in proof for a residual (fidelity ladder).
Surrogate success enables honest “laptop-max” status, not automatic claim
upgrade to production/multi-DGX/`claimable_100`.

---

## T

### T1 / ZRC T1

Honesty tier: **laptop-max re-cert** (honest non-claimable). Code-closeable
gaps closed, FPV green on scoped paths, AEP open CHML driven to zero where the
campaign scopes it, while **`claimable_100` stays false** if production packages
are absent. ZDA closed at T1 laptop honesty before ZRC pushed to T2. **Not** the
current tip claim for product **1.2.0** (tip is **T2** + T2-plus). Defined in
the ZRC hard plan success tiers.

### T2 / T2 laptop-max / ZRC T2

Current tip honesty tier for product **1.2.0**: **operator-ready laptop
maximum**. Builds on T1 with multi-host farm and multi_machine not skipped,
multi-node K8s **or** ladder-exhausted amplified Docker farm, local **OIDC
JWKS** product path, live smoke **or** credentials HARD_BLOCK, scale/KEDA/FPV
lanes as labeled, AEP residual packages clean on campaign scope, and ZRC report
status. Authoritative: `docs/certification/zrc-report-20260729.md`.

**Does not** claim production BHS 100, multi-DGX, corporate IdP, or auto-publish.

### T2-plus / ZRC T2-plus

Post-merge operator unlock layer on top of T2: **fidelity ladder**, T3 intake
dry-run (`scripts/t3_intake_dry_run.py`), and operator one-pager
(`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`). Unlocks the
**path** and paperwork toward T3; does **not** grant T3 or `claimable_100`
without real packages.

### T3 / ZRC T3

Claimability tier: strict **`bhs-run`** with real `production` /
`approved_staging` packages + valid manual reviewed score such that
**`claimable_100: true`**. **Not claimed** at v1.2.0 tip. Handoff:
`docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md`. Intake
**dry-run without packages must keep claimability false**.

### tenant policy

Governance object constraining providers, languages, retention, and related
routing for a tenant. Enforced in the shared service layer; corporate policy
sign-off remains external.

### TranslationBundle v1

**Output** contract for this product (JSON Schema Draft 7; schema id
`translation-bundle-v1`). Typical contents: translated spans, target language,
engine/provider and model provenance, quality scores, **`certified`** (machine
default **`false`**), custody head, hashes linking to source DocumentBundle/OCR,
and artifact manifest.

| | |
|---|---|
| Schema | `schemas/translation-bundle-v1.schema.json` (packaged twin under `edc_translation/schemas/`) |
| Fixtures | `tests/fixtures/edc_contracts/` |
| Validation | `edc_translation/contracts.py` |
| `schema_version` | must be `"translation-bundle-v1"` |

Batch jobs with **`Bundles=true`** write per-file TranslationBundle JSON
sidecars. Mock / `deterministic_ci` bundles prove **wiring**, not production
translation quality or certification.

### TSA anchors

Optional trusted timestamp / anchoring fields on translation outputs and legal
retention phases. Presence of template fields is not a production TSA
operational claim without real artifacts.

---

## V

### v1.2.0

Product version identity for the merged ZRC T2 / multi-host farm / local OIDC
tip on `main`. Canonical: `docs/releases/v1.2.0.md`. Numeric product / package
version is **1.2.0** (`edc_translation.version.VERSION`, `pyproject.toml`);
public tag `v1.2.0` and registry/PyPI publish remain operator-gated
(`RELEASE_AUTHORIZED`). **`claimable_100` remains false** without real
production packages, manual review, and strict `bhs-run`. See **SEMVER vs
product version 1.2.0**.

---

## W

### worker

Async process/container that claims jobs from local queue, Postgres, or Kafka
fanout and runs translation. Multi-host farm workers use distinct hostnames and
lease fencing. Worker Deployments may be KEDA-scaled in packaging profiles.

---

## Z

### ZDA

**Zero-debt ARCH-AEP** re-cert campaign: residual inventory and AEP re-pass that
preceded full ZRC. Report example:
`docs/certification/zda-report-20260729.md`. Tracks open CHML, FPV posture, and
honest non-claimability. ZDA closed at **T1 laptop honesty**; ZRC then advanced
to **T2**. `CLAIMABLE_100=false` without production packages.

### ZRC

**Zero Residual Closeout** / full-capability residual closeout campaign. Drives
residuals R1–R13 to DONE (full or laptop-max) or visible HARD_BLOCK with no open
soft DEFER. Authoritative tip report:
`docs/certification/zrc-report-20260729.md`; evidence tree:
`docs/certification/zrc-evidence-20260729/`; hard plan:
`docs/planning/2026-07-29-zrc-full-capability-hard-plan.md`.

### ZRC T1 / T2 / T3

ZRC success tiers (do not conflate with package SemVer):

| Tier | Claim allowed | Summary |
|---|---|---|
| **T1** | Honest non-claimable re-cert | Code-closeable gaps closed; FPV green; scoped AEP CHML=0; `claimable_100` false if packages absent |
| **T2** | Operator-ready laptop max | T1 + farm multi_machine not skipped + multi-node K8s or amplified Docker farm + local OIDC JWKS + live smoke or key HARD_BLOCK + scale/KEDA/browser as labeled |
| **T2-plus** | Path toward T3 | Fidelity ladder + T3 intake dry-run + operator handoff docs (not claimable_100) |
| **T3** | Claimable 100 | T2 + real production/`approved_staging` packages + manual reviewed score + strict bhs-run `claimable_100: true` |

Product **1.2.0** tip: **T2** with **T2-plus** pack merged; **T3 not claimed**.

---

## Quick claimability checklist

| Phrase | Honest at v1.2.0 T2? |
|---|---|
| Contract DocumentBundle → TranslationBundle path works | Yes (local/product evidence) |
| Multi-host Docker farm / multi_machine with farm DSN | Yes as labeled farm, not multi-DGX |
| Local OIDC RS256/JWKS product path | Yes; corporate tenant still external |
| FPV core pass / ZRC T2 validated | Yes as laptop-max certification |
| `claimable_100=true` / production BHS 100 | **No** without packages + manual review + strict bhs-run |
| Multi-DGX / multi-node prod K8s Ready | **No** from farm sim alone |
| Live provider quality | **No** without keys + opt-in smoke + real artifacts |
| Auto PyPI/GHCR publish | **No** without `RELEASE_AUTHORIZED` / operator |

---

## See also

| Topic | Path |
|---|---|
| Help index | [index.md](index.md) |
| FAQ | [faq.md](faq.md) |
| BHS status | [`BHS_STATUS.md`](../../BHS_STATUS.md) |
| Release identity | [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) |
| Agent hard rules | [`AGENTS.md`](../../AGENTS.md) · [`CLAUDE.md`](../../CLAUDE.md) |
| Contracts | [`docs/agents/contracts.md`](../agents/contracts.md) |
| Fidelity ladder | [`docs/certification/zrc-evidence-20260729/fidelity-ladder.md`](../certification/zrc-evidence-20260729/fidelity-ladder.md) |
| Operator T2-plus | [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |
| Farm setup | [`docs/setup/03-farm-multihost.md`](../setup/03-farm-multihost.md) |
| OIDC setup | [`docs/setup/04-oidc-auth.md`](../setup/04-oidc-auth.md) |
| Brutal Honesty rulebook | [`docs/conventions/brutal-honesty-rulebook.md`](../conventions/brutal-honesty-rulebook.md) |
