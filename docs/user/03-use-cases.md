# Use cases — EDC Translation 1.2.0

Each use case includes: who it is for, problem statement, recommended
configuration, step-by-step workflow, success criteria, and pitfalls.

**Convention:** examples use `deterministic_ci` for credential-free smoke.
Replace with a real provider for linguistic quality.

---

## UC-1 — Contract smoke testing (integration CI)

| Field | Detail |
|-------|--------|
| **User** | Pipeline / OCR integrator |
| **Problem** | Prove DocumentBundles from upstream validate and produce TranslationBundles |
| **Providers** | `deterministic_ci` only in CI |
| **Auth** | disabled or static test token |
| **Stores** | local / in-memory |

### Workflow

1. Install `.[dev]`.  
2. Commit a golden DocumentBundle fixture (or use the shipped fixture).  
3. In CI:

```bash
edc-translation translate path/to/document-bundle.json \
  --target fr --provider deterministic_ci --out out/tb.json
python -c "from edc_translation.contracts import validate_payload; \
  import json; validate_payload(json.load(open('out/tb.json')), 'translation-bundle-v1')"
```

4. Optionally run `python scripts/smoke_pipeline.py`.

### Success

- Exit code 0; schema valid; span ids stable across runs for deterministic provider.  
- No network calls; no secrets in logs.

### Pitfalls

- Do not use CI green as production quality certification.  
- Keep fixtures free of customer PII.

---

## UC-2 — Local application API (product feature development)

| Field | Detail |
|-------|--------|
| **User** | Application developer |
| **Problem** | App needs translate endpoints during feature work |
| **Providers** | `deterministic_ci` early; local LLM later |
| **Auth** | disabled locally; static/OIDC before shared environments |
| **Stores** | local |

### Workflow

1. Start API: `uvicorn edc_translation.api:app --reload --port 8080`.  
2. App calls `POST /api/v1/translation/jobs/text` or `/bundles`.  
3. Poll job status; render translated spans in UI.  
4. Switch `provider_id` to `local_openai_compat` when a local runtime exists.

### Success

- App handles 2xx, 4xx validation, 401 auth, 409 idempotency, 429 rate limit.  
- UI shows provider + quality class, not just bare text.

### Pitfalls

- Silent empty glossaries: omit vs `[]` semantics — see [02](02-concepts-and-architecture.md).  
- Browser admin cookies require correct trusted origins in non-local deploys.

---

## UC-3 — OCR-adjacent sidecar (eDiscovery / review)

| Field | Detail |
|-------|--------|
| **User** | Platform engineer next to OCR |
| **Problem** | OCR emits DocumentBundle; translation must not import OCR internals |
| **Providers** | CT2 or local LLM for offline; cloud only if policy allows |
| **Auth** | static or oidc between services |
| **Stores** | Postgres preferred for durability |

### Workflow

1. OCR produces DocumentBundle JSON (HTTP or filesystem).  
2. Sidecar `POST /api/v1/translation/jobs` with the bundle + target language.  
3. Poll `GET /jobs/{id}` then `GET /jobs/{id}/bundle`.  
4. Optional: fetch `GET /jobs/{id}/evidence`.  
5. Review UI displays side-by-side spans; reviewer records decision via review API.

Reference helper patterns: `edc_translation.sidecar_smoke`,
`scripts/sidecar_edcommander_smoke.py` (when present).

### Success

- Contract-only coupling (no OCR package imports).  
- Span-aligned translations in the review tool.  
- Failed OCR pages do not hang the translation service (failed job + clear error).

### Pitfalls

- Tight binding to OCR private modules — forbidden.  
- Submitting unvalidated OCR JSON — always validate DocumentBundle first.

---

## UC-4 — Multilingual legal / compliance review

| Field | Detail |
|-------|--------|
| **User** | Review workflow owner |
| **Problem** | Reviewers need governed translation with glossary and audit trail |
| **Providers** | Domain-appropriate CT2 or approved LLM |
| **Auth** | oidc or static with distinct principals |
| **Governance** | Glossaries + instruction sets + tenant policy |

