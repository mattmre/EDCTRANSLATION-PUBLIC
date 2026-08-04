# Operator decision trees — EDC_TRANSLATION v1.2.0

**Product version:** `1.2.0`  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` until real operator packages, strict `bhs-run`, and a
valid manual reviewed score say otherwise

Use this page when you must choose a stack, auth mode, farm bed, live-smoke
gate, packaging surface, or **release publish** path. Each tree ends in an
**honest action** and an explicit **non-claim**. Authoritative claim posture
remains [BHS_STATUS.md](../../BHS_STATUS.md).

**Hard product facts for v1.2.0**

| Fact | Value |
|---|---|
| Product version | **1.2.0** |
| Honesty tier | T2 laptop-max |
| `claimable_100` | **false** without real operator packages + strict `bhs-run` + manual score |
| Public PyPI / GHCR / tag | Operator-gated (`RELEASE_AUTHORIZED`) — never agent-default |

Setup deep-dives:

| Topic | Setup guide |
|---|---|
| Compose files | [docs/setup/02-docker-compose.md](../setup/02-docker-compose.md) |
| Multi-host farm | [docs/setup/03-farm-multihost.md](../setup/03-farm-multihost.md) |
| OIDC | [docs/setup/04-oidc-auth.md](../setup/04-oidc-auth.md) |
| Helm / K8s | [docs/setup/05-helm-k8s.md](../setup/05-helm-k8s.md) |
| Validation gates | [docs/setup/06-validation.md](../setup/06-validation.md) |
| Live providers | [docs/live-provider-setup.md](../live-provider-setup.md) |
| Release / publish | [docs/setup/11-release-and-publish.md](../setup/11-release-and-publish.md) |
| Release identity | [docs/releases/v1.2.0.md](../releases/v1.2.0.md) |
| T2-plus unlock path | [OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |

---

## Master orientation

```mermaid
flowchart TD
  start([What do you need?]) --> goal{Primary goal}

  goal -->|Edit code / unit tests| py[Python venv + pytest<br/>EDC_AUTH_MODE=disabled]
  goal -->|Product surfaces API/MCP/mock| local[docker-compose.local.yml]
  goal -->|Durable jobs one host| sm[docker-compose.single-machine.yml]
  goal -->|Prod-like API+worker laptop| prod[docker-compose.prod.yml]
  goal -->|Kafka/outbox data plane| dp[docker-compose.local-data-plane.yml]
  goal -->|Lease fencing multi-host| farm[Farm bed + FARM_DSN]
  goal -->|Cluster topology render/deploy| helm[Helm chart helm/edc-translation]
  goal -->|External identity API bearer| oidc[EDC_AUTH_MODE=oidc + JWKS]
  goal -->|Real model call smoke| live[EDC_TRANSLATION_LIVE_SMOKE=1]
  goal -->|Production BHS 100| claim[Operator packages + bhs-run]
  goal -->|Public tag / PyPI / GHCR| rel[Release publish gate<br/>RELEASE_AUTHORIZED]

  py --> tip[T2 laptop path]
  local --> tip
  sm --> tip
  prod --> tip
  dp --> tip
  farm --> tip
  helm --> tip
  oidc --> tip
  live --> tip
  claim --> hard{Real production or<br/>approved_staging packages?}
  hard -->|No / invented / missing| false1[claimable_100 stays false<br/>NEVER without packages]
  hard -->|Yes + manual score + strict bhs-run true| maybe[Only then claimable_100 can be true]
  rel --> relHard{Operator authority +<br/>RELEASE_AUTHORIZED=true?}
  relHard -->|No| noPub[Local wheel / check-metadata only<br/>do not tag or publish]
  relHard -->|Yes + policy + tag authority| maybePub[Public publish may proceed]

  tip --> note[None of the laptop paths alone<br/>set claimable_100 true or authorize publish]
  false1 --> note
  noPub --> note
