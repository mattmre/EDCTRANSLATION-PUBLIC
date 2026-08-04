# Configuration Reference

> **Canonical detailed configuration:**
> [docs/user/04-configuration-reference.md](user/04-configuration-reference.md)

Configuration is environment-variable driven. Helm values map into the same
names. Public examples use safe local defaults — never commit real secrets.

## Core runtime

| Variable | Default | Purpose |
|---|---|---|
| `EDC_DEPLOYMENT_ENV` | `local` | Deployment class; non-local tightens policy |
| `EDC_AUTH_MODE` | `disabled` | `disabled` \| `static` \| `standalone_jwt` \| `oidc` |
| `EDC_TRANSLATION_JOB_BACKEND` | `local` | `local` or `postgres` |
| `EDC_TRANSLATION_QUEUE_BACKEND` | `local` | `local`, `postgres`, or `kafka` |
| `EDC_TRANSLATION_GOVERNANCE_BACKEND` | local | `local` or `postgres` |
| `EDC_TRANSLATION_POSTGRES_DSN` | unset | Durable Postgres |
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` | unset | Multi-host farm queue |
| `EDC_TRANSLATION_BATCH_ROOT` | unset | Batch path jail under protected auth |
| `EDC_TRANSLATION_JOB_STORE_DIR` | unset | File job store directory |

## Auth (high level)

| Mode | When |
|---|---|
| `disabled` | Solo laptop only |
| `static` | Shared lab / service tokens |
| `standalone_jwt` | Lab JWT without corporate IdP |
| `oidc` | Staging/production-like JWKS |

## Local OpenAI-compatible models

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` | Base URL (`…/v1`) |
| `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` | Comma-separated model ids |
| `EDC_TRANSLATION_LOCAL_LLM_API_KEY` | Optional |
| `EDC_TRANSLATION_LIVE_SMOKE` | Set `1` only for tiny live probes |

## CT2

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LOCAL_CT2_*_MODEL_DIR` | OPUS / NLLB / MADLAD dirs |
| `EDC_TRANSLATION_CT2_DEVICE` | `cpu` or `cuda` |
| `EDC_TRANSLATION_MAX_LOADED_MODELS` | Memory pressure |

Install: `pip install -e ".[ct2]"`.

## Optional cloud smoke

| Variable | Purpose |
|---|---|
| `OPENROUTER_API_KEY` | OpenRouter |
| `GOOGLE_API_KEY` / `GEMINI_API_KEY` | Gemini |
| `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` | OpenRouter models |
| `EDC_TRANSLATION_GOOGLE_MODEL_ID` | Gemini model |

Requires `EDC_TRANSLATION_LIVE_SMOKE=1`. See [live-provider-setup.md](live-provider-setup.md).

## Rate limits and body size

Tune via env families for submit / MCP / auth / session limits and Helm
`rateLimits`. Prefer **queue + workers** for bulk instead of raising public HTTP
limits. Details: [user/04](user/04-configuration-reference.md) and
[user/06-batch-and-scale.md](user/06-batch-and-scale.md).

## Kafka (optional)

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_KAFKA_BOOTSTRAP_SERVERS` | Brokers |
| `EDC_TRANSLATION_KAFKA_TOPIC` | Work topic |
| `EDC_TRANSLATION_KAFKA_CONSUMER_GROUP` | Consumer group |

## Profile sketches

### Laptop smoke

Defaults; `EDC_AUTH_MODE=disabled`; provider `deterministic_ci`.

### Local model

```bash
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=qwen2.5:7b-instruct
```

### Durable workers

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_QUEUE_BACKEND=postgres
export EDC_TRANSLATION_POSTGRES_DSN='postgresql://USER:PASS@HOST:5432/DB'
```

## Next

- [user/04-configuration-reference.md](user/04-configuration-reference.md)  
- [user/07-deployment-profiles.md](user/07-deployment-profiles.md)  
- [setup/13-staging-production-test-deploy.md](setup/13-staging-production-test-deploy.md)  
