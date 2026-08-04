# Configuration reference — EDC Translation 1.2.0

Configuration is primarily **environment variables**, with Helm `values` mapping
into the same names. This page is a **user-facing map**. Exact defaults can
vary slightly by chart revision — always confirm with `helm template` and
`/readyz` on your build.

> **Security:** Never commit real secrets. Use platform secret stores for
> staging/production. Examples below use placeholders.

---

## 1. Deployment class

| Variable | Default | Purpose |
|----------|---------|---------|
| `EDC_DEPLOYMENT_ENV` | `local` | `local` / `dev` / `test` vs non-local policy |

Non-local environments **fail closed** on unsafe combinations (for example
disabled auth, local-only governance backends on durable planes). Prefer
`staging` / `production`-like values only when policy and secrets are real.

---

## 2. Authentication

| Variable | Values | Notes |
|----------|--------|-------|
| `EDC_AUTH_MODE` | `disabled` \| `static` \| `standalone_jwt` \| `oidc` | Core switch |
| `EDC_STATIC_API_TOKEN_HASH` | PBKDF2 hash | Static bearer mode |
| `EDC_STATIC_API_TOKEN_TENANT` | tenant id | Bound tenant |
| `EDC_STATIC_API_TOKEN_SCOPES` | scopes | Optional scope list |
| JWT secret / issuer / audience | mode-specific | `standalone_jwt` |
| JWKS URL or inline JWKS | OIDC | `oidc` mode |
| Browser trusted origins | browser sessions | Admin UI CSRF/cookie path |

### Mode selection guide

| Environment | Recommended mode |
|-------------|------------------|
| Solo laptop | `disabled` |
| Shared lab | `static` or `standalone_jwt` |
| Staging | `oidc` (lab JWKS) or `static` with rotation |
| Production | `oidc` with corporate JWKS (operator IdP work) |

**Corporate IdP tenant registration** is outside product config — identity team
work, not a single env var flip.

---

## 3. Job, queue, and governance backends

| Variable | Typical values | Purpose |
|----------|----------------|---------|
| `EDC_TRANSLATION_JOB_BACKEND` | `local` \| `postgres` | Job ledger |
| `EDC_TRANSLATION_QUEUE_BACKEND` | `local` \| `postgres` \| `kafka` | Work queue |
| `EDC_TRANSLATION_GOVERNANCE_BACKEND` | `local` \| `postgres` | Policy / glossary store |
| `EDC_TRANSLATION_AUTH_STORE_BACKEND` | `json` \| `postgres` | Token/audit |
| `EDC_TRANSLATION_MODEL_REGISTRY_BACKEND` | local \| postgres | Model statuses |
| `EDC_TRANSLATION_POSTGRES_DSN` | DSN | Durable Postgres |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | DSN | Multi-host farm queue |
| `EDC_TRANSLATION_JOB_STORE_DIR` | path | File job store |

### Recommended combinations

| Profile | Job | Queue | Governance | Notes |
|---------|-----|-------|------------|-------|
| Laptop solo | local | local | local | Zero infra |
| Compose lab | postgres | postgres | local/postgres | Durable jobs |
| Kafka fan-out | postgres | kafka | postgres | Workers + Redpanda/Kafka |
| Staging | postgres | postgres(+kafka) | postgres | Fail closed |

---

## 4. Kafka / Redpanda (optional)

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS` | Brokers |
| `EDC_TRANSLATION_KAFKA_TOPIC` | Work topic |
| `EDC_TRANSLATION_KAFKA_CONSUMER_GROUP` | Worker group |
| DLQ-related product settings | Poison → DLQ lab path |

Use Kafka when multiple worker pools need fan-out. Local Redpanda in compose is
a **lab** stand-in for Strimzi/Kafka in clusters.

---

## 5. Batch filesystem jail

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_BATCH_ROOT` | Allowed root for batch source/output under protected auth |
| Batch write flags | Per-request: write text, write TranslationBundle sidecars, write manifest |

Without a jail, protected auth modes reject free-form host paths.

---

## 6. Rate limits and body size

Env knobs (names may include submit / MCP / auth / session families) and Helm
`rateLimits` control:

- HTTP submit flood  
- MCP tool attempt / execution  
- Auth attempt and session login  

| Goal | Approach |
|------|----------|
| Local soak of many docs | Raise limits **or** use queue/batch (preferred) |
| Public edge | Keep tight limits; put bulk behind trusted gateway |
| 100k docs | Workers + queue, not raw HTTP |

Exact default numbers are code/chart defined; treat them as **tunable**, not
sacred.