```

**Rule of thumb:** if the proof fits on one laptop with compose, farm scripts,
or `helm template`, it is **implementation / T2** evidence — not production
claimability and not publication authority.

---

## 1. Which Compose file?

```mermaid
flowchart TD
  A([Need a Docker stack?]) --> B{What must run?}

  B -->|API + MCP + mock LLM<br/>file job store, quick wiring| C[docker-compose.local.yml]
  B -->|API + worker + Postgres<br/>durable queue, one machine| D[docker-compose.single-machine.yml]
  B -->|API + worker + Postgres<br/>no mock; optional external LLM| E[docker-compose.prod.yml]
  B -->|Postgres jobs + Kafka queue<br/>outbox + result consumer| F[docker-compose.local-data-plane.yml]
  B -->|Multi-host lease reclaim / scale sim| G[Not compose alone<br/>farm scripts + FARM_DSN]
  B -->|K8s packaging / operators| H[Not compose<br/>use Helm]

  C --> portsC[Host: API :18080 · MCP :18081 · mock :18082]
  D --> portsD[Host: API :18084 · Postgres :15434]
  E --> portsE[Host: API :18080 · Postgres :15432]
  F --> portsF[Host Postgres often :15433 · Redpanda internal]
  G --> farmLink[See section 3 — Farm]
  H --> helmLink[See section 6 — Helm vs Docker]

  C --> auth[All four compose files default<br/>EDC_AUTH_MODE=disabled]
  D --> auth
  E --> auth
  F --> auth
  auth --> claim[Not production evidence<br/>not claimable_100]
```

### Quick matrix

| File | Use when | Do **not** use for |
|---|---|---|
| `docker-compose.local.yml` | Dev product E2E; mock OpenAI wiring; bootstrap-friendly | Approved GPU/runtime live smoke; production auth |
| `docker-compose.single-machine.yml` | Durable S1 path; farm Postgres host; sidecar against simple API | Kafka fanout; multi-host workers by itself |
| `docker-compose.prod.yml` | Production-**like** laptop validation; optional external model env | Real production deploy; vault/secrets proof |
| `docker-compose.local-data-plane.yml` | Postgres + Kafka outbox integration smoke | Cloud credentials; multi-tenant auth |

### Commands (start)

```bash
# Product wiring (most common laptop path)
docker compose -f docker-compose.local.yml up --build

# Durable single-machine (S1) — also typical farm Postgres host
docker compose -f docker-compose.single-machine.yml up --build

# Production-like laptop stack (live model still opt-in)
docker compose -f docker-compose.prod.yml up --build

# Data-plane integration (needs pre-built runtime image)
docker compose -f docker-compose.local-data-plane.yml up
```

Details and port collisions: [02-docker-compose.md](../setup/02-docker-compose.md),
[local-stack-runbook.md](../local-stack-runbook.md).

---

## 2. When to enable OIDC?

```mermaid
flowchart TD
  A([Do you need API bearer auth?]) --> B{Environment / intent}

  B -->|Pure local smoke / unit tests| C[EDC_AUTH_MODE=disabled]
  B -->|Local HMAC / hashed API tokens only| D[EDC_AUTH_MODE=standalone_jwt]
  B -->|External identity RS256 tokens<br/>laptop IdP or corporate JWKS| E[EDC_AUTH_MODE=oidc]
  B -->|Production / approved_staging deploy| F{Is oidc fully configured?}
  B -->|Want LDAP mode| G[jwt_ldap is RETIRED<br/>do not use]

  C --> limC[Local/dev only — rejected when<br/>EDC_DEPLOYMENT_ENV is production/staging]
  D --> limD[Not external-identity evidence]
  E --> req[Require issuer + audience + JWKS]
  req --> ok{EDC_OIDC_ISSUER and<br/>EDC_OIDC_AUDIENCE set?}
  ok -->|No| fail[Fail closed — 503/401]
  ok -->|Yes| jwks{JWKS_JSON or JWKS_URL?}
  jwks -->|No| fail
  jwks -->|Yes| path[API validates RS256 bearer tokens]
  F -->|No| block[Deployment policy rejects disabled]
  F -->|Yes| path
  path --> honest[OIDC alone does NOT set<br/>claimable_100 true]
  path --> browser[Browser auth-code + PKCE<br/>still optional / not required for T2]
