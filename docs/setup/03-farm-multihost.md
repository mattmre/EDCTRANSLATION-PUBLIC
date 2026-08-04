# 03 — Multi-host Docker farm

**Product version:** `1.2.0`  
**Audience:** operator / agent re-running laptop farm beds  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** **`false`** — farm pass is **not** production/live BHS and
does **not** unlock claimability without real production packages + strict
`bhs-run` + manual reviewed score (see [`BHS_STATUS.md`](../../BHS_STATUS.md))

### Hard honesty (read before any claim)

| Statement | Rule |
|-----------|------|
| Multi-host Docker farm **≠** multi-DGX | Never label farm evidence as multi-DGX, bare-metal multi-node, or production cluster Ready |
| Multi-machine scale **sim** **≠** multi-node K8s prod | Host-VM stand-ins on **one** physical laptop |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` **required** | Both beds **fail closed** if unset/empty — no embedded default credentials |
| Lease fencing is the product under test | Claim → renew → kill → lease expiry → survivor reclaim → **zero double-success** |
| Chaos reclaim is opt-in on Bed B | `EDC_TRANSLATION_MM_CHAOS` only; Bed A always kills host-b |
| Honesty labels only | Use script `label` / `honest_scope` fields; never invent “HA certified” or BHS 100 |

**Canonical labels (use these, not marketing synonyms):**

| Label | Script | Meaning |
|-------|--------|---------|
| `multi_host_docker_network_farm` | `scripts/farm_multihost_docker_bed.py` | ≥2 Docker hostnames, shared Postgres queue, mid-job kill + lease reclaim |
| `multi_machine_docker_host_vm_sim` | `scripts/multi_machine_scale_sim.py` | N Docker host-VM stand-ins + autoscale controller (+ optional chaos) |

**Topology context:** where this farm sits on the deploy ladder (and what it must
not claim) is mapped in
[`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md)
§ Multi-host Docker farm. Lease/claim mechanics for product workers live in
[`docs/setup/08-workers-and-queues.md`](08-workers-and-queues.md).

---

## Table of contents

