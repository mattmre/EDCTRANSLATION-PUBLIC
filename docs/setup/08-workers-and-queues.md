# 08 — Workers and queues (v1.2.0)

**Product version:** `1.2.0`  
**Audience:** platform and app operators standing up durable translation workers  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` — worker/queue smoke and farm lease beds do not raise
production/live BHS

This page covers how translation work is **claimed, leased, reclaimed, and
acked** across the three queue backends (`local`, `postgres`, `kafka`), how to
**start** the worker and data-plane daemons, how those processes **link to
compose**, and how the **multi-host farm bed** differs from ordinary compose
workers.

| Item | Value |
|---|---|
| Worker console script | `edc-translation-worker` → `edc_translation.worker:main` |
| Data-plane console script | `edc-translation-data-plane` → `edc_translation.data_plane_daemon:main` |
| Queue backends | `local` · `postgres` · `kafka` |
| Queue contract id | `translation-queue-backend-contract-v2` (`queue_backend_contracts()`) |
| S1 durable compose | `docker-compose.single-machine.yml` |
| Farm bed (not multi-DGX) | `scripts/farm_multihost_docker_bed.py` |

Related deeper material:

| Doc | Use when |
|---|---|
| [02-docker-compose.md](02-docker-compose.md) | Choosing among the four compose files |
| [03-farm-multihost.md](03-farm-multihost.md) | Multi-host Docker lease kill / reclaim beds |
| [single-machine.md](../runbooks/single-machine.md) | Short S1 durable path runbook |
| [strimzi_kafka.md](../runbooks/strimzi_kafka.md) | Cluster Kafka packaging (templates ≠ live proof) |
| [keda_autoscaling.md](../runbooks/keda_autoscaling.md) | Optional worker autoscaling chart pieces |

---

## Table of contents

1. [Honesty boundaries](#honesty-boundaries-read-first)
2. [Mental model](#mental-model)
3. [Backends at a glance](#backends-at-a-glance-local--postgres--kafka)
4. [Worker start commands](#worker-start-commands)
5. [Lease, heartbeat, reclaim, and reap](#lease-heartbeat-reclaim-and-reap)
6. [Compose linkage](#compose-linkage)
7. [Farm distinction](#farm-distinction-not-multi-dgx)
8. [Data-plane daemon](#data-plane-daemon-edc-translation-data-plane)
9. [Team playbooks](#how-teams-stand-up-workers-playbooks)
10. [Environment reference](#environment-reference-workers--queues)
11. [Scale honesty](#scale-honesty-what-green-workers-mean)
12. [Quick validation checklist](#quick-validation-checklist)

---

## Honesty boundaries (read first)

| Claim | Status at v1.2.0 |
|---|---|
| Local / compose worker processes jobs | **Supported** with deterministic providers |
| Postgres durable job + work queue (S1) | **Supported** for local validation only |
| Kafka fanout / outbox / result-consumer path | **Supported** by `docker-compose.local-data-plane.yml` + opt-in smoke |
| Multi-host lease fencing + reclaim bed | **Supported** as Docker-network farm sim (**not** multi-DGX) |
| Production / live BHS 100 / `claimable_100` | **Not claimed** by workers or queues alone |
| Multi-node K8s Ready / Strimzi live recovery | **Not claimed** from laptop compose or Helm templates |
| Production managed queue HA (Postgres/Kafka failover) | **Not claimed** from local compose |
| Auth hardened for multi-tenant production | **No** on default compose (usually `EDC_AUTH_MODE=disabled`) |

Do **not** label a green worker on Docker Desktop as production queue proof,
multi-DGX validation, or managed Kafka/Postgres failover evidence.

---

## Mental model

```text
Client / API / CLI
        │
        ▼
  Job submit path  ── EDC_TRANSLATION_JOB_BACKEND=local|postgres
        │
        ▼
  Work queue item (TranslationWorkItem)
        │
        ▼
  Worker poll/claim  ── --queue-backend local|postgres|kafka
        │
        ├─ renew lease (heartbeat) while processing
        ├─ translate DocumentBundle → TranslationBundle
        └─ ack (success) or nack (retry / DLQ)