```

### Enable OIDC when

- You are proving the **production-class API bearer path** (local IdP or
  corporate JWKS).
- `EDC_DEPLOYMENT_ENV` is `production`, `prod`, `staging`, or
  `approved_staging` (disabled/local modes are rejected).
- You need fail-closed rejection of missing/invalid tokens.

### Keep OIDC off when

- You only need deterministic CLI/API smoke (`disabled` is fine on laptop).
- You do not have issuer, audience, and a JWKS document or URL yet.

### Minimal env (laptop)

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=local
export EDC_OIDC_ISSUER="https://idp.test/realms/edc"
export EDC_OIDC_AUDIENCE="edc-api"
export EDC_OIDC_JWKS_JSON='{"keys":[...]}'   # or EDC_OIDC_JWKS_URL
```

| In scope (v1.2.0) | Out of scope |
|---|---|
| RS256 access-token validation via JWKS | Browser authorization-code + PKCE login |
| Issuer + audience + expiry enforcement | Corporate tenant registration approval as BHS package |
| Fail closed without JWKS | `claimable_100` from enabling OIDC alone |

Full guide: [04-oidc-auth.md](../setup/04-oidc-auth.md).

---

## 3. When is the farm needed?

```mermaid
flowchart TD
  A([Do you need multi-host proof?]) --> B{What are you proving?}

  B -->|Single-process API/CLI only| C[No farm — venv or compose.local]
  B -->|Durable queue one worker host| D[single-machine compose<br/>no multi-host farm bed]
  B -->|Lease fencing across ≥2 Docker hostnames<br/>kill host → reclaim, zero double-success| E[YES — farm_multihost_docker_bed]
  B -->|Scale up/down multi-machine sim| F[YES — multi_machine_scale_sim]
  B -->|FPV multi_machine lane required| G[YES — FARM_DSN + FPV --require-multi-machine]
  B -->|Multi-DGX bare metal / prod cluster Ready| H[NOT this farm<br/>operator cluster evidence only]

  E --> dsn
  F --> dsn
  G --> dsn
  dsn{EDC_TRANSLATION_POSTGRES_FARM_DSN set?}
  dsn -->|No| fail[Fail closed / skip honest<br/>no embedded credentials]
  dsn -->|Yes| boot[Prefer zrc_bootstrap_env.py<br/>source .env.zrc]
  boot --> run[Run bed or FPV multi-machine lane]
  run --> label[Label: multi_host_docker_network_farm<br/>or multi_machine_docker_host_vm_sim]
  label --> notclaim[Still not multi-DGX<br/>still not claimable_100]
  H --> ops[Real multi-node / multi-DGX packages<br/>are operator-owned]
```

### You need the farm when

| Need | Tool |
|---|---|
| Multi-host lease reclaim bed | `scripts/farm_multihost_docker_bed.py` |
| Multi-machine scale simulation | `scripts/multi_machine_scale_sim.py` |
| FPV with multi-machine required | `scripts/full_production_validation.py --require-multi-machine` |
| ZRC T2 multi-machine / FPV evidence re-run | Farm DSN + bootstrap |

### You do **not** need the farm when

- Running unit tests, deterministic CLI translate, or `scripts/smoke_pipeline.py`.
- Only exercising API/MCP/mock-llm product wiring.
- Only rendering Helm charts.

### Fail-closed DSN

```bash
# Bootstrap from a running local Postgres (e.g. single-machine compose)
python scripts/zrc_bootstrap_env.py
set -a && source .env.zrc && set +a
# exports EDC_TRANSLATION_POSTGRES_FARM_DSN (gitignored .env.zrc)

python scripts/farm_multihost_docker_bed.py
# or
python scripts/multi_machine_scale_sim.py
# or
python scripts/full_production_validation.py --require-multi-machine
```

| Honest label | Forbidden label |
|---|---|
| Multi-host Docker network farm | Multi-DGX validated |
| Multi-machine sim on one physical host | Production multi-node K8s Ready |
| Adaptive multi-VM stand-in | Full production BHS 100 |

Guide: [03-farm-multihost.md](../setup/03-farm-multihost.md).

---

## 4. When can `claimable_100` ever be true?

**Never without real operator packages.** Local pytest, compose, farm beds,
Helm renders, OIDC lab JWKS, mock-llm, and laptop FPV **cannot** flip the flag.

