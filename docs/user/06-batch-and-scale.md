# Batch translation and scale — EDC Translation 1.2.0

How to move from “one curl” to **thousands or hundreds of thousands of
documents** without fighting HTTP rate limits.

---

## 1. Mental model

```text
                 ┌──────────────┐
  HTTP clients ─►│     API      │── create jobs ──► durable ledger
                 └──────┬───────┘
                        │ enqueue
                        ▼
                 ┌──────────────┐
                 │  Postgres /  │
                 │    Kafka     │
                 └──────┬───────┘
          ┌─────────────┼─────────────┐
          ▼             ▼             ▼
       worker-1      worker-2      worker-N
          │             │             │
          └─────────────┴─────────────┘
                        │
                        ▼
                 TranslationBundle / files
```

| Path | Good for | Bad for |
|------|----------|---------|
| Sync `/bundles` | Interactive UI, tiny jobs | Bulk |
| Async `/jobs` firehose | Moderate load if rate limits raised | 100k unpaced |
| **Batch files API** | Folders of text | Binary docs (need upstream DocumentBundles) |
| **Queue + workers** | Scale-out | Single-process laptop only |

---

## 2. Batch filesystem jobs

### Request ideas

- `source_dir` / `output_dir` under `EDC_TRANSLATION_BATCH_ROOT` when auth is on  
- `source_language` / `target_language` / `provider_id`  
- `write_translation_bundles` / `Bundles=true` → per-file TranslationBundle JSON sidecars  
- `write_manifest` → job inventory  
- encoding options when not UTF-8  

### Operator checklist

1. Jail paths with `EDC_TRANSLATION_BATCH_ROOT`.  
2. Ensure disk space for outputs + sidecars.  
3. Prefer durable job backend so batch survives API restart.  
4. Stream logs via batch log endpoints during long runs.  
5. Re-run failed files only (manifest-driven) when supported by your tooling.

### Sidecar meaning

| Bundles flag | Result |
|--------------|--------|
| true | Text outputs **plus** TranslationBundle JSON per file |
| false | Text outputs + logs + manifest data still useful |

---

## 3. Rate limits vs bulk

Submit rate limiters protect the API process from accidental or hostile floods.
They are **env/Helm tunable**.

| Goal | Do this |
|------|---------|
| Local demo of 20 jobs | Default limits usually fine |
| Lab soak of 180 GPU jobs | Pace ~1/s or raise submit rate |
| Production bulk | Enqueue via batch/workers; raise limits only on trusted internal gateways |

**Workers do not consume the HTTP submit rate limit when draining the queue.**
The bottleneck becomes model latency, GPU memory, and DB throughput.

---

## 4. Postgres durable path

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_QUEUE_BACKEND=postgres
export EDC_TRANSLATION_POSTGRES_DSN='postgresql://user:pass@host:5432/edc_translation'
```

Start:

1. API with those env vars  
2. One or more `edc-translation-worker` processes with the **same** DSN  

Verify:

- Create job → appears queued  
- Worker picks up → succeeded  
- Kill worker mid-flight → lease reaper / reclaim behavior  

Farm multi-host DSN may use `EDC_TRANSLATION_POSTGRES_FARM_DSN` for coordinated
beds (laptop multi-host Docker is still not multi-DGX).

---

## 5. Kafka path

When `QUEUE_BACKEND=kafka`:

- API/outbox publishes work items  
- Workers consume groups  
- Poison messages can land in DLQ in lab drills  

Use Kafka when you need independent scale axes or multiple consumer groups
(for example segment workers vs main workers).

---

## 6. Helm scale knobs

| Knob | Effect |
|------|--------|
| `worker.replicas` | Static worker count |
| `keda.enabled` | KEDA owns scale; static replicas omitted |
| `rateLimits` | HTTP/MCP/auth protection |
| GPU node selectors / hostNetwork flags | Local GPU reachability patterns |

Apply changes with your cluster’s upgrade process; verify with a canary job
before full soak.

---

## 7. Designing a 100k document campaign

1. **Upstream:** ensure DocumentBundles exist (OCR done offline).  
2. **Ingress:** batch loaders or job producers write to Postgres/Kafka, not
   unlimited HTTP.  
3. **Concurrency:** size workers to GPU/CPU; start small and ramp.  
4. **Idempotency:** stable keys per document+target to allow resume.  
5. **Observability:** track queued/running/failed, p50/p95 latency, OOM kills.  
6. **Failure handling:** quarantine poison docs; do not block the whole farm.  
7. **Evidence:** keep soak reports as operator artifacts — do not invent BHS
   packages.

---

## 8. Segment fan-out

For very large span lists, segment fan-out splits work:

```bash
export EDC_TRANSLATION_SEGMENT_FANOUT=true
export EDC_TRANSLATION_SPANS_PER_SEGMENT=50
```

Only enable when you understand reassembly semantics on your tip.

---

## 9. Success metrics for scale

| Metric | Healthy signal |
|--------|----------------|
| Queue depth | Drains under steady load |
| Lease expiries | Occasional reclaim OK; constant expiry → under-provisioned workers or stuck models |
| HTTP 429 | Rare on internal producers; expected if firehosing |
| Failed job rate | Investigate spikes; quarantine bad inputs |
| VRAM | No thrash; max loaded models respected |

---

## Next

- [07 — Deployment profiles](07-deployment-profiles.md)  
- [04 — Configuration](04-configuration-reference.md)  
