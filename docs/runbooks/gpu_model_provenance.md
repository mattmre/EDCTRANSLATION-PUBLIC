# Runbook: gpu_model_provenance evidence

Closes the BHS production-evidence blocker gated by
`TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE` (requirement `gpu-model-provenance`).

The artifact proves three controls, validated by
`edc_translation.bhs_evidence._typed_artifact_invalid_reason`:

- `gpu_scheduling_verified` — GPU is schedulable/ready (nvidia-smi readiness;
  GPU operator / device-plugin status where a cluster exists)
- `model_provenance_verified` — model weights have real sha256 digests + a
  provenance reference
- `model_quality_report_approved` — an operator-approved model quality report
  reference

> HONEST SCOPE: this runbook + the capture tool close the blocker **only with
> real evidence**, produced on a host that actually has the GPU and the model
> weights. Running it without `nvidia-smi`, without `sha256sum`, or without the
> real weight files **fails closed** (`MISSING: ...`, exit 2). It does not, and
> must not, manufacture a passing artifact.

---

## 1. Prerequisites

Tools / infra / credentials (the capture tool checks these and fails closed if
absent):

| Prerequisite | Why | Owner |
| --- | --- | --- |
| `nvidia-smi` on PATH | GPU readiness JSON (count, VRAM, driver, compute cap) | hardware / operator |
| At least one GPU reporting via nvidia-smi | `gpu_scheduling_verified` | hardware |
| `sha256sum` on PATH | real digests of model weight files | operator |
| Approved model weight file(s) on disk | `model_provenance_verified` | operator / model owner |
| Provenance reference(s) (registry URI, signed manifest digest, license ref) | `model_provenance_verified` | operator / legal |
| Operator-approved model quality report reference | `model_quality_report_approved` | human reviewer |
| `kubectl` + cluster access (OPTIONAL) | GPU operator / device-plugin pod status when running in-cluster | Agent 1 Platform / Kubernetes / GitOps |
| Reviewer identity (`--reviewed-by`) | artifact `reviewed_by` field | human reviewer |

`kubectl` is optional. On a bare GPU host the capture records that operator
status was not collected here (the cluster operator owns that lane). If
`kubectl` **is** present, the GPU operator / device-plugin queries must succeed
or the capture fails closed.

---

## 2. Shape-test the artifact (no real tools needed)

To see the artifact shape before you have hardware, write a clearly-marked
non-evidence sample:

```bash
python scripts/evidence-capture/capture_gpu_model_provenance.py \
  --dry-run \
  --out /tmp/gpu_model_provenance.json
# writes /tmp/gpu_model_provenance.json.sample.json
```

The sample is marked `"mock": true` and `"environment": "local-staging-candidate"`.
The strict BHS gate **rejects** that environment, so the sample can never pass —
it is for inspecting the structure only. Do **not** point
`TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE` at a `*.sample.json` file.

---

## 3. Real capture (on the GPU host)

Run on the host that has the GPU and the approved model weights:

```bash
python scripts/evidence-capture/capture_gpu_model_provenance.py \
  --out "$HOME/evidence/gpu_model_provenance.json" \
  --model-weight /models/approved/qwen36/model.gguf \
  --provenance-ref "evidence://model-registry/<approved-model-id>/provenance" \
  --provenance-ref "oci://registry.example.com/models/qwen36@sha256:<digest>" \
  --quality-report-ref "evidence://quality/<approved-model-id>" \
  --reviewed-by "your-name <you@example.com>" \
  --environment approved_staging
```

What it does:

1. Runs `nvidia-smi --query-gpu=...` and parses a structured GPU readiness block
   (real transcript embedded). Zero GPUs / nvidia-smi failure → `MISSING:` exit 2.
2. If `kubectl` is present, captures GPU operator + nvidia-device-plugin pod
   status (real transcript). If absent, records that cluster status was not
   collected here.
3. Runs `sha256sum` on each `--model-weight` and cross-checks the digest with
   Python `hashlib` (so the embedded digest is independently real). Missing file
   / digest mismatch → `MISSING:` exit 2.
4. Assembles the typed JSON artifact with all three controls `passed=true`, each
   carrying a real `evidence_ref` + `command`, and writes it to `--out`.

`--environment` accepts only `production` or `approved_staging` (the only values
the strict gate accepts). It defaults to `approved_staging`.

On success the tool prints the exact `export` / `$env:` line to run next. It
does **not** set the env var itself.

---

## 4. Plug the artifact into the gate

After a real capture, set the gate env var to the artifact path yourself:

```bash
# bash / POSIX
export TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE="$HOME/evidence/gpu_model_provenance.json"
```

```powershell
# PowerShell
$env:TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE = "C:\Users\<you>\evidence\gpu_model_provenance.json"
```

---

## 5. Confirm

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` reports the `gpu-model-provenance` requirement as present + valid
once the env var points at a real artifact that satisfies all required controls.
`bhs-run` folds it into the production-lane manifest. Note: a single requirement
does not by itself yield `claimable_100: true`; that needs the full evidence set
plus the manually reviewed score artifact (see `BHS_STATUS.md`).

---

## 6. Who can provide this

- **Hardware / operator** — the GPU host, `nvidia-smi`, the running GPU
  operator / device-plugin (`gpu_scheduling_verified`).
- **Operator / model owner** — the approved weight files on disk and the
  provenance references (`model_provenance_verified`).
- **Legal** — confirms the model license / provenance reference is approved for
  use (`--provenance-ref`).
- **Human reviewer** — the operator-approved model quality report reference and
  the `--reviewed-by` identity (`model_quality_report_approved`).

This blocker is closed **only** by a real artifact captured on real hardware
with real weights. If any prerequisite is missing the capture fails closed and
the blocker stays open — by design.
