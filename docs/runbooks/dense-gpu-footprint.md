# Dense GPU / DGX Spark footprint (S3)

Namespace budgets for coexistence with other GPU workloads. Chart-level
controls only — **not** production/live BHS evidence and **not** hardware smoke.

## Modes

| Mode | Intent | Typical knobs |
|---|---|---|
| `share` | Coexist on a multi-tenant / dense box (DGX Spark-class) | 1 GPU, low pod cap, `maxLoadedModelsCap=1` |
| `dedicated` | Own the node/partition for throughput | higher CPU/memory/GPU; still enforce ResourceQuota |

Configured under Helm `footprint.*` in `helm/edc-translation/values.yaml`.

## Conservative profile: `values-spark-share.yaml`

```bash
helm template edc-t ./helm/edc-translation \
  --set worker.enabled=true \
  -f helm/edc-translation/values.yaml \
  -f helm/edc-translation/values-spark-share.yaml
```

When `footprint.enabled=true`, the chart emits:

- `ResourceQuota` named `…-footprint` with hard CPU/memory/GPU/pod limits
- `LimitRange` with conservative container defaults
- label `edc-translation.io/footprint-mode: share|dedicated`

## Operator assumptions (share mode)

1. At most one loaded translation model on the shared GPU (`maxLoadedModelsCap`).
2. Workers use drain-safe grace (`terminationGracePeriodSeconds` ≥ max job) so
   scale-in does not SIGKILL mid-translate within the budget.
3. Prefer `drain.podDisruptionBudget.minAvailable: 1` so voluntary disruption
   leaves at least one worker to finish leases.
4. KEDA scale-out is **off** by default in `values-spark-share.yaml` — enabling
   lag-based scale can exceed GPU budget if max replicas are not also capped.
5. Mutual exclusion with other services on the same GPU is operator policy
   (time-slicing, MIG, or exclusive node labels) — this chart only caps
   requests.

## Hardware smoke (when box available)

```bash
nvidia-smi
# optional live path with tiny input under EDC_TRANSLATION_LIVE_SMOKE=1
```

Record `nvidia-smi` + live-smoke artifacts under `docs/evidence/` only when
actually run. Do not invent GPU evidence for BHS production/live.

## Explicit non-claims

- Footprint templates do not close package **P4** (model approval) or
  `TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE`.
- Kind/local renders are not `environment=production` or `approved_staging`.
- Historical OCR 99/96/78 scores are not current EDC scores.
