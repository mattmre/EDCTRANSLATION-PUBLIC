# 02 — Docker Compose setups (v1.2.0)

**Product version:** `1.2.0`  
**Audience:** operators and developers standing up local or laptop stacks  
**Honesty tier:** T2 laptop-max  
**`claimable_100`:** `false` for every file on this page

None of the four checked-in Compose files are production evidence. They do
**not** support production/live BHS score increases, multi-DGX claims,
corporate IdP approval, or `claimable_100=true`. A green `/health` after
`compose up` is local wiring proof only.

| Related doc | Use when |
|---|---|
| [00-overview.md](00-overview.md) | Setup series map |
| [01-local-dev.md](01-local-dev.md) | Process-local Python path (no compose) |
| [03-farm-multihost.md](03-farm-multihost.md) | Multi-host Docker farm / scale beds (not these four files) |
| [08-workers-and-queues.md](08-workers-and-queues.md) | Worker CLI, lease/queue backends, data-plane daemons |
| [12-security-hardening.md](12-security-hardening.md) | Secrets hygiene, farm DSN fail-closed, auth modes |
| [04-oidc-auth.md](04-oidc-auth.md) | Lab OIDC (compose defaults stay `disabled`) |
| [Local stack runbook](../local-stack-runbook.md) | Longer notes for `docker-compose.local.yml` |
| [Single-machine durable path](../runbooks/single-machine.md) | Short S1 path for `docker-compose.single-machine.yml` |
| [Live provider setup](../live-provider-setup.md) | Opt-in live model gates |
| [05-helm-k8s.md](05-helm-k8s.md) | Production packaging path (still not claim) |
| [releases/v1.2.0.md](../releases/v1.2.0.md) · [BHS_STATUS.md](../../BHS_STATUS.md) | Identity and claimability tip |

---

## Table of contents