```

Two env knobs are easy to confuse:

| Knob | Owner | Meaning |
|---|---|---|
| `EDC_TRANSLATION_JOB_BACKEND` | API / service job repository | Where job rows and (for durable mode) work-queue rows live. Typical values: `local`, `postgres`. |
| Worker `--queue-backend` / `EDC_TRANSLATION_QUEUE_BACKEND` | Worker process | How the worker **claims** work: `local`, `postgres`, or `kafka`. |

| Topology | API job backend | Worker queue backend | Shared deps |
|---|---|---|---|
| Offline / unit | `local` (default) | `local` | none |
| **S1 single-machine durable** | `postgres` | `postgres` | `EDC_TRANSLATION_POSTGRES_DSN` |
| **Local data-plane** | `postgres` | `kafka` | Postgres DSN + Kafka bootstrap; outbox + result daemons |

Contract helpers live in `edc_translation/jobs.py` as
`queue_backend_contracts()` (`translation-queue-backend-contract-v2`). That is
**static contract evidence**, not a live broker/DB proof.

---

## Backends at a glance (`local` · `postgres` · `kafka`)

Shared worker protocol (`edc_translation.worker.WorkQueue`):

| Method | Meaning |
|---|---|
| `poll()` | Claim next work → `QueueClaim` (item + process-local `LeaseReceipt`) or `None` |
| `renew(claim)` | Refresh lease expiry for the same token/generation; raises `StaleLeaseError` if fenced out |
| `ack(claim, result)` | Terminal success for this claim |
| `nack(claim, result)` | Failure path (retry delay / DLQ depending on backend) |

**Lease tokens never enter** `TranslationWorkItem` payloads, Kafka result bodies,
governance snapshots, or evidence logs (`LeaseReceipt` redacts tokens in
`repr`).

| | `local` | `postgres` | `kafka` |
|---|---|---|---|
| Module | `LocalWorkQueue` | `postgres_backend.make_postgres_work_queue` | `kafka_backend.make_kafka_work_queue` |
| When | Unit tests, one-shot smoke, offline CI | S1 durable single-machine / prod-like compose | Data-plane fanout topology |
| Durability | Process memory only | Postgres rows | Kafka transport + Postgres ledger |
| Claim | Ephemeral token + generation | Row-locked `queued` or **expired running** | Manual-offset consumer of job envelopes |
| Lease / reclaim | In-process fence only | Visibility TTL; another worker reclaims after expiry | Kafka offset/retry path; job durability still Postgres |
| Retry / DLQ | Acked/nacked lists for tests | Requeue with delay → dead letter after max attempts | Republish retry → failed result + DLQ before commit |
| Install extra | none | `.[postgres]` | `.[kafka,postgres]` |
| Required env | none | `EDC_TRANSLATION_POSTGRES_DSN` | DSN + `KAFKA_BOOTSTRAP_SERVERS` (or aliases) |

### `local` — process-only

Use for unit tests, offline CI, and “does the translate path work?” without
Postgres or Kafka.

- One-shot: read `TranslationWorkItem` JSON from `--input` or stdin.
- Loop: `--loop --input-dir DIR` drains `*.json` via `LocalWorkQueue`.
- Priority: higher `metadata.priority` (1–100) first; insertion order on ties.
- **No** durable lease reclaim story across processes.

### `postgres` — durable work queue (recommended default durable)

- Tables (conceptual): `translation_jobs`, `translation_work_queue`,
  `translation_results`, `translation_dead_letters` (+ outbox/reassembly when
  data-plane is enabled).
- Defaults: `max_attempts=3`, `retry_delay_seconds=30`, lease TTL **900s**.
- Ack: persist result; mark job + work succeeded under lease fence.
- Nack: requeue with delay until max attempts, then dead-letter + job failed.
- Reap: `reap_expired_max_attempts()` terminal-fails expired running rows that
  already exhausted attempts.
- API-side durable submit also expects `EDC_TRANSLATION_JOB_BACKEND=postgres`.

This is the **default durable path for teams on one machine (S1)**. It is the
same lease/heartbeat/deadline control plane used for farm reclaim thinking.

### `kafka` — fanout transport + Postgres ledger

- Role: multi-worker fanout and result event transport.
- Poll: reconstruct `TranslationWorkItem` from job envelopes.
- Ack: confirm result publish path then commit offset (failures propagate).
- Nack: republish retry work up to max attempts, then failed result + DLQ
  publish before commit.
- Job durability still depends on Postgres job/outbox/result persistence in
  full data-plane topologies.

Worker Kafka env (see `_kafka_runtime_settings_from_env`):

| Env | Role | Default-ish |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` or `REDPANDA_BOOTSTRAP_SERVERS` / `REDPANDA_BOOTSTRAP` | Broker list | `localhost:19092` |
| `KAFKA_CONSUMER_GROUP` or `EDC_TRANSLATION_KAFKA_CONSUMER_GROUP` | Consumer group | `edc-translation-workers` |
| `KAFKA_CONSUME_TOPICS` or `EDC_TRANSLATION_KAFKA_CONSUME_TOPICS` | Comma-separated topics | product defaults when unset |

