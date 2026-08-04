# EDCOMMANDER-class SIDECAR attach (ET-C3)

Simple peer attach for apps that submit **DocumentBundle** or **text** jobs to
EDC_TRANSLATION and poll results.

## Contract

| Direction | Schema |
|---|---|
| In | DocumentBundle v1 or raw text job |
| Out | TranslationBundle v1 / job status |

Do not import peer-app internals. OCR peers emit DocumentBundle only.

## Minimal paths

| Step | Method | Path |
|---|---|---|
| Health | GET | `/readyz` |
| Text job | POST | `/api/v1/translation/jobs/text` |
| Bundle translate | POST | `/api/v1/translation/bundles` |
| Bundle job | POST | `/api/v1/translation/jobs` |
| Status | GET | `/api/v1/translation/jobs/{job_id}` |

## Smoke

```bash
# In-process (TestClient) — no compose required
python scripts/sidecar_edcommander_smoke.py

# Against a running single-machine / kind API
export EDC_TRANSLATION_BASE_URL=http://127.0.0.1:18080
python scripts/sidecar_edcommander_smoke.py
```

## Profiles

Use `edc-translation recommend-profile --intent sidecar` for knobs (ET-C1/C4).

## Single-machine stack

```bash
docker compose -f docker-compose.single-machine.yml up -d
```

See `docs/runbooks/single-machine.md`.
