# 05 — Helm / Kubernetes (chart v1.2.0)

**Product version:** `1.2.0`  
**Chart path:** [`helm/edc-translation/`](../../helm/edc-translation/)  
**Audience:** platform operators and agents standing up **lab / kind / renderable
topology** profiles  
**Honesty tier:** T2 laptop-max  
**`claimable_100`:** **`false`** — Helm lint, template, and laptop lab apply do
**not** raise production/live BHS or invent operator packages

This document is setup guidance for **linting, templating, lab apply, secrets
shape, KEDA packaging notes, and common failures** with the chart. Completing
any section here does **not** authorize `claimable_100: true`, production live
BHS 100, multi-DGX claims, multi-node production Ready, or invented packages.

Related setup and architecture:

| Step / surface | Doc |
| --- | --- |
| Overview / honesty map | [`00-overview.md`](00-overview.md) |
| Local dev | [`01-local-dev.md`](01-local-dev.md) |
| Docker Compose | [`02-docker-compose.md`](02-docker-compose.md) |
| Multi-host Docker farm | [`03-farm-multihost.md`](03-farm-multihost.md) |
| OIDC / auth | [`04-oidc-auth.md`](04-oidc-auth.md) |
| Validation gates | [`06-validation.md`](06-validation.md) |
| Release identity / package gates | [`11-release-and-publish.md`](11-release-and-publish.md) |
| Deployment topology ladder | [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md) |
| Release notes | [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) |
| Claimability tip | [`BHS_STATUS.md`](../../BHS_STATUS.md) |

---

## 1. Evidence ladder — lint / template / lab apply vs multi-node Ready

Keep these rungs separate. Higher packaging fidelity is **not** higher BHS.

| Rung | Command / action | Proves | Does **not** prove |
| --- | --- | --- | --- |
| **Lint** | `helm lint helm/edc-translation` | Chart structure / values schema hygiene | Anything running in a cluster |
| **Template** | `helm template …` (+ values files) | Renderable YAML for a profile | Operators installed, pods Ready, secrets populated |
| **Client dry-run** | `helm upgrade --install … --dry-run=client` | API server accepts the client plan (when a context exists) | Live apply, scale, GPU, multi-node HA |
| **Lab apply** | kind / Docker Desktop + `values-kind-local.yaml` (or overnight) | Laptop chart install shape; optional host-LLM wiring | Multi-node production Ready; HA CNPG/Strimzi durability |
| **Staging/prod values render** | `values-staging.yaml` / `values-production.yaml` template | Topology **shape** + fail-closed gates | Approved-staging or production packages |
| **Multi-node production Ready** | Operator cluster + real packages + review | **Not claimed** from this doc or laptop path | — |

```text
  helm lint  →  helm template  →  lab apply (kind)  →  operator multi-node Ready
     │               │                  │                        │
     └─ packaging ───┴─ packaging ──────┴─ lab only ─────────────┴─ external
```

**Hard rules:**

1. `helm lint` / `helm template` = **packaging proof only**.
2. Single-host kind / k3d / Desktop K8s = **lab**, never multi-node production Ready.
3. Multi-host Docker farm ([`03-farm-multihost.md`](03-farm-multihost.md)) is the
   T2 multi-machine **substitute** — still not multi-DGX and not K8s multi-node Ready.
4. KEDA / CNPG / Strimzi CR renders are **companion packaging**, not live lag or
   HA evidence until an approved cluster captures them.
5. Chart / image / product version alignment at **1.2.0** is release packaging
   (see [`11-release-and-publish.md`](11-release-and-publish.md)), not claimability.