```mermaid
flowchart TD
  A([Want claimable_100 true?]) --> packages{Real operator packages<br/>exist on disk?}

  packages -->|No / invented / missing| NEVER[claimable_100 = false<br/>STOP — do not invent packages]
  packages -->|Yes — operator-supplied only| env{Typed packages with<br/>environment production or<br/>approved_staging?}

  env -->|No / wrong env / local-staging-candidate| NEVER
  env -->|Yes status passed or approved| live{Reviewed non-mock<br/>live runtime smoke?}
  live -->|No| NEVER
  live -->|Yes| man{Valid manual reviewed<br/>score artifact?}
  man -->|No| NEVER
  man -->|Yes| bhs[python -m edc_translation.cli bhs-run]
  bhs --> flag{Manifest reports<br/>claimable_100: true?}
  flag -->|No| stay[Stay false — exit nonzero is correct]
  flag -->|Yes| ok[claimable_100 may be true<br/>only with that evidence bound]

  NEVER --> tip[v1.2.0 tip: claimable_100 false]
  stay --> tip
  ok --> review[Do not force the flag in chat,<br/>PRs, or docs without the bound manifest]

  subgraph alone[Paths that NEVER suffice alone]
    p1[pytest / deterministic_ci]
    p2[compose + mock-llm]
    p3[farm / multi-machine sim]
    p4[helm template green]
    p5[local OIDC JWKS]
  end
  alone --> NEVER
```

### Required conjunction (all of these)

1. **Typed production or `approved_staging` evidence packages** with
   `environment` ∈ {`production`, `approved_staging`} and
   `status` ∈ {`passed`, `approved`}. **Without these packages, stop — flag
   stays false.**
2. **Reviewed non-mock live runtime smoke** (or approved-staging equivalent).
3. **Valid manual reviewed score artifact**.
4. **Strict** `python -m edc_translation.cli bhs-run` manifest that actually
   reports `claimable_100: true`.

Historical or relaxed `local-staging-candidate` artifacts do **not** satisfy the
production/live lane.

### Prove fail-closed today (no packages)

```bash
python scripts/t3_intake_dry_run.py
# expect exit 0 for the dry-run harness and claimable_100 still false

python -m edc_translation.cli bhs-run --out bhs-manifest.json
# nonzero / claimable_100 false at T2 is correct without real packages
```

### When real packages exist (operator only)

```bash
python scripts/operator_evidence_intake.py \
  --production-dir /secure/operator-packages \
  --local-evidence docs/evidence/<local>.json \
  --product-e2e docs/evidence/<product-e2e>.json \
  --live-smoke docs/evidence/<live-smoke>.json \
  --manual-review /secure/operator-packages/manual-review.json \
  --out intake-report.json

python -m edc_translation.cli bhs-run --out bhs-manifest.json
# Claim only if both report claimable_100 true AND manual review is valid.
```

| Residual (T2-plus) | Operator brings |
|---|---|
| R1 claimable | production/approved_staging packages + manual score |
| R5 live | API keys + budget for non-mock smoke |
| R2 corporate IdP | issuer/audience/JWKS + tenant approval process |
| R3 multi-node | Ready multi-node cluster evidence |

See [OPERATOR_T2PLUS.md](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md)
and [BHS_STATUS.md](../../BHS_STATUS.md).

---

## 5. When to use live smoke?

```mermaid
flowchart TD
  A([Need a real model call?]) --> B{Purpose}

  B -->|Deterministic product path only| C[Do NOT enable live smoke<br/>use deterministic_ci / fixtures]
  B -->|Prove OpenAI-compatible wiring<br/>with Docker mock-llm| D[Local stack LIVE_SMOKE=1<br/>against mock only]
  B -->|Reviewed non-mock GPU/runtime<br/>or approved provider evidence| E[YES — opt-in live smoke]
  B -->|Cloud engine under default policy| F[llm_cloud blocked by default<br/>tenant policy — not casual smoke]

  D --> mock[edc-local-smoke = wiring only<br/>NOT approved GPU evidence]
  E --> gate{EDC_TRANSLATION_LIVE_SMOKE=1?}
  gate -->|No| none[No live call is made]
  gate -->|Yes| keys{Provider keys / local base URL set?}
  keys -->|No| skip[Tests skip / CLI fails closed]
  keys -->|Yes| tiny[One short sentence · ≤64 tokens]
  tiny --> providers[local_openai_compat · OpenRouter · Gemini]
  providers --> honest[Defensible E2E evidence only<br/>does not alone raise production BHS]

  mock --> note[Product E2E lane stays partial<br/>until non-mock artifact reviewed]
```