Data-plane compose also sets:

```text
EDC_TRANSLATION_QUEUE_BACKEND=kafka
EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS=redpanda:9092
KAFKA_CONSUME_TOPICS=translation-jobs
```

**Honesty:** in-memory transport unit tests and single-node Redpanda compose are
**not** Strimzi multi-broker production recovery proof. See
`queue_backend_contracts()` remaining blockers for kafka_fanout.

---

## Entry points and install

Defined in `pyproject.toml`:

| Console script | Module entry | Role |
|---|---|---|
| `edc-translation-worker` | `edc_translation.worker:main` | Main translation worker (local one-shot/loop or durable daemon) |
| `edc-translation-data-plane` | `edc_translation.data_plane_daemon:main` | Outbox publisher, segment worker, or result consumer |
| `edc-translation` | `edc_translation.cli:main` | Product CLI (submit/status/translate); **not** the long-running worker |

```bash
python -m edc_translation.worker --help
python -m edc_translation.data_plane_daemon --help
```

Install extras when using durable backends:

```bash
python -m pip install -e ".[dev]"
python -m pip install -e ".[postgres]"   # psycopg pool
python -m pip install -e ".[kafka]"      # aiokafka
# or combined when needed:
python -m pip install -e ".[dev,postgres,kafka]"
```

Without the matching extra, durable imports fail closed (missing driver), which
is intentional.

---

## Worker start commands

Prog: `edc-translation-worker` (`edc_translation/worker.py`).

### Modes by `--queue-backend`

| Backend | When | Behavior |
|---|---|---|
| `local` (default) | Unit tests, one-shot smoke, offline CI | One-shot or `--loop --input-dir` |
| `postgres` | S1 durable / prod-like compose | Daemon claims `PostgresWorkQueue` rows; needs DSN |
| `kafka` | Data-plane / fanout | Daemon consumes Kafka job envelopes; still needs Postgres DSN for ledger paths |

Daemon mode activates for `postgres` or `kafka` when neither `--input` nor
`--loop` is supplied. The process:

1. Starts the process-shared Postgres runtime (migrations + pool) when durable.
2. Builds the queue adapter.
3. Optionally serves HTTP health on `--health-port` (`/health`, `/readyz`, `/live`).
4. Prewarms model runtime for the configured profile.
5. Runs `TranslationWorker.run_forever` until SIGTERM/SIGINT (drain current item).
6. Periodically reaps expired max-attempt work when the queue supports it.

### Important flags

| Flag | Default / notes |
|---|---|
| `--queue-backend` | `local` \| `postgres` \| `kafka` |
| `--worker-id` | Default `local-worker`; use unique IDs per process in multi-worker beds |
| `--health-port` | Optional; compose/Helm set this for probes |
| `--model-profile` | Default `local-cpu`; Helm uses GPU profile labels |
| `--max-items` | Bound daemon loop (tests); omit for unbounded daemons |
| `--lease-ttl-seconds` | Default `900` or `EDC_TRANSLATION_LEASE_TTL_SECONDS` |
| `--lease-heartbeat-seconds` | Omit → TTL/3 on durable backends; `0` disables; env `EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS` |
| `--processing-deadline-seconds` | Omit → align with lease TTL on durable; `0` disables |
| `--reap-interval-seconds` | Default `30`; how often to call `reap_expired_max_attempts` when present |
| `--print-runtime-config` | Print resolved settings JSON and exit (no queue connect) |
| `--poll-interval-seconds` | Idle sleep; durable daemon defaults to `1.0` when `≤ 0` |

