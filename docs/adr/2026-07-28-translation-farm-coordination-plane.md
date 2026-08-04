# ADR: Translation multi-host farm coordination plane (ET-E1)

**Status:** Accepted for implementation  
**Date:** 2026-07-28  
**Product:** EDC_TRANSLATION only (not OCR_LOCAL)

## Context

Enterprise Wave E requires multi-server translation workers with reclaim safety
and no double-terminal success. Options:

1. **Lease + Kafka + KEDA plane** (existing scaffolding)
2. **Explicit queue-master / pool-analyzer / agent processes** (new product)

## Decision

**Primary plane: Postgres lease fencing + optional Kafka fanout + KEDA lag scale
+ drain-safe workers.**

Rationale:

- Lease fencing and multi-worker reclaim already exist and are tested.
- Kafka consumer groups provide cross-process claim partitioning.
- KEDA provides lag-based scale-out/in without a custom master process.
- Explicit queue-master is deferred unless farm beds prove the lease plane
  insufficient (split-brain, routing gaps, or custody breaks).

## Consequences

- ET-E2/E3/E4 prove multi-process then multi-VM workers against **shared**
  Postgres (and Kafka when available), not a new master service.
- Single-host multi-worker compose is **not** multi-server farm readiness.
- Multi-process stand-in evidence is labeled `multi_process_not_multi_host`.
- If operator needs a master process later, open a new ADR; do not rename this
  decision without proof.

## Status

Implement ET-E2+ against this plane.

## Runtime proof (2026-07-29)

| Tier | Evidence | Label | Farm SUCCESS? |
|---|---|---|---|
| Multi-process stand-in | `farm-multiprocess-standin.json` | `multi_process_not_multi_host` | **No** |
| Single-host multi-worker Postgres | `farm-shared-postgres-multiprocess.json` | `multi_worker_shared_postgres_single_host` | **No** |
| Multi-host Docker farm (adaptive multi-VM) | `farm-multihost-docker.json` (enqueued=1000, kill+reclaim, ds=0) | `multi_host_docker_network_farm` | **Yes** (adaptive) |

Bare-metal multi-DGX / multi-physical-VM remains unproven and must not be claimed from the Docker stand-in alone.
