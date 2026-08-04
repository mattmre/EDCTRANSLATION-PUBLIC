# Getting started — EDC Translation 1.2.0

This guide takes you from a clean clone to a **working translation** on the
CLI and HTTP API using only the **deterministic** provider (no model download,
no API keys).

**Time:** about 10–20 minutes.  
**OS:** Linux, macOS, or Windows (PowerShell).  
**Python:** 3.11–3.14.

---

## 1. Prerequisites

| Requirement | Notes |
|-------------|--------|
| Python 3.11+ | `python3.11 --version` or `py -3.11 --version` |
| pip | Ships with modern Python |
| git | Clone the repository |
| Optional Docker | Local stack with API, MCP, Postgres, Redpanda |
| Optional GPU / Ollama | Later — not needed for this guide |

---

## 2. Clone and virtualenv

### Linux / macOS

```bash
git clone https://github.com/mattmre/EDCTRANSLATION-PUBLIC.git
# or your internal clone of EDC_TRANSLATION
cd EDCTRANSLATION-PUBLIC   # or EDC_TRANSLATION

python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### Windows PowerShell

```powershell
git clone https://github.com/mattmre/EDCTRANSLATION-PUBLIC.git
cd EDCTRANSLATION-PUBLIC

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

### Optional extras (install when needed)

| Extra | Install | When |
|-------|---------|------|
| CT2 models | `pip install -e ".[ct2]"` | Local OPUS/NLLB/MADLAD-style engines |
| Postgres | `pip install -e ".[postgres]"` | Durable jobs / farm |
| Kafka | `pip install -e ".[kafka]"` | Kafka/Redpanda queue |
| All of the above | `pip install -e ".[ct2,postgres,kafka,dev]"` | Full lab |

---

## 3. Confirm the CLI and engines

```bash
edc-translation list-engines
# equivalent:
python -m edc_translation.cli list-engines
```

You should see at least:

- `deterministic_ci` — fixed, credential-free output for tests and docs  
- `passthrough` — returns source text (useful for same-language paths)  

Other engines (CT2, local OpenAI-compatible, OpenRouter, Gemini) may appear
with `"configured": false` until you set their env vars.

Routing diagnostics (optional):

```bash
edc-translation list-engines --include-routing-diagnostics --source en --target fr
```

Hardware profile recommendation (optional):

```bash
edc-translation recommend-profile
edc-translation list-profiles
```

---

## 4. Translate raw text (CLI)

```bash
edc-translation submit-text "Hello world." \
  --source en \
  --target fr \
  --provider deterministic_ci
```

**What you get:** JSON job status with:

- `status` typically `succeeded` on the local synchronous path  
- `job_id` for later `job-status` / `get-bundle`  
- metadata describing tenant, instruction set, and provider  

This path **normalizes raw text into a DocumentBundle** internally, then runs
the same service layer as the HTTP API.

---

## 5. Translate a DocumentBundle fixture (CLI)

```bash
edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr \
  --provider deterministic_ci
```

Write the bundle to a file:

```bash
edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr \
  --provider deterministic_ci \
  --out /tmp/translation-bundle.json
```

**Inspect the result:**

- `schema_version` is `translation-bundle-v1`  
- `translated_spans` preserve `span_id` / source linkage  
- `engine_provider` and quality fields are present  
- `certified` remains **false** unless a review workflow certifies later  

Validate with the product helper (from Python):

```python
from pathlib import Path
import json
from edc_translation.contracts import validate_payload

bundle = json.loads(Path("/tmp/translation-bundle.json").read_text())
validate_payload(bundle, "translation-bundle-v1")
print("valid")
```

---

## 6. Async job submit (CLI)

```bash
edc-translation submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr \
  --provider deterministic_ci

# then, with the printed job_id:
edc-translation job-status <job_id>
edc-translation get-bundle <job_id>
```

On the **default local** job store, submit often completes in-process. With
**Postgres + workers**, jobs stay queued until a worker drains them — see
[06 — Batch and scale](06-batch-and-scale.md).

---