### Enable live smoke when

- An operator authorized a **real** local runtime or cloud provider probe.
- You are capturing a **reviewed non-mock** artifact for product E2E / live
  evidence (templates under `docs/evidence-templates/`).
- You run with **tiny inputs** and token caps (default: one short sentence,
  ≤64 tokens).

### Do not enable live smoke when

- You only need contracts, deterministic CLI, or CI without keys.
- You intend to treat `mock-llm` / `edc-local-smoke` as production quality.
- You lack `EDC_TRANSLATION_LIVE_SMOKE=1` and provider configuration.

### Opt-in examples

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1

# Local OpenAI-compatible (real server — not the docker mock for GPU claims)
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL="http://127.0.0.1:1234"
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS="your-model-id"
python -m edc_translation.cli live-smoke \
  --provider local_openai_compat --source en --target fr \
  --text "Hello." --max-tokens 32

# Optional pytest live suite
python -m pytest tests/live
```

| Surface | Counts as |
|---|---|
| Docker `mock-llm` + `edc-local-smoke` | Product **wiring** only |
| Reviewed local GPU/runtime (`runtime.mock_runtime=false`, provenance, `nvidia-smi`) | Non-mock local live-smoke candidate |
| Approved provider smoke with keys | Provider live-smoke candidate |
| Either without production packages | Still **not** automatic `claimable_100` |

Full env matrix: [live-provider-setup.md](../live-provider-setup.md).

---

## 6. Helm vs Docker Compose?

```mermaid
flowchart TD
  A([Choose packaging surface]) --> B{What are you proving?}

  B -->|Laptop process or compose stack| C[Docker Compose / process-local]
  B -->|K8s manifests, CR shapes, GitOps input| D[Helm chart]
  B -->|Multi-host lease reclaim on Docker network| E[Farm scripts not Helm alone]
  B -->|Production cluster Ready + operators| F[Helm install on real cluster<br/>+ operator packages]

  C --> c1[compose.local / single-machine / prod / data-plane]
  C --> c2[Fast feedback · fixed local secrets · auth disabled]
  C --> c3[Not multi-node K8s proof]

  D --> d1[helm lint / helm template — render only]
  D --> d2[values-kind-local — laptop kind/Desktop]
  D --> d3[values-staging / values-production — topology shape]
  D --> d4[helm template ≠ production Ready]
  D --> d5[Chart version 1.2.0 · image tag 1.2.0]

  F --> f1[Still need production packages for claimable_100]
  E --> e1[Requires FARM_DSN · see section 3]
```

### Choose Docker Compose when

- You want a **laptop** API/worker/Postgres/Kafka path quickly.
- Auth can stay `disabled` for local smoke.
- You are not scheduling CNPG, Strimzi, KEDA, or NetworkPolicy objects.

### Choose Helm when

- You need **Kubernetes manifests** (Deployment, Service, worker, optional
  CNPG/Strimzi/KEDA/NetworkPolicy).
- You are previewing staging/production topology (`helm template`).
- You deploy to kind/Docker Desktop or a lab cluster via
  `scripts/deploy-to-local-k8s.sh` or `helm upgrade --install`.

### Values file picker

| Values file | Intent | Claim class |
|---|---|---|
| `values.yaml` | Chart defaults (API-centric) | Local render |
| `values-kind-local.yaml` | Fast kind/Desktop; image `:local` | Laptop functional only |
| `values-kind-overnight.yaml` | Disposable CR shapes | Overnight evidence shape only |
| `values-staging.yaml` | Staging topology render | Not production BHS |
| `values-production.yaml` | Full production topology (fails closed without gates) | Topology shape until cluster evidence exists |
| `values-spark-share.yaml` | Dense-GPU footprint overlay | Config only |

### Safe render commands

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation
helm template edc-translation helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml
helm template edc-translation helm/edc-translation \
  -f helm/edc-translation/values-production.yaml \
  --set auth.existingSecret=edc-translation-auth \
  --set worker.runtimeAdapterVerified=true \
  --set mcp.runtimeHttpServerVerified=true
```