Inspect config without connecting:

```bash
edc-translation-worker --queue-backend postgres --print-runtime-config --pretty
# or:
python -m edc_translation.worker --queue-backend kafka --print-runtime-config --pretty
```

### A) Local one-shot / loop

```bash
# One-shot from file or stdin
edc-translation-worker --input /tmp/work-item.json --pretty
cat /tmp/work-item.json | edc-translation-worker --pretty

# Drain a directory of TranslationWorkItem JSON files
edc-translation-worker --loop --input-dir /tmp/work-items --pretty
```

### B) Durable Postgres daemon (host venv)

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_POSTGRES_DSN='postgresql://edc:LOCAL_ONLY@127.0.0.1:15434/edc_translation'
export EDC_AUTH_MODE=disabled
export EDC_TRANSLATION_LEASE_TTL_SECONDS=900
export EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS=300
export EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS=900
export EDC_TRANSLATION_REAP_INTERVAL_SECONDS=30

# Terminal A — API
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080

# Terminal B — worker
edc-translation-worker \
  --queue-backend postgres \
  --worker-id host-worker-1 \
  --health-port 8082
```

### C) Kafka data-plane worker (host venv shape)

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_QUEUE_BACKEND=kafka
export EDC_TRANSLATION_POSTGRES_DSN='postgresql://edc:LOCAL_ONLY@127.0.0.1:15433/edc_translation'
export EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:19093
export KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:19093
export KAFKA_CONSUMER_GROUP=edc-translation-workers
export KAFKA_CONSUME_TOPICS=translation-jobs
export EDC_AUTH_MODE=disabled

edc-translation-worker \
  --queue-backend kafka \
  --worker-id host-kafka-worker-1 \
  --health-port 8082
```

