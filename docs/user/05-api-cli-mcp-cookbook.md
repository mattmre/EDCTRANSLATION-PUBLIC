# API, CLI, client, and MCP cookbook — EDC Translation 1.2.0

Copy-paste recipes for common integrations. Assume a running API on
`http://127.0.0.1:8080` with auth disabled unless noted.

OpenAPI: [`docs/api/openapi.json`](../api/openapi.json) · interactive
`http://127.0.0.1:8080/docs`.

---

## 1. CLI recipes

### 1.1 List engines

```bash
edc-translation list-engines
edc-translation list-engines --include-routing-diagnostics --source en --target de
```

### 1.2 Translate fixture to stdout / file

```bash
edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci \
  --out /tmp/tb.json
```

### 1.3 Submit text job

```bash
edc-translation submit-text "Bonjour le monde" \
  --source fr --target en --provider deterministic_ci
```

### 1.4 Submit bundle job + poll

```bash
edc-translation submit-bundle bundle.json --target es --provider deterministic_ci
edc-translation job-status "$JOB_ID"
edc-translation get-bundle "$JOB_ID"
edc-translation evidence-bundle "$JOB_ID"
```

### 1.5 Score a pair

```bash
edc-translation score-pair \
  --source-text "Hello" \
  --translated-text "Bonjour" \
  --source-language en \
  --target-language fr
```

### 1.6 Glossaries and tenant policy

```bash
# list
edc-translation glossaries list

# upsert draft (then approve via API or dedicated command surface)
edc-translation glossaries upsert --file glossary.json

edc-translation tenant-policy get standalone
# update via CLI/API depending on tip commands — prefer API for complex JSON
```

### 1.7 Live smoke (opt-in)

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=qwen2.5:7b-instruct
edc-translation live-smoke
edc-translation runtime-readiness
edc-translation rank-local-models
```

### 1.8 Model lifecycle

```bash
edc-translation verify-model-bundle /models/my-ct2-model
edc-translation model-status
# model-transition / model-rollback require actor + versions — see --help
```

### 1.9 Honesty / BHS (operators)

```bash
edc-translation bhs-check
edc-translation bhs-run --out /tmp/bhs-manifest.json
# non-zero while non-claimable is honest, not a harness crash
```

---

## 2. HTTP recipes

### 2.1 Health

```bash
curl -fsS "$BASE/healthz"
curl -fsS "$BASE/readyz"
curl -fsS "$BASE/health"
```

### 2.2 List engines / languages

```bash
curl -fsS "$BASE/api/v1/translation/engines"
curl -fsS "$BASE/api/v1/translation/languages"
```

### 2.3 Sync bundle translate

```bash
curl -fsS -X POST "$BASE/api/v1/translation/bundles" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d @request-bundle.json
```

`request-bundle.json` shape:

```json
{
  "document_bundle": { "...": "DocumentBundle v1 object" },
  "target_language": "fr",
  "provider_id": "deterministic_ci",
  "glossary_ids": null,
  "instruction_set_id": null,
  "tenant_id": "standalone"
}
```

### 2.4 Async document job

```bash
curl -fsS -X POST "$BASE/api/v1/translation/jobs" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: $(uuidgen)" \
  -d @job-request.json

curl -fsS -H "Authorization: Bearer $TOKEN" \
  "$BASE/api/v1/translation/jobs/$JOB_ID"

curl -fsS -H "Authorization: Bearer $TOKEN" \
  "$BASE/api/v1/translation/jobs/$JOB_ID/bundle"
```

### 2.5 Async text job

```bash
curl -fsS -X POST "$BASE/api/v1/translation/jobs/text" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Hello world.",
    "source_language": "en",
    "target_language": "fr",
    "provider_id": "deterministic_ci"
  }'
```

### 2.6 Batch files

```bash
curl -fsS -X POST "$BASE/api/v1/translation/files/batch" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "source_dir": "/data/batch/in",
    "output_dir": "/data/batch/out",
    "source_language": "en",
    "target_language": "fr",
    "provider_id": "deterministic_ci",
    "write_translation_bundles": true,
    "write_manifest": true
  }'
```

Poll:

```bash
curl -fsS "$BASE/api/v1/translation/files/batch/$BATCH_ID"
curl -fsS "$BASE/api/v1/translation/files/batch/$BATCH_ID/logs"
curl -fsS "$BASE/api/v1/translation/files/batch/$BATCH_ID/outputs"
```

### 2.7 Tenant policy and glossaries

```bash
curl -fsS "$BASE/api/v1/translation/tenant-policy/standalone"

