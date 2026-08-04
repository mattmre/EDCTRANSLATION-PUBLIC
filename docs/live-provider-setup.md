# Live Provider Setup

Added: 2026-05-14.

This repo supports optional live provider smoke checks for local
OpenAI-compatible LLMs, OpenRouter, and Google Gemini. These checks are
defensible E2E evidence only. They do not change production/live BHS unless the
separate production evidence prerequisites also validate.

## Safety Contract

- No live provider call is made unless `EDC_TRANSLATION_LIVE_SMOKE=1`.
- Default smoke text is one short sentence.
- Smoke output is capped at 64 tokens or the provider equivalent.
- A smoke run sends one translation request per selected model/provider.
- Env discovery reports file paths and variable names only, never values.
- Cloud engines are `llm_cloud` and remain blocked by the default tenant policy.
- The Docker `mock-llm` endpoint and model id `edc-local-smoke` are product
  wiring fixtures only. They are not approved local GPU/runtime smoke evidence.

## Environment Variables

Local OpenAI-compatible provider:

```powershell
$env:EDC_TRANSLATION_LIVE_SMOKE="1"
$env:EDC_TRANSLATION_LOCAL_LLM_BASE_URL="http://127.0.0.1:1234"
$env:EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS="model-a,model-b"
```

OpenRouter:

```powershell
$env:EDC_TRANSLATION_LIVE_SMOKE="1"
$env:OPENROUTER_API_KEY="<redacted>"
$env:EDC_TRANSLATION_OPENROUTER_MODEL_IDS="provider/model:free"
```

If `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` is not set, the smoke helper can
discover free models from OpenRouter metadata and select a free chat-capable
model for the probe.

Gemini:

```powershell
$env:EDC_TRANSLATION_LIVE_SMOKE="1"
$env:GEMINI_API_KEY="<redacted>"
$env:EDC_TRANSLATION_GOOGLE_MODEL_ID="gemini-2.0-flash-lite"
```

`GOOGLE_API_KEY` is also accepted. If `EDC_TRANSLATION_GOOGLE_MODEL_ID` is not
set, the smoke helper lists Gemini text-generation models and prefers a
Flash-style text model.

Production/live BHS evidence variables:

```powershell
$env:TRANSLATION_CLOUD_RESIDENCY_EVIDENCE="path\to\cloud-residency-baa-zero-retention.json"
$env:TRANSLATION_CT2_MODEL_DIR="path\to\approved-production-ct2-model-bundle"
$env:TRANSLATION_TSA_URL="path\to\tsa-rfc3161-roundtrip-evidence.json"
$env:KUBECONFIG="path\to\production-or-approved-staging-kubeconfig"
$env:PLUGIN_SANDBOX_RUNTIME_PROOF="path\to\production-plugin-runtime-attestation.json"
```

Despite the legacy variable name, `TRANSLATION_TSA_URL` must point to a typed
JSON evidence artifact accepted by `bhs-run`, not directly to a bare TSA URL.
That artifact must record the reviewed TSA endpoint, a command-backed RFC3161
timestamp round trip, legal approval, reviewer, timestamp, and passing control
entries. A raw URL value is not strict-BHS evidence.

## Commands

List engines and configuration status:

```powershell
python -m edc_translation.cli list-engines
```

Run one local provider smoke after explicit opt-in:

```powershell
python -m edc_translation.cli live-smoke --provider local_openai_compat --source en --target fr
```

Rank up to four local OpenAI-compatible models:

```powershell
python -m edc_translation.cli rank-local-models --source en --target fr --max-models 4
```

Probe local GPU/runtime readiness without loading or downloading models:

```powershell
python -m edc_translation.cli runtime-readiness --provider local_openai_compat
```