### Workflow

1. Create glossary entries (source→target terms).  
2. Approve glossary.  
3. Attach glossary ids to tenant policy (or pass per request).  
4. Translate DocumentBundles for target languages allowed by instruction set.  
5. Reviewer (different principal from submitter) records certification when policy allows.

### Success

- `glossary_hits` reflect applied terms.  
- Certification rejected when reviewer == submitter.  
- Custody validate succeeds on completed bundles.

### Pitfalls

- Self-certification.  
- Using NC-licensed models without `allow_nc_licensed` policy and legal approval.  
- Expecting machine `certified=true` without review.

---

## UC-5 — Folder batch of text files

| Field | Detail |
|-------|--------|
| **User** | Operator / analyst |
| **Problem** | Directory of `.txt` / plain text needs translated outputs |
| **Providers** | Any configured provider |
| **Auth** | protected modes require `EDC_TRANSLATION_BATCH_ROOT` jail |
| **API** | `POST /api/v1/translation/files/batch` |

### Workflow

1. Place inputs under an allowed root.  
2. Submit batch with source dir, output dir, languages, provider.  
3. Set `write_translation_bundles` / `Bundles=true` if JSON sidecars are required.  
4. Poll batch job; stream logs via batch log endpoints.  
5. Collect outputs + manifest.

### Success

- Relative structure preserved under output root.  
- Optional TranslationBundle sidecars schema-valid.  
- Logs explain per-file failures without stopping unrelated files (per product policy).

### Pitfalls

- Paths outside batch root under auth — rejected.  
- Huge trees without workers — use durable queue.  
- Encoding mismatches — set encoding explicitly when non-UTF-8.

---

## UC-6 — Agent / MCP automation

| Field | Detail |
|-------|--------|
| **User** | Agent platform engineer |
| **Problem** | LLM agent needs a bounded translate tool |
| **Surfaces** | MCP stdio or MCP HTTP |
| **Providers** | deterministic in unit tests; local LLM in lab |

### Workflow

1. `edc-translation-mcp --list-tools` (or HTTP MCP catalog).  
2. Agent host registers tools with schemas.  
3. Agent calls translate/submit with tiny payloads.  
4. Agent polls status tool until terminal.  
5. For live models: set live smoke only for operator-approved probes.

### Success

- Tools return structured JSON; errors are tool-level, not process crashes.  
- Origin allowlist blocks unexpected browser origins on HTTP MCP.

### Pitfalls

- Unbounded agent loops generating spend on cloud LLMs.  
- Passing secrets into tool arguments that get logged.

---

## UC-7 — Local model evaluation / ranking

| Field | Detail |
|-------|--------|
| **User** | ML / model owner |
| **Problem** | Compare local OpenAI-compatible models before wiring production |
| **CLI** | `runtime-readiness`, `rank-local-models`, `live-smoke` |
| **Env** | `EDC_TRANSLATION_LOCAL_LLM_*` + optional `EDC_TRANSLATION_LIVE_SMOKE=1` |

### Workflow

1. Start Ollama / vLLM / etc. with `/v1/models` and chat completions.  
2. Point `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` at the runtime.  
3. Set model id list.  
4. Run readiness without downloading.  
5. Run ranking with tiny probes.  
6. Promote a model into normal job `provider_id` traffic only after review.

### Success

- Failures are structured (timeout, mock rejection, not configured).  
- Ranking does not print secrets.  
- `/readyz` reflects real local provider readiness when configured.

### Pitfalls

- Using mock URLs containing `mock` when fail-closed policy rejects them.  
- Docker containers calling `127.0.0.1` for host Ollama — use host gateway /
  proxy patterns documented in compose notes.

---

## UC-8 — Durable multi-worker farm (lab or staging)

| Field | Detail |
|-------|--------|
| **User** | Platform / SRE |
| **Problem** | Many concurrent jobs, durability across restarts |
| **Backend** | Postgres job + queue; optional Kafka |
| **Scale** | Multiple workers; optional KEDA |

