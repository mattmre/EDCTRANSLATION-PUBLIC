# Runbook: live_smoke_gpu (non-mock local GPU live smoke)

Closes the BHS live-smoke blocker by capturing a REAL translation through a
local GPU model (`runtime.mock_runtime=false`). The operator points
`TRANSLATION_LIVE_SMOKE_ARTIFACT` at the captured artifact and passes it to
`bhs-run --live-smoke-artifact`.

The artifact (`artifact_type: edc_translation_live_smoke`) is validated by the
same checks the gate uses:

- `edc_translation.live_smoke_evidence.validate_local_live_smoke_artifact`
- `edc_translation.bhs_evidence._live_smoke_artifact_invalid_reason`
  (consumed by `live_smoke_artifact_status`, which `bhs-run` reads)

It proves, with real captured data:

- `runtime.gpu_readiness` — at least one GPU is present via a real `nvidia-smi`
  probe (count, VRAM, driver), with the verbatim command recorded.
- `smoke` — a real translation round-trip through the local OpenAI-compatible
  GPU runtime (`/v1/chat/completions`), yielding a real `model_id`, `latency_ms`,
  and `quality_score`. `smoke.success` must be true.
- `runtime.mock_runtime=false`, `runtime.approved_runtime=true`,
  `runtime.runtime_kind=local_openai_compatible_gpu`, and a
  `runtime.model_provenance_ref` that contains the served `model_id`.

> HONEST SCOPE: this runbook + the capture tool close the blocker **only with
> real evidence**, produced on a host that actually has the GPU and a running
> local LLM runtime. Without `nvidia-smi`, without `EDC_TRANSLATION_LIVE_SMOKE=1`,
> without a configured loopback runtime endpoint, or if the translation fails,
> the capture **fails closed** (`MISSING: ...`, exit 2). It does not, and must
> not, manufacture a passing artifact. A single live-smoke artifact does **not**
> by itself make BHS `claimable_100`; see `BHS_STATUS.md`.

---

## 1. Prerequisites

The capture tool checks these and fails closed (`MISSING:`, exit 2) if absent:

| Prerequisite | Why | Owner |
| --- | --- | --- |
| `nvidia-smi` on PATH | real GPU readiness (count, VRAM, driver) | hardware / operator |
| At least one GPU reported by `nvidia-smi` | `runtime.gpu_readiness.available=true` | hardware |
| `EDC_TRANSLATION_LIVE_SMOKE=1` | opt-in gate for any live provider call | operator |
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` (`localhost`/`127.0.0.1`/`::1`, or the explicit Docker host bridge) | the local GPU runtime endpoint; bind wildcards such as `0.0.0.0` are rejected as client destinations | operator |
| `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` | the model id(s) the runtime serves | operator |
| A running local OpenAI-compatible GPU runtime (vLLM / llama.cpp server / TGI / etc.) on that endpoint | serves the real translation | operator / hardware |
| `--model-provenance-ref` containing the served `model_id` | binds the smoke model to its provenance | operator / model owner |
| `--reviewed-by` identity | artifact `reviewed_by` | human reviewer |
| `edc_translation` package importable (`pip install -e .`) | runs the real probe + translation | operator |

`EDC_TRANSLATION_LOCAL_LLM_API_KEY` is optional (only if the local runtime
requires a bearer token).

---

## 2. Shape-test the artifact (no real tools needed)

To inspect the artifact shape before you have hardware:

```bash
python scripts/evidence-capture/capture_live_smoke_gpu.py \
  --dry-run \
  --out /tmp/live_smoke_gpu.json
