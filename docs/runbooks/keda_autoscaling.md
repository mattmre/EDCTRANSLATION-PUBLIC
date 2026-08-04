# Runbook: KEDA Autoscaling Evidence Capture

Evidence class: **`keda_autoscaling`**
Gate env var: **`TRANSLATION_KEDA_EVIDENCE`** (requirement id `keda-scaling`)
Capture script: `scripts/evidence-capture/capture_keda_autoscaling.py`

This runbook captures REAL KEDA autoscaling evidence from an approved cluster:
the applied ScaledObject status, the lag-metric threshold (the KEDA-generated
HPA external metric target/current), and the scale-out / scale-in events. The
script assembles a typed `edc_translation_production_evidence` artifact in the
exact shape the strict BHS gate validates
(`edc_translation.bhs_evidence._typed_artifact_invalid_reason`).

> Honesty note: this artifact closes the KEDA blocker **only with real evidence
> from an approved cluster**. The script FAILS CLOSED when `kubectl`, the
> cluster, or the runtime data is absent — it never fabricates. The `--dry-run`
> sample is explicitly non-evidence and is rejected by the strict gate. Setting
> `TRANSLATION_KEDA_EVIDENCE` is an operator action and is intentionally NOT
> done automatically.

## What the strict gate requires

The artifact must satisfy all of:

- `artifact_type == "edc_translation_production_evidence"`
- `requirement == "keda-scaling"`
- `status in {"passed", "approved"}`
- `environment in {"production", "approved_staging"}`
- non-empty `reviewed_by` and `timestamp`
- a `controls` list where every control has `passed: true`, a non-empty
  `command`, a non-empty `evidence_ref`, and an `id`, covering all three control
  ids:
  - `scaledobject_applied`
  - `lag_metric_verified`
  - `scale_test_recorded`

The capture script populates each control from a real kubectl transcript saved
next to the artifact (`<out>.transcripts/`) and records the transcript's
SHA-256 digest.

## Prerequisites

| Prerequisite | Detail |
| --- | --- |
| Tooling | `kubectl` on `PATH`; Python 3.11+ with this repo installed (`pip install -e .`). |
| Cluster | An **approved staging or production** Kubernetes cluster with the KEDA operator installed and a deployed worker `ScaledObject`. |
| Credentials | A working `KUBECONFIG` / current-context with read access to `scaledobjects`, `hpa`, and `events` in the worker namespace. |
| Runtime state | The ScaledObject must report `Ready=True`, the KEDA-generated HPA must exist, and real **scale-out and scale-in events** must already have occurred (run a backlog load test against the worker queue first). |
| Human reviewer | An operator identity to record in `--reviewed-by`. |

If any of these is missing, the script prints `MISSING: <prereq>` and exits
non-zero. Do not attempt to hand-edit an artifact to get past the gate.

## Step-by-step

### 1. Point kubectl at the approved cluster

```bash
kubectl config current-context        # confirm the approved cluster
kubectl get scaledobject -n edc-translation
```

### 2. Generate real scale activity (if not already present)

KEDA only emits scale-out / scale-in events when the lag metric crosses the
threshold and later drains. Drive a backlog through the worker queue, watch the
replicas grow, then let the queue drain and the cooldown elapse so replicas
scale back in. Confirm events exist:

```bash
kubectl get events -n edc-translation \
  --field-selector involvedObject.name=edc-translation-worker
```

### 3. Run the capture script

```bash
python scripts/evidence-capture/capture_keda_autoscaling.py \
  --out evidence/keda/keda_autoscaling.json \
  --namespace edc-translation \
  --scaledobject edc-translation-worker \
  --environment approved_staging \
  --status passed \
  --reviewed-by "you@example.com"
```

PowerShell:

```powershell
python scripts\evidence-capture\capture_keda_autoscaling.py `
  --out evidence\keda\keda_autoscaling.json `
  --namespace edc-translation `
  --scaledobject edc-translation-worker `
  --environment approved_staging `
  --status passed `
  --reviewed-by "you@example.com"
```

On success the script writes the artifact plus a `*.transcripts/` directory of
raw kubectl output and prints the exact `export` / `$env:` commands to run next.

To inspect the artifact shape without a cluster (non-evidence only):

```bash
python scripts/evidence-capture/capture_keda_autoscaling.py \
  --dry-run --out evidence/keda/keda_autoscaling.json
# writes evidence/keda/keda_autoscaling.json.sample.json (mock:true) — NOT evidence
```

### 4. Wire the artifact into the gate (operator action)

Only after a real (non-`--dry-run`) capture:

```bash
export TRANSLATION_KEDA_EVIDENCE=/abs/path/to/evidence/keda/keda_autoscaling.json
```

PowerShell:

```powershell
$env:TRANSLATION_KEDA_EVIDENCE = "D:\abs\path\to\evidence\keda\keda_autoscaling.json"
```

### 5. Confirm

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` reports the production-live lane readiness; the `keda-scaling`
requirement should now show `valid: true`. `bhs-run` recomputes the bounded BHS
rubric. Note: `claimable_100` still depends on **all** production requirements
plus the manual reviewed score artifact — this runbook closes only the KEDA
requirement.

## Where the artifact plugs in

`edc_translation/bhs_evidence.py` resolves `TRANSLATION_KEDA_EVIDENCE`, loads the
JSON, and validates it with `_typed_artifact_invalid_reason` for the
`keda-scaling` requirement. A valid artifact flips that requirement's `valid`
flag to true in `production_evidence_status()`, which feeds the strict
production-live lane and the `bhs-run` manifest.

## Who can provide this

- **Operator / SRE** — has cluster access, runs the load test, executes the
  capture script, and sets the env var.
- **Hardware / cluster** — an approved staging or production cluster with KEDA
  and the worker deployment running.
- **Human reviewer** — recorded in `reviewed_by`; for a full BHS-100 claim, an
  independent reviewed score artifact is required separately (see
  `BHS_STATUS.md`).
- **Legal** — not required for this specific evidence class.

This blocker is closed **only** when a real artifact from an approved cluster
validates. Local manifests, mocked output, or the `--dry-run` sample do not
count and are rejected by the strict gate.