1. [Honest purpose](#honest-purpose-read-first)
2. [Architecture](#architecture-what-actually-runs)
3. [Lease fencing (what the farm proves)](#lease-fencing-what-the-farm-proves)
4. [Prerequisites](#prerequisites)
5. [Environment variable reference](#full-environment-variable-reference)
6. [Bootstrap](#step-by-step-bootstrap)
7. [Bed A — multi-host kill / reclaim](#bed-a--multi-host-farm-lease-kill--reclaim)
8. [Bed B — multi-machine scale sim](#bed-b--multi-machine-scale-simulation)
9. [Chaos vs non-chaos (`MM_CHAOS`)](#chaos-vs-non-chaos-mm_chaos)
10. [FPV multi_machine lane](#full-production-validation-fpv)
11. [Evidence paths](#expected-evidence-paths-index)
12. [Honesty labeling](#labeling-cheat-sheet)
13. [Quick re-run + failure modes](#quick-re-run-checklist)
14. [Related docs](#related-docs)

---

## Honest purpose (read first)

This bed family proves **shared-queue lease fencing, reclaim, and scale policy**
across **distinct Docker network hostnames** that talk to **one Postgres queue**
on a **single physical host** (adaptive multi-VM stand-in).

| Claim | Status |
|-------|--------|
| ≥2 containers with unique hostnames claim durable work | In scope (Bed A always; Bed B when peak ≥ 2) |
| Mid-job host kill → lease expiry → survivor reclaim | In scope (Bed A always; Bed B with `EDC_TRANSLATION_MM_CHAOS=1`) |
| Zero double-success on durable queue results | In scope (Bed A pass gate) |
| Multi-machine scale-up / scale-down simulation | In scope (`multi_machine_scale_sim.py`) |
| Fail-closed when farm DSN is missing | In scope (no embedded default credentials) |
| Bare-metal multi-DGX / multi-node production cluster | **Out of scope** |
| Multi-region / multi-DC consistency | **Out of scope** |
| Production BHS / `claimable_100` | **Out of scope** |

**Forbidden labels** (do not write these from farm evidence alone):

- “multi-DGX”
- “production cluster validation”
- “full multi-node K8s Ready”
- “HA cluster certified”
- “production BHS 100” / `claimable_100=true`

The farm is an **adaptive multi-VM stand-in** on one physical host via Docker
network hostnames. It is **not** multi-process threads on a single hostname, and
it is **not** a hardware farm.

---

## Architecture (what actually runs)

```text
                    ┌─────────────────────────────────────┐
                    │  Host (laptop)                      │
                    │  EDC_TRANSLATION_POSTGRES_FARM_DSN  │
                    │  → 127.0.0.1:<published_port>       │
                    │                                     │
                    │  farm_multihost_docker_bed.py       │
                    │  multi_machine_scale_sim.py         │
                    │  (admin: CREATE DB, enqueue, watch) │
                    └──────────────┬──────────────────────┘
                                   │ docker network
                                   │ (EDC_TRANSLATION_FARM_DOCKER_NETWORK)
          ┌────────────────────────┼────────────────────────┐
          │                        │                        │
   ┌──────▼──────┐          ┌──────▼──────┐          ┌──────▼──────┐
   │ farm-host-a │          │ farm-host-b │   …      │  postgres  │
   │ worker_id A │          │ worker_id B │          │  :5432     │
   │ DSN host=   │          │ (kill target│          │ service DNS│
   │  postgres   │          │  on Bed A)  │          │            │
   └─────────────┘          └─────────────┘          └────────────┘
```

| Plane | Role |
|-------|------|
| Host admin process | Uses farm DSN on **published** port (e.g. `127.0.0.1:15434`); creates disposable DB; enqueues; observes queue |
| Worker containers | Use rewritten DSN: host = `EDC_TRANSLATION_FARM_PG_HOST` (default `postgres`), port forced to **`5432`** |
| Shared queue | Postgres `translation_work_queue` + `translation_results` in disposable DB (`edc_mhfarm_*` or `edc_mmsim_*`) |
| Worker entry | `scripts/farm_multihost_host_worker.py` (host-scoped `worker_id`, lease TTL, optional `--slow-ms`) |
| Provider under test | `deterministic_ci` (wiring only — **not** live quality evidence) |

Host-published ports (e.g. `15434`) **must not** be reused inside the Docker
network. Both bed scripts rewrite admin DSN → docker DNS + port `5432` for
workers.

For the broader topology ladder (local process → compose → S1 → farm → Helm),
see
[`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md).

---

## Lease fencing (what the farm proves)

Farm beds exercise the **same durable claim/lease ideas** as product workers
(documented fully in
[`08-workers-and-queues.md`](08-workers-and-queues.md) § Lease, heartbeat,
reclaim, and reap). Farm knobs use **short** TTLs so kill/reclaim finishes in
minutes on a laptop.

| Concept | Farm meaning |
|---------|--------------|
| **Claim** | Distinct host-scoped `worker_id`s take work on the shared Postgres queue |
| **Lease TTL** | Bed A: `EDC_TRANSLATION_FARM_LEASE_TTL` (default **8s**). Bed B: `EDC_TRANSLATION_MM_LEASE_TTL` (default **8s**) |
| **Kill** | Hard stop of a worker container mid-flight (no graceful drain) |
| **Reclaim** | After lease expiry, a survivor (or replacement machine) claims remaining work |
| **Fence** | Only one terminal success per job; `double_success_events == 0` is a Bed A gate |
| **Not proven** | Multi-DC partitions, multi-DGX HA, production SRE chaos certification |

**Failure story the beds encode:**

1. Host A and host B both claim durable work (distinct hostnames / `worker_id`s).
2. Host B is killed while work is still `running` under its lease.
3. Lease expires without heartbeat.
4. Host A (or a Bed B replacement machine) reclaims expired rows.
5. Queue drains with **one** result row per enqueued job — no double terminal success.

Bed A **always** runs that kill path. Bed B runs it only when
`EDC_TRANSLATION_MM_CHAOS` is truthy (see [Chaos](#chaos-vs-non-chaos-mm_chaos)).

---

## Prerequisites

1. **Docker** available (`docker info` succeeds).
2. **Postgres container** reachable from the host **and** on a Docker network
   workers can join.
   - Typical: `docker compose -f docker-compose.single-machine.yml up -d postgres`
   - Publishes e.g. `127.0.0.1:15434` and service name `postgres` on project
     network `edc_translation_default` (name may vary by compose project).
3. **Python env** with project deps + `psycopg` for host-side admin:
   ```bash
   source .venv/bin/activate   # or: python3.11 -m venv .venv && pip install -e ".[dev,postgres]"
   ```
   Worker containers install a minimal pip set on start (`psycopg`, `jsonschema`,
   `pydantic`, `PyYAML`) against the repo mounted read-only at `/work`.
4. **Farm DSN** in the environment (**required**, fail-closed). Prefer
   [bootstrap](#step-by-step-bootstrap) rather than hand-typing passwords into
   shell history. Do not commit secrets.

If the DSN is missing:

```text
SKIPPED_GATES: farm_multihost_dsn: not_configured
```

(and bed scripts exit non-zero with a JSON error — they do **not** invent a password).

---

## Full environment variable reference

### At a glance

| Category | Variables | Required? |
|----------|-----------|-----------|
| **Farm admin DSN** | `EDC_TRANSLATION_POSTGRES_FARM_DSN` | **Yes** — both beds fail closed without it |
| Docker network | `EDC_TRANSLATION_FARM_DOCKER_NETWORK`, `EDC_TRANSLATION_FARM_PG_HOST`, `EDC_TRANSLATION_FARM_WORKER_IMAGE` | Optional (defaults OK for S1 compose) |
| Bed A knobs | `EDC_TRANSLATION_FARM_*` | Optional |
| Bed B knobs | `EDC_TRANSLATION_MM_*` | Optional; chaos off unless `MM_CHAOS` set |
| Bootstrap inputs | `ZRC_PG_*`, `ZRC_BOOTSTRAP_OUT` | Only for `zrc_bootstrap_env.py` |

### Required (fail-closed)

Farm beds **do not embed default DB credentials**. Both of these exit non-zero
with a JSON error if the env var is missing or empty:

- `scripts/farm_multihost_docker_bed.py`
- `scripts/multi_machine_scale_sim.py`

```text
EDC_TRANSLATION_POSTGRES_FARM_DSN is required (no embedded default credentials)
```

| Variable | Required | Default | Role |
|----------|----------|---------|------|
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | **Yes** (both beds) | *(none)* | Host-side admin DSN: create disposable DB, enqueue, observe queue. Shape: `postgresql://USER:PASS@127.0.0.1:PORT/DB` |

**DSN rewrite rule:** admin process uses the **published** host port; workers
inside Docker get host rewritten to `EDC_TRANSLATION_FARM_PG_HOST` and port
**`5432`**. Never point workers at `127.0.0.1:15434` from inside the network.

### Shared Docker / network knobs

Used by both Bed A and Bed B (and written by `zrc_bootstrap_env.py`).

| Variable | Default | Role |
|----------|---------|------|
| `EDC_TRANSLATION_FARM_DOCKER_NETWORK` | `edc_translation_default` | Docker network attached to worker containers |
| `EDC_TRANSLATION_FARM_PG_HOST` | `postgres` | In-container Postgres DNS name (port forced to `5432`) |
| `EDC_TRANSLATION_FARM_WORKER_IMAGE` | `python:3.12-slim-bookworm` | Base image for worker containers |

### Bed A — multi-host farm (`farm_multihost_docker_bed.py`)

| Variable | Default | Role |
|----------|---------|------|
| `EDC_TRANSLATION_FARM_SCRATCH` | `.cache/farm-multihost-scratch` | Host path for per-host worker result JSON mounts |
| `EDC_TRANSLATION_FARM_LEASE_TTL` | `8` | Lease TTL seconds; reclaim window after kill |
| `EDC_TRANSLATION_FARM_SLOW_MS` | `50` | Artificial per-item delay so work stays in flight for kill |
| `EDC_TRANSLATION_FARM_MAX_RUNTIME` | `420` | Per-host worker runtime cap (seconds) |

CLI:

```text
python scripts/farm_multihost_docker_bed.py [JOB_COUNT]
```

| Arg | Default | Notes |
|-----|---------|--------|
| `JOB_COUNT` (argv\[1\]) | `60` | Corpus size; use `200` for a mid profile, `1000` for 1k drain |

### Bed B — multi-machine scale sim (`multi_machine_scale_sim.py`)

| Variable | Default | Role |
|----------|---------|------|
| `EDC_TRANSLATION_MM_SCRATCH` | `.cache/multi-machine-sim` | Host path for per-machine result JSON mounts |
| `EDC_TRANSLATION_MM_MACHINES` | `3` | Fleet size (machine stand-ins) |
| `EDC_TRANSLATION_MM_JOBS` | `120` | Enqueued work units |
| `EDC_TRANSLATION_MM_MIN` | `1` | Warm / floor active machines |
| `EDC_TRANSLATION_MM_MAX` | = `MM_MACHINES` | Cap active machines |
| `EDC_TRANSLATION_MM_SCALE_UP_THRESHOLD` | `8` | Queue depth that triggers scale-up |
| `EDC_TRANSLATION_MM_IDLE_DOWN_SEC` | `6` | Idle seconds before scale-down |
| `EDC_TRANSLATION_MM_SLOW_MS` | `40` | Per-item delay (keeps load visible to controller) |
| `EDC_TRANSLATION_MM_LEASE_TTL` | `8` | Lease TTL seconds (fencing window) |
| `EDC_TRANSLATION_MM_CHAOS` | `0` (off) | **Opt-in** mid-job machine kill + reclaim; see [Chaos](#chaos-vs-non-chaos-mm_chaos) |

Worker max runtime inside the sim is hard-coded at **300s** per machine start
(not an env knob today).

Profiles applied per machine stand-in (from
`edc_translation.hardware_profiles` / controller fleet builder):

| Slot (typical) | Inventory knobs | Modular profile |
|----------------|-----------------|-----------------|
| machine 0 | 2 CPU / 2 GiB | `solo-cpu` |
| machine 1 | 4 CPU / 8 GiB | `farm-small` |
| machine 2+ | 8 CPU / 16 GiB | `farm-small` |

Inside containers the sim sets `EDC_TRANSLATION_WORKER_CONCURRENCY` and
`EDC_TRANSLATION_PROFILE_ID`, and **strips** durable backend envs
(`EDC_TRANSLATION_QUEUE_BACKEND` / `EDC_TRANSLATION_JOB_BACKEND`) so workers use
the explicit `--dsn` Postgres queue while in-process translation stays local.

### Bootstrap (`zrc_bootstrap_env.py`)

| Variable | Default | Role |
|----------|---------|------|
| `ZRC_PG_USER` | `edc` (or container `POSTGRES_USER` if unset) | DB user written into DSN |
| `ZRC_PG_PASSWORD` | *(none)* | Preferred password source; **required** if container env unreadable |
| `ZRC_PG_DB` | `edc_translation` (or container `POSTGRES_DB`) | Database name in host DSN |
| `ZRC_BOOTSTRAP_OUT` | `docs/certification/zrc-evidence-20260729/bootstrap` | Directory for detect report JSON |

Bootstrap **writes** (never commit secrets):

| Export in `.env.zrc` | Source |
|----------------------|--------|
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | `postgresql://{user}:{password}@127.0.0.1:{host_port}/{db}` |
| `EDC_TRANSLATION_FARM_DOCKER_NETWORK` | Inspected container network, else `edc_translation_default` |
| `EDC_TRANSLATION_FARM_PG_HOST` | Always `postgres` |

### Related product gates (not farm-only)

| Variable | Role for this doc |
|----------|-------------------|
| `EDC_TRANSLATION_LIVE_SMOKE` | Live provider smoke; **not required** for farm beds (farm uses `deterministic_ci`) |
| `EDC_AUTH_MODE` | Auth mode for API stacks; farm workers do not require OIDC |
| `EDC_TRANSLATION_POSTGRES_DSN` | Product/API single-host durable path — **not** a substitute for `*_FARM_DSN` |
| `EDC_TRANSLATION_LEASE_TTL_SECONDS` | Product worker default lease (often 900s) — farm beds use **short** `FARM_LEASE_TTL` / `MM_LEASE_TTL` instead |

---

## Step-by-step bootstrap

### Bootstrap notes (read before step 0)

| Note | Detail |
|------|--------|
| Secrets stay local | `.env.zrc` is **gitignored**, mode `0600`; never paste passwords into PR bodies or evidence JSON |
| Password source order | Prefer readable container `POSTGRES_PASSWORD`; else export `ZRC_PG_PASSWORD` to match the running container |
| No invent | If Docker or a matching Postgres container is missing, bootstrap **does not** invent a production DSN |
| Network name drift | Compose project name can change the network (`edc_translation_default` vs `<project>_default`); bootstrap inspects the container |
| Admin vs worker host | Host DSN uses `127.0.0.1:<published>`; workers always get docker DNS `postgres:5432` rewrite inside beds |
| S1 is the usual Postgres | `docker-compose.single-machine.yml` publishes PG on **15434** — same stack product workers use for durable S1 |
| Re-bootstrap after PG recreate | Container recreate changes password/port → re-run `zrc_bootstrap_env.py` and re-source `.env.zrc` |

### 0) Repo + venv

```bash
cd /path/to/EDC_TRANSLATION
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev,postgres]"
```

### 1) Start Postgres on a farm-reachable network

```bash
docker compose -f docker-compose.single-machine.yml up -d postgres
docker compose -f docker-compose.single-machine.yml ps
# Expect postgres healthy; note published host port (often 15434)
```

Confirm Docker can resolve the service name on the project network later; the
bed scripts also probe `getent hosts $EDC_TRANSLATION_FARM_PG_HOST`.

### 2) Bootstrap farm env (no secrets in git)

```bash
# Optional overrides if docker inspect cannot read POSTGRES_PASSWORD:
# export ZRC_PG_PASSWORD='…'   # must match running container
# export ZRC_PG_USER=edc
# export ZRC_PG_DB=edc_translation
# export ZRC_BOOTSTRAP_OUT=docs/certification/zrc-evidence-20260729/bootstrap

python scripts/zrc_bootstrap_env.py
```

What bootstrap does (honest):

1. Detects Docker (`docker info`), optional `kind` / `k3d` binaries.
2. Finds a running container whose name contains both `postgres` and `edc`.
3. Reads `POSTGRES_PASSWORD` / user / db from container env when possible
   (**no hardcoded password** in the script).
4. Writes **gitignored** `.env.zrc` mode `0600` with the three farm exports.
5. Writes detect report (no password) under the bootstrap out dir.

```bash
set -a && source .env.zrc && set +a
# Sanity (redact password in logs):
echo "DSN host side: ${EDC_TRANSLATION_POSTGRES_FARM_DSN%%@*}@…"
echo "Network: $EDC_TRANSLATION_FARM_DOCKER_NETWORK"
echo "PG host in containers: $EDC_TRANSLATION_FARM_PG_HOST"
```

| Artifact | Git? | Notes |
|----------|------|--------|
| `.env.zrc` | **No** (`.gitignore`) | Contains DSN with password; never commit; mode `0600` |
| `…/bootstrap/zrc-1-bootstrap-detect.json` | Yes (detection only) | Host/port/network presence; `git_sha`; **no password** |

Exit codes:

| Condition | Exit | Notes |
|-----------|------|--------|
| Docker + matching postgres container | `0` if password obtained | `pass: true` in detect JSON |
| Password missing and unreadable | `2` | Does not invent credentials |
| Docker or postgres container missing | `1` | `pass: false`; may still write detect JSON |

If no matching Postgres container is found, bootstrap does **not** invent a
production DSN.

### 3) Optional unit-level fail-closed check (no full bed)

```bash
# Unset DSN and assert scripts refuse to run with default secrets
env -u EDC_TRANSLATION_POSTGRES_FARM_DSN \
  python -m pytest tests/test_fds_skeptic_residuals.py -q -k farm_multihost
```

### 4) Run beds (see sections below)

```bash
python scripts/farm_multihost_docker_bed.py 200
python scripts/multi_machine_scale_sim.py
# optional chaos reclaim:
EDC_TRANSLATION_MM_CHAOS=1 python scripts/multi_machine_scale_sim.py
```

### 5) Optional FPV with multi_machine required

```bash
python scripts/full_production_validation.py --require-multi-machine
```

---

## Bed A — Multi-host farm (lease kill / reclaim)

**Script:** [`scripts/farm_multihost_docker_bed.py`](../../scripts/farm_multihost_docker_bed.py)  
**Worker:** [`scripts/farm_multihost_host_worker.py`](../../scripts/farm_multihost_host_worker.py)  
**Label:** `multi_host_docker_network_farm`  
**Artifact type:** `edc_translation_multihost_docker_farm`  
**Honesty:** multi-host Docker network farm — **not** multi-DGX; `claimable_100` remains **false**

### Sequence

1. Require farm admin DSN; fail closed if unset.
2. Create disposable DB `edc_mhfarm_<id>` on the admin DSN.
3. Apply migrations; enqueue deterministic corpus (`deterministic_ci`,
   tenant `farm-multihost`, prefix `mhfarm`).
4. Start **two** containers on the farm Docker network:
   - hostnames: `farm-host-a`, `farm-host-b`
   - container names: `edc-farm-host-a-<id>`, `edc-farm-host-b-<id>`
   - distinct host-scoped `worker_id`s
5. Wait until **both** planned workers appear in `locked_by` (claimers union)
   and work is still open (`running >= 1`, `succeeded < enqueued`). Warm window
   up to ~150s (covers container pip install).
6. `docker kill` **host-b** mid-flight (**always**; not gated by `MM_CHAOS`).
7. Wait for lease TTL + survivor reclaim + drain (grace up to
   `max(200, lease_ttl + 60)` seconds).
8. Assert durable counts; write evidence; drop disposable DB; kill stragglers.

### Commands

```bash
set -a && source .env.zrc && set +a

# Optional tuning
# export EDC_TRANSLATION_FARM_LEASE_TTL=8
# export EDC_TRANSLATION_FARM_SLOW_MS=50
# export EDC_TRANSLATION_FARM_MAX_RUNTIME=420
# export EDC_TRANSLATION_FARM_SCRATCH=.cache/farm-multihost-scratch

python scripts/farm_multihost_docker_bed.py          # default ~60 units
python scripts/farm_multihost_docker_bed.py 200      # mid profile
python scripts/farm_multihost_docker_bed.py 1000     # 1k drain profile
```

### Pass criteria (from script)

All must be true for `"pass": true` and exit `0`:

| Check | Meaning |
|-------|---------|
| `both_hosts_claimed` | Both planned `worker_id`s seen in claimers union |
| `distinct_hosts` | Planned hostnames ≥ 2 and both claimed |
| `kill_executed` | Host-b kill ran while container was up |
| `queue_succeeded == enqueued` | Durable queue fully drained |
| `result_rows == enqueued` | One result row per job |
| `double_success_events == 0` | **Lease fencing held** — no double terminal success |
| `host_failed_sum == 0` | No host-reported failures |

Also recorded (supporting, not separate gates): `reclaim_after_kill`,
`pre_kill_queue_stats`, `honest_scope` string denying multi-DGX.

### Evidence (default write path)

The bed **always overwrites**:

```text
docs/certification/etm-evidence-20260728/farm-multihost-docker.json
```

Scratch (host result files, not the certification JSON):

```text
.cache/farm-multihost-scratch/<bed_id>-host-a.json
.cache/farm-multihost-scratch/<bed_id>-host-b.json
```

Related historical / rebind packs (read existing; do not invent new claim packages):

```text
docs/certification/etm-evidence-20260728/farm-multihost-docker-1k.json
docs/certification/fds-evidence-20260729/fds-l2-multihost-farm-1k.json
docs/certification/fds-evidence-20260729/fds-l2-multihost-1k-rebind.json
docs/certification/fds-evidence-20260729/fds-l5-dsn-failclosed.json
docs/certification/etm-evidence-20260728/et-e4-multihost-residual.json
```

Exit codes: `0` pass · `1` fail · `2` preflight (docker/DSN/postgres unavailable).

---

## Bed B — Multi-machine scale simulation

**Script:** [`scripts/multi_machine_scale_sim.py`](../../scripts/multi_machine_scale_sim.py)  
**Controller:** `edc_translation/multi_machine_scale_controller.py`  
**Label:** `multi_machine_docker_host_vm_sim`  
**Artifact type:** `edc_translation_multi_machine_scale_sim`  
**Honesty:** multi-machine Docker host-VM **sim** — **not** multi-node production cluster; **not** multi-DGX

### Sequence

1. Require farm admin DSN; fail closed if unset.
2. Create disposable DB `edc_mmsim_<id>`.
3. Build fleet of N machine stand-ins (distinct hostnames `mm-host-*`) with
   modular hardware profiles (`solo-cpu` / `farm-small`).
4. Enqueue load (`deterministic_ci`, tenant `mm-sim`, prefix `mmsim`).
5. Warm `min` machines → control loop:
   - observe queue depth / running / succeeded
   - **scale UP** when backlog exceeds threshold
   - **scale DOWN** after idle policy
6. Optional mid-job chaos kill (see next section).
7. Stop when: complete drain + observed scale-up + scale-down + active ≤ min
   (or idle policy forced down), within ~300s loop deadline.
8. Write primary evidence; if chaos enabled, also bind chaos copy under ZRC.

### Commands

```bash
set -a && source .env.zrc && set +a

export EDC_TRANSLATION_MM_MACHINES=3
export EDC_TRANSLATION_MM_JOBS=120
export EDC_TRANSLATION_MM_MIN=1
export EDC_TRANSLATION_MM_MAX=3
# export EDC_TRANSLATION_MM_SCALE_UP_THRESHOLD=8
# export EDC_TRANSLATION_MM_IDLE_DOWN_SEC=6
# export EDC_TRANSLATION_MM_SLOW_MS=40
# export EDC_TRANSLATION_MM_LEASE_TTL=8

python scripts/multi_machine_scale_sim.py
```

### Pass criteria (from script)

| Check | Meaning |
|-------|---------|
| `complete` | `final_queue.succeeded >= enqueued` |
| `scaled_up` | Active machines increased under load |
| `scaled_down` | Active machines decreased when idle |
| `multi_machine_talk` | ≥2 hostnames claimed **or** `peak_active_machines >= 2` |
| `chaos.reclaim_ok` | True if chaos off; else kill fired + more succeeded after kill + complete |

### Evidence

**Primary (always written):**

```text
docs/certification/multi-machine-sim-20260729/multi-machine-scale-sim.json
docs/certification/multi-machine-sim-20260729/REPORT.md   # human summary (may include KEDA companion)
```

**Chaos bind (only when `EDC_TRANSLATION_MM_CHAOS` is on and parent dir exists):**

```text
docs/certification/zrc-evidence-20260729/multi-machine-scale-sim-chaos.json
```

Scratch:

```text
.cache/multi-machine-sim/<bed_id>-<machine_id>-g<gen>.json
```

Companion KEDA drill (separate script / optional):

```text
docs/certification/multi-machine-sim-20260729/keda-scale-up-down.json
docs/certification/etm-evidence-20260728/keda-live-translation-worker-drill.json
```

KEDA is a **companion** scaler path (`scripts/keda_live_translation_worker_drill.py`);
it needs `kubectl` + a cluster with KEDA and is **not** the same as the Docker
multi-machine sim pass.

---

## Chaos vs non-chaos (`MM_CHAOS`)

Two different beds treat kill differently. Do not conflate them.

| Aspect | Bed A `farm_multihost_docker_bed` | Bed B `multi_machine_scale_sim` |
|--------|-----------------------------------|----------------------------------|
| Kill behavior | **Always** kills host-b after both claimers warm | **Opt-in** via `EDC_TRANSLATION_MM_CHAOS` |
| Default FPV path | Not invoked by FPV multi_machine lane | FPV invokes Bed B **without** chaos |
| Gate | Kill + reclaim required for pass | If chaos off: `reclaim_ok` treated as N/A-pass |
| Evidence path | `etm-evidence-…/farm-multihost-docker.json` | Primary sim JSON; chaos **also** → ZRC chaos file |
| Label | `multi_host_docker_network_farm` | `multi_machine_docker_host_vm_sim` |

### Bed B chaos flag

```bash
export EDC_TRANSLATION_MM_CHAOS=1   # also accepts true / yes (case-insensitive)
python scripts/multi_machine_scale_sim.py
```

| `EDC_TRANSLATION_MM_CHAOS` | Behavior |
|----------------------------|----------|
| unset / `0` / other | No kill; `chaos.enabled=false`; `reclaim_ok` not required (treated true) |
| `1` / `true` / `yes` | When `running ≥ 1`, `active ≥ 2`, and not fully drained: kill one running container, mark slot stopped, restart toward desired capacity; require **more succeeded after kill** and full completion |

Chaos meta recorded on the payload:

```json
"chaos": {
  "enabled": true,
  "killed_machine_id": "…",
  "succeeded_before_kill": 12,
  "succeeded_after": 120,
  "reclaim_ok": true
}
```

If chaos is requested but never fires (insufficient load / never reached
multi-machine activity), `reclaim_ok` is **false** and overall pass fails
(`chaos_kill_never_fired`).

**Why FPV defaults non-chaos:** FPV’s multi_machine lane stays deterministic and
stable for campaign re-runs. R3 / ZRC chaos reclaim is a separate opt-in drill;
do not clobber the non-chaos primary artifact’s *semantics* when you only need
scale up/down proof — chaos writes an **additional** ZRC bind file and still
overwrites the primary sim JSON for that run.

### What chaos proves (honest)

| Proves | Does **not** prove |
|--------|---------------------|
| Lease fencing across distinct Docker hostnames after a hard kill | Multi-DC partition theory |
| Survivor / replacement machines can finish remaining work | Multi-DGX HA |
| Durable queue reclaim under short lease TTL | Production SRE chaos-engineering certification |
| Optional ZRC bind artifact when `MM_CHAOS=1` | `claimable_100=true` or production BHS 100 |

---

## Full production validation (FPV)

**Script:** [`scripts/full_production_validation.py`](../../scripts/full_production_validation.py)

Without a farm DSN, the `multi_machine` lane is an **honest adaptive skip**
(`pass: true`, `skipped: true`, reason DSN unset) — **not** a product core
failure unless you pass `--require-multi-machine`.

Record skips explicitly:

```text
SKIPPED_GATES: farm_multihost_dsn: not_configured
# or, when FPV skips the lane:
SKIPPED_GATES: multi_machine: EDC_TRANSLATION_POSTGRES_FARM_DSN unset
```

### FPV flags (farm-relevant)

| Flag | Effect |
|------|--------|
| *(default)* | Runs multi_machine when DSN set; otherwise skips with pass |
| `--require-multi-machine` | `core_pass=false` if multi_machine lane missing, **skipped**, or failed |
| `--skip-scale` | Skips **scale_bed**, **multi_machine**, and **keda** lanes entirely |
| `--skip-slow` | Skips full pytest suite (unrelated to farm; product pytest still runs) |
| `--out DIR` | Evidence directory (default `docs/certification/full-prod-validation-YYYYMMDD`) |

### Commands

```bash
set -a && source .env.zrc && set +a

# Campaign: multi_machine lane runs when DSN is set (unless --skip-scale)
python scripts/full_production_validation.py

# Fail campaign core if multi_machine was skipped or failed
python scripts/full_production_validation.py --require-multi-machine

# Explicitly skip all scale / multi_machine / keda
python scripts/full_production_validation.py --skip-scale
```

### FPV multi_machine profile (injected env)

When DSN is set and scale is not skipped, FPV runs
`multi_machine_scale_sim.py` with a **small deterministic profile** and does
**not** set `EDC_TRANSLATION_MM_CHAOS`:

| Env set by FPV | Value |
|----------------|-------|
| `EDC_TRANSLATION_MM_MACHINES` | `3` |
| `EDC_TRANSLATION_MM_JOBS` | `60` |
| `EDC_TRANSLATION_MM_MIN` | `1` |
| `EDC_TRANSLATION_MM_MAX` | `3` |
| `EDC_TRANSLATION_MM_SCALE_UP_THRESHOLD` | `5` |
| `EDC_TRANSLATION_MM_IDLE_DOWN_SEC` | `5` |
| `EDC_TRANSLATION_MM_SLOW_MS` | `20` |
| `EDC_TRANSLATION_MM_CHAOS` | *(unset → non-chaos)* |

Timeout for the lane: **360s**. Pass requires process exit 0 **and**
`multi-machine-scale-sim.json` `"pass": true`.

FPV also runs a separate **scale_bed** lane (`scripts/scale_bed_run.py`,
count 200, `--chaos-every 25`) which is **not** the multi-host Docker farm and
**not** multi-DGX.

### FPV evidence roots (examples under v1.2.0 campaigns)

```text
docs/certification/full-prod-validation-20260729/
docs/certification/full-prod-validation-20260729/lane-multi_machine.json
docs/certification/full-prod-validation-20260729/summary.json
docs/certification/full-prod-validation-20260729/REPORT.md

docs/certification/zrc-evidence-20260729/fpv-final/
docs/certification/zrc-evidence-20260729/fpv/

docs/certification/zda-evidence-20260729/full-prod-validation-v1/
docs/certification/zda-evidence-20260729/full-prod-validation-v2/
```

Lane artifact for multi_machine (sim primary, shared path):

```text
docs/certification/multi-machine-sim-20260729/multi-machine-scale-sim.json
```

Summary env flags recorded by FPV include `has_farm_dsn` and
`require_multi_machine` — useful when auditing whether skip was honest.

---

## Expected evidence paths (index)

Treat completion as false until the written JSON for **the bed you ran** has
`"pass": true`. Do not promote farm pass to multi-DGX or `claimable_100`.

| Path | Writer | Content |
|------|--------|---------|
| `docs/certification/zrc-evidence-20260729/bootstrap/zrc-1-bootstrap-detect.json` | `zrc_bootstrap_env.py` | Docker/Postgres detect; no password |
| `.env.zrc` | `zrc_bootstrap_env.py` | **Gitignored** farm DSN exports |
| `docs/certification/etm-evidence-20260728/farm-multihost-docker.json` | `farm_multihost_docker_bed.py` | Default multihost bed result |
| `docs/certification/etm-evidence-20260728/farm-multihost-docker-1k.json` | historical / rebind | Larger multihost drain snapshot |
| `docs/certification/etm-evidence-20260728/farm-multiprocess-standin.json` | multiprocess bed | **Not** multi-host (see labels) |
| `docs/certification/etm-evidence-20260728/farm-shared-postgres-multiprocess.json` | postgres multiprocess | **Not** multi-host |
| `docs/certification/multi-machine-sim-20260729/multi-machine-scale-sim.json` | `multi_machine_scale_sim.py` | Scale sim primary |
| `docs/certification/multi-machine-sim-20260729/REPORT.md` | operator / prior run | Human summary (sim + optional KEDA) |
| `docs/certification/multi-machine-sim-20260729/keda-scale-up-down.json` | KEDA companion | Optional cluster drill |
| `docs/certification/zrc-evidence-20260729/multi-machine-scale-sim-chaos.json` | sim when chaos on | Chaos reclaim bind |
| `docs/certification/fds-evidence-20260729/fds-l2-multihost-farm-1k.json` | FDS rebind | Multihost 1k residual |
| `docs/certification/fds-evidence-20260729/fds-l5-dsn-failclosed.json` | FDS residual | DSN fail-closed |
| `docs/certification/full-prod-validation-*/lane-multi_machine.json` | FPV | Per-campaign multi_machine lane capture |
| `docs/certification/full-prod-validation-*/summary.json` | FPV | Campaign rollup (`core_pass`, `has_farm_dsn`) |
| `.cache/farm-multihost-scratch/` | Bed A workers | Ephemeral per-host results |
| `.cache/multi-machine-sim/` | Bed B workers | Ephemeral per-machine results |

JSON fields operators should spot-check:

| Field | Bed A | Bed B |
|-------|-------|-------|
| `label` | `multi_host_docker_network_farm` | `multi_machine_docker_host_vm_sim` |
| `honest_scope` | denies multi-DGX | denies multi-DGX |
| `pass` | boolean gate | boolean gate |
| `kill_executed` / `reclaim_after_kill` | yes | via `chaos.*` |
| `double_success_events` | must be `0` | supporting |
| `scaled_up` / `scaled_down` | n/a | yes |
| `enqueued` / queue stats | yes | yes |
| `chaos.enabled` / `chaos.reclaim_ok` | n/a (always-kill path) | only when `MM_CHAOS` set |

---

## Labeling cheat sheet

**`multi_host_docker_network_farm` ≠ multi-DGX.**  
**`multi_machine_docker_host_vm_sim` ≠ multi-node production cluster.**  
**Farm green ≠ `claimable_100`.**

### Use this / not that

| Use this wording | Do **not** say |
|------------------|----------------|
| multi-host Docker network farm | multi-DGX |
| multi-machine Docker host-VM sim | bare-metal multi-node production |
| adaptive multi-VM stand-in (one physical host) | hardware farm validated |
| lease fencing / reclaim across Docker hostnames | “HA cluster certified” |
| opt-in chaos (`EDC_TRANSLATION_MM_CHAOS`) | always-on failure injection |
| FPV `--require-multi-machine` (DSN-backed) | inventing production packages |
| T2 laptop-max farm evidence | production BHS 100 / `claimable_100=true` |
| deterministic_ci durable queue proof | live provider quality certification |
| kind / KEDA companion drill (when present) | multi-region production Ready |

### Bed / script contrast matrix

| Script | Label / class | Host isolation | Kill | Proves |
|--------|---------------|----------------|------|--------|
| `farm_multiprocess_bed.py` | multi-process stand-in | **Same host**, processes | profile-specific | **Not** multi-host |
| `farm_postgres_multiprocess_bed.py` | shared-Postgres multi-worker | **Same host**, multi-worker | n/a | **Not** multi-host |
| `farm_multihost_docker_bed.py` | `multi_host_docker_network_farm` | Distinct Docker **hostnames** | Always host-b | Lease reclaim, zero double-success |
| `multi_machine_scale_sim.py` | `multi_machine_docker_host_vm_sim` | Distinct Docker host-VMs | Opt-in `MM_CHAOS` | Scale up/down + optional reclaim |
| `scale_bed_run.py` | scale bed (FPV) | In-process / local scale harness | `--chaos-every` | Load/chaos metrics — still not multi-DGX |
| `keda_live_translation_worker_drill.py` | KEDA companion | Cluster Deployment scale | n/a | KEDA SO up/down when cluster available |
| Real multi-DGX / multi-node prod | *(unproven here)* | Physical / cluster fabric | ops-owned | **Not claimed at v1.2.0** |

### One-line honesty stamp (paste into reports)

> Multi-host Docker network farm / multi-machine Docker host-VM sim on one
> laptop — adaptive multi-VM stand-in; **not** bare-metal multi-DGX; **not**
> production `claimable_100`.

---

## Quick re-run checklist

```bash
# 0) Postgres stack up (example)
docker compose -f docker-compose.single-machine.yml up -d postgres

# 1) Bootstrap secrets out of band
python scripts/zrc_bootstrap_env.py
set -a && source .env.zrc && set +a

# 2) Unit-level DSN fail-closed (no Docker required for the assert)
python -m pytest tests/test_fds_skeptic_residuals.py -q -k farm_multihost

# 3) Multi-host lease reclaim (always kills host-b)
python scripts/farm_multihost_docker_bed.py 200
# inspect: docs/certification/etm-evidence-20260728/farm-multihost-docker.json

# 4) Multi-machine scale (deterministic, non-chaos)
python scripts/multi_machine_scale_sim.py
# inspect: docs/certification/multi-machine-sim-20260729/multi-machine-scale-sim.json

# 5) Multi-machine + chaos reclaim
EDC_TRANSLATION_MM_CHAOS=1 python scripts/multi_machine_scale_sim.py
# also: docs/certification/zrc-evidence-20260729/multi-machine-scale-sim-chaos.json

# 6) FPV requiring multi_machine (non-chaos profile)
python scripts/full_production_validation.py --require-multi-machine
```

### Failure modes

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `EDC_TRANSLATION_POSTGRES_FARM_DSN is required` | Env not sourced; wrong shell; only `POSTGRES_DSN` set | `source .env.zrc` or export **farm** DSN; product `EDC_TRANSLATION_POSTGRES_DSN` is **not** a substitute |
| `ZRC_PG_PASSWORD unset and container POSTGRES_PASSWORD not readable` | Bootstrap cannot read secrets | Export `ZRC_PG_PASSWORD` matching container; ensure container is up; re-run bootstrap |
| Bootstrap exit `1`, `pass: false` | No Docker or no postgres+edc container | Start S1 postgres; re-run detect |
| Bootstrap exit `2` | Password unreadable | Set `ZRC_PG_PASSWORD`; do not invent unrelated credentials |
| `docker_unavailable` | No Docker daemon | Start Docker; re-run `docker info` |
| `postgres_unavailable:…` | Wrong DSN / Postgres down / bad password after recreate | Check compose health + published port; re-bootstrap |
| Workers cannot reach Postgres | Host port reused inside network | Keep host DSN for admin; workers must use `postgres:5432` rewrite |
| Warm window times out (~150s) | Image pull / pip install slow; network wrong | Pre-pull `python:3.12-slim-bookworm`; verify `FARM_DOCKER_NETWORK` |
| Kill path fails / `kill_executed` false | host-b never stayed up | Inspect docker logs; raise `FARM_SLOW_MS` / job count so work is still open |
| `double_success_events != 0` | Lease fencing regression | Treat as bed **fail**; do not re-label as multi-DGX proof of anything |
| Chaos never fires (`chaos_kill_never_fired`) | Load too small / only 1 active | Raise `MM_JOBS` / `MM_SLOW_MS`; ensure `MM_MIN`/`MAX` allow ≥2 |
| Confused with multi-process bed | Wrong script / wrong evidence path | Multi-host label **only** from `farm_multihost_docker_bed.py` |
| FPV multi_machine skipped but core still green | Adaptive skip without `--require-multi-machine` | Expected when DSN unset; use `--require-multi-machine` to force; record `SKIPPED_GATES` |
| Promoted farm green to BHS 100 | Honesty breach | Farm is T2 wiring only; `claimable_100` stays **false** |

Also: [`docs/help/troubleshooting.md`](../help/troubleshooting.md) and product
lease defaults in [`08-workers-and-queues.md`](08-workers-and-queues.md).

---

## Related docs

| Doc | Why |
|-----|-----|
| [`docs/setup/08-workers-and-queues.md`](08-workers-and-queues.md) | Claim / lease / heartbeat / reclaim / reap for product workers; farm bed is the multi-host kill drill |
| [`docs/architecture/deployment-topology.md`](../architecture/deployment-topology.md) | Topology ladder; multi-host farm rung; proves vs forbidden claims |
| [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) | Product version / non-claims |
| [`BHS_STATUS.md`](../../BHS_STATUS.md) | Authoritative claimability tip state |
| [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | T2-plus unlock path only |
| [`docs/certification/zrc-evidence-20260729/fidelity-ladder.md`](../certification/zrc-evidence-20260729/fidelity-ladder.md) | Multi-node vs farm fidelity ladder |
| [`docs/setup/02-docker-compose.md`](02-docker-compose.md) | Compose stacks + `.env.zrc` rules |
| [`docs/setup/00-overview.md`](00-overview.md) | Setup series map |
| [`docs/setup/05-helm-k8s.md`](05-helm-k8s.md) | Helm ≠ farm ≠ multi-DGX |
| [`docs/setup/06-validation.md`](06-validation.md) | FPV / gate matrix |
| [`docs/runbooks/translation-farm-ops.md`](../runbooks/translation-farm-ops.md) | Ops join/leave / upgrade order |
| [`docs/agents/tooling-map.md`](../agents/tooling-map.md) | Script index for agents |
| [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) | SKIPPED_GATES + closeout honesty |
| [`docs/local-stack-runbook.md`](../local-stack-runbook.md) | Local stack (API compose; different Postgres port story) |

### Source scripts (authoritative for knobs)

| Script | Role |
|--------|------|
| [`scripts/zrc_bootstrap_env.py`](../../scripts/zrc_bootstrap_env.py) | Detect Docker/Postgres; write `.env.zrc` + bootstrap detect JSON |
| [`scripts/farm_multihost_docker_bed.py`](../../scripts/farm_multihost_docker_bed.py) | Bed A multi-host kill/reclaim |
| [`scripts/farm_multihost_host_worker.py`](../../scripts/farm_multihost_host_worker.py) | In-container worker entry |
| [`scripts/multi_machine_scale_sim.py`](../../scripts/multi_machine_scale_sim.py) | Bed B scale sim + optional chaos |
| [`scripts/full_production_validation.py`](../../scripts/full_production_validation.py) | FPV campaign / multi_machine lane |

---

## Version stamp

| Field | Value |
|-------|--------|
| Product version | **1.2.0** |
| Honesty tier | **T2 laptop-max** |
| Farm claim class | multi-host Docker / multi-machine sim only |
| `claimable_100` | **false** until strict `bhs-run` + real packages + manual review say otherwise |
| Multi-DGX | **Not claimed** |
| Farm DSN | **Required** (`EDC_TRANSLATION_POSTGRES_FARM_DSN`); fail-closed |
| Chaos reclaim | Bed A always; Bed B only with `EDC_TRANSLATION_MM_CHAOS` |
