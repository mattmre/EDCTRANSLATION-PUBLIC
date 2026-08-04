# Concepts and architecture — EDC Translation 1.2.0

This page explains the mental model you need before integrating. It is not a
full ADR set; for deployment topology detail see
[07 — Deployment profiles](07-deployment-profiles.md) and
[`docs/architecture/`](../architecture/) when present in your checkout.

---

## 1. The contract seam

```text
  Upstream (OCR / CMS / agent / human)
            │
            ▼
   DocumentBundle v1  ──►  EDC Translation  ──►  TranslationBundle v1
            │                      │
            │                      ├── routing / policy / glossary
            │                      ├── provider engines
            │                      └── jobs / evidence / review
            ▼
   Downstream (review UI, CMS, eDiscovery, agent)
```

| Contract | Role |
|----------|------|
| **DocumentBundle v1** | Input: pages, spans, language metadata, custody head, artifact hashes |
| **TranslationBundle v1** | Output: translated spans, engine/provider provenance, quality, glossary hits, custody |

**JSON Schema dialect:** Draft 7.  
**On disk:** `schemas/` and packaged `edc_translation/schemas/`.  
**Runtime validation:** `edc_translation.contracts.validate_payload`.

### Why contracts matter

- **OCR systems own layout.** This service does not parse PDFs or images.  
- **Span identity is preserved.** Downstream systems can map translated text back
  to source regions (`span_id`, page, bbox).  
- **Provenance is first-class.** Engine id, quality class, and custody fields
  travel with the result for audit and review.  
- **Certification is separate.** Machine emission keeps `certified: false` until
  an authorized review workflow certifies a result.

---

## 2. DocumentBundle essentials

A valid DocumentBundle includes (simplified):

| Field | Meaning |
|-------|---------|
| `schema_version` | Must be `document-bundle-v1` |
| `document_id` | Stable id for the document unit |
| `source_file_sha256` / `source_ocr_sha256` | Integrity anchors |
| `pages[]` | Page-level text and span id lists |
| `spans[]` | Atomic units of text with geometry and language |
| `language_metadata` | Primary / detected languages |
| `ocr_engine_metadata` | Upstream engine identity |
| `custody_chain_head` | Custody pointer from upstream |
| `artifact_manifest` | Artifact list for evidence linkage |

**Minimal conceptual span:**

```json
{
  "span_id": "p1-s1",
  "page_number": 1,
  "text": "Hello world.",
  "bbox": [10.0, 20.0, 150.0, 40.0],
  "bboxes": [[10.0, 20.0, 150.0, 40.0]],
  "language": "en",
  "confidence": 0.99
}
```

**Raw text convenience:** CLI `submit-text` and API `/jobs/text` wrap plain text
into a DocumentBundle so you can integrate without building full OCR output
first. Production eDiscovery flows almost always prefer real DocumentBundles
from OCR.

Fixture path in this repo:

`tests/fixtures/edc_contracts/document-bundle-v1.valid.json`

---

## 3. TranslationBundle essentials

A TranslationBundle adds:

| Field | Meaning |
|-------|---------|
| `translated_spans` | Target text + linkage to source spans |
| `engine_provider` | Provider identity payload |
| `model_provenance` | Model / runtime metadata when applicable |
| `quality_scores` | Aggregate quality class / scores |
| `glossary_hits` | Which glossary terms matched |
| `model_approval_refs` | Instruction set / approval references |
| `certified` | Review certification flag (default false) |
| `source_bundle_sha256` | Hash of the source DocumentBundle |

Consumers should:

1. Validate schema.  
2. Join on `span_id`.  
3. Surface provider + quality to humans when the result is used for decisions.  
4. Never assume `certified=true` without a review decision.

---

## 4. Tenants, policy, glossaries, instruction sets

### Tenant

Jobs run in a **tenant** context (default often `standalone` for local auth-disabled).
Tenant id is used for policy lookup, glossary isolation, and model lifecycle.

### Tenant policy

Policy can set:

- default provider  
- approved instruction sets  
- default **glossary_ids**  
- allow_nc_licensed and other governance flags  

**HTTP / CLI omit semantics for glossaries:**

| Request | Behavior |
|---------|----------|
| `glossary_ids` omitted or `null` | Use **tenant policy** `glossary_ids` |
| `glossary_ids: []` | Explicitly **no** glossaries (do not fall back) |
| `glossary_ids: ["legal-fr"]` | Use those ids only |

This distinction matters for admin UIs and generated clients.

### Glossaries