The readiness payload includes `gpu_profiles.single_card` for 16 GB and 24 GB
single-card checks derived from `nvidia-smi`, plus
`gpu_profiles.operator_handoff` for 2/4/8 GPU and DGX profiles. Multi-GPU and
DGX entries are not claimable from a single host probe; they require Platform
handoff evidence from Helm GPU profiles, KEDA scaling, the GPU operator, and a
scheduled worker pod on the approved cluster.

Run optional live tests:

```powershell
$env:EDC_TRANSLATION_LIVE_SMOKE="1"
python -m pytest tests/live
```

Check BHS prerequisites without changing scores:

```powershell
python -m edc_translation.cli bhs-check
```

Discover relevant env variable names in top-level repos only:

```powershell
python -m edc_translation.cli discover-env --root D:\GITHUB
```

Discovery output from the 2026-05-14 local scan found only variable names:

```text
D:\GITHUB\evokore.com\.env: GEMINI_API_KEY
D:\GITHUB\evokore.com\.env.example: GEMINI_API_KEY
D:\GITHUB\mattmre.com\.env: GEMINI_API_KEY
D:\GITHUB\myainewsbot.com\.env: OPENROUTER_API_KEY
D:\GITHUB\yourediscovery.com\.env.local.example: GEMINI_API_KEY
```

No secret values were emitted.

## Approved Local GPU Runtime Smoke

For BHS workstream 3, do not use the Docker mock OpenAI-compatible endpoint as
the live smoke artifact. The approved local path needs all of these:

- `nvidia-smi` evidence showing at least one available NVIDIA GPU.
- `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` pointing at the real approved local
  OpenAI-compatible runtime, not `mock-llm`.
- `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` set to approved local model ids, not
  `edc-local-smoke`.
- A successful opt-in `live-smoke` run against that local runtime.
- A reviewed artifact using
  `docs/evidence-templates/live-smoke.local-gpu-runtime.template.json`, with
  `runtime.approved_runtime=true`, `runtime.mock_runtime=false`, a non-empty
  `runtime.model_provenance_ref`, and the captured GPU readiness payload.

Bounded command sequence:

```powershell
nvidia-smi
python -m edc_translation.cli runtime-readiness --provider local_openai_compat
$env:EDC_TRANSLATION_LIVE_SMOKE="1"
python -m edc_translation.cli live-smoke --provider local_openai_compat --source en --target fr --text "Hello." --max-tokens 32
```

On the 2026-05-16 Agent 3 host audit, `nvidia-smi` detected one NVIDIA GeForce
RTX 3090 with 24576 MiB VRAM. That validates the 16 GB and 24 GB single-card
readiness profiles only. No approved `EDC_TRANSLATION_LOCAL_LLM_BASE_URL`,
`EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS`, `TRANSLATION_CT2_MODEL_DIR`, or
`TRANSLATION_GPU_MODEL_PROVENANCE_EVIDENCE` value was present, so no passing
non-mock live-smoke or production model-provenance artifact was generated from
that audit.

The BHS artifact validator now rejects `local_openai_compat` live-smoke
artifacts that use `edc-local-smoke`, omit runtime evidence, mark the runtime as
mocked, or lack GPU readiness.

## API, MCP, And Client Surfaces

REST endpoints:

- `POST /api/v1/translation/live-smoke`
- `GET /api/v1/translation/local-model-ranking`
- `GET /api/v1/translation/env-discovery`
- `GET /api/v1/translation/bhs/evidence-status`

MCP-style tools:

- `translation_live_smoke`
- `translation_rank_local_models`
- `translation_discover_env`
- `translation_bhs_evidence_status`

Python client helpers:

- `TranslationClient.live_smoke(...)`
- `TranslationClient.rank_local_models(...)`
- `TranslationClient.discover_env(...)`
- `TranslationClient.bhs_evidence_status()`

## BHS Interpretation

A passing live provider smoke can support the Product E2E lane for configured
providers. Production/live remains blocked until all required artifact
variables resolve to valid files, directories, URLs, and kubeconfig evidence.
The checker reports readiness for review; it does not assign or increase a
numeric BHS score.