Topology placement of Helm among other deploy shapes:  
[`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md).

---

## 2. Chart identity and image tag alignment

| Field | Value | Source |
| --- | --- | --- |
| Chart `version` | `1.2.0` | [`helm/edc-translation/Chart.yaml`](../../helm/edc-translation/Chart.yaml) |
| Chart `appVersion` | `"1.2.0"` | same |
| Default `image.repository` | `edc-translation` | `values.yaml` |
| Default `image.tag` | `"1.2.0"` | `values.yaml` |
| Default `image.digest` | `""` (empty) | `values.yaml` |
| Image reference rule | `repository:tag`, or `repository@digest` when `image.digest` is set | `templates/_helpers.tpl` (`edc-translation.image`) |
| Package / product version | `1.2.0` | `edc_translation.version.VERSION`, release note |

**Alignment rule for release-shaped installs:** keep `Chart.yaml` `version` /
`appVersion`, package version, and `image.tag` on the same **1.2.0** line unless
you deliberately pin a digest or a local override. Full surface list (pyproject,
OpenAPI, Ansible, changelog): [`11-release-and-publish.md`](11-release-and-publish.md).

| Profile | Typical image | Notes |
| --- | --- | --- |
| Default / staging / production values | `edc-translation:1.2.0` (or registry path + digest) | Production should prefer digest + supply-chain annotations when available |
| `values-kind-local.yaml` | `edc-translation:local` (or `local-<sha>` via deploy script), `pullPolicy: Never` | Local build + `kind load` / Desktop image; **not** the release tag |
| `values-kind-overnight.yaml` | `edc-translation:local`, `pullPolicy: Never` | Disposable kind evidence only |

Local kind tags do **not** claim chart/app release readiness. They prove “this
laptop can render and run a local image,” nothing more.

Release identity: [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md)

### 2.1 Chart path map

| Path | Role |
| --- | --- |
| `helm/edc-translation/` | Chart root |
| `helm/edc-translation/Chart.yaml` | Chart / app version **1.2.0** |
| `helm/edc-translation/values.yaml` | Defaults (API-centric; many companions off) |
| `helm/edc-translation/values-*.yaml` | Profile overlays (see §3) |
| `helm/edc-translation/templates/` | Deployments, guards, CNPG/Strimzi/KEDA CRs, … |
| `scripts/deploy-to-local-k8s.sh` | kind / Desktop one-liner helper |
| `gitops/argocd/` | GitOps Application stubs (templates ≠ production proof) |

---

## 3. Values files — intent

All under [`helm/edc-translation/`](../../helm/edc-translation/):

| File | `platform.environment` (approx.) | Intent | Claim class |
| --- | --- | --- | --- |
| `values.yaml` | `local` | Chart defaults: API only; worker/MCP/CNPG/Strimzi/KEDA off | Render defaults only |
| `values-kind-local.yaml` | `local-kind` | Fast laptop kind/Docker Desktop path; host LLM optional; no durable infra | Laptop functional / host-LLM reachability |
| `values-kind-overnight.yaml` | `local-staging-candidate` | Disposable kind with CR *shapes* (tiny CNPG/Strimzi/KEDA) for overnight evidence | Local-staging-candidate evidence shapes only |
| `values-staging.yaml` | `approved_staging` | Renderable staging topology; not production | Topology *shape*; real staging needs operator cluster + packages |
| `values-production.yaml` | `production` | Full production topology; fails closed without auth/runtime gates | Topology *shape* only until cluster evidence exists |
| `values-spark-share.yaml` | (overlay) | Dense-GPU / share footprint budgets; KEDA off by default | Chart config only; not hardware smoke |

Also see:

- Topology ladder: [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md)
- Dense footprint: [`docs/runbooks/dense-gpu-footprint.md`](../runbooks/dense-gpu-footprint.md)
- Farm ops: [`docs/runbooks/translation-farm-ops.md`](../runbooks/translation-farm-ops.md)
- Farm coordination ADR: [`docs/adr/2026-07-28-translation-farm-coordination-plane.md`](../adr/2026-07-28-translation-farm-coordination-plane.md)
- Multi-host Docker farm setup: [`03-farm-multihost.md`](03-farm-multihost.md)
- Single-machine durable compose: [`docs/runbooks/single-machine.md`](../runbooks/single-machine.md)
- Staging readiness inventory: [`docs/kubernetes-staging-readiness-2026-05-16.md`](../kubernetes-staging-readiness-2026-05-16.md)

---

## 4. Full `values-*.yaml` comparison

Flags below are **effective intent** from each file (and chart defaults where a
profile does not override). Overlays like `values-spark-share.yaml` must be
stacked on a base file (`-f values.yaml -f values-spark-share.yaml`).

### 4.1 Platform, auth, image

| Concern | `values.yaml` | `values-kind-local.yaml` | `values-kind-overnight.yaml` | `values-staging.yaml` | `values-production.yaml` | `values-spark-share.yaml` (overlay) |
| --- | --- | --- | --- | --- | --- | --- |
| `platform.production` | `false` | `false` | `false` | `false` | `true` | (inherits base) |
| `platform.environment` | `local` | `local-kind` | `local-staging-candidate` | `approved_staging` | `production` | (inherits) |
| Auth mode | `disabled` | `disabled` | `disabled` | `standalone_jwt` + `existingSecret` | `external_identity_required` + secret/ESO | (inherits) |
| Auth secret | none required | none | none | `edc-translation-auth` | `edc-translation-auth` (+ ExternalSecret target) | (inherits) |
| `secretManager.enabled` | `false` | `false` | `false` | default off | `true` (External Secrets) | (inherits) |
| Image tag | `1.2.0` | `local` | `local` | default `1.2.0` | default `1.2.0` | (inherits) |
| `image.pullPolicy` | `IfNotPresent` | `Never` | `Never` | default | default | (inherits) |
| Claim / honesty | defaults only | laptop functional | disposable CR shapes | staging topology shape | prod topology shape; fail-closed gates | dense-share budget only |

### 4.2 Workloads and data plane

| Concern | `values.yaml` | `kind-local` | `kind-overnight` | `staging` | `production` | `spark-share` overlay |
| --- | --- | --- | --- | --- | --- | --- |
| API `replicaCount` | `1` | `1` | `1` | `1` | `3` | (inherits) |
| Worker | off (`enabled=false`) | off (sync API path) | on, `queueBackend=local` | on, `queueBackend=kafka` | on, kafka | `replicaCount: 1` (caller still enables) |
| Worker runtime verified flags | `false` | `true` (local adapter path) | `true` | `false` until operator proves | `true` in values (must still be real) | (inherits) |
| MCP | off | on, 1 replica | on, 1 replica | on, 1 replica | on, 2 replicas | (inherits) |
| Data-plane (outbox / result / segment) | all off | off | off | all on | all on (higher replicas) | (inherits) |
| Queue model | N/A / local default | local / sync | local worker | Kafka + CNPG/Strimzi shape | Kafka + HA CNPG/Strimzi | (inherits) |

### 4.3 Operators, scale, network, GPU

| Concern | `values.yaml` | `kind-local` | `kind-overnight` | `staging` | `production` | `spark-share` overlay |
| --- | --- | --- | --- | --- | --- | --- |
| CNPG | off | off | on, 1 instance, 1Gi | on, 1 instance, 20Gi, backups off | on, 3 instances, 200Gi, pooler + backups | (inherits) |
| Strimzi | off | off | on, 1 broker, 1Gi topics tiny RF=1 | on, 1 broker, 20Gi | on, 3 brokers, RF=3, large storage | (inherits) |
| KEDA | **off** | **off** | **on** min0/max2, lag `5`, topic jobs | **on** min1/max2, lag `5`, topic jobs | **on** min1/max8, lag `20`, topic **segments** | **off** (GPU budget safety) |
| Ingress | off | off | off | off | on (nginx + cert-manager annotations, example host) | (inherits) |
| NetworkPolicy | off | off | on (no egress-allow-all) | on | on (ingress + monitoring selectors) | (inherits) |
| `gpuProfile.selected` | `local-cpu` | `local-cpu` | `local-cpu` | `local-cpu` | `gpu-1x24` + nodeSelector/tolerations | (inherits) |
| Model cache / trust | off | off | off | cache off | cache + model-trust on | (inherits) |
| Footprint / ResourceQuota | off | off | off | off | off by default | **on**, `mode=share`, max GPU `1`, max pods `12` |
| Drain / PDB | on by default (grace 960s, minAvailable 1) | inherits | inherits | inherits | inherits | drain on, PDB minAvailable 1 |
| Metrics | off | off | off | default | on (port 9090, scrape annotations) | (inherits) |
| Host LLM (`localLlm`) | off | wired optional (`host.docker.internal:8081`) | off / default | off | off (operator approval required) | (inherits) |

### 4.4 kind-local vs production (honest contrast)

| Concern | `values-kind-local.yaml` | `values-production.yaml` |
| --- | --- | --- |
| `platform.production` | `false` | `true` |
| Auth | `disabled` | `external_identity_required` + secret/ExternalSecrets |
| Image | `:local` / Never pull | release tag or digest |
| Worker queue | local/sync (worker often off) | `kafka` + data-plane components |
| CNPG / Strimzi | off | on (HA-shaped) |
| KEDA | off | on (lag scale companion packaging) |
| Ingress / NetworkPolicy | off / simple | on |
| GPU profile | `local-cpu` | e.g. `gpu-1x24` with node selectors |
| Claim class | laptop functional / host-LLM reachability | topology *shape* only until cluster evidence exists |

### 4.5 Production fail-closed gates (summary)

`templates/prod-required.yaml` fails production topology renders unless
operator-owned conditions are met. Non-exhaustive list:

- `platform.environment=production` for real production (not offline-render)
- External identity decision accepted with refs + 64-hex digests (or deliberate
  offline-render non-proof path for **lint only**)
- `auth.existingSecret`, non-empty `browserTrustedOrigins`
- Worker + MCP enabled with runtime-verified flags
- Metrics, NetworkPolicy, Ingress, KEDA, CNPG, Strimzi enabled
- GPU profile **not** `local-cpu`

**Offline render escape** (`auth.offlineRenderNonProof=true` +
`platform.environment=offline-render-nonproof`) is **lint/template only**. It
can never satisfy production or approved-staging evidence.

---

## 5. Template / lint commands (safe, non-mutating)

From the repo root:

```bash
helm version --short
helm lint helm/edc-translation

# Defaults (API + SA/RBAC/Service/Deployment only)
helm template edc-translation helm/edc-translation

# Kind-local preview
helm template edc-translation-local helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml

# Overnight CR-shape preview
helm template edc-translation-overnight helm/edc-translation \
  -f helm/edc-translation/values-kind-overnight.yaml

# Staging preview
helm template edc-translation-staging helm/edc-translation \
  -f helm/edc-translation/values-staging.yaml

# Production preview — expects auth secret + runtime verification flags.
# Real production still needs accepted external-identity decision fields.
# For offline topology lint only, use the non-proof environment flags
# documented in tests/templates — never for live install claims.
helm template edc-translation-prod helm/edc-translation \
  -f helm/edc-translation/values-production.yaml \
  --set auth.existingSecret=edc-translation-auth \
  --set worker.runtimeAdapterVerified=true \
  --set mcp.runtimeHttpServerVerified=true

# Spark share overlay (chart config only; not hardware smoke)
helm template edc-translation-spark helm/edc-translation \
  -f helm/edc-translation/values.yaml \
  -f helm/edc-translation/values-spark-share.yaml \
  --set worker.enabled=true

# Inspect what would be applied without installing
helm template edc-translation-local helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml \
  --debug | head -n 80
```

`helm template` / `helm lint` prove **renderability**. They do not install
operators, schedule GPUs, create real Secrets with values, or make ScaledObjects
Ready.

Optional dry-run against a real context (still not “production proven”):

```bash
helm upgrade --install edc-translation-local helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml \
  --namespace edc-local --create-namespace \
  --dry-run=client
```

Release packaging cross-check (version surfaces including chart + image tag):

```bash
python scripts/release_artifacts.py check-metadata
# or: python -m pytest -q tests/test_release_metadata.py
```

See [`11-release-and-publish.md`](11-release-and-publish.md).

---

## 6. Local kind / Docker Desktop install path (lab apply)

### 6.1 Prerequisites

1. Tools on `PATH`: `docker`, `kubectl`, `helm` (`kind` if using kind).
2. A local cluster context ready:
   - Docker Desktop Kubernetes, **or**
   - `kind create cluster --name edc-k8s-local` and
     `kubectl config use-context kind-edc-k8s-local`
3. Optional host OpenAI-compatible model on port **8081** (llama-server, ollama
   proxy, vLLM, etc.). Verify: `curl http://localhost:8081/v1/models`.
4. Built app image (script builds; manual path below).

### 6.2 Preferred one-liner (deploy helper)

```bash
# Build + load + deploy helper
MODEL_ID="<exact-id-from-v1-models>" ./scripts/deploy-to-local-k8s.sh

# Named kind cluster:
MODEL_ID="<exact-id-from-v1-models>" ./scripts/deploy-to-local-k8s.sh edc-k8s-local

# Host gateway override if host.docker.internal fails from pods:
MODEL_ID="<exact-id-from-v1-models>" HOST_IP="172.17.0.1" ./scripts/deploy-to-local-k8s.sh
```

The script:

- builds a local image tag (often `local-<git-sha>`),
- `kind load`s when the context is kind,
- runs `helm upgrade --install` with `values-kind-local.yaml` + model/host overrides,
- waits for API + MCP,
- runs an in-cluster reachability probe to the host model.

See header comments in [`scripts/deploy-to-local-k8s.sh`](../../scripts/deploy-to-local-k8s.sh).

### 6.3 Manual shape (mirrors kind-local values header)

```bash
docker build --build-arg EDC_TRANSLATION_INSTALL_PROFILE=base -t edc-translation:local .

# kind only:
kind load docker-image edc-translation:local --name edc-k8s-local

helm upgrade --install edc-translation-local ./helm/edc-translation \
  -f ./helm/edc-translation/values-kind-local.yaml \
  --namespace edc-local --create-namespace \
  --set localLlm.enabled=true \
  --set localLlm.baseUrl="http://host.docker.internal:8081" \
  --set-string localLlm.modelIds="the-exact-id-from-v1-models"
```

Post-install checks:

```bash
kubectl -n edc-local get pods,svc
helm -n edc-local status edc-translation-local
kubectl -n edc-local port-forward svc/edc-translation-local-edc-translation 8080:8080
# then curl /healthz /readyz on localhost:8080
```

Host-model debug from a throwaway pod:

```bash
kubectl -n edc-local run -it --rm debug --image=busybox --restart=Never -- sh -c \
  'wget -qO- http://host.docker.internal:8081/v1/models || echo "host.docker.internal failed"'
```

### 6.4 What kind-local actually configures

The kind-local values file points pods at the **host** model via
`host.docker.internal` / `hostAccess`, not in-cluster model weights. Chart
templates configure network and provider contract only; they do not license,
approve, or prove translation quality for the operator’s model.

- Worker often **disabled** — API uses the synchronous local queue path.
- CNPG / Strimzi / KEDA / Ingress **off**.
- Auth **disabled** for laptop convenience only.
- Enabling `localLlm` injects the live-smoke runtime gate into model-calling
  containers; still use tiny inputs.

### 6.5 Overnight kind (CR shapes only)

For disposable kind evidence with tiny CNPG/Strimzi/KEDA CR *shapes*, use
`values-kind-overnight.yaml` and the overnight capture tooling (for example
`scripts/capture-overnight-kind-evidence.py`). Label results as
`local-staging-candidate`. They are **not** approved-staging or production
evidence for strict BHS packages.

---

## 7. Secrets warnings (read before any non-local install)

| Rule | Why |
| --- | --- |
| **Never** put JWT secrets, static token hashes, Bearer tokens, or Postgres DSNs in values files checked into git | Values are config surface; secrets belong in Kubernetes Secrets / External Secrets |
| Prefer `auth.existingSecret` + secret keys (`jwtSecretKey`, `staticApiTokenHashKey`) | Chart mounts secret keys; does not invent values |
| Prefer `secretManager.enabled` + External Secrets in production | Production values enable ESO (`templates/externalsecret.yaml`) |
| Optional LLM API key only via `localLlm.apiKey.existingSecret` | Never `--set localLlm.apiKey=...` with a literal |
| Do not `kubectl get secret -o yaml` into tickets, chat, or evidence packs | Evidence captures metadata/version only (see secret-manager runbook) |
| CNPG app DSN secrets are operator/cluster-owned | Farm / worker DSN paths fail closed without real DSN; no default password |
| `helm get values` / rendered manifests can leak if someone pastes secrets into `--set` | Prefer files outside the repo or sealed/ESO refs |
| Offline-render non-proof flags are **not** a secret bypass for live clusters | Lint only |

Auth / secret runbooks:

- [`docs/runbooks/secret_manager.md`](../runbooks/secret_manager.md)
- [`docs/runbooks/auth_provider.md`](../runbooks/auth_provider.md)
- Setup auth: [`04-oidc-auth.md`](04-oidc-auth.md)

Illustrative **shape** (values never contain the secret bytes):

```bash
# Operator creates the Secret out-of-band (example shape only):
kubectl -n edc-translation create secret generic edc-translation-auth \
  --from-literal=jwt-secret='<operator-owned>' \
  --from-literal=static-api-token-hash='<operator-owned>'

helm upgrade --install edc-translation helm/edc-translation \
  -f helm/edc-translation/values-staging.yaml \
  --namespace edc-translation --create-namespace \
  --set auth.existingSecret=edc-translation-auth
```

Production path expects External Secrets Operator + ClusterSecretStore, not
hand-pasted literals in CI logs.

---

## 8. KEDA notes — packaging companion, not live scale proof

KEDA is **optional chart wiring** for lag-based scale of the worker or
segment-worker Deployment (`templates/keda-scaledobject.yaml`). Treat every
rung below as packaging unless an **approved** cluster captures applied status
and real lag drain artifacts.

| Fact | Implication |
| --- | --- |
| `keda.enabled` defaults to `false` | Nothing scales until you opt in |
| Staging/production values enable KEDA | Only when Kafka (and optionally Postgres queue) exist |
| `values-kind-overnight.yaml` enables KEDA | CR *shape* + laptop drill only unless operators + real lag exist |
| `values-spark-share.yaml` keeps KEDA **off** | Lag scale can blow GPU budget on dense boxes |
| When KEDA is on, static worker `replicas` are omitted | KEDA owns scale; drain settings still apply |
| Triggers | Kafka lag (required when enabled); optional Postgres queue depth when **not** on segment-worker topology |
| Production shape (values) | min 1 / max 8, topic `translation-segments`, lag threshold `20` |
| Staging / overnight shape | smaller max, often topic `translation-jobs`, lag `5` |
| Scale-down behavior | stabilization window (default 300s), percent/pods policies in ScaledObject |

**What KEDA packaging is not:**

- Not automatic multi-DGX or multi-node farm readiness  
- Not a substitute for GPU operator, node labels, MIG, or footprint quotas  
- Not production BHS evidence until applied ScaledObject + lag + scale-out/in
  artifacts exist from an **approved** cluster  
- Not “enterprise scale proven” from `helm template` alone  
- Not multi-node production Ready from kind overnight CR shapes  

| Path | Honesty label |
| --- | --- |
| [`docs/runbooks/keda_autoscaling.md`](../runbooks/keda_autoscaling.md) | Approved-cluster typed evidence only |
| [`docs/phase36-keda-evidence.md`](../phase36-keda-evidence.md) | Local source/template contract only |
| `scripts/keda_live_translation_worker_drill.py` | Laptop-adaptive drill when KEDA is installed; label “not multi-DGX” |

Dense-GPU coexistence (why spark-share disables KEDA):  
[`docs/runbooks/dense-gpu-footprint.md`](../runbooks/dense-gpu-footprint.md)

---

## 9. Common failures

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `helm: command not found` | Helm CLI missing | Install Helm 3; `helm version --short`. Chart path: `helm/edc-translation/` |
| `helm lint` / `helm template` fails on defaults | Broken chart checkout or wrong cwd | Run from repo root; confirm `helm/edc-translation/Chart.yaml` exists |
| Production values fail closed on template | Missing auth secret / runtime verification / identity gates | Preview with `--set auth.existingSecret=edc-translation-auth --set worker.runtimeAdapterVerified=true --set mcp.runtimeHttpServerVerified=true`; real production still needs external-identity fields (or offline-render **lint only**) |
| `required "… is required when …"` during template | Values incomplete for an enabled feature | Read the `required` message; set the named value or disable the feature |
| Kafka backend guard fails on render | `worker.queueBackend=kafka` without Postgres ledger / data-plane companions | Enable companion flags (`keda.postgres` / outbox / result consumer per `templates/backend-guard.yaml`); set bootstrap/topic/consumer group |
| KEDA ScaledObject render fails | Missing Kafka lag scale inputs | Provide `keda.kafka.bootstrapServers`, topic, consumer group when KEDA Kafka scaling is enabled |
| kind / k3d create fails or no cluster binary | Local K8s control plane unavailable | For multi-host **farm** proof use Docker multi-host substitute ([`03-farm-multihost.md`](03-farm-multihost.md)); do not invent multi-node Ready |
| `ImagePullBackOff` / image pull errors on kind-local | Image not loaded / wrong `pullPolicy` | Build `edc-translation:local`, `kind load` as needed; kind-local uses `pullPolicy: Never` |
| Deploy script: dirty worktree blocks default tag | Uncommitted changes | Commit/stash, or set explicit `IMAGE_TAG` for local experiments (`scripts/deploy-to-local-k8s.sh`) |
| Pods cannot reach host model | `host.docker.internal` fails on this Docker/kind path | Set `HOST_IP` / `hostAccess.hostIP` (e.g. bridge gateway); debug with a throwaway busybox pod (§6.3) |
| API up, no worker pods | Default / kind-local often leave worker off | Expected for sync path; enable worker values only when you need queue processing |
| Chart `appVersion` / image tag confusion | Local `:local` vs release `1.2.0` | Keep release-shaped installs on **1.2.0**; kind-local is not release proof ([`11-release-and-publish.md`](11-release-and-publish.md)) |
| Strimzi/CNPG/KEDA templates render but CRs never Ready | Operators not installed or single-node lab | Render ≠ Ready; capture operator status separately; do not claim HA production from template |
| Stakeholders treat green lab pods as multi-node Ready | Honesty ladder collapse | Re-state §1: lab apply is packaging/lab only; multi-node production Ready remains **not claimed** |

Also: [`docs/help/troubleshooting.md`](../help/troubleshooting.md) (Helm render / chart section).

---

## 10. Rollback notes

### 10.1 Helm-native rollback (application / config revision)

```bash
# See release history
helm -n <namespace> history <release>

# Roll back to previous revision
helm -n <namespace> rollback <release> 0
# or explicit revision:
helm -n <namespace> rollback <release> <revision>

# Confirm
helm -n <namespace> status <release>
kubectl -n <namespace> rollout status deploy/<api-deployment>
# Require both:
#   /healthz alive
#   /readyz ready
```

Rules of thumb:

1. Record chart version, image digest/tag, values files, and git SHA **before**
   upgrade.
2. Prefer immutable image digests for anything beyond kind-local.
3. After rollback, re-run the **smallest approved smoke** for that environment.
4. Laptop kind rollback is operational practice only — not
   `rollout-smoke-rollback` production evidence.

### 10.2 When rollback is unsafe

| Situation | Action |
| --- | --- |
| No Postgres migration committed | Helm/app rollback to prior immutable revision is usually safe |
| Forward migration **committed** | Do **not** delete migration rows or assume old binary is schema-compatible; prefer forward fix or reviewed restore |
| In-flight translation jobs | Respect drain: `terminationGracePeriodSeconds`, PDB `minAvailable`, lease TTL; do not SIGKILL mid-job casually |
| KEDA-owned replicas | Rollback chart may reintroduce static replicas or change ScaledObject; wait for cooldown and verify HPA/ScaledObject |
| Secrets rotated mid-flight | Rolling back app without matching secret material can fail auth/readiness |

Platform-neutral checklist:  
[`docs/runbooks/upgrade_rollback.md`](../runbooks/upgrade_rollback.md)

Approved-cluster evidence (strict gate; kind is not enough):  
[`docs/runbooks/rollout_smoke_rollback.md`](../runbooks/rollout_smoke_rollback.md)

Farm upgrade order (when using durable queue plane):

1. Postgres migrations  
2. API / control plane  
3. Workers (rolling, drain-safe)  
4. KEDA ScaledObject last  

See [`docs/runbooks/translation-farm-ops.md`](../runbooks/translation-farm-ops.md).

---

## 11. Honest limits of laptop kind / k3d

A single-host kind or k3d cluster **can**:

- Render and apply chart shapes  
- Exercise API / MCP / local queue paths  
- Optionally host tiny CNPG/Strimzi/KEDA CR *shapes* (`values-kind-overnight.yaml`)  
- Reach a host-bound LLM for functional smoke  
- Practice `helm upgrade` / `helm rollback` mechanics  

A single-host kind/k3d cluster **cannot** honestly claim:

- Multi-node Ready production topology  
- Multi-DGX or multi-physical-VM farm readiness  
- HA Postgres/Kafka durability equal to production instance counts  
- Production/live BHS 100 or `claimable_100: true`  
- That KEDA packaging “proves” enterprise scale without real lag drain artifacts  
- That External Secrets “proves” production secret-manager without approved-cluster capture  

If multi-node Ready is incomplete on the laptop path, do **not** re-label kind
pods or KEDA drills as multi-node production. Prefer the Docker multi-host
substitute below for adaptive multi-host reclaim evidence.

---

## 12. Multi-machine Docker substitute (use this instead of overclaiming kind)

When you need multi-host reclaim / lease fencing without inventing a multi-node
K8s cluster:

| Path | Script / doc | Label honesty |
| --- | --- | --- |
| Multi-process stand-in | `scripts/farm_multiprocess_bed.py` | `multi_process_not_multi_host` — **not** multi-host |
| Single-host multi-worker Postgres | `scripts/farm_postgres_multiprocess_bed.py` | single host only |
| **Multi-host Docker network farm** | `scripts/farm_multihost_docker_bed.py` | `multi_host_docker_network_farm` — adaptive multi-VM stand-in |
| Scale sim / controller tests | `scripts/multi_machine_scale_sim.py` | sim, not cluster Ready |
| Setup guide | [`03-farm-multihost.md`](03-farm-multihost.md) | operator path for farm beds |
| Topology map | [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md) | where farm sits vs Helm |
| Ops runbook | [`docs/runbooks/translation-farm-ops.md`](../runbooks/translation-farm-ops.md) | join/leave, upgrade order, validation |
| Coordination ADR | [`docs/adr/2026-07-28-translation-farm-coordination-plane.md`](../adr/2026-07-28-translation-farm-coordination-plane.md) | lease + Kafka + KEDA plane |
| Dense GPU share | [`docs/runbooks/dense-gpu-footprint.md`](../runbooks/dense-gpu-footprint.md) | footprint budgets; spark-share overlay |

Example:

```bash
# Requires: docker, network edc_translation_default, postgres healthy
python scripts/farm_multihost_docker_bed.py 1000
```

Bare-metal multi-DGX / multi-physical-VM remains **unproven** from the Docker
stand-in alone. Do not upgrade that evidence into “K8s multi-node Ready.”

Single-machine durable compose (non-farm): [`docs/runbooks/single-machine.md`](../runbooks/single-machine.md)  
Local product stack (API/MCP/mock): [`docs/local-stack-runbook.md`](../local-stack-runbook.md) and
`docker-compose.local.yml`.

---

## 13. Production install shape (operator-owned)

Production values enable auth secret requirements, External Secrets, CNPG,
Strimzi, KEDA, NetworkPolicy, Ingress, model cache/trust, and a GPU profile.
Guards live in `templates/prod-required.yaml` and related fail-closed templates.

Before any production claim, operators still need (non-exhaustive):

- Approved cluster with operators installed (CNPG, Strimzi, KEDA, cert-manager, ingress, monitoring, External Secrets)  
- Auth identity decision + secrets — not offline-render escapes  
- Image registry, digest, SBOM/signature/provenance refs  
- GPU scheduling and model provenance  
- Reviewed backup/restore, rollout, and live smoke artifacts  
- Manual reviewed score + strict `bhs-run` with `claimable_100: true` if claiming 100  

GitOps stubs (templates ≠ production proof): [`gitops/argocd/`](../../gitops/argocd/)  
ArgoCD runbook: [`docs/runbooks/argocd_gitops.md`](../runbooks/argocd_gitops.md)  
Staging readiness inventory: [`docs/kubernetes-staging-readiness-2026-05-16.md`](../kubernetes-staging-readiness-2026-05-16.md)  
Release identity / package gates: [`11-release-and-publish.md`](11-release-and-publish.md), [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md)

Illustrative production-shaped install (still requires real identity decision
fields and cluster operators — this is not a paste-and-claim path):

```bash
helm upgrade --install edc-translation helm/edc-translation \
  -f helm/edc-translation/values-production.yaml \
  --namespace edc-translation --create-namespace \
  --set auth.existingSecret=edc-translation-auth \
  --set image.repository=registry.example.com/edc-translation \
  --set image.digest=sha256:<immutable> \
  --set worker.runtimeAdapterVerified=true \
  --set mcp.runtimeHttpServerVerified=true
  # plus operator-owned externalIdentity.* accepted fields
```

---

## 14. Chart template map (quick orientation)

| Template | Role when enabled |
| --- | --- |
| `deployment.yaml` / `service.yaml` | API |
| `mcp-deployment.yaml` / `mcp-service.yaml` | MCP HTTP |
| `worker-deployment.yaml` | Worker Deployment (static replicas unless KEDA on) |
| `data-plane-deployments.yaml` | Outbox / result consumer / segment worker |
| `keda-scaledobject.yaml` | Lag-based ScaledObject companion (**packaging** until live proof) |
| `cnpg.yaml` | CloudNativePG Cluster (+ optional pooler/backups) |
| `strimzi.yaml` | Kafka + topics CR shapes |
| `externalsecret.yaml` | External Secrets target for auth material |
| `ingress.yaml` / `networkpolicy.yaml` | Edge + egress/ingress policy |
| `resource-quota.yaml` | Footprint budgets (spark-share / footprint.enabled) |
| `pdb.yaml` | PodDisruptionBudget for drain-safe scale |
| `prod-required.yaml` | Fail-closed production gates |
| `backend-guard.yaml` | Kafka + data-plane companion requirements |
| `llm-external-service.yaml` | ExternalName to host model (kind-local) |
| `rbac.yaml` / `serviceaccount.yaml` | Least-privilege SA |

---

## 15. Claim boundary (read this)

| Allowed | Not allowed |
| --- | --- |
| “Chart **1.2.0** renders with values X” | “Multi-node cluster is Ready because helm template passed” |
| “kind-local ran API/MCP with host LLM” | “Production / multi-DGX proven on laptop kind” |
| “KEDA ScaledObject *template* matches lag contract” | “KEDA automatically scales multi-DGX farm” / live scale proven from packaging |
| “Multi-host Docker farm reclaim passed” | “That equals bare-metal multi-DGX or HA K8s Ready” |
| “helm rollback restored prior revision on lab cluster” | “rollout-smoke-rollback production package closed without approved cluster + review” |
| Product version **1.2.0** packaging alignment | `claimable_100` or production BHS without external artifacts |
| “spark-share ResourceQuota rendered” | “Dense GPU soak / model approval complete” |

**v1.2.0. No false Ready multi-node claims.**

Authoritative claimability tip: [`BHS_STATUS.md`](../../BHS_STATUS.md)  
Topology map: [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md)  
Release / publish gates: [`11-release-and-publish.md`](11-release-and-publish.md)  
Next setup step: [`06-validation.md`](06-validation.md)

---

## Related docs

| Doc | Why |
| --- | --- |
| [`00-overview.md`](00-overview.md) | Series map and honesty |
| [`03-farm-multihost.md`](03-farm-multihost.md) | Multi-host substitute when kind is not multi-node Ready |
| [`04-oidc-auth.md`](04-oidc-auth.md) | Auth modes for non-local values |
| [`06-validation.md`](06-validation.md) | Gates after packaging/lab smoke |
| [`11-release-and-publish.md`](11-release-and-publish.md) | Chart/app/image **1.2.0** alignment and package gates |
| [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md) | Full deploy-shape ladder (process → compose → farm → Helm) |
| [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) | What 1.2.0 includes / refuses |
| [`docs/help/troubleshooting.md`](../help/troubleshooting.md) | Broader symptom matrix including Helm |
| [`docs/runbooks/keda_autoscaling.md`](../runbooks/keda_autoscaling.md) | Approved-cluster KEDA evidence only |
| [`BHS_STATUS.md`](../../BHS_STATUS.md) | Tip claimability state |
