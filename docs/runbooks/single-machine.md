# Single-machine durable path (S1)

Same core engine and controls as cluster mode; Postgres-backed jobs and a
worker on one host. Not production evidence.

## Compose

```bash
docker compose -f docker-compose.single-machine.yml up -d --build
curl -fsS http://127.0.0.1:18084/health
```

API: `127.0.0.1:18084` · Postgres: `127.0.0.1:15434`

Submit deterministic text:

```bash
curl -fsS -X POST http://127.0.0.1:18084/api/v1/translation/jobs/text \
  -H 'content-type: application/json' \
  -d '{"text":"hello","source_language":"en","target_language":"fr","provider_id":"deterministic_ci"}'
```

Lease/heartbeat/deadline envs match cluster drain defaults.

## Host venv alternative

```bash
export EDC_TRANSLATION_JOB_BACKEND=postgres
export EDC_TRANSLATION_POSTGRES_DSN=postgresql://...
export EDC_AUTH_MODE=disabled
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
edc-translation-worker --queue-backend postgres --health-port 8082
```
