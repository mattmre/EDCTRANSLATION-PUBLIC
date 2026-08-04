# Troubleshooting — EDC Translation 1.2.0

Symptom → likely cause → fix. Start with health endpoints and recent logs.

---

## 1. Install and import

| Symptom | Cause | Fix |
|---------|-------|-----|
| `edc-translation: command not found` | Package not installed / venv inactive | Activate `.venv`; `pip install -e ".[dev]"` |
| Import errors for psycopg / aiokafka / ctranslate2 | Extra not installed | `pip install -e ".[postgres]"` / `.[kafka]` / `.[ct2]` |
| Editable install fails on license classifier | Old tip conflict | Ensure MIT `license` expression without obsolete license classifiers |
| Wrong Python version | &lt;3.11 or unsupported | Use 3.11–3.14 per `requires-python` |

---

## 2. CLI translate / submit failures

| Symptom | Cause | Fix |
|---------|-------|-----|
| Schema validation error | Invalid DocumentBundle | Validate with `validate_payload`; compare to fixture |
| `no approved instruction sets` | Empty tenant policy | Seed instruction sets / use default tenant bootstrap |
| Glossary not approved | Draft glossary | Approve glossary before use |
| Glossary language pair mismatch | fr glossary on es request | Match glossary languages to job |
| Unknown provider | Typo / not installed extra | `list-engines`; install extras |
| NC engine blocked | Policy deny | Legal review + allow_nc flags |
| Target language not allowed | Instruction set constraints | Adjust constraints or target |

---

## 3. API health and readiness

| Symptom | Cause | Fix |
|---------|-------|-----|
| `/healthz` down | Process not listening | Check uvicorn/compose |
| `/readyz` 503 | Provider/runtime not ready | Configure local LLM or expect fail-closed until ready |
| Ready with mock URL rejected | Fail-closed mock policy | Point to real runtime / allowed hostnames |
| Admin UI blank / CSRF | Trusted origins / cookies | Set browser trusted origins; use HTTPS in non-local |

---

## 4. Auth

| Symptom | Cause | Fix |
|---------|-------|-----|
| 401 on all calls | Auth enabled, no token | Send `Authorization: Bearer …` |
| 403 cross-tenant | Tenant isolation | Use correct tenant claim |
| OIDC works in lab, not prod | JWKS / issuer mismatch | Align issuer, audience, JWKS |
| Static token never matches | Wrong hash algorithm/salt | Regenerate hash with product tooling |

---

## 5. Jobs stuck or missing

| Symptom | Cause | Fix |
|---------|-------|-----|
| Always queued | No workers | Start `edc-translation-worker` with same backend DSN |
| Stuck running | Worker crash / lease | Check worker logs; reaper interval |
| 404 job | Wrong store / process restart (memory backend) | Use Postgres for durability |
| 409 on submit | Idempotency key reuse | New key or accept prior result |
| 429 | Rate limit | Backoff; raise limits only if trusted; prefer queue |

---

## 6. Batch files

| Symptom | Cause | Fix |
|---------|-------|-----|
| Path rejected | Outside batch root | Set `EDC_TRANSLATION_BATCH_ROOT` |
| Empty outputs | Wrong encoding / empty inputs | Check encoding; sample one file |
| Missing sidecars | Bundles=false | Enable write_translation_bundles |
| Partial completion | Per-file failures | Read batch logs; fix bad files |

---

## 7. Local models / GPU

| Symptom | Cause | Fix |
|---------|-------|-----|
| Connection refused from container to host Ollama | Loopback isolation | Host gateway / TCP proxy to host port |
| OOM on GPU | Model too large / concurrent loads | Smaller model; `MAX_LOADED_MODELS`; fewer workers |
| Slow first request | Cold load | Warm model; readiness probe |
| Live smoke no-ops | `EDC_TRANSLATION_LIVE_SMOKE` unset | Set to `1` only for approved tiny probes |

---

## 8. Postgres / Kafka

| Symptom | Cause | Fix |
|---------|-------|-----|
| DSN errors at start | Wrong URL / network | Test with `psql`; check compose ports |
| Migrations fail | Permissions | Grant DDL to migration role |
| Kafka not consuming | Wrong group/topic | Align env on API and workers |
| Poison message loops | Bad payload | DLQ configuration; fix producers |

---

## 9. MCP / agents

| Symptom | Cause | Fix |
|---------|-------|-----|
| Origin blocked | Allowlist | Set `EDC_MCP_ALLOWED_ORIGINS` |
| Tool errors only | Validation | Read tool error payload |
| Agent spend explosion | Unbounded live model | Disable live smoke; use deterministic in tests |

---

## 10. “Is this a product bug or config?”

1. Reproduce with `deterministic_ci` fixture.  
2. If fixture fails → product/regression (file issue with version + logs).  
3. If only real model fails → runtime/model config.  
4. If only under auth fails → identity/config.  
5. If only under load fails → rate limits / workers / resources.

---

## 11. Collecting a good support packet

Include:

- Product version (`edc_translation.version.VERSION`) and git tag/SHA  
- Auth mode and deployment env (no secrets)  
- Provider id and non-secret runtime base URL  
- Exact CLI/HTTP request (redacted)  
- Status codes and error JSON  
- `/readyz` body  
- Whether Postgres/Kafka workers are in use  

Do **not** include: API keys, JWTs, customer DocumentBundles with PII, full `.env`.

---

## 12. Related guides

- [01 Getting started](01-getting-started.md)  
- [04 Configuration](04-configuration-reference.md)  
- [06 Batch and scale](06-batch-and-scale.md)  
- [help/troubleshooting](../help/troubleshooting.md) when present  
- [live-provider-setup](../live-provider-setup.md)  