# writes /tmp/live_smoke_gpu.json.sample.json
```

The sample is marked `"mock": true` and
`"environment": "local-staging-candidate"`. Both validators **reject** that
environment, so the sample can never pass — it is for inspecting structure only.
Do **not** point `TRANSLATION_LIVE_SMOKE_ARTIFACT` at a `*.sample.json` file.

---

## 3. Real capture (on the GPU host)

Start your local GPU runtime first, then export the runtime env and run the
capture. Example (vLLM-style local server on `127.0.0.1:8000`):

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL="http://127.0.0.1:8000/v1"
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS="<served-model-id>"
# export EDC_TRANSLATION_LOCAL_LLM_API_KEY="<token>"   # only if required

python scripts/evidence-capture/capture_live_smoke_gpu.py \
  --out "$HOME/evidence/live_smoke_gpu.json" \
  --model-provenance-ref "evidence://model-registry/<served-model-id>/provenance" \
  --reviewed-by "your-name <you@example.com>" \
  --environment local_gpu_runtime \
  --text "Translate this sentence." \
  --source-language en --target-language fr \
  --max-tokens 64
```

What it does:

1. Runs the real `nvidia-smi` readiness probe. Zero GPUs / nvidia-smi failure →
   `MISSING:` exit 2.
2. Runs a REAL translation via `smoke_provider('local_openai_compat', ...)` →
   `/v1/chat/completions` against your loopback runtime. The runtime must return
   a non-empty translation; a mock/fixture model id, a failed request, or
   `EDC_TRANSLATION_LIVE_SMOKE` unset → `MISSING:` exit 2.
3. Requires `--model-provenance-ref` to contain the served `model_id` (the
   validator binds them). Missing or non-binding ref → `MISSING:` exit 2.
4. Assembles the `edc_translation_live_smoke` artifact, re-validates it with the
   REAL gate validators, and writes it to `--out`.

`--environment` accepts only `local_non_mock`, `local_gpu_runtime`, or
`approved_staging` (the values the gate accepts). It defaults to
`local_gpu_runtime`. `production` is intentionally not accepted here — this lane
is local non-mock evidence and does not claim production/live BHS.

On success the tool prints the exact `export` / `$env:` line to run next. It
does **not** set the env var itself.

---

## 4. Plug the artifact into the gate

After a real capture, set the gate env var to the artifact path yourself:

```bash
# bash / POSIX
export TRANSLATION_LIVE_SMOKE_ARTIFACT="$HOME/evidence/live_smoke_gpu.json"
```

```powershell
# PowerShell
$env:TRANSLATION_LIVE_SMOKE_ARTIFACT = "C:\Users\<you>\evidence\live_smoke_gpu.json"
```

---

## 5. Confirm

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run --live-smoke-artifact "$TRANSLATION_LIVE_SMOKE_ARTIFACT"
```

`bhs-run` reads the artifact via `live_smoke_artifact_status` and marks the
live-smoke artifact valid once it satisfies all required fields
(`artifact_type=edc_translation_live_smoke`, `status=passed`, `smoke.success`,
non-mock runtime, GPU readiness, bound provenance ref). `bhs-check` reports the
production-live lane status.

> A valid live-smoke artifact is necessary but **not sufficient** for
> `claimable_100`. The strict `bhs-run` manifest only returns
> `claimable_100: true` with the full evidence set **and** a manually reviewed
> score artifact tied to the current commit (see `BHS_STATUS.md`). Do not claim
> BHS 100 from this artifact alone.

---

## 6. Who can provide this

- **Hardware / operator** — the GPU host, `nvidia-smi`, and the running local
  GPU LLM runtime (`runtime.gpu_readiness`, `smoke`).
- **Operator / model owner** — the served `model_id` and the
  `--model-provenance-ref` that binds to it (`runtime.model_provenance_ref`).
- **Human reviewer** — the `--reviewed-by` identity that signs off the capture.
- **Legal** — confirms the served model's license/provenance is approved for the
  intended use (referenced via `--model-provenance-ref`).

This blocker is closed **only** by a real artifact captured on real hardware
running a real local GPU model. If any prerequisite is missing the capture fails
closed and the blocker stays open — by design. This local non-mock lane does not
license a production/live BHS increase; that still requires the external
operator/legal/human-reviewer artifacts listed in `BHS_STATUS.md`.