| Docker Compose | Helm |
|---|---|
| Proves process wiring on one host | Proves chart **renderability** / K8s shape |
| Local passwords, auth often disabled | Production values require secrets/auth gates |
| Farm beds use Docker network + Postgres | Multi-node Ready needs a real cluster |
| Not production packaging | Not production BHS by itself |

Guide: [05-helm-k8s.md](../setup/05-helm-k8s.md).

---

## 7. When is the release publish gate open?

**Numeric product identity `1.2.0` is not publication authority.** Local
metadata checks, wheel builds, and clean-venv install smoke prove
**source-bound laptop packaging** only. Public tag / PyPI / GHCR require
explicit operator authority.

```mermaid
flowchart TD
  A([Want to publish or tag?]) --> intent{What are you doing?}

  intent -->|Align versions / local packaging smoke| local[Local release-candidate path]
  intent -->|Git tag v1.2.0| tagPath[Tag path — operator only]
  intent -->|PyPI / GHCR / marketing publish| pubPath[Public publish path — operator only]
  intent -->|Lift claimable_100| claimNote[Wrong tree — see section 4<br/>packages required; publish ≠ claim]

  local --> meta[scripts/release_artifacts.py check-metadata]
  meta --> ready{ready: true?}
  ready -->|No e.g. SPDX unbound| localOk[Continue product work<br/>public metadata not ready]
  ready -->|Yes| build[build + manifest + optional smoke<br/>from clean 40-char SHA]
  build --> localDone[Local package proof only<br/>NOT public publish]

  tagPath --> whoT{Operator authorized tag?}
  whoT -->|No / agent self-auth| stopT[Do not cut tag]
  whoT -->|Yes| tagEq[check-tag: tag must be v1.2.0]
  tagEq --> authT{RELEASE_AUTHORIZED=true?}
  authT -->|No| stopT
  authT -->|Yes| tagOk[Operator may create annotated tag]

  pubPath --> whoP{Operator + legal authority?}
  whoP -->|No| stopP[Do not publish]
  whoP -->|Yes| pol[check-policy with RELEASE_* vars]
  pol --> authP{RELEASE_AUTHORIZED=true<br/>and policy supported?}
  authP -->|No| stopP
  authP -->|Yes| metaP{check-metadata ready true<br/>SPDX bound?}
  metaP -->|No| stopP
  metaP -->|Yes| pubOk[Operator may publish<br/>PyPI / GHCR / registry]

  localDone --> honest[Packaging green ≠ claimable_100<br/>≠ multi-DGX ≠ corporate IdP]
  tagOk --> honest
  pubOk --> honest
  stopT --> honest
  stopP --> honest
  localOk --> honest
```

### Local packaging (agents may run)

```bash
python scripts/release_artifacts.py check-metadata
# ready:false for unbound SPDX is expected until operator chooses license

REV="$(git rev-parse HEAD)"
OUT="/tmp/edc-1.2.0-dist"
python scripts/release_artifacts.py build "$OUT" --revision "$REV"
# optional: manifest + isolated smoke — still not public publish
```

### Public publish (operator only)

| Required | Notes |
|---|---|
| Operator legal / release authority | Agents must not self-authorize |
| `RELEASE_AUTHORIZED=true` | Explicit policy env — not a CI default |
| Supported `RELEASE_*` policy values | Via `scripts/release_artifacts.py check-policy` |
| `check-metadata` → `ready: true` | Includes SPDX license binding |
| Tag equals `v{project.version}` | For product tip: **`v1.2.0`** |
| Clean full SHA export for build | Source-bound artifacts only |

Do **not** set `RELEASE_AUTHORIZED=true` in docs, agent reports, or default CI
to force a publish path.

| In scope (laptop) | Out of scope without operator |
|---|---|
| Version alignment at **1.2.0** | Public PyPI upload |
| Local wheel/sdist + clean-venv smoke | GHCR / registry push |
| `check-metadata` fail-closed (SPDX) | Annotated tag `v1.2.0` cut by agent |
| Chart/image tag identity **1.2.0** | Auto-publish from green pytest |

Full guide: [11-release-and-publish.md](../setup/11-release-and-publish.md),
[docs/releases/v1.2.0.md](../releases/v1.2.0.md).