Prefer the compose path in [Local data-plane stand-up](#local-data-plane-stand-up-kafka-path)
unless you are deliberately iterating on host processes.

### D) Compose-equivalent commands (what containers run)

| Compose file | Worker / data-plane command |
|---|---|
| `docker-compose.single-machine.yml` | `edc-translation-worker --queue-backend postgres --health-port 8082` |
| `docker-compose.prod.yml` | `edc-translation-worker --queue-backend postgres` (no published health port) |
| `docker-compose.local-data-plane.yml` | `edc-translation-worker --queue-backend kafka --worker-id local-data-plane-worker --health-port 8082` (+ outbox-publisher / result-consumer) |
| `docker-compose.local.yml` | **No** translation worker service (file job store; API path only) |

### Worker health endpoints

When `--health-port` is set:

| Path | Meaning |
|---|---|
| `/health` or `/live` | Process up; returns runtime settings payload |
| `/readyz` | Dependency readiness (Postgres, optional Kafka, model runtime probes) |

---

## Lease, heartbeat, reclaim, and reap

These controls exist so a crashed worker does not permanently strand work and
so two workers cannot both **succeed** the same durable item.

### Concepts

| Concept | Meaning |
|---|---|
| **Claim** | Worker takes exclusive ownership for a lease generation (`lease_token` + `lease_generation` + `worker_id`) |
| **Lease TTL** | How long ownership lasts without renewal (default **900s**) |
| **Heartbeat / renew** | Periodic `renew()` while processing; default interval **TTL/3** (~300s when TTL=900) |
| **Processing deadline** | Hard wall-clock bound per item; durable default aligns with lease TTL |
| **Reclaim** | After lease expiry (no heartbeat / dead worker), another worker may claim the same work if attempts remain |
| **Stale lease** | `StaleLeaseError` when ack/nack/renew no longer matches the fenced row |
| **Reap** | Terminal-fail path for **expired + max attempts exhausted** running rows → job failed + dead letter |

### Defaults used by single-machine compose

From `docker-compose.single-machine.yml` (API + worker):

```text
EDC_TRANSLATION_LEASE_TTL_SECONDS=900
EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS=300
EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS=900
EDC_TRANSLATION_REAP_INTERVAL_SECONDS=30
```

`docker-compose.prod.yml` relies on the same code defaults (TTL 900, heartbeat
TTL/3, reap 30) unless you inject the envs yourself. S1 is the explicit
lease-knob reference topology.

### Failure story (honest)

1. Worker A claims work, starts translate, process dies mid-flight.
2. Lease expires without heartbeat.
3. Worker B claims the expired row (attempts still < max).
4. Only one terminal success is accepted under fencing; double-success is the
   failure mode the farm bed is designed to catch.
5. If attempts are exhausted while still expired/running, the reaper marks the
   job failed and inserts a dead-letter row so operators are not stuck forever.

Local (`--queue-backend local`) has in-process lease fencing only — it does
**not** prove multi-process reclaim.

---

## Compose linkage

None of the four compose files are production queue evidence. Full file map:
[02-docker-compose.md](02-docker-compose.md).

| File | Job backend | Queue backend | Worker present? | Honest label |
|---|---|---|---|---|
| `docker-compose.local.yml` | File store (`EDC_TRANSLATION_JOB_STORE_DIR`) | n/a | **No** | Dev API/MCP/mock LLM; not S1 durable |
| `docker-compose.single-machine.yml` | Postgres | Postgres | **Yes** (`--queue-backend postgres`) | **S1** single-host durable path |
| `docker-compose.prod.yml` | Postgres | Postgres | **Yes** (`--queue-backend postgres`) | Production-**like** Desktop validation only |
| `docker-compose.local-data-plane.yml` | Postgres | Kafka (Redpanda) | **Yes** (kafka worker + outbox + result) | Local data-plane wiring; not cloud Kafka HA |

### Port and service map (worker-relevant)

| File | API host | Postgres host | Worker health (host) | Notes |
|---|---|---|---|---|
| `single-machine.yml` | `127.0.0.1:18084` | `127.0.0.1:15434` | container `8082` (not published by default) | Lease envs set on API + worker |
| `prod.yml` | `127.0.0.1:18080` | `127.0.0.1:15432` | not published | No `--health-port` in compose command |
| `local-data-plane.yml` | `127.0.0.1:18083` | `127.0.0.1:15433` | `127.0.0.1:18182` (worker); `18181` outbox; `18183` result | Redpanda `127.0.0.1:19093` |
| `local.yml` | see [02](02-docker-compose.md) | present but not default job backend | none | File job store |

### Single-machine compose path (S1)

**File:** `docker-compose.single-machine.yml`  
**Topology:** Postgres + API + worker (no Kafka)  
**Honest label:** single-host durable path; **not** production packaging

```bash
docker compose -f docker-compose.single-machine.yml up -d --build
curl -fsS http://127.0.0.1:18084/health
```

Worker command in compose:

```text
edc-translation-worker --queue-backend postgres --health-port 8082
```

Local password default `edc_translation_local_only` is a **laptop placeholder**.
Do not reuse outside disposable compose networks. Override with
`EDC_TRANSLATION_POSTGRES_PASSWORD` if needed; farm beds use a separate
fail-closed `EDC_TRANSLATION_POSTGRES_FARM_DSN`.

Submit a deterministic job:

```bash
curl -fsS -X POST http://127.0.0.1:18084/api/v1/translation/jobs/text \
  -H 'content-type: application/json' \
  -d '{"text":"hello","source_language":"en","target_language":"fr","provider_id":"deterministic_ci"}'
```

Poll job status via the API (or CLI against the same store) until terminal.
Healthy worker + Postgres is required; the API alone will enqueue but not finish
durable work without a consumer.

### Local data-plane stand-up (Kafka path)

**File:** `docker-compose.local-data-plane.yml`  
**Project name:** `edc-translation-local-data-plane`  
**Image:** default `edc-translation:supply-chain-check` with `pull_policy: never`
(bind-mounts `edc_translation/` for iteration)

Requires a pre-built runtime image that already has deps. Services:

| Service | Command sketch |
|---|---|
| `api` | `uvicorn edc_translation.api:app` |
| `worker` | `edc-translation-worker --queue-backend kafka --worker-id local-data-plane-worker --health-port 8082` |
| `outbox-publisher` | `edc-translation-data-plane outbox-publisher --health-port 8081` |
| `result-consumer` | `edc-translation-data-plane result-consumer --health-port 8083` |
| `postgres` / `redpanda` | Local durable + single-node broker |

```bash
# stack must already be healthy
export EDC_TRANSLATION_LOCAL_DATA_PLANE_SMOKE=1
python scripts/local_data_plane_smoke.py
```

This proves local durable outbox → Kafka → worker/result paths under fixed
credentials. It does **not** prove cloud Kafka, CNPG HA, or production BHS.

---

## Farm distinction (not multi-DGX)

| | Ordinary compose workers (S1 / prod-like) | Multi-host farm bed |
|---|---|---|
| Purpose | Process durable jobs on one Docker host topology | Prove lease fencing + kill/reclaim across **≥2 Docker hostnames** |
| Entry | `edc-translation-worker` in compose / host venv | `scripts/farm_multihost_docker_bed.py` (+ host worker helper) |
| Queue | Shared Postgres on the compose network | Shared Postgres via fail-closed `EDC_TRANSLATION_POSTGRES_FARM_DSN` |
| Worker IDs | One or few stable IDs | Distinct host-scoped IDs per farm hostname |
| Kill / reclaim | Manual if you experiment | **In-scope gate:** mid-job kill → lease expiry → survivor reclaim → zero double-success |
| Label | `single_machine_postgres_worker` | `multi_host_docker_network_farm` |
| Multi-DGX? | **No** | **No** |
| Production queue HA? | **No** | **No** |
| Raises `claimable_100`? | **No** | **No** |

See [03-farm-multihost.md](03-farm-multihost.md):

- Script: `scripts/farm_multihost_docker_bed.py`
- Requires fail-closed `EDC_TRANSLATION_POSTGRES_FARM_DSN` (no embedded password)
- Proves ≥2 distinct Docker hostnames, mid-job kill, survivor reclaim, zero
  double-success on the durable queue
- Typical Postgres source: S1 compose Postgres only
  (`docker compose -f docker-compose.single-machine.yml up -d postgres`)
  then bootstrap DSN via `python scripts/zrc_bootstrap_env.py` → source
  `.env.zrc` (gitignored)

That bed is a **multi-host Docker network sim on one physical machine**. It is
not bare-metal multi-DGX and not multi-node production K8s Ready.

Related scale **simulation** (also not multi-DGX):
`scripts/multi_machine_scale_sim.py` → label
`multi_machine_docker_host_vm_sim`.

**Forbidden labels from farm/compose workers alone:** “multi-DGX”, “production
cluster validation”, “full multi-node K8s Ready”, “HA cluster certified”,
“production BHS 100”, “production queue proof”.

---

## Data-plane daemon (`edc-translation-data-plane`)

Module: `edc_translation/data_plane_daemon.py`.  
Prog: `edc-translation-data-plane`.

Required env for all roles:

```text
EDC_TRANSLATION_POSTGRES_DSN=...
EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS=...   # or product default bootstrap
```

### Roles

```bash
edc-translation-data-plane outbox-publisher [--health-port N] [--batch-size 100] [--idle-seconds 1.0]
edc-translation-data-plane segment-worker   [--health-port N] [--poll-timeout-ms 1000]
edc-translation-data-plane result-consumer  [--health-port N] [--poll-timeout-ms 1000]
edc-translation-data-plane <role> --once    # single iteration then exit
```

| Role | What it does | Commit / fence rule (summary) |
|---|---|---|
| **outbox-publisher** | Reads fenced Postgres outbox rows, publishes to Kafka, marks published only after broker delivery is committed | Broker first, then outbox row |
| **segment-worker** | Consumes `translation.segment.requested`, runs translate with the **enqueue-time governance snapshot**, publishes segment results | Runtime probe must be ready; does not re-resolve live governance after fanout |
| **result-consumer** | Consumes result events, persists whole-job or segment reassembly into Postgres, commits Kafka offset only after durable write | Postgres durability before offset commit |

Segment topic / group overrides:

```text
EDC_TRANSLATION_SEGMENT_TOPIC=...
EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP=edc-translation-segment-workers
```

Default topics (from outbox contracts): segment topic and results topic used by
the publisher/consumer pair (`translation-segments` / `translation-results`
family — see `edc_translation/outbox_contracts.py`).

Health for data-plane daemons: `/health`, `/healthz`, `/readyz` when
`--health-port` is set. `/readyz` includes dependency probes (Postgres + Kafka;
model runtime for segment-worker).

SIGTERM/SIGINT stop after the current loop boundary; shutdown steps close health
server, Kafka transport, and Postgres runtime without inventing success on
cleanup failure.

---

## How teams stand up workers (playbooks)

### Team path A — Developer workstation (no durable queue)

1. `python -m pip install -e ".[dev]"`
2. Deterministic CLI / API without worker daemon (`list-engines`,
   `translate` fixture, or API with local job backend).
3. Optional: `edc-translation-worker --input work.json` for isolated process
   shape tests.

**Outcome:** contract path green. No lease/reclaim claims.

### Team path B — Single-machine durable (recommended default durable)

1. Install Docker; from repo root run
   `docker compose -f docker-compose.single-machine.yml up -d --build`.
2. Confirm `http://127.0.0.1:18084/health`.
3. Submit deterministic text job (curl above).
4. Confirm job reaches `succeeded` with a `TranslationBundle v1`.
5. Optional host venv worker against published Postgres (`15434`) if iterating
   outside the container image.

**Owners:** Platform owns compose/Postgres; App owns worker flags and provider
routing; QA records smoke evidence and refuses BHS inflation.

### Team path C — Local data-plane (Kafka + outbox)

1. Build/tag the runtime image expected by the compose file.
2. `docker compose -f docker-compose.local-data-plane.yml up -d`
3. Wait for API `/readyz` and data-plane health ports.
4. Run `scripts/local_data_plane_smoke.py` only with the opt-in env set.
5. Keep auth disabled secrets local; do not export compose passwords into CI
   logs.

### Team path D — Multi-host lease reclaim bed

1. Start S1 Postgres (or equivalent farm network Postgres).
2. Bootstrap farm DSN via `python scripts/zrc_bootstrap_env.py` → source
   `.env.zrc` (gitignored).
3. Run `scripts/farm_multihost_docker_bed.py` per [03-farm-multihost.md](03-farm-multihost.md).
4. Archive bed artifacts; label as `multi_host_docker_network_farm` only.

### Team path E — Helm / lab cluster (templates)

Chart: `helm/edc-translation`

- Worker Deployment: `templates/worker-deployment.yaml`  
  args include `--queue-backend {{ .Values.worker.queueBackend }}`,
  `--worker-id $(EDC_TRANSLATION_WORKER_ID)` (pod name), `--health-port`.
- Optional data-plane Deployments: `templates/data-plane-deployments.yaml`
  (`outbox-publisher`, `segment-worker`, `result-consumer`).
- Optional KEDA ScaledObject for worker or segment-worker.

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation
```

**Honest outcome of lint/template:** packaging shape checks. Not multi-node
Ready, not live Strimzi/KEDA proof, not `claimable_100`.

Ansible inventory may set `edc_worker.queue_backend: local` for lab defaults —
see `ansible/group_vars/all.yml` and playbooks; treat as deploy automation, not
production evidence packages.

---

## Environment reference (workers / queues)

| Variable | Used by | Notes |
|---|---|---|
| `EDC_TRANSLATION_JOB_BACKEND` | API / service | `local` or `postgres` for job repository |
| `EDC_TRANSLATION_QUEUE_BACKEND` | API / Helm / data-plane wiring | Often mirrors worker backend (`postgres` / `kafka`) |
| `EDC_TRANSLATION_POSTGRES_DSN` | API, worker, data-plane | Required for durable backends |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | Farm scripts only | Fail-closed; no default password |
| `EDC_TRANSLATION_LEASE_TTL_SECONDS` | Worker / compose | Default 900 |
| `EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS` | Worker / compose | Default TTL/3 when unset on durable |
| `EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS` | Worker / compose | Hard per-item deadline |
| `EDC_TRANSLATION_REAP_INTERVAL_SECONDS` | Worker / compose | Reaper cadence; `0` disables |
| `EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS` | Data-plane | Broker list |
| `KAFKA_BOOTSTRAP_SERVERS` / Redpanda aliases | Worker Kafka adapter | Bootstrap discovery |
| `KAFKA_CONSUMER_GROUP` | Worker Kafka | Consumer group id |
| `KAFKA_CONSUME_TOPICS` | Worker Kafka | Topics to consume |
| `EDC_TRANSLATION_OUTBOX_PUBLISHER_ENABLED` | API / Helm | Enables outbox emission path when true |
| `EDC_TRANSLATION_SEGMENT_TOPIC` | Segment worker | Override segment consume topic |
| `EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP` | Segment worker | Override consumer group |
| `EDC_AUTH_MODE` | API | Compose defaults often `disabled` — not production auth |

---

## Scale honesty (what green workers mean)

| Green signal | Honest interpretation |
|---|---|
| Local one-shot worker succeeds | Process + translate path works offline |
| S1 compose job succeeds | Durable Postgres queue + one worker on one host works for lab traffic |
| Local data-plane smoke green | Outbox/Kafka/result wiring works on single-node Redpanda + local Postgres |
| Multi-host farm reclaim green | Lease fencing works across Docker hostnames on a shared DSN |
| Helm template/lint green | Chart renders; **not** cluster capacity proof |
| N worker replicas in lab | Horizontal **process** fan-out for that topology only |
| Multi-machine scale controller / sim scripts | Scale **simulation** and reclaim-safe coordination beds — not multi-DGX hardware |

**Do not claim from workers alone:**

- Production BHS 100 or `claimable_100=true`
- Multi-DGX or multi-rack capacity
- Production managed queue HA / failover SLOs
- Corporate IdP / multi-tenant isolation (especially with auth disabled)
- Managed Kafka/Postgres HA, Strimzi operator health, or KEDA production SLOs
- Live provider quality (requires `EDC_TRANSLATION_LIVE_SMOKE=1` + keys + tiny inputs)
- Public registry publish authority

When capacity numbers are discussed, keep the **topology label** explicit
(e.g. `single_machine_postgres_worker`, `local_data_plane_redpanda`,
`multi_host_docker_network_farm`). Under-claim beats over-claim.

Authoritative claimability tip: [`BHS_STATUS.md`](../../BHS_STATUS.md).  
Release include/exclude list: [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md).

---

## Quick validation checklist

```bash
# 1) Package + worker help
python -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0'"
edc-translation-worker --print-runtime-config --pretty

# 2) S1 durable path
docker compose -f docker-compose.single-machine.yml up -d --build
curl -fsS http://127.0.0.1:18084/health
# submit deterministic job (see curl above); wait for succeeded

# 3) Optional farm reclaim (requires farm DSN)
# set -a && source .env.zrc && set +a
# python scripts/farm_multihost_docker_bed.py

# 4) Optional data-plane smoke (requires stack + image + opt-in env)
# export EDC_TRANSLATION_LOCAL_DATA_PLANE_SMOKE=1
# python scripts/local_data_plane_smoke.py
```

Record any skipped beds as `SKIPPED_GATES: ...` in operator notes. Do not fill
gaps with invented production packages.

---

## Version stamp

| Field | Value |
|---|---|
| Product version | **1.2.0** |
| Worker entry | `edc-translation-worker` → `edc_translation.worker:main` |
| Data-plane entry | `edc-translation-data-plane` → `edc_translation.data_plane_daemon:main` |
| Queue backends | `local`, `postgres`, `kafka` |
| Queue contract id | `translation-queue-backend-contract-v2` |
| S1 compose | `docker-compose.single-machine.yml` |
| Farm bed | `scripts/farm_multihost_docker_bed.py` (`multi_host_docker_network_farm`) |
| Honesty tier | T2 laptop-max |
| `claimable_100` | **false** until strict `bhs-run` + real packages + manual review |
