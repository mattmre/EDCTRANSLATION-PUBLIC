# Use Cases

> **Canonical detailed use cases:** [docs/user/03-use-cases.md](user/03-use-cases.md)
> (twelve full scenarios with workflows, success criteria, and pitfalls).

EDC Translation is for teams that already have text or document-span output and
need a **governed translation layer**. It is not an OCR engine and not a managed
translation marketplace.

## Snapshot index

| # | Use case | Start with |
|---|----------|------------|
| 1 | Contract smoke / CI | `deterministic_ci` + fixture translate |
| 2 | Local product API | Uvicorn + jobs/text or bundles |
| 3 | OCR-adjacent sidecar | DocumentBundle POST → poll → bundle |
| 4 | Multilingual review | Glossaries + instruction sets + review API |
| 5 | Folder batch | Files batch API + batch root jail |
| 6 | Agent / MCP tools | MCP stdio or HTTP |
| 7 | Local model evaluation | runtime-readiness + rank-local-models |
| 8 | Durable multi-worker farm | Postgres + workers |
| 9 | Staging live testing | [setup/13-staging-production-test-deploy](setup/13-staging-production-test-deploy.md) |
| 10 | Air-gapped offline | CT2 only, no live smoke |
| 11 | Glossary / terminology control | Policy default glossary_ids |
| 12 | Multi-target rollout | One job per target language |

## Minimal examples

### Contract smoke

```bash
edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

### Local API text job

```bash
curl -fsS -X POST http://127.0.0.1:8080/api/v1/translation/jobs/text \
  -H 'Content-Type: application/json' \
  -d '{
    "text": "Hello world.",
    "source_language": "en",
    "target_language": "fr",
    "provider_id": "deterministic_ci"
  }'
```

### Batch intent (auth + root jail in shared environments)

```text
POST /api/v1/translation/files/batch
  source_dir, output_dir, languages, provider_id,
  write_translation_bundles, write_manifest
```

## Honesty

Deterministic providers prove **wiring**. Production quality, corporate IdP,
multi-DGX, and `claimable_100` require operator configuration and evidence.

## Next

- [user/03-use-cases.md](user/03-use-cases.md) — full narratives  
- [user/05-api-cli-mcp-cookbook.md](user/05-api-cli-mcp-cookbook.md) — recipes  
- [user/07-deployment-profiles.md](user/07-deployment-profiles.md) — profiles  