curl -fsS -X PUT "$BASE/api/v1/translation/tenant-policy/standalone" \
  -H "Content-Type: application/json" \
  -d '{"glossary_ids": ["legal-fr"]}'

curl -fsS -X POST "$BASE/api/v1/translation/glossaries" \
  -H "Content-Type: application/json" \
  -d @glossary-create.json

curl -fsS -X POST "$BASE/api/v1/translation/glossaries/legal-fr/approve" \
  -H "Content-Type: application/json" \
  -d '{"approved": true}'
```

### 2.8 Job operations

```bash
# priority / resume / correct / hang assessment / consumption
curl -fsS -X POST "$BASE/api/v1/translation/jobs/$JOB_ID/priority" -d '{"priority": 10}'
curl -fsS -X POST "$BASE/api/v1/translation/jobs/$JOB_ID/resume"
curl -fsS "$BASE/api/v1/translation/jobs/$JOB_ID/evidence"
```

### 2.9 Auth header patterns

```bash
# static or JWT bearer
curl -H "Authorization: Bearer $TOKEN" ...

# some lab setups use API key headers — confirm OpenAPI security schemes
```

---

## 3. Python client recipes

```python
from edc_translation.client import TranslationClient

# HTTP mode against a running API
client = TranslationClient(base_url="http://127.0.0.1:8080")
# add authorization= if required by your client version

# In-process patterns may also exist — prefer HTTP for sidecars
```

Low-level service (in-process, advanced):

```python
from edc_translation.service import (
    submit_text_job,
    translate_document_bundle,
    raw_text_to_document_bundle,
)
from edc_translation.contracts import validate_payload

bundle = raw_text_to_document_bundle(
    "Hello world.",
    source_language="en",
    source_name="note.txt",
)
validate_payload(bundle, "document-bundle-v1")

tb = translate_document_bundle(
    bundle,
    target_language="fr",
    provider_id="deterministic_ci",
)
validate_payload(tb, "translation-bundle-v1")

job = submit_text_job(
    "Hello world.",
    source_language="en",
    target_language="fr",
    provider_id="deterministic_ci",
)
print(job["status"], job.get("job_id"))
```

---

## 4. MCP recipes

### 4.1 Stdio MCP

```bash
edc-translation-mcp --list-tools
# host configures command: edc-translation-mcp
```

### 4.2 HTTP MCP

```bash
export EDC_MCP_ALLOWED_ORIGINS=http://127.0.0.1:3000
edc-translation-mcp-http
# compose often maps :18081
```

Agent pattern:

1. health/ready tool or HTTP health  
2. submit_text / submit_bundle tool  
3. job_status until terminal  
4. get_bundle  

Keep tool arguments free of secrets; use env for credentials.

---

## 5. Polling pattern (recommended)

```python
import time
import httpx

def wait_job(base: str, job_id: str, token: str | None = None, timeout=120.0):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    deadline = time.time() + timeout
    with httpx.Client(base_url=base, headers=headers, timeout=30.0) as client:
        while time.time() < deadline:
            r = client.get(f"/api/v1/translation/jobs/{job_id}")
            r.raise_for_status()
            body = r.json()
            job = body.get("job", body)
            status = job.get("status")
            if status in {"succeeded", "failed", "completed"}:
                return job
            time.sleep(0.5)
    raise TimeoutError(job_id)
```

---

## 6. Error handling cheat sheet

| HTTP | Typical cause | Client action |
|------|---------------|---------------|
| 400 | Schema / governance / language constraints | Fix payload |
| 401 / 403 | Auth / scope / tenant | Fix token |
| 404 | Unknown job | Wrong id / tenant isolation |
| 409 | Idempotency conflict | Reuse response or new key |
| 413 | Body too large | Split batch / raise limit carefully |
| 429 | Rate limit | Backoff; use queue for bulk |
| 500 | Unexpected server error | Capture request id / logs; usually a bug |

CLI maps many validation failures to non-zero exit with JSON errors.

---

## 7. Sidecar health → submit → poll

```bash
# against compose API
export EDC_TRANSLATION_BASE_URL=http://127.0.0.1:18080
python scripts/sidecar_edcommander_smoke.py
```

Or use `edc_translation.sidecar_smoke.run_sidecar_smoke()` in tests.

---

## 8. OpenAPI-driven clients

```bash
# generate clients from checked-in OpenAPI (your toolchain)
# docs/api/openapi.json
```

Ensure generated models treat `glossary_ids` as **nullable** so omit ≠ empty
list.

---

## Next

- [06 — Batch and scale](06-batch-and-scale.md)  
- [03 — Use cases](03-use-cases.md)  