1. [Honesty boundaries](#honesty-boundaries)
2. [Four files at a glance](#four-files-at-a-glance)
3. [When to use which stack](#when-to-use-which-stack)
4. [When NOT to use each file](#when-not-to-use-each-file)
5. [Host port map](#host-port-map)
6. [Network diagrams](#network-diagrams)
7. [Volume notes](#volume-notes)
8. [Health checks](#health-checks)
9. [Sample curl after up](#sample-curl-after-up)
10. [Start / stop runbooks](#start--stop-runbooks)
11. [Postgres networking notes](#postgres-networking-notes)
12. [Secrets: local placeholders vs production](#secrets-local-placeholders-vs-production)
13. [Credential / auth matrix](#credential--auth-matrix-compose-stacks)
14. [Common failure matrix](#common-failure-matrix)
15. [Resource ceilings](#resource-ceilings-honest)
16. [What these stacks are not](#what-these-stacks-are-not)
17. [Quick decision flowchart](#quick-decision-flowchart)

---

## Honesty boundaries

| Claim | Status |
|---|---|
| Local API/MCP/worker smoke | Supported by compose files when healthy |
| Durable Postgres job path (S1 / prod-like) | Supported for **local validation only** |
| Kafka/outbox data-plane integration | Supported by `local-data-plane` only |
| Production / live BHS evidence | **Not** claimed by any compose file |
| Auth hardened for multi-tenant use | **No** — all four files set `EDC_AUTH_MODE=disabled` |
| Production credentials / vault | **No** — fixed local passwords only |
| Multi-DGX / multi-node K8s production | **No** — single-host Docker only |
| Multi-host farm lease reclaim | **No** on these four files alone — see [03-farm-multihost.md](03-farm-multihost.md) |
| Mock LLM as quality or live-provider evidence | **No** |

Default Postgres password strings such as `edc_translation_local_only` are
**local laptop placeholders**. They are not a production credential path and
must never be reused outside disposable compose networks. Farm scripts and
bootstrap **fail closed** when real DSNs/secrets are missing — they do not
embed production passwords. Details: [12-security-hardening.md](12-security-hardening.md).

---

## Four files at a glance

| File | Purpose (honest) | Services | Job backend | Queue | Typical use |
|---|---|---|---|---|---|
| `docker-compose.local.yml` | Dev / product E2E wiring with mock LLM | API + MCP + mock-llm + Postgres + Redpanda | File store (`JOB_STORE_DIR`) | n/a (API path) | First local product smoke |
| `docker-compose.single-machine.yml` | Single-host durable path (S1) | API + worker + Postgres | Postgres | Postgres | Durable jobs + worker on one laptop |
| `docker-compose.prod.yml` | **Production-like** Docker Desktop validation (not packaging) | API + worker + Postgres | Postgres | Postgres | Optional external model hooks |
| `docker-compose.local-data-plane.yml` | Local Postgres + Kafka outbox path | API + worker + outbox + result-consumer + Postgres + Redpanda | Postgres | Kafka (Redpanda) | Data-plane integration smoke |

### Project names / images

| File | Compose project / notes |
|---|---|
| `docker-compose.local.yml` | Project name `edc-translation-local`; builds `edc-translation:local` (`INSTALL_PROFILE=base`) |
| `docker-compose.single-machine.yml` | Builds with `INSTALL_PROFILE=production`; default project name from directory |
| `docker-compose.prod.yml` | Builds with `INSTALL_PROFILE=production`; default project name from directory |
| `docker-compose.local-data-plane.yml` | Project name `edc-translation-local-data-plane`; image default `edc-translation:supply-chain-check`, `pull_policy: never`, bind-mounts source |

### Job / queue / worker comparison

| File | Job backend | Queue backend | Worker process | Worker queue flag |
|---|---|---|---|---|
| `local.yml` | File store (`EDC_TRANSLATION_JOB_STORE_DIR=/data/jobs`) | n/a | none (API handles path) | — |
| `single-machine.yml` | Postgres | Postgres | `edc-translation-worker` | `--queue-backend postgres` |
| `prod.yml` | Postgres | Postgres | `edc-translation-worker` | `--queue-backend postgres` |
| `local-data-plane.yml` | Postgres | Kafka (Redpanda) | worker + outbox-publisher + result-consumer | worker: `--queue-backend kafka` |

Worker and queue semantics (leases, heartbeats, data-plane roles):  
[08-workers-and-queues.md](08-workers-and-queues.md).

### Auth, secrets, and live-model defaults

| File | `EDC_AUTH_MODE` | Postgres password | Live / model notes |
|---|---|---|---|
| `local.yml` | `disabled` | fixed `edc_translation_local_only` (user `edc_translation`) | Points at **mock-llm**; `LIVE_SMOKE=1` is for mock wiring only — not production quality |
| `single-machine.yml` | `disabled` | `${EDC_TRANSLATION_POSTGRES_PASSWORD:-edc_translation_local_only}` (user `edc`) | No bundled model; use `deterministic_ci` for wiring |
| `prod.yml` | `disabled` | same env default as single-machine | Live env pass-through; remains off until operator sets live vars |
| `local-data-plane.yml` | `disabled` | fixed `edc_translation_local_only` (user `edc`) | No cloud credentials; opt-in smoke script only |

---

## When to use which stack

### Prefer `docker-compose.local.yml` when you need

- Quick API + MCP HTTP surfaces with a **bundled mock** OpenAI-compatible LLM
- File-backed job store (`EDC_TRANSLATION_JOB_STORE_DIR`) for local product E2E
- Side containers (Postgres, Redpanda) present for optional schema/topic work
  without wiring the API to them by default
- Overnight / bootstrap-friendly local smoke (`scripts/bootstrap_overnight.sh`
  targets this file)

**Do not** treat healthy `/health` with the mock model as approved production
readiness. `/readyz` remains intentionally non-authoritative for mock-only
paths. Mock completions are **wiring**, not quality or live-provider evidence.

### Prefer `docker-compose.single-machine.yml` when you need

- A **durable** Postgres-backed job queue and a real worker on **one machine**
- The same lease/heartbeat/deadline defaults used for cluster drain thinking
- Fewer moving parts than Kafka/outbox multi-service stacks
- Sidecar / OCR host integration against a simple durable API  
  (`docs/runbooks/edcommander-sidecar.md`, `docs/sidecar-ocr-integration.md`)
- A host-published Postgres port for farm DSN bootstrap ([03](03-farm-multihost.md))

Use this as the default **single-machine durable** path (S1). It is still
local-only: auth disabled, local password, no production claimability.  
Worker details: [08-workers-and-queues.md](08-workers-and-queues.md).

### Prefer `docker-compose.prod.yml` when you need

- A production-**like** API + worker + Postgres stack for Docker Desktop
  validation
- Optional hook-up to an **external** OpenAI-compatible model (opt-in; see
  live-smoke env below)
- No bundled mock-llm

This file is **not** a production deploy artifact. It does not replace Helm,
Ansible, GitOps, CNPG, Strimzi, or operator-reviewed production packages.
The filename contains `prod` for “prod-like topology,” not production claim.

### Prefer `docker-compose.local-data-plane.yml` when you need

- End-to-end **Postgres job backend + Kafka queue** with outbox publisher and
  result consumer
- Integration smoke via `scripts/local_data_plane_smoke.py` (opt-in env
  `EDC_TRANSLATION_LOCAL_DATA_PLANE_SMOKE`)
- Bind-mounted `edc_translation/` source for rapid local iteration without
  image rebuilds (requires a pre-existing runtime image)

Intentionally uses fixed local credentials, single-node Redpanda, disabled
auth, and no cloud credentials. Not production evidence.  
Daemon roles: [08-workers-and-queues.md](08-workers-and-queues.md).

### Goal → file (summary)

| Goal | Choose |
|---|---|
| Durable jobs on one host, minimal surface | `docker-compose.single-machine.yml` |
| Dev API + MCP + mock LLM for product wiring | `docker-compose.local.yml` |
| Production-like API/worker + optional live model on laptop | `docker-compose.prod.yml` |
| Kafka fanout / outbox / result-consumer path | `docker-compose.local-data-plane.yml` |
| Multi-host farm scale / chaos beds | **Not these files** — [03-farm-multihost.md](03-farm-multihost.md) + `EDC_TRANSLATION_POSTGRES_FARM_DSN` |
| Worker/queue theory and CLI flags | [08-workers-and-queues.md](08-workers-and-queues.md) |
| Secrets, OIDC, farm DSN fail-closed | [12-security-hardening.md](12-security-hardening.md) |
| Cluster production packaging | Helm / Ansible / GitOps ([05-helm-k8s.md](05-helm-k8s.md)) |

---

## When NOT to use each file

Use this section before starting a stack. Picking the wrong file wastes ports,
images, and trust.

### Do **not** use `docker-compose.local.yml` when

| Situation | Prefer instead |
|---|---|
| You need Postgres-backed durable job leases / worker reclaim | `single-machine.yml` or `prod.yml` → [08](08-workers-and-queues.md) |
| You need Kafka outbox / result-consumer path | `local-data-plane.yml` |
| You need production-profile image extras (`INSTALL_PROFILE=production`) | `single-machine.yml` or `prod.yml` |
| You treat mock-llm completions as live quality or provider evidence | Live opt-in + real endpoint ([live-provider-setup.md](../live-provider-setup.md)); never claim from mock |
| You need host-reachable Postgres for farm DSN bootstrap | `single-machine.yml` (publishes `15434`) — local.yml Postgres is **not** published → [03](03-farm-multihost.md) |
| You need multi-tenant auth | OIDC setup ([04-oidc-auth.md](04-oidc-auth.md)); compose leaves `EDC_AUTH_MODE=disabled` → [12](12-security-hardening.md) |
| Port `18080` is already taken by `prod.yml` | Stop the other stack or change ports; do not force both |

### Do **not** use `docker-compose.single-machine.yml` when

| Situation | Prefer instead |
|---|---|
| You only need API + MCP + mock LLM wiring without a worker | `local.yml` |
| You need Kafka / outbox / result-consumer | `local-data-plane.yml` |
| You need MCP HTTP surface on a published port | `local.yml` (`18081`) — single-machine has API only |
| You need external OpenAI-compatible env hooks pre-wired | `prod.yml` (live-smoke env pass-through) |
| You need production packaging evidence | Helm / Ansible / GitOps — not compose |
| You need multi-host lease kill / reclaim | Farm beds ([03](03-farm-multihost.md)), not this single-host file |

### Do **not** use `docker-compose.prod.yml` when

| Situation | Prefer instead |
|---|---|
| You need a mock LLM without external models | `local.yml` |
| You need MCP HTTP | `local.yml` |
| You need Kafka data plane | `local-data-plane.yml` |
| You intend to cite the stack as production deploy | Helm charts, operator packages — **compose is not production packaging** |
| You will run live providers without `EDC_TRANSLATION_LIVE_SMOKE=1` | Do not — live remains fail-closed / opt-in |
| Name “prod” misleads stakeholders into readiness claims | Use `single-machine.yml` naming when teaching S1 durable path |

### Do **not** use `docker-compose.local-data-plane.yml` when

| Situation | Prefer instead |
|---|---|
| You lack a prebuilt image (`edc-translation:supply-chain-check` or override) | Build/tag the image first, or use a build-based compose file |
| You only need simple durable jobs (no Kafka) | `single-machine.yml` |
| You need MCP + mock LLM | `local.yml` |
| You need image rebuild on every code change | This file **bind-mounts** source (`pull_policy: never`); rebuild image only when deps change |
| You want production Kafka (Strimzi / multi-broker) evidence | Operator cluster path — single-node Redpanda is not that |
| You expect `restart: always` resilience | All data-plane services use `restart: "no"` by design |

### Never use any of these four files when

- Claiming production/live BHS 100 or `claimable_100`
- Multi-DGX or multi-node production cluster proof
- Corporate tenant IdP / vault integration demos that imply production secrets
- Public internet exposure (all host ports bind `127.0.0.1` only — keep it that way)
- Replacing Helm/Ansible/GitOps as the packaging story
- Replacing farm beds ([03](03-farm-multihost.md)) for multi-host lease fencing

---

## Host port map

All published ports bind to `127.0.0.1` only. Do not rebind to `0.0.0.0`
for “convenience” — that is a security regression on a laptop with auth
disabled. See [12-security-hardening.md](12-security-hardening.md).

### Port collision overview

| Host port | `local` | `single-machine` | `prod` | `local-data-plane` (default) |
|---|:---:|:---:|:---:|:---:|
| `18080` | API | — | API | — |
| `18081` | MCP | — | — | — |
| `18082` | mock-llm | — | — | — |
| `18083` | — | — | — | API |
| `18084` | — | API | — | — |
| `18181` | — | — | — | outbox health |
| `18182` | — | — | — | worker health |
| `18183` | — | — | — | result-consumer health |
| `15432` | — | — | Postgres | — |
| `15433` | — | — | — | Postgres |
| `15434` | — | Postgres | — | — |
| `19092` | Redpanda ext | — | — | — |
| `19093` | — | — | — | Redpanda ext |

**Collision note:** `local` and `prod` both default API host port `18080`.
Do not run both stacks at once without changing ports. Single-machine uses
`18084` / `15434`; data-plane uses `18083` / `15433` to stay clear of those.

### Per-file published endpoints

#### `docker-compose.local.yml`

| Service | Host | Container | Host health path |
|---|---|---|---|
| api | `127.0.0.1:18080` | `8080` | `GET /health` |
| mcp | `127.0.0.1:18081` | `8081` | `GET /health` |
| mock-llm | `127.0.0.1:18082` | `8082` | `GET /healthz` |
| postgres | *(not published)* | `5432` internal | `pg_isready` inside container |
| redpanda | `127.0.0.1:19092` | external Kafka advertise | `rpk` inside container |
| jobs-init | — | one-shot chown | exits successfully |

Postgres is **internal-only** in this file (no host port). Reach it via
`docker compose exec` into the postgres container, not `localhost:5432`.

#### `docker-compose.single-machine.yml`

| Service | Host | Container | Host health path |
|---|---|---|---|
| api | `127.0.0.1:18084` | `8080` | `GET /health` |
| postgres | `127.0.0.1:15434` | `5432` | `pg_isready -U edc` (compose healthcheck) |
| worker | *(no host API port)* | health on container `8082` | exec into container or add a publish if needed |

#### `docker-compose.prod.yml`

| Service | Host | Container | Host health path |
|---|---|---|---|
| api | `127.0.0.1:18080` | `8080` | `GET /health` |
| postgres | `127.0.0.1:15432` | `5432` | `pg_isready -U edc` |
| worker | *(no host API port)* | — | logs / `docker compose ps` |

#### `docker-compose.local-data-plane.yml`

Ports are overridable via env; defaults:

| Service | Host default | Env override | Health path |
|---|---|---|---|
| api | `127.0.0.1:18083` | `EDC_TRANSLATION_INTEGRATION_API_PORT` | `GET /readyz` |
| postgres | `127.0.0.1:15433` | `EDC_TRANSLATION_INTEGRATION_POSTGRES_PORT` | `pg_isready -U edc` |
| redpanda (Kafka external) | `127.0.0.1:19093` | `EDC_TRANSLATION_INTEGRATION_KAFKA_PORT` | `rpk cluster info` |
| outbox-publisher health | `127.0.0.1:18181` | `EDC_TRANSLATION_INTEGRATION_OUTBOX_HEALTH_PORT` | `GET /healthz` |
| worker health | `127.0.0.1:18182` | `EDC_TRANSLATION_INTEGRATION_WORKER_HEALTH_PORT` | `GET /health` |
| result-consumer health | `127.0.0.1:18183` | `EDC_TRANSLATION_INTEGRATION_RESULT_HEALTH_PORT` | `GET /healthz` |

---

## Network diagrams

All four stacks use a single Compose project network (bridge). Service names
are DNS names inside that network. Host processes use published loopback ports
only.

### `docker-compose.local.yml`

```mermaid
flowchart TB
  subgraph host["Host loopback 127.0.0.1"]
    HAPI["API :18080"]
    HMCP["MCP :18081"]
    HMOCK["mock-llm :18082"]
    HRP["Redpanda Kafka :19092"]
  end

  subgraph net["Compose network: edc-translation-local"]
    jobsInit["jobs-init<br/>chown jobs volume"]
    api["api :8080<br/>file job store"]
    mcp["mcp :8081"]
    mock["mock-llm :8082"]
    pg["postgres :5432<br/>NOT published"]
    rp["redpanda<br/>internal :9092 / ext :19092"]
    volJobs[("volume<br/>edc_translation_jobs")]
    volPg[("volume<br/>edc_translation_postgres")]
    volRp[("volume<br/>edc_translation_redpanda")]
  end

  HAPI --> api
  HMCP --> mcp
  HMOCK --> mock
  HRP --> rp

  jobsInit --> volJobs
  api --> volJobs
  mcp --> volJobs
  api --> mock
  mcp --> mock
  api -.->|depends_on healthy; not job DSN| pg
  api -.->|depends_on started; not wired as queue| rp
  pg --> volPg
  rp --> volRp
```

Notes:

- API/MCP use **file** job store on the shared jobs volume, not Postgres DSN.
- Postgres and Redpanda are present for optional schema/topic experiments and
  dependency ordering; they are not the API job backend in this file.
- Mock LLM is the default `EDC_TRANSLATION_LOCAL_LLM_BASE_URL`.

### `docker-compose.single-machine.yml`

```mermaid
flowchart TB
  subgraph host["Host loopback 127.0.0.1"]
    HAPI["API :18084"]
    HPG["Postgres :15434"]
  end

  subgraph net["Compose network project default"]
    api["api :8080<br/>JOB_BACKEND=postgres"]
    worker["worker<br/>queue-backend postgres<br/>health :8082 internal"]
    pg["postgres :5432"]
    vol[("volume<br/>single_machine_pg")]
  end

  HAPI --> api
  HPG --> pg
  api -->|DSN @postgres:5432| pg
  worker -->|DSN + lease/claim| pg
  pg --> vol
```

### `docker-compose.prod.yml`

```mermaid
flowchart TB
  subgraph host["Host loopback 127.0.0.1"]
    HAPI["API :18080"]
    HPG["Postgres :15432"]
    EXT["Optional external<br/>OpenAI-compatible model<br/>host.docker.internal or remote"]
  end

  subgraph net["Compose network project default"]
    api["api :8080<br/>JOB_BACKEND=postgres"]
    worker["worker<br/>queue-backend postgres"]
    pg["postgres :5432"]
    vol[("volume<br/>postgres_data")]
  end

  HAPI --> api
  HPG --> pg
  api --> pg
  worker --> pg
  pg --> vol
  api -.->|only if LIVE_SMOKE=1<br/>+ BASE_URL + MODEL_IDS| EXT
  worker -.->|same live env| EXT
```

### `docker-compose.local-data-plane.yml`

```mermaid
flowchart LR
  subgraph host["Host loopback 127.0.0.1"]
    HAPI["API :18083"]
    HPG["Postgres :15433"]
    HK["Kafka :19093"]
    HOB["outbox health :18181"]
    HW["worker health :18182"]
    HRC["result-consumer health :18183"]
  end

  subgraph net["Compose network: edc-translation-local-data-plane"]
    api["api<br/>JOB=postgres QUEUE=kafka"]
    outbox["outbox-publisher"]
    worker["worker<br/>queue-backend kafka"]
    result["result-consumer"]
    pg["postgres"]
    rp["redpanda<br/>internal :9092"]
    volPg[("postgres_data")]
    volRp[("redpanda_data")]
    src["bind-mount ro<br/>./edc_translation<br/>./schemas"]
  end

  HAPI --> api
  HPG --> pg
  HK --> rp
  HOB --> outbox
  HW --> worker
  HRC --> result

  api --> pg
  outbox --> pg
  outbox -->|publish jobs| rp
  worker --> rp
  worker --> pg
  result --> rp
  result --> pg
  pg --> volPg
  rp --> volRp
  src --> api
  src --> outbox
  src --> worker
  src --> result
```

Data path (honest, simplified): API enqueues in Postgres → outbox-publisher
ships to Kafka topics → worker consumes → results flow through result-consumer
back into durable store. Exact topic names and failure modes are covered by
`scripts/local_data_plane_smoke.py` and
[08-workers-and-queues.md](08-workers-and-queues.md), not by this diagram alone.

---

## Volume notes

Named volumes persist across `docker compose down` (without `-v`). They do
**not** survive `down -v` or volume prune. None of these volumes are
production backups or disaster-recovery artifacts.

| Compose file | Volume name | Mount | Contents / role |
|---|---|---|---|
| `local.yml` | `edc_translation_jobs` | `/data/jobs` (api, mcp; chown via jobs-init) | File-backed job store; non-root uid `65532` after init |
| `local.yml` | `edc_translation_postgres` | `/var/lib/postgresql/data` | Local PG data; **not** used as API job backend by default |
| `local.yml` | `edc_translation_redpanda` | `/var/lib/redpanda/data` | Local broker data for optional topic work |
| `single-machine.yml` | `single_machine_pg` | `/var/lib/postgresql/data` | Durable job queue / leases for S1 |
| `prod.yml` | `postgres_data` | `/var/lib/postgresql/data` | Durable job queue for prod-like stack |
| `local-data-plane.yml` | `postgres_data` | `/var/lib/postgresql/data` | Jobs + model registry backend |
| `local-data-plane.yml` | `redpanda_data` | `/var/lib/redpanda/data` | Kafka-compatible topics |

### Bind mounts (data-plane only)

`docker-compose.local-data-plane.yml` mounts:

| Host path | Container path | Mode |
|---|---|---|
| `./edc_translation` | `/app/edc_translation` | read-only |
| `./schemas` | `/app/schemas` | read-only |

Implications:

- Python source changes apply without rebuild (image still required for deps).
- `pull_policy: never` — Docker will not pull the runtime image; it must exist
  locally (`EDC_TRANSLATION_RUNTIME_IMAGE`, default
  `edc-translation:supply-chain-check`).
- Schema edits on host are visible immediately; restart services if processes
  cache loaded modules.

### Volume hygiene

```bash
# Stop and keep data
docker compose -f docker-compose.single-machine.yml down

# Stop and DELETE named volumes (destructive local reset)
docker compose -f docker-compose.single-machine.yml down -v

# Inspect volumes for a project
docker volume ls | grep -E 'edc|single_machine|postgres_data|redpanda'
```

Password / user mismatch after first init: Postgres only applies
`POSTGRES_USER` / `POSTGRES_PASSWORD` on **empty** data dirs. Changing the
password env later without `down -v` leaves the old password in the volume —
a common failure (see [Common failure matrix](#common-failure-matrix)).

---

## Health checks

### What each endpoint means

| Endpoint | Meaning | Honest use |
|---|---|---|
| `/health` / `/healthz` / `/live` | Process liveness | Wiring smoke; **not** production readiness |
| `/readyz` | Dependency readiness when configured | Postgres/Kafka/model dirs when wired; mock-only stacks are still not production-ready |
| `pg_isready` | Postgres accepts connections | Local DB up; not backup or HA proof |
| `rpk cluster info` | Single-node Redpanda responds | Local broker up; not Strimzi multi-broker proof |

### Compose-defined healthchecks (in-file)

| File | Service | Probe |
|---|---|---|
| `local.yml` | api | `python` open `http://127.0.0.1:8080/health` |
| `local.yml` | mcp | `http://127.0.0.1:8081/health` |
| `local.yml` | mock-llm | `http://127.0.0.1:8082/healthz` |
| `local.yml` | postgres | `pg_isready -U edc_translation -d edc_translation` |
| `local.yml` | redpanda | *(no compose healthcheck)*; `depends_on: service_started` |
| `single-machine.yml` | postgres | `pg_isready -U edc` |
| `prod.yml` | postgres | `pg_isready -U edc` |
| `local-data-plane.yml` | postgres | `pg_isready -U edc -d edc_translation` |
| `local-data-plane.yml` | redpanda | `rpk cluster info --brokers=127.0.0.1:9092` |
| `local-data-plane.yml` | api | `http://127.0.0.1:8080/readyz` |
| `local-data-plane.yml` | outbox-publisher | `http://127.0.0.1:8081/healthz` |
| `local-data-plane.yml` | worker | `http://127.0.0.1:8082/health` |
| `local-data-plane.yml` | result-consumer | `http://127.0.0.1:8083/healthz` |

Note: `single-machine` and `prod` API/worker services have **no** compose
`healthcheck:` block; use host `curl` against the published API port. Worker
probe semantics: [08-workers-and-queues.md](08-workers-and-queues.md).

### Host-side probes after `up`

#### Local (mock + MCP)

```bash
curl -fsS http://127.0.0.1:18080/health
curl -fsS http://127.0.0.1:18081/health
curl -fsS http://127.0.0.1:18082/healthz
docker compose -f docker-compose.local.yml ps
docker compose -f docker-compose.local.yml exec postgres \
  pg_isready -U edc_translation -d edc_translation
```

#### Single-machine (S1)

```bash
curl -fsS http://127.0.0.1:18084/health
# optional readiness when dependencies allow:
curl -fsS http://127.0.0.1:18084/readyz || true
docker compose -f docker-compose.single-machine.yml ps
docker compose -f docker-compose.single-machine.yml exec postgres \
  pg_isready -U edc
# worker health is internal :8082 unless you exec:
docker compose -f docker-compose.single-machine.yml exec worker \
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8082/health', timeout=2)"
```

#### Production-like

```bash
curl -fsS http://127.0.0.1:18080/health
curl -fsS http://127.0.0.1:18080/readyz || true
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml exec postgres pg_isready -U edc
```

#### Local data plane

```bash
curl -fsS http://127.0.0.1:18083/readyz
curl -fsS http://127.0.0.1:18181/healthz
curl -fsS http://127.0.0.1:18182/health
curl -fsS http://127.0.0.1:18183/healthz
docker compose -f docker-compose.local-data-plane.yml ps
```

### Health failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| `curl: (7) Failed to connect` right after `up -d` | Container still starting | Wait; `compose ps` until healthy; retry |
| API `/health` 200 but jobs stuck `queued` | Worker down / wrong queue backend (S1, prod, data-plane) | `compose ps` + worker logs; see [08](08-workers-and-queues.md) |
| data-plane API unhealthy on `/readyz` | Postgres or Redpanda not ready; DSN/Kafka misconfig | Wait for both healthy; check compose logs |
| mock-llm unhealthy on local | Image build failed or OOM under mem_limit | `compose logs mock-llm`; free RAM |
| `jobs-init` failed | jobs volume ownership | Re-run so init chowns `65532:65532` |
| Postgres healthcheck fails forever | Volume/password mismatch or disk full | Align password; `down -v` if disposable; free disk |
| Green `/health` used as production claim | Honesty violation | Re-state: local wiring only; no `claimable_100` |

Mock-only local stacks must not be treated as production-ready solely because
`/health` returns 200.

---

## Sample curl after up

Auth is **disabled** on all four stacks — no bearer token required. Use only
on loopback. Prefer deterministic providers for wiring checks; do not treat
mock or deterministic output as production quality.

### 1) Local — health triad

```bash
docker compose -f docker-compose.local.yml up -d --build

curl -fsS http://127.0.0.1:18080/health
curl -fsS http://127.0.0.1:18081/health
curl -fsS http://127.0.0.1:18082/healthz
```

### 2) Single-machine — text job + poll

```bash
docker compose -f docker-compose.single-machine.yml up -d --build
curl -fsS http://127.0.0.1:18084/health

# Submit a tiny deterministic text job
JOB_JSON=$(curl -fsS -X POST http://127.0.0.1:18084/api/v1/translation/jobs/text \
  -H 'content-type: application/json' \
  -d '{"text":"hello","source_language":"en","target_language":"fr","provider_id":"deterministic_ci"}')
echo "$JOB_JSON"

# Poll by job id from the create envelope: {"job": {"job_id": "..."}}
JOB_ID=$(printf '%s' "$JOB_JSON" | python -c \
  'import json,sys; d=json.load(sys.stdin); j=d.get("job") or d; print(j.get("job_id") or "")')
test -n "$JOB_ID"
curl -fsS "http://127.0.0.1:18084/api/v1/translation/jobs/${JOB_ID}"
```

A completed deterministic job on this stack is local wiring proof only — not
production quality or BHS evidence. Lease/worker behavior:
[08-workers-and-queues.md](08-workers-and-queues.md).

### 3) Single-machine — DocumentBundle (sync translate or async job)

The HTTP body is a **request envelope**, not the raw DocumentBundle alone:

```bash
# Sync translate → TranslationBundle in response (not a job queue claim)
python - <<'PY' | curl -fsS -X POST http://127.0.0.1:18084/api/v1/translation/bundles \
  -H 'content-type: application/json' -d @-
import json
from pathlib import Path
doc = json.loads(Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text())
print(json.dumps({
    "document_bundle": doc,
    "target_language": "fr",
    "provider_id": "deterministic_ci",
}))
PY

# Async job path (worker processes when JOB_BACKEND=postgres):
python - <<'PY' | curl -fsS -X POST http://127.0.0.1:18084/api/v1/translation/jobs \
  -H 'content-type: application/json' -d @-
import json
from pathlib import Path
doc = json.loads(Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json").read_text())
print(json.dumps({
    "document_bundle": doc,
    "target_language": "fr",
    "provider_id": "deterministic_ci",
}))
PY
```

In-process CLI (no compose required) remains the simplest contract smoke:

```bash
python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

### 4) Production-like — health only (default)

```bash
docker compose -f docker-compose.prod.yml up -d --build
curl -fsS http://127.0.0.1:18080/health

curl -fsS -X POST http://127.0.0.1:18080/api/v1/translation/jobs/text \
  -H 'content-type: application/json' \
  -d '{"text":"hello","source_language":"en","target_language":"fr","provider_id":"deterministic_ci"}'
```

Optional external model (still **not** production claimability):

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://host.docker.internal:8081/v1
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=your-exact-model-id
export EDC_TRANSLATION_LOCAL_LLM_API_KEY=your-local-token
docker compose -f docker-compose.prod.yml up -d --build
# tiny inputs only; see docs/live-provider-setup.md
```

### 5) Local data plane — readiness + opt-in smoke

```bash
# Image must already exist (example tag):
# docker build -t edc-translation:supply-chain-check --build-arg EDC_TRANSLATION_INSTALL_PROFILE=production .

docker compose -f docker-compose.local-data-plane.yml up -d
curl -fsS http://127.0.0.1:18083/readyz
curl -fsS http://127.0.0.1:18181/healthz
curl -fsS http://127.0.0.1:18182/health
curl -fsS http://127.0.0.1:18183/healthz

export EDC_TRANSLATION_LOCAL_DATA_PLANE_SMOKE=1
python scripts/local_data_plane_smoke.py --help
# run with the flags that script documents; opt-in only
```

---

## Start / stop runbooks

Validate config without starting:

```bash
docker compose -f docker-compose.local.yml config --quiet
docker compose -f docker-compose.single-machine.yml config --quiet
docker compose -f docker-compose.prod.yml config --quiet
docker compose -f docker-compose.local-data-plane.yml config --quiet
```

### Operator checklist (every stack)

| Step | Command / check | Pass criteria |
|---|---|---|
| 1. Config | `docker compose -f <file> config --quiet` | Exit 0 |
| 2. Up | `up -d` (+ `--build` when the file builds) | Containers created |
| 3. Health | Host probes from [Health checks](#health-checks) | Expected HTTP 200 / `pg_isready` |
| 4. Smoke | Deterministic job or contract CLI | Schema-valid wiring only |
| 5. Honesty | Do not raise BHS / claimability | `claimable_100` stays false |
| 6. Down | `down` or `down -v` if disposable reset | Ports free; volumes intentional |

### Local (mock LLM + MCP)

```bash
docker compose -f docker-compose.local.yml up -d --build
curl -fsS http://127.0.0.1:18080/health
curl -fsS http://127.0.0.1:18081/health
curl -fsS http://127.0.0.1:18082/healthz
docker compose -f docker-compose.local.yml ps
docker compose -f docker-compose.local.yml down
# optional: drop volumes
docker compose -f docker-compose.local.yml down -v
```

| Failure mode | Action |
|---|---|
| Port `18080` allocated | Stop `prod.yml` or other occupant |
| `jobs-init` failed | Inspect volume perms; re-up |
| mock-llm never healthy | `compose logs mock-llm`; rebuild image |

### Single-machine durable (S1)

```bash
docker compose -f docker-compose.single-machine.yml up -d --build
curl -fsS http://127.0.0.1:18084/health
docker compose -f docker-compose.single-machine.yml down
```

| Failure mode | Action |
|---|---|
| Jobs stuck queued | Ensure `worker` is running; logs → [08](08-workers-and-queues.md) |
| Password auth failed | Align env **before first init**, or `down -v` |
| Need farm DSN next | Bootstrap via [03](03-farm-multihost.md) after Postgres is healthy |

### Production-like (Docker Desktop validation only)

```bash
docker compose -f docker-compose.prod.yml up -d --build
curl -fsS http://127.0.0.1:18080/health
docker compose -f docker-compose.prod.yml down
```

Live provider calls must remain opt-in (`EDC_TRANSLATION_LIVE_SMOKE=1`) with
tiny inputs and token caps. See [live-provider-setup.md](../live-provider-setup.md).

| Failure mode | Action |
|---|---|
| Collides with local API on `18080` | Stop `local.yml` first |
| Live model empty base URL | Set live env only when intentional |
| Stakeholder “prod = production ready” | Correct: Desktop validation only |

### Local data plane

Requires a prebuilt runtime image matching
`EDC_TRANSLATION_RUNTIME_IMAGE` (default `edc-translation:supply-chain-check`)
because `pull_policy: never`.

```bash
docker compose -f docker-compose.local-data-plane.yml up -d
curl -fsS http://127.0.0.1:18083/readyz
docker compose -f docker-compose.local-data-plane.yml down
```

| Failure mode | Action |
|---|---|
| Image not found | Build/tag runtime image or set `EDC_TRANSLATION_RUNTIME_IMAGE` |
| `/readyz` fails | Wait for Postgres + Redpanda healthy; check DSN/Kafka env |
| Outbox/worker/result health down | `compose logs` that service; restart stack |

### Docker context note

On hosts with multiple Docker contexts, pin the desktop/default engine if
needed:

```bash
docker --context default compose -f docker-compose.local.yml up -d
```

---

## Postgres networking notes

Compose service hostname inside a project network is the service name
(`postgres`). Containers reach Postgres as:

```text
postgresql://USER:PASSWORD@postgres:5432/edc_translation
```

Host processes (pytest beds, farm scripts, `psql` on the laptop) must use the
**published** loopback port for that stack, or `docker compose exec`.

| Compose file | User | DB | Host DSN pattern | In-network host |
|---|---|---|---|---|
| `local.yml` | `edc_translation` | `edc_translation` | not published — use `exec` | `postgres` |
| `single-machine.yml` | `edc` | `edc_translation` | `127.0.0.1:15434` | `postgres` |
| `prod.yml` | `edc` | `edc_translation` | `127.0.0.1:15432` | `postgres` |
| `local-data-plane.yml` | `edc` | `edc_translation` | `127.0.0.1:15433` (default) | `postgres` |

Password defaults:

- Most files: `edc_translation_local_only` (literal or via
  `${EDC_TRANSLATION_POSTGRES_PASSWORD:-edc_translation_local_only}`)
- Override on single-machine / prod-like with
  `EDC_TRANSLATION_POSTGRES_PASSWORD` before `up` so Postgres init and app DSN
  stay in sync

**Farm DSN vs compose DSN:** multi-host farm beds do **not** invent production
secrets. They expect an operator-local DSN exported as
`EDC_TRANSLATION_POSTGRES_FARM_DSN`. Generate that with the bootstrap script
(below) after a Postgres container is running; do not hardcode passwords into
git-tracked files. Full farm path: [03-farm-multihost.md](03-farm-multihost.md).
Fail-closed secret rules: [12-security-hardening.md](12-security-hardening.md).

Docker network name for farm attach is typically the compose project network
(for example `edc_translation_default` or the project-specific name). Bootstrap
writes the detected network into `.env.zrc` when it can inspect a running
Postgres container.

---

## Secrets: local placeholders vs production

### Local placeholders (compose)

| Item | Value / behavior | Allowed for |
|---|---|---|
| Postgres password label | `edc_translation_local_only` class | Disposable laptop compose only |
| Auth | `EDC_AUTH_MODE=disabled` | Local wiring only |
| Host bind | `127.0.0.1` only | Keeps disabled-auth stacks off the LAN |
| Mock LLM | Bundled mock in `local.yml` | Wiring — **not** quality evidence |
| Live model keys | Operator env only (`prod.yml` pass-through) | Opt-in `EDC_TRANSLATION_LIVE_SMOKE=1` + tiny inputs |

### Production / approved-staging (not these files)

| Item | Required behavior | Where documented |
|---|---|---|
| Credentials | Operator secret manager / vault — **never** compose defaults | [12](12-security-hardening.md) |
| Auth | `EDC_AUTH_MODE=oidc` + JWKS | [04](04-oidc-auth.md), [12](12-security-hardening.md) |
| Farm DSN | Fail closed if `EDC_TRANSLATION_POSTGRES_FARM_DSN` unset | [03](03-farm-multihost.md), [12](12-security-hardening.md) |
| Packaging | Helm / Ansible / GitOps + reviewed packages | [05](05-helm-k8s.md) |
| Claimability | Strict `bhs-run` + real packages + manual review | [BHS_STATUS.md](../../BHS_STATUS.md) |

### Rules (fail closed)

1. **Never commit** `.env.zrc`. It is listed in `.gitignore` and may contain a
   full Postgres DSN with password.
2. **Never commit** generic `.env` files with secrets either.
3. Local compose passwords (`edc_translation_local_only`) are for disposable
   laptop stacks only. Rotate or override for any shared machine; do not
   present them as production secrets.
4. Farm / multi-host scripts require
   `EDC_TRANSLATION_POSTGRES_FARM_DSN` from the operator environment — they
   **must fail closed** when it is unset (no embedded production secret).
5. Do not rebind compose host ports to `0.0.0.0` while auth is disabled.
6. Do not paste live API keys or long-lived credentials into docs, PR bodies,
   or agent reports.

### Bootstrap farm DSN (after a compose Postgres is up)

Use the checked-in bootstrap script after a Postgres container is running
(typically single-machine on port `15434`, or whatever host port Docker
inspect reports):

```bash
# Optional overrides if inspect cannot read container env:
# export ZRC_PG_USER=edc
# export ZRC_PG_PASSWORD=...
# export ZRC_PG_DB=edc_translation

python scripts/zrc_bootstrap_env.py
```

What it does (honest):

- Detects Docker availability, optional `kind` / `k3d` presence
- Locates a running container whose name contains both `postgres` and `edc`
- Reads `POSTGRES_PASSWORD` / user / db from that container when possible
  (no hardcoded password in the script)
- Writes **gitignored** `.env.zrc` with mode `0600`, exporting:
  - `EDC_TRANSLATION_POSTGRES_FARM_DSN` (host loopback + published port)
  - `EDC_TRANSLATION_FARM_DOCKER_NETWORK`
  - `EDC_TRANSLATION_FARM_PG_HOST=postgres`
- Emits a bootstrap detect report under
  `docs/certification/zrc-evidence-20260729/bootstrap/` (or
  `ZRC_BOOTSTRAP_OUT`) for local certification notebooks — **not** a
  production approval packet

Load for the current shell:

```bash
set -a && source .env.zrc && set +a
echo "${EDC_TRANSLATION_POSTGRES_FARM_DSN%%:*}://…redacted…"
```

If no matching Postgres container is found, the script exits non-zero and does
not invent a production DSN.

| Path | Role |
|---|---|
| [`scripts/zrc_bootstrap_env.py`](../../scripts/zrc_bootstrap_env.py) | Bootstrap entry |
| [03-farm-multihost.md](03-farm-multihost.md) | Farm beds after DSN exists |
| [12-security-hardening.md](12-security-hardening.md) | Fail-closed secret policy |

---

## Credential / auth matrix (compose stacks)

| Setting | Value in all four files |
|---|---|
| `EDC_AUTH_MODE` | `disabled` |
| Default Postgres password | local placeholder (`edc_translation_local_only` class) |
| Network bind | loopback host ports only where published |
| Production secret manager | not integrated |
| Farm default password in scripts | **none** — fail closed without env/container secret |

OIDC / corporate IdP and hardened multi-tenant auth are **out of band** for
these compose files. See [04-oidc-auth.md](04-oidc-auth.md) and
[12-security-hardening.md](12-security-hardening.md); do not assume compose
auth is production-safe.

---

## Common failure matrix

| Symptom | Likely cause | Fix |
|---|---|---|
| `Bind for 127.0.0.1:18080 failed: port is already allocated` | `local` and `prod` both claim `18080`, or a leftover container | `docker compose … ps` / `down` the other stack; or free the port |
| `Bind for 127.0.0.1:1543x failed` | Another stack or host Postgres on that port | Stop conflicting compose project; change host mapping only if you update all DSN docs |
| API up, jobs stuck `queued` (single-machine / prod) | Worker not running or wrong queue backend | `docker compose … ps` and logs for `worker`; ensure worker uses postgres queue → [08](08-workers-and-queues.md) |
| data-plane jobs never complete | outbox/worker/result-consumer down | Probe `:18181` / `:18182` / `:18183`; check Kafka + Postgres health |
| `password authentication failed for user "edc"` | Volume initialized with different password/user; env changed later | Align `EDC_TRANSLATION_POSTGRES_PASSWORD` **before first up**, or `down -v` and recreate (destroys local data) |
| `connection refused` to `127.0.0.1:5432` against local.yml | Postgres **not published** on host in local.yml | Use `docker compose exec postgres …` or switch to single-machine for host DSN |
| data-plane: `pull access denied` / image not found | `pull_policy: never` and missing local image | Build/tag `edc-translation:supply-chain-check` or set `EDC_TRANSLATION_RUNTIME_IMAGE` |
| data-plane: api unhealthy, `/readyz` fails | Postgres or Redpanda not healthy yet; DSN/Kafka misconfig | `compose ps`; wait for postgres/redpanda healthy; check logs |
| data-plane: `ModuleNotFoundError` after source edit | Bind-mount expects package layout; incomplete install in image | Rebuild runtime image with correct install profile; keep `PYTHONPATH=/app` |
| `jobs-init` failed / permission denied on `/data/jobs` | jobs volume ownership | Re-run stack so `jobs-init` chowns to `65532:65532`; avoid mounting host dir with hostile perms |
| Build OOM / killed during image build | Laptop memory pressure | Free RAM; reduce parallel builds; raise Docker Desktop memory |
| Redpanda exits / OOM | mem_limit tight (`512M`–`768m` class) | Stop other heavy stacks; do not raise limits and then claim “production capacity” |
| `curl: (7) Failed to connect` immediately after `up -d` | Health not ready yet | Retry with short sleep; `compose ps` until healthy |
| Live model calls fail with empty base URL | `EDC_TRANSLATION_LIVE_SMOKE` / model env unset | Set live env only when intentional; tiny inputs; see live-provider-setup |
| Auth 401 on compose stack | Something re-enabled auth outside compose defaults | Compose files set `EDC_AUTH_MODE=disabled`; check overridden env files → [12](12-security-hardening.md) |
| Farm scripts fail closed without DSN | `EDC_TRANSLATION_POSTGRES_FARM_DSN` unset | Start Postgres (e.g. single-machine), run `scripts/zrc_bootstrap_env.py`, source `.env.zrc` → [03](03-farm-multihost.md) |
| Stakeholders treat “prod compose” as production ready | Naming confusion | Re-state honesty: Docker Desktop validation only; no BHS production claim; no multi-DGX |

Honest escalation: if a failure is environmental (no Docker, no disk), fix the
environment. If a failure is “we need production proof,” compose cannot provide
it — use operator packages, live evidence, and strict `bhs-run` instead of
stretching these files.

---

## Resource ceilings (honest)

Compose files set laptop-friendly `mem_limit` / `cpus` on several services
(typically 256m–768m, 0.5–1.0 CPU). These caps are for local coexistence, not
capacity planning evidence. Raising limits on a workstation still does not
create multi-node production proof or multi-DGX capacity.

| File | Notable caps |
|---|---|
| `local.yml` | api/mcp ~512m (env-overridable), mock-llm ~256m, postgres ~512m, redpanda ~768m |
| `single-machine.yml` | postgres/api/worker each `mem_limit: 512m` |
| `prod.yml` | no explicit mem_limit in file |
| `local-data-plane.yml` | postgres/api/worker ~512m; outbox/result ~256m; redpanda ~768m |

---

## What these stacks are not

- Not a substitute for Helm/GitOps/CNPG/Strimzi production packaging
- Not evidence for production/live BHS elevation or `claimable_100`
- Not a vault, secret manager, or corporate credential channel
- Not multi-tenant hardened networking (auth disabled; local passwords)
- Not multi-DGX or multi-host production cluster proof (use
  [03-farm-multihost.md](03-farm-multihost.md) for multi-host **sim**, still
  not multi-DGX)
- Not a replacement for worker/queue theory ([08](08-workers-and-queues.md))
  or security hardening ([12](12-security-hardening.md))

For current product version identity and explicit non-claims, see
[`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) and
[`BHS_STATUS.md`](../../BHS_STATUS.md).

---

## Quick decision flowchart

```text
Need mock LLM + MCP for local product wiring?
  └─ yes → docker-compose.local.yml
     └─ NOT if you need durable Postgres jobs or host PG port

Need durable Postgres jobs + worker on one laptop?
  └─ yes → docker-compose.single-machine.yml
     └─ NOT if you need Kafka outbox path
     └─ worker details → 08-workers-and-queues.md

Need production-like API/worker and maybe external model?
  └─ yes → docker-compose.prod.yml  (still not production claimability)
     └─ NOT if the word "prod" will be misread as production ready

Need Kafka + outbox + result consumer path?
  └─ yes → docker-compose.local-data-plane.yml
     └─ NOT without a prebuilt runtime image

Need multi-host farm DSN for scale beds?
  └─ start Postgres (e.g. single-machine) → scripts/zrc_bootstrap_env.py
     → source .env.zrc (never commit it)
     → 03-farm-multihost.md
     → secrets policy: 12-security-hardening.md

Need production packaging / claimability?
  └─ not compose — Helm/GitOps + operator packages + strict bhs-run
```

```mermaid
flowchart TD
  start([Need a local stack?]) --> q1{Mock LLM + MCP?}
  q1 -->|yes| local[docker-compose.local.yml]
  q1 -->|no| q2{Kafka outbox path?}
  q2 -->|yes| dp[docker-compose.local-data-plane.yml]
  q2 -->|no| q3{Durable Postgres worker?}
  q3 -->|yes| q4{External live model env hooks?}
  q4 -->|yes| prod[docker-compose.prod.yml<br/>Desktop validation only]
  q4 -->|no| sm[docker-compose.single-machine.yml<br/>S1 default]
  q3 -->|no| local
  local --> honest[No claimable_100 / no prod BHS / no multi-DGX]
  sm --> honest
  prod --> honest
  dp --> honest
  honest --> farm{Need multi-host farm?}
  farm -->|yes| f03[03-farm-multihost.md<br/>fail-closed DSN]
  farm -->|no| done([Local wiring complete])
  f03 --> sec[12-security-hardening.md]
```
