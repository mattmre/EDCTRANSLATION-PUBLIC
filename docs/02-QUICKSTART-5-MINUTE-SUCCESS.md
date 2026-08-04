# Quickstart: 5-Minute Success

> **Full guide:** for deep install, contracts, use cases, configuration, batch
> scale, and deployment profiles, start at
> **[docs/user/README.md](user/README.md)** (EDC Translation **1.2.0**).

This short path verifies the package, CLI, deterministic provider, and REST API
without model downloads or external credentials.

## Prerequisites

| Requirement | Version or note |
|---|---|
| Python | 3.11–3.14 |
| Git | Any current version |
| Shell | PowerShell on Windows, Bash on Linux/macOS |
| Optional | Docker for Compose |

## 1. Environment

```bash
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## 2. Engines

```bash
edc-translation list-engines
```

Expect `deterministic_ci` and `passthrough`.

## 3. Translate text

```bash
edc-translation submit-text "Hello world." \
  --source en --target fr --provider deterministic_ci
```

## 4. Translate a DocumentBundle

```bash
edc-translation translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

## 5. API

```bash
uvicorn edc_translation.api:app --host 127.0.0.1 --port 8080
```

| URL | Purpose |
|-----|---------|
| http://127.0.0.1:8080/healthz | Liveness |
| http://127.0.0.1:8080/readyz | Readiness |
| http://127.0.0.1:8080/docs | OpenAPI UI |
| http://127.0.0.1:8080/admin | Admin smoke UI |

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

## 6. Product smoke

```bash
python scripts/smoke_pipeline.py
```

## What this proves

Wiring of contracts, CLI, and API with a credential-free provider. It does
**not** prove production translation quality, corporate IdP, multi-node HA, or
BHS `claimable_100`.

## Next

| Goal | Doc |
|------|-----|
| Full getting started | [user/01-getting-started.md](user/01-getting-started.md) |
| Use cases | [user/03-use-cases.md](user/03-use-cases.md) |
| Config | [user/04-configuration-reference.md](user/04-configuration-reference.md) |
| Cookbook | [user/05-api-cli-mcp-cookbook.md](user/05-api-cli-mcp-cookbook.md) |
| Batch / workers | [user/06-batch-and-scale.md](user/06-batch-and-scale.md) |
| Deploy profiles | [user/07-deployment-profiles.md](user/07-deployment-profiles.md) |
