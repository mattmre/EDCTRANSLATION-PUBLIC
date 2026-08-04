# Deployment profiles — EDC Translation 1.2.0

Choose a profile that matches your risk, scale, and infrastructure. Each profile
lists components, typical config, when to use it, and what it **does not**
prove.

---

## Profile A — Solo process (developer laptop)

| Component | Choice |
|-----------|--------|
| Install | `pip install -e ".[dev]"` |
| Auth | disabled |
| Jobs | local memory / file |
| Providers | deterministic_ci |
| UI | optional uvicorn + admin |

**Commands:**

```bash
edc-translation list-engines
edc-translation submit-text "Hello" --source en --target fr --provider deterministic_ci
uvicorn edc_translation.api:app --reload --port 8080
```

**Use when:** feature development, CI contract tests, docs examples.  
**Does not prove:** multi-tenant security, durability, model quality.

---

## Profile B — Local API + real local model

| Component | Choice |
|-----------|--------|
| Runtime | Ollama / vLLM / llama-server OpenAI-compatible |
| Provider | local_openai_compat |
| Auth | disabled or static |
| GPU | optional |

**Env sketch:**

```bash
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=qwen2.5:7b-instruct
uvicorn edc_translation.api:app --port 8080
```

**Use when:** evaluating offline LLM translation quality on a workstation.  
**Does not prove:** production HA, corporate SSO.

---

## Profile C — Docker Compose lab stack

| Component | Choice |
|-----------|--------|
| Compose | `docker-compose.local.yml` |
| Services | API, MCP, Postgres, Redpanda, optional lab LLM |
| Auth | often disabled in lab |

```bash
docker compose -f docker-compose.local.yml up --build
curl -fsS http://127.0.0.1:18080/healthz
```

**Use when:** integration across API/MCP/queue deps without k8s.  
**Does not prove:** multi-node Ready cluster or multi-DGX.

---

## Profile D — Durable workers (Compose or systemd)

| Component | Choice |
|-----------|--------|
| Postgres | required |
| API | job_backend=postgres |
| Workers | ≥1 `edc-translation-worker` |
| Auth | static recommended for shared lab |

**Use when:** overnight soaks, multi-job durability.  
**Does not prove:** automated K8s failover.

---

## Profile E — Multi-host Docker farm (laptop class)

| Component | Choice |
|-----------|--------|
| Farm DSN | `EDC_TRANSLATION_POSTGRES_FARM_DSN` |
| Scripts | farm multihost bed helpers when present |
| Hosts | multiple Docker hosts or containers |

**Use when:** exercising coordination planes and scale sims.  
**Honesty:** **not** multi-DGX validation.

---

## Profile F — Helm / Kubernetes staging

| Component | Choice |
|-----------|--------|
| Chart | `helm/edc-translation` |
| Auth | oidc or static via secrets |
| Workers | enabled; optional KEDA |
| Postgres | CNPG or external |
| Kafka | optional Strimzi |

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation -f values-staging.yaml > /tmp/render.yaml
# upgrade --install with your cluster process
```

**Use when:** pre-production live testing.  
**Follow:** [setup/13-staging-production-test-deploy](../setup/13-staging-production-test-deploy.md).  
**Does not prove:** `claimable_100` without packages + manual score.

---

## Profile G — Air-gapped offline

| Component | Choice |
|-----------|--------|
| Providers | CT2 only |
| Network | no egress |
| Models | pre-staged directories |
| Live smoke | never enabled |

**Use when:** regulated offline facilities.  
**Requires:** model license review (including NC flags).

---

## Profile H — Agent / MCP sidecar

| Component | Choice |
|-----------|--------|
| MCP | stdio next to agent host, or HTTP with origin allowlist |
| Auth | match agent environment |
| Provider | deterministic in CI; real model in lab |

**Use when:** tool-using agents need governed translation.  
**Does not prove:** agent safety overall — only the translation tool boundary.

---

## Profile I — OCR-adjacent production candidate

| Component | Choice |
|-----------|--------|
| Input | DocumentBundle from OCR over HTTP/files |
| Boundary | **contract-only** (no OCR imports) |
| Auth | mTLS or OIDC service accounts |
| Store | Postgres |
| Workers | horizontal |
| Review | human certification path enabled |

**Use when:** eDiscovery / review platforms.  
**Success:** span-aligned TranslationBundles + evidence API for audits.

---

## Decision tree

```text
Need only wiring tests? ──────────────► Profile A
Need local model quality samples? ───► Profile B
Need multi-service lab? ─────────────► Profile C / D
Need multi-host coordination tests? ─► Profile E
Need cluster staging? ───────────────► Profile F
No internet? ────────────────────────► Profile G
Agents? ─────────────────────────────► Profile H
OCR pipeline? ───────────────────────► Profile I
```

---

## Cross-cutting production-test requirements

Regardless of profile, production **live testing** should include:

1. Non-disabled auth  
2. Durable job ledger  
3. Workers for async load  
4. Real model runtime (not deterministic for quality judgments)  
5. Observability (logs, job metrics)  
6. Honest claims (`claimable_100` false until packages + manual score)  

---

## Next

- [08 — Troubleshooting](08-troubleshooting.md)  
- [setup overview](../setup/00-overview.md) (operator depth)  
