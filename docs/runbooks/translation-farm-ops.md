# Translation farm ops runbook (ET-E5)

## Architecture

See `docs/adr/2026-07-28-translation-farm-coordination-plane.md`.

Plane: **Postgres leases + optional Kafka + KEDA + drain-safe Helm workers**.

## Join / leave

1. Deploy worker Deployment with shared Postgres DSN and queue backend.
2. Ensure `terminationGracePeriodSeconds` ≥ max job lease budget.
3. PDB `minAvailable` ≥ 1 during voluntary disruption.
4. Scale: KEDA maxReplicas must respect GPU footprint if dense profiles used.

## Partition behavior (residual honesty)

- Network partition between workers and Postgres: leases expire; reclaim after TTL.
- Do not claim multi-DC consistency without explicit multi-region design.

## Upgrade order

1. Migrations on Postgres  
2. API / control plane  
3. Workers (rolling, drain-safe)  
4. KEDA ScaledObject last  

## Validation

```bash
# multi-process stand-in (not multi-host)
python scripts/farm_multiprocess_bed.py 200 2

# shared Postgres multi-worker on one host (not multi-host)
python scripts/farm_postgres_multiprocess_bed.py 60 2

# multi-host Docker network farm (ET-E4 adaptive multi-VM stand-in)
# Requires: docker, network edc_translation_default, postgres service healthy
# Use ≥1000 for farm scale-test vs ET-D1 corpus
python scripts/farm_multihost_docker_bed.py 1000

# live KEDA scale-up/down for translation-worker shaped Deployment (ET-A1)
# Requires: kubectl context with keda namespace Running
python scripts/keda_live_translation_worker_drill.py

# scale bed
python scripts/scale_bed_run.py --count 1000 --out docs/certification/etm-evidence-20260728/
```

### Multi-host bed notes

- Spins two containers (`farm-host-a`, `farm-host-b`) on the shared Postgres
  docker network with distinct hostnames and host-scoped `worker_id`s.
- SIGKILLs host-b mid-flight after both claimers appear in `locked_by`.
- Survivor reclaims after lease TTL; pass requires `double_success_events=0`
  and durable queue succeeded count == enqueued.
- Evidence: `docs/certification/etm-evidence-20260728/farm-multihost-docker.json`
- Label: `multi_host_docker_network_farm` (not single-host multi-worker).