### Workflow

1. Provision Postgres; set DSN + job/queue backends.  
2. Deploy API + N workers (Compose farm or Helm).  
3. Submit load via batch or paced job API.  
4. Observe queue depth, lease heartbeats, DLQ if Kafka poison path enabled.  
5. Capture logs and job failure rates for soak report.

### Success

- Jobs survive API restart.  
- Workers reclaim leases; no permanent stuck “running” without reaper.  
- Rate limits do not block **queue drain** (limits apply to HTTP submit).

### Pitfalls

- Calling multi-host Docker “multi-DGX validated”.  
- Missing farm DSN while expecting multi-host coordination.

---

## UC-9 — Staging / production live testing

| Field | Detail |
|-------|--------|
| **User** | Operator preparing go-live testing |
| **Problem** | Exercise real auth + durable store + real model under controlled load |
| **Guide** | [setup/13-staging-production-test-deploy](../setup/13-staging-production-test-deploy.md) |

### Workflow

1. Deploy chart/compose with non-disabled auth.  
2. Wire Postgres + workers.  
3. Point provider at approved staging model.  
4. Run health, deterministic job, real-provider job, then paced soak.  
5. Record SHAs, digests, failure rates — do not invent BHS packages.

### Success

- Staging checklist complete with runtime evidence paths.  
- `claimable_100` still false until formal packages + manual score.

---

## UC-10 — Air-gapped / offline translation

| Field | Detail |
|-------|--------|
| **User** | Air-gapped environment operator |
| **Problem** | No egress to cloud LLMs |
| **Providers** | CT2 + local model cache only |
| **Auth** | static or offline-capable OIDC lab |

### Workflow

1. Pre-stage model directories on approved media.  
2. Install `.[ct2]` and set model dir env vars.  
3. `verify-model-bundle` / model status APIs.  
4. Run translate against offline engines.  
5. Disable live smoke env entirely.

### Success

- No outbound network required for translate path.  
- NC licenses explicitly approved if used.

---

## UC-11 — Glossary-driven brand / terminology control

| Field | Detail |
|-------|--------|
| **User** | Localization lead |
| **Problem** | Product names and legal terms must not free-translate |
| **Tools** | glossaries CLI/API + tenant policy defaults |

### Workflow

1. Upsert glossary with required term map.  
2. Approve glossary.  
3. Set policy `glossary_ids` for the tenant.  
4. Omit `glossary_ids` on client requests so policy defaults apply.  
5. Audit `glossary_hits` on outputs.

### Success

- Hits present when source contains terms.  
- Explicit `glossary_ids: []` correctly disables for special jobs.

---

## UC-12 — Multi-target language rollout

| Field | Detail |
|-------|--------|
| **User** | Product expansion team |
| **Problem** | Same DocumentBundle → many targets (es, fr, de, …) |
| **Pattern** | One job per target language (or batch fan-out) |

### Workflow

1. Confirm instruction set allows each target.  
2. For each target, submit job with same document_id lineage.  
3. Store TranslationBundles keyed by `(document_id, target_language)`.  
4. UI language switcher loads the matching bundle.

### Success

- Constraint violations fail closed with clear 4xx.  
- Parallel workers process targets without share-state corruption.

---

## Choosing a use case quickly

| Situation | Start with |
|-----------|------------|
| “Does our OCR JSON work?” | UC-1 |
| “Ship a feature that calls translate” | UC-2 |
| “OCR box next to translation box” | UC-3 |
| “Reviewers need controlled FR/ES” | UC-4 |
| “Folder of transcripts” | UC-5 |
| “Agent tools” | UC-6 |
| “Which local model is usable?” | UC-7 |
| “Many jobs, durable” | UC-8 |
| “Break staging for real” | UC-9 |
| “No internet” | UC-10 |

---

## Next

- [04 — Configuration](04-configuration-reference.md)  
- [05 — Cookbook](05-api-cli-mcp-cookbook.md)  
- [06 — Batch and scale](06-batch-and-scale.md)  