Glossaries are draft-created, then **approved**. Unapproved or deleted glossaries
fail closed at resolution. Language pair of the glossary must match
source/target of the request.

### Instruction sets

Instruction sets constrain allowed engines and target languages and supply
templates / safety constraints. Tenants must have at least one approved
instruction set for translation to proceed.

---

## 5. Jobs, stores, and queues

| Concept | Local default | Production-like |
|---------|---------------|-----------------|
| Job store | In-memory or file JSON | Postgres |
| Work queue | In-process | Postgres and/or Kafka |
| Worker | Optional | Required for bulk async |
| Evidence / audit | In-memory or file | Durable backends |

**Lifecycle (async):**

```text
submit → queued → running → succeeded | failed
                ↘ (optional) resume / correct / priority
```

**Sync bundle API** (`POST /api/v1/translation/bundles`) runs translate in the
API process path (still subject to auth, rate limits, and governance).

**Idempotency:** Clients may send idempotency keys; conflicts return **HTTP 409**
when the same key is reused with an incompatible payload.

---

## 6. Providers and routing

### Engine families (conceptual)

| Family | Examples | Typical use |
|--------|----------|-------------|
| Deterministic / test | `deterministic_ci` | CI, docs, contract smoke |
| Passthrough | `passthrough` | Identity / same-language |
| Local OpenAI-compatible | `local_openai_compat` | Ollama, vLLM, etc. |
| CT2 | OPUS / NLLB / MADLAD adapters | Offline MT |
| Cloud LLM | OpenRouter, Gemini | Optional live |

### Routing policy

Routing considers:

- source/target language pair  
- tenant allow_nc and engine family constraints  
- instruction set constraints  
- explicit `provider_id` vs `tenant_default` / auto routes  

`list-engines --include-routing-diagnostics` and the HTTP routing diagnostics
endpoint help explain selections without guessing.

### Quality honesty

| Provider class | Proves | Does not prove |
|----------------|--------|----------------|
| `deterministic_ci` | Contract wiring | Linguistic quality |
| Local 7B instruct | Runtime path + latency | Enterprise certification |
| CT2 domain model | Offline MT path | Legal/regulatory approval alone |
| Cloud LLM | API path with keys | Retention/residency compliance |

---

## 7. Auth modes

| Mode | Use | Notes |
|------|-----|-------|
| `disabled` | Laptop only | Never for shared staging/prod |
| `static` | Early staging / service tokens | Hashed tokens, tenant binding |
| `standalone_jwt` | Lab JWT without IdP | Shared secret / local issuer |
| `oidc` | Production-like | JWKS validation |

Auth principal subject is used for submitter attribution and certification
independence rules (reviewer ≠ submitter).

---

## 8. Rate limits and bulk

Process-local limiters protect API/MCP/auth floods. Defaults are intentionally
conservative (for example submit rate on the order of tens per minute window —
exact knobs are env/Helm `rateLimits`).

**Bulk design:**

```text
  100,000 documents
        │
        ▼
  batch filesystem OR many jobs into Postgres/Kafka queue
        │
        ▼
  N workers (scale out) + optional KEDA
```

Do **not** firehose 100k HTTP submits against default rate limits. See
[06 — Batch and scale](06-batch-and-scale.md).

---

## 9. Evidence, custody, review

| Capability | Purpose |
|------------|---------|
| Evidence bundle | Job-level evidence retrieval for audits |
| Custody validate | Check TranslationBundle custody fields |
| Review decision | Record review / certification decisions |
| Model lifecycle | Validate / approve / rollback model bundles |

Machine translation **does not** self-certify quality. Certification is a
separate, attributable act.

---

## 10. MCP and agents

MCP tools wrap the same service layer as CLI/API:

- list tools / schemas  
- submit text or bundles  
- poll jobs  

HTTP MCP applies Origin allowlists (`EDC_MCP_ALLOWED_ORIGINS`). Prefer
health → submit → poll patterns and tiny live smokes when using real models.

---

## 11. What is intentionally out of scope

| Out of scope here | Owned by |
|-------------------|----------|
| PDF/image OCR, layout | Upstream OCR (e.g. EDC OCR) |
| Corporate IdP registration | Customer identity team |
| Multi-DGX cluster ops | Platform / HPC team |
| Inventing production BHS packages | Forbidden — operator only |
| Shipping model weights | Operator model cache / license |

---

## Next

- [03 — Use cases](03-use-cases.md)  
- [04 — Configuration](04-configuration-reference.md)  
- [05 — Cookbook](05-api-cli-mcp-cookbook.md)  