Also:

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_MAX_BODY_BYTES` | Request body cap |
| `EDC_TRANSLATION_BODY_READ_TIMEOUT_SECONDS` | Slowloris-style protection |
| Max JSON depth | Nested payload protection |

---

## 7. Providers — local OpenAI-compatible

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` | e.g. `http://127.0.0.1:11434/v1` |
| `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` | Comma-separated model ids |
| `EDC_TRANSLATION_LOCAL_LLM_API_KEY` | Optional key if runtime requires it |
| Timeout seconds | Optional |

Runtime should expose:

- `GET /v1/models`  
- `POST /v1/chat/completions`  

Fail-closed behaviors may reject:

- URLs that look like mock doubles  
- Unreachable hosts  
- Models not on allowlists  

Docker-to-host networking often needs `host.docker.internal` or a host-side
TCP proxy if the runtime binds only to loopback.

---

## 8. Providers — CT2

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR` | OPUS CT2 tree |
| `EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR` | NLLB CT2 tree |
| `EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR` | MADLAD CT2 tree |
| `EDC_TRANSLATION_CT2_DEVICE` | `cpu` or `cuda` |
| `EDC_TRANSLATION_CT2_COMPUTE_TYPE` | Optional compute type |
| `EDC_TRANSLATION_MAX_LOADED_MODELS` | Memory pressure control |

Install extra: `pip install -e ".[ct2]"`.  
Validate directories with `edc-translation verify-model-bundle` / model-status APIs.

**NC-licensed models** require explicit allow flags on tenant/request after legal
review.

---

## 9. Providers — optional cloud live smoke

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_LIVE_SMOKE` | Must be `1` to allow live smoke |
| `OPENROUTER_API_KEY` | OpenRouter |
| `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` | Model list |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` | Gemini |
| `EDC_TRANSLATION_GOOGLE_MODEL_ID` | Gemini model |

Rules:

1. No live call without `EDC_TRANSLATION_LIVE_SMOKE=1`.  
2. Use **tiny** inputs and low token caps.  
3. Keys never in git, PRs, or docs.  
4. Live smoke ≠ production quality certification.  

Full detail: [live-provider-setup](../live-provider-setup.md).

---

## 10. Segment fan-out (advanced)

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_SEGMENT_FANOUT` | `true` to split spans into work items |
| `EDC_TRANSLATION_SPANS_PER_SEGMENT` | Chunk size |

Use only when you understand reassembly and worker topology.

---

## 11. Env discovery (admin)

| Variable | Purpose |
|----------|---------|
| `EDC_TRANSLATION_ENV_DISCOVERY_ROOTS` | Allowlisted roots for **name-only** env file discovery |

Discovery returns **names**, not values. Still confine roots carefully.

---

## 12. Helm values map (conceptual)

| Chart area | Maps to |
|------------|---------|
| `auth.mode` | `EDC_AUTH_MODE` |
| `worker.enabled` / replicas | worker Deployment |
| `keda.enabled` | autoscaling ownership of replicas |
| Postgres secret refs | DSN injection |
| `rateLimits` | submit/MCP/auth/session limits |
| Image tag | release identity **1.2.0** when cut |

Always `helm lint` + `helm template` before apply. Templates are not production
runtime proof.

---

## 13. Compose profiles (conceptual)

| File | Intent |
|------|--------|
| `docker-compose.local.yml` | API + MCP + lab dependencies |
| `docker-compose.prod.yml` | Staging-shaped durable layout (still not claimable_100) |
| `docker-compose.single-machine.yml` | Single-host denser layout when present |

Read the compose file for **actual host ports** on your tip.

---

## 14. Configuration checklist by goal

### A. First laptop smoke

```bash
# mostly defaults
EDC_AUTH_MODE=disabled   # or unset
# no postgres, no live smoke
```

### B. Local API + real local model

```bash
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=qwen2.5:7b-instruct
# optional tiny smoke:
# export EDC_TRANSLATION_LIVE_SMOKE=1
```

### C. Durable workers

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_QUEUE_BACKEND=postgres
export EDC_TRANSLATION_POSTGRES_DSN='postgresql://USER:PASS@HOST:5432/DB'
# start API + workers with same DSN
```

### D. Staging-like auth

```bash
export EDC_DEPLOYMENT_ENV=staging
export EDC_AUTH_MODE=oidc
# + JWKS configuration
# + secrets via Secret objects
```

---

## 15. Where to see effective config

- CLI: `edc-translation runtime-readiness`  
- HTTP: `/readyz`, readiness diagnostics endpoints  
- Worker: print-config / health endpoints when enabled  
- Admin UI: env **name** discovery only  

Never paste full env dumps with secrets into tickets.

---

## Next

- [05 — Cookbook](05-api-cli-mcp-cookbook.md)  
- [07 — Deployment profiles](07-deployment-profiles.md)  
- [setup/13 staging deploy](../setup/13-staging-production-test-deploy.md)  