---

## Combined “what should I run today?”

```mermaid
flowchart LR
  subgraph day[Day-to-day laptop]
    t1[pip install -e . dev] --> t2[pytest / smoke_pipeline]
    t2 --> t3[compose.local optional]
  end

  subgraph scale[Scale / farm day]
    s1[single-machine Postgres] --> s2[zrc_bootstrap_env]
    s2 --> s3[farm bed or FPV multi-machine]
  end

  subgraph auth[Auth day]
    a1[Issue local RS256 JWKS] --> a2[EDC_AUTH_MODE=oidc]
    a2 --> a3[Hit API with bearer token]
  end

  subgraph live[Live day]
    l1[Keys + LIVE_SMOKE=1] --> l2[tiny live-smoke]
    l2 --> l3[Optional reviewed artifact]
  end

  subgraph pack[Package day]
    p1[check-metadata / local wheel] --> p2[clean-venv smoke]
    p2 --> p3[Still not public publish]
  end

  subgraph claim[Claim day — operator]
    c1[Real prod packages] --> c2[intake + bhs-run]
    c2 --> c3{claimable_100 true?}
  end

  subgraph release[Publish day — operator]
    r1[RELEASE_AUTHORIZED + policy] --> r2[tag v1.2.0 / PyPI / GHCR]
  end

  day --> note[All remain T2 unless claim/publish day has operator authority]
  scale --> note
  auth --> note
  live --> note
  pack --> note
  claim --> note
  release --> note
```

### Default ladder (recommended order)

1. **Local Python** — venv, `pytest`, deterministic translate.
2. **Compose local** — API/MCP/mock wiring if you need HTTP surfaces.
3. **Single-machine** — durable jobs; foundation for farm DSN.
4. **Farm / FPV** — only if multi-host or multi-machine lanes matter.
5. **OIDC** — when proving bearer path or non-local deployment env.
6. **Live smoke** — only with keys, opt-in flag, and tiny inputs.
7. **Helm** — when you need K8s packaging or kind deploy.
8. **Local package gates** — `check-metadata` / wheel smoke; SPDX may stay open.
9. **Claimability** — only with real operator packages; **never without packages**.
10. **Public publish** — only with operator `RELEASE_AUTHORIZED` + policy + tag authority.

---

## Forbidden shortcuts

Do **not**:

- Treat any compose file as production evidence or vault integration.
- Call multi-host Docker farm “multi-DGX” or “production cluster Ready.”
- Enable OIDC and claim corporate IdP approval without operator process.
- Set `claimable_100=true` in docs, PR bodies, or manifests without a strict
  `bhs-run` that actually reports it **and** a valid manual score **and** real
  production/`approved_staging` packages (never invent packages).
- Run live providers without `EDC_TRANSLATION_LIVE_SMOKE=1` and tiny caps.
- Use `helm template` success as production BHS 100.
- Set `RELEASE_AUTHORIZED=true`, cut tag `v1.2.0`, or publish to PyPI/GHCR
  without explicit operator authority.
- Treat local wheel build or `check-metadata` green as public-publish authority.
- Import OCR internals; stay contract-only (`DocumentBundle` in,
  `TranslationBundle` out).

---

## Related help

| Page | Role |
|---|---|
| [index.md](index.md) | Help center map |
| [faq.md](faq.md) | FAQ including OIDC, farm DSN, claimability |
| [troubleshooting.md](troubleshooting.md) | Symptom → fix for farm, OIDC, smoke |
| [team-roles.md](team-roles.md) | Who owns packages, review, release |
| [docs/setup/11-release-and-publish.md](../setup/11-release-and-publish.md) | Local package gates vs public publish |
| [docs/releases/v1.2.0.md](../releases/v1.2.0.md) | What 1.2.0 includes and refuses to claim |

---

## Version stamp

| Field | Value |
|---|---|
| Product version | **1.2.0** |
| Honesty tier | **T2 laptop-max** |
| `claimable_100` | **false** at tip without real packages |
| Public publish | Operator-gated (`RELEASE_AUTHORIZED`) |
| Chart | `helm/edc-translation` **1.2.0** |
| Document | Operator decision trees (compose, OIDC, farm, claimability, live smoke, Helm vs Docker, release publish) |