## 7. Run the HTTP API

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
```

| URL | Purpose |
|-----|---------|
| http://127.0.0.1:8080/healthz | Liveness |
| http://127.0.0.1:8080/readyz | Readiness (provider/runtime aware) |
| http://127.0.0.1:8080/docs | Interactive OpenAPI |
| http://127.0.0.1:8080/admin | Local admin UI (auth mode dependent) |

### Health check

```bash
curl -fsS http://127.0.0.1:8080/healthz
curl -fsS http://127.0.0.1:8080/readyz
```

### Sync translate a DocumentBundle

```bash
curl -fsS -X POST http://127.0.0.1:8080/api/v1/translation/bundles \
  -H 'Content-Type: application/json' \
  -d @- <<'EOF'
{
  "document_bundle": {
    "schema_version": "document-bundle-v1",
    "document_id": "doc-local-001",
    "source_file_name": "note.txt",
    "source_file_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "source_ocr_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "pages": [{"page_number": 1, "text": "Hello world.", "span_ids": ["s1"]}],
    "spans": [{
      "span_id": "s1",
      "page_number": 1,
      "text": "Hello world.",
      "bbox": [0, 0, 100, 20],
      "bboxes": [[0, 0, 100, 20]],
      "language": "en",
      "confidence": 0.99
    }],
    "language_metadata": {
      "primary_language": "en",
      "detected_languages": ["en"],
      "source": "manual"
    },
    "ocr_engine_metadata": {
      "engine_id": "manual",
      "engine_version": "1"
    },
    "custody_chain_head": "custody-local-001",
    "artifact_manifest": {"artifacts": []}
  },
  "target_language": "fr",
  "provider_id": "deterministic_ci"
}
EOF
```

### Async text job

```bash
curl -fsS -X POST http://127.0.0.1:8080/api/v1/translation/jobs/text \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Hello enterprise sidecar.",
    "source_language": "en",
    "target_language": "es",
    "provider_id": "deterministic_ci"
  }'
```

Poll:

```bash
curl -fsS http://127.0.0.1:8080/api/v1/translation/jobs/<job_id>
curl -fsS http://127.0.0.1:8080/api/v1/translation/jobs/<job_id>/bundle
```

Default local auth is often **disabled** for laptop smoke. Staging and
production **must** enable `static`, `standalone_jwt`, or `oidc` — see
[04 — Configuration](04-configuration-reference.md).

---

## 8. Product smoke script

From the repo root (with venv active):

```bash
python scripts/smoke_pipeline.py
# or
bash scripts/smoke.sh
```

Expect `SMOKE_PIPELINE PASS`. This proves the **deterministic product path**,
not live model quality.

---

## 9. Docker Compose local stack (optional)

```bash
docker compose -f docker-compose.local.yml up --build
```

Typical host ports (see compose file for the tip of your checkout):

| Service | Port (host) |
|---------|-------------|
| API | 18080 |
| MCP HTTP | 18081 |
| Lab LLM / proxy (if present) | 18082 |
| Postgres | 15436 (varies by compose revision) |
| Redpanda / Kafka | 19092 |

```bash
curl -fsS http://127.0.0.1:18080/healthz
curl -fsS http://127.0.0.1:18080/readyz
```

---

## 10. Success criteria for “I’m started”

- [ ] `edc-translation list-engines` exits 0  
- [ ] CLI `submit-text` or `translate` returns a schema-valid result  
- [ ] API `/healthz` is 200  
- [ ] Optional: `scripts/smoke_pipeline.py` PASS  

You are ready for [use cases](03-use-cases.md) and the [cookbook](05-api-cli-mcp-cookbook.md).

---

## 11. Common first-hour mistakes

| Mistake | Fix |
|---------|-----|
| Using system Python without venv | Always create `.venv` and install editable |
| Expecting French quality from `deterministic_ci` | That provider is for **wiring**, not linguistic quality |
| Calling live OpenAI/Gemini without opt-in | Set `EDC_TRANSLATION_LIVE_SMOKE=1` and keys only for tiny smoke |
| Submitting bulk over HTTP without workers | Use batch + Postgres queue + workers ([06](06-batch-and-scale.md)) |
| Claiming production readiness from local smoke | Keep lanes honest; use staging checklist for live testing |

---

## Next

- [02 — Concepts](02-concepts-and-architecture.md)  
- [03 — Use cases](03-use-cases.md)  
- [05 — Cookbook](05-api-cli-mcp-cookbook.md)  
