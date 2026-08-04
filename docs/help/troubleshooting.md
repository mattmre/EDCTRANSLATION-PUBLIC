# Troubleshooting — EDC_TRANSLATION v1.2.0

Common laptop and local-stack failures for product version **1.2.0**.  
This page is operator guidance only. It does **not** raise BHS scores or make
`claimable_100` true.

Use **Symptom | Cause | Fix** tables below. Prefer under-claim: a green local
fix does not prove production readiness.

## Setup docs (start here)

| Topic | Document |
|---|---|
| Overview | [../setup/00-overview.md](../setup/00-overview.md) |
| Local development / `.venv` | [../setup/01-local-dev.md](../setup/01-local-dev.md) |
| Docker Compose | [../setup/02-docker-compose.md](../setup/02-docker-compose.md) |
| Multi-host farm | [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md) |
| OIDC auth | [../setup/04-oidc-auth.md](../setup/04-oidc-auth.md) |
| Helm / Kubernetes | [../setup/05-helm-k8s.md](../setup/05-helm-k8s.md) |
| Validation gates | [../setup/06-validation.md](../setup/06-validation.md) |
| Product quickstart | [../../README.md](../../README.md) |
| Contracts (DocumentBundle / TranslationBundle) | [../agents/contracts.md](../agents/contracts.md) |
| Local stack runbook | [../local-stack-runbook.md](../local-stack-runbook.md) |
| Live providers | [../live-provider-setup.md](../live-provider-setup.md) |
| BHS truth | [../../BHS_STATUS.md](../../BHS_STATUS.md) |
| Release notes | [../releases/v1.2.0.md](../releases/v1.2.0.md) |
| Operator unblock packets | [../operator-unblock-packets.md](../operator-unblock-packets.md) |
| Help index / FAQ | [index.md](index.md), [faq.md](faq.md) |

---

## Import errors / install / Python environment

| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'edc_translation'` | Package not installed into the active interpreter | Create/activate venv, then editable install: `python3.11 -m venv .venv && source .venv/bin/activate && python -m pip install -U pip && python -m pip install -e ".[dev]"`. Prefer `.venv/bin/python -m …` explicitly. See [../setup/01-local-dev.md](../setup/01-local-dev.md). |
| `ModuleNotFoundError: No module named 'fastapi'` (or `uvicorn`, `pydantic`, `httpx`, …) under `pytest` / CLI | System Python or wrong venv; product deps missing | Same as above. Confirm `which python` → `.venv`. Re-run `python -m pip install -e ".[dev]"`. |
| `ModuleNotFoundError: No module named 'jsonschema'` when validating contracts | Core dep missing or non-product script path without install | Install product env (`".[dev]"` includes `jsonschema`). Scripts that import `jsonschema` lazily expect the same venv. |
| `ImportError` / missing `psycopg` on Postgres / farm beds | Optional `[postgres]` extra not installed | `python -m pip install -e ".[postgres]"` (or `".[dev,postgres]"`). Farm multi-host beds need a real DSN + Postgres client stack. See [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md). |
| `ImportError` / missing Kafka client (`aiokafka` or backend import fails at runtime) | Optional `[kafka]` extra not installed | `python -m pip install -e ".[kafka]"`. Local compose data-plane still needs Redpanda/Kafka up. See [../setup/02-docker-compose.md](../setup/02-docker-compose.md). |
| `ImportError` involving CTranslate2 / `ctranslate2` | Optional `[ct2]` extra not installed or platform wheel unavailable | Install only when needed: `python -m pip install -e ".[ct2]"`. Deterministic CI path does not require CT2. |
| `edc-translation` / `edc-translation-worker` command not found | Entry points not on `PATH` (non-editable install or wrong env) | Use module form: `python -m edc_translation.cli …`. Reinstall `-e ".[dev]"` into the active venv so console scripts land under `.venv/bin`. |
| Version assert fails / wrong package version | Stale install or mixed interpreters | `python -c "from edc_translation.version import VERSION; print(VERSION)"` → expect `1.2.0`. Reinstall editable from repo root. See [../setup/01-local-dev.md](../setup/01-local-dev.md). |
| `requires-python` / interpreter rejected by pip | Python outside `>=3.11,<3.15` | Use 3.11–3.14 (prefer 3.11 or 3.12). Recreate the venv with the correct binary. |
| Editable install missing CLI entry points after `pip install -e .` without extras | Incomplete install profile | Use `python -m pip install -e ".[dev]"` for day-to-day work. |

**Sanity check after install:**

```bash
source .venv/bin/activate
python -c "import fastapi; from edc_translation.version import VERSION; print(VERSION)"
python -m edc_translation.cli list-engines
```

---

## Schema validation fails (DocumentBundle / TranslationBundle)

| Symptom | Cause | Fix |
|---|---|---|
| CLI/API rejects input with JSON Schema validation error | Payload is not valid `DocumentBundle v1` | Validate against `schemas/document-bundle-v1.schema.json` (or packaged `edc_translation/schemas/`). Start from `tests/fixtures/edc_contracts/document-bundle-v1.valid.json`. See [../agents/contracts.md](../agents/contracts.md). |
| `schema_version` rejected / const failure | Wrong or missing `schema_version` | Input must be exactly `"document-bundle-v1"`; output schema is `"translation-bundle-v1"`. Do not invent versions. |
| Missing required fields (`document_id`, `pages`, `spans`, hashes, …) | Incomplete hand-built JSON or OCR export cut short | Required top-level fields are documented in [../agents/contracts.md](../agents/contracts.md). Ensure `pages` and `spans` are non-empty arrays with valid nested objects. |
| `source_file_sha256` / `source_ocr_sha256` format errors | Not 64-char lowercase hex SHA-256 | Recompute hashes; schema uses a shared `sha256` definition. |
| `additionalProperties` / unexpected field errors | Extra keys not in schema | Strip unknown top-level keys. Schema is Draft 7 with `additionalProperties: false` at the root. |
| `ValueError: Unknown contract schema: '…'` | Code passed a name outside the known set | Only `document-bundle-v1` and `translation-bundle-v1` are known (`edc_translation.contracts.KNOWN_SCHEMAS`). |
| Packaged install cannot load schema resource | Wheel/sdist missing package data (historical risk; fixed packaging includes schemas) | Prefer current v1.2.0 packaging: `edc_translation = ["schemas/*.json", …]` in `pyproject.toml`. Reinstall from a clean build. Do not hardcode checkout-only paths at runtime—use `load_schema()` / `validate_payload()`. |
| Checkout `schemas/` differs from packaged copy | Drift between repo root schemas and `edc_translation/schemas/` | Keep them identical; `tests/test_contracts.py` enforces parity. Copy from the package side if you only changed one tree. |
| HTTP **422** on job/bundle submit | FastAPI/Pydantic request-body shape wrong (not always JSON Schema Draft 7) | Fix request model fields (content-type, required body keys). Contract schema failures often surface as **400** with a validation message—read `detail`. |
| Translation output fails downstream consumer validation | Consumer expects full `TranslationBundle v1`; got text-only or partial envelope | Use bundle-emitting paths (`Bundles=true` for batch text files; job bundle endpoints). Sidecars are per-file `TranslationBundle v1` JSON when bundles are enabled. |

**Quick local prove path:**

```bash
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

---

## Auth: 401 / 403 / OIDC / fail-closed

OIDC is the only production-class mode (`PRODUCTION_AUTH_MODES = {oidc}`).
Laptop green OIDC is **not** corporate IdP approval and does **not** raise
`claimable_100`. Full browser authorization-code + PKCE is **not** required for
the T2 laptop path. See [../setup/04-oidc-auth.md](../setup/04-oidc-auth.md).

| Symptom | Cause | Fix |
|---|---|---|
| **401** `Authentication required` | Protected mode (`static` / `standalone_jwt` / `oidc`) and no valid principal | Send `Authorization: Bearer <token>` (or allowed session cookie when designed for browser). For pure local smoke keep `EDC_AUTH_MODE=disabled`. |
| **401** `Malformed Authorization header` | Header present but not a parseable Bearer / channel selection | Use `Authorization: Bearer <jwt-or-token>` with a single scheme; do not mix malformed values that block cookie-channel selection. |
| **403** on tenant-scoped call | `X-EDC-Tenant-ID` does not match principal tenant (or tenant not allowed) | Align header with token/principal tenant, or omit header when single-tenant default is intended. |
| **403** `allow_nc_licensed override requires tenant:policy:write` | NC override requested without policy-write scope | Drop override, or issue a principal/role that includes `tenant:policy:write` (admin-class roles). |
| **403** on route after successful auth | Missing route scope (e.g. `models:read`, `jobs:write`) | Expand token scopes/roles. OIDC subjects without explicit scopes default to read-only: `models:read`, `jobs:read`, `audit:read`. |
| **503** when `EDC_AUTH_MODE=oidc` | Incomplete OIDC env; mode **fails closed** | Set all of: `EDC_OIDC_ISSUER`, `EDC_OIDC_AUDIENCE`, and either `EDC_OIDC_JWKS_JSON` or `EDC_OIDC_JWKS_URL`. |
| `AuthError: EDC_OIDC_ISSUER and EDC_OIDC_AUDIENCE are required for oidc mode` | Issuer and/or audience missing or blank | Export non-empty values that match IdP token `iss` / `aud` **exactly** (including trailing slash / realm path). |
| `AuthError: EDC_OIDC_JWKS_JSON or EDC_OIDC_JWKS_URL is required for oidc mode` | No JWKS source configured | Provide static JWKS JSON or a reachable JWKS URL. Prefer inline JSON for air-gapped laptop tests. |
| `AuthError: OIDC JWKS URL is unreachable` / invalid JWKS JSON | Bad URL, network block, timeout (5s), or malformed document | Verify URL from the **API host**; JWKS must be a JSON **object** with `keys[]`. Inline `EDC_OIDC_JWKS_JSON` skips network fetch entirely. |
| Both JWKS_JSON and JWKS_URL set; unexpected key used | When both are set, **inline JSON wins** and the URL is never fetched | Pin the intended source: clear one env, or update the inline JWKS when rotating keys. |
| JWT rejected after JWKS loads | Issuer/audience mismatch, wrong `kid`, non-RS256, expired `exp`, future `iat` skew | Align `iss`/`aud`; ensure JWKS has the signing key. Product path is **RS256** + JWKS—not HS256 session secrets. Algorithm confusion (`none`, HS*) is rejected. Clock skew: `iat` may not be far in the future (≤60s). |
| Token has list `aud` and validation fails | Audience string not a member of the token’s `aud` list | Set `EDC_OIDC_AUDIENCE` to the exact client/API audience present in the access token. |
| Tenant falls back to unexpected value | Token lacks `tenant_id` / `tid` | Set `EDC_OIDC_DEFAULT_TENANT` (default `standalone`) or mint claims that include tenant. |
| Cookie `edc_session` accepted under wrong expectation | Under `oidc`, cookie is validated as **RS256 OIDC JWT** against the same JWKS path—not HMAC standalone session | Prefer Bearer for API clients. Do not set `EDC_JWT_SECRET` expecting OIDC cookie validation. |
| `EDC_JWT_SECRET` / static token vars ignored under OIDC | Expected: those paths are not consulted when `EDC_AUTH_MODE=oidc` | Configure issuer/audience/JWKS; drop static-token assumptions for OIDC mode. |
| **500** `Unsupported EDC_AUTH_MODE: …` / `jwt_ldap` rejected | Typo or retired mode | Use `disabled`, `static`, `standalone_jwt`, or `oidc`. Production-class external identity is **`oidc` only**. `jwt_ldap` is always rejected. |
| **503** `… auth is local-only and rejected outside local/dev/test` | `EDC_DEPLOYMENT_ENV` outside `{local, local-kind, dev, test}` while mode is local-only | Use `EDC_AUTH_MODE=oidc` for non-local deployment envs; keep `disabled`/`static`/`standalone_jwt` for laptop only. |
| Local dev blocked by auth | Protected mode enabled accidentally | For pure local smoke keep `EDC_AUTH_MODE=disabled` (compose defaults). Do not treat disabled auth as production evidence. |
| Corporate IdP “done” assumed from laptop OIDC | Nested HARD_BLOCK: product path ≠ tenant registration / allowlist / evidence package | Keep residual owner on identity/platform. Local RS256 mint or pytest green is not `TRANSLATION_AUTH_PROVIDER_EVIDENCE`. See setup guide corporate residual table. |
| Browser redirect login / PKCE expected | Authorization-code + PKCE is out of scope unless ADR-0001 Option A is built | Use Bearer API tokens (or existing session bootstrap where implemented). Do not treat missing code-flow as a product regression on the T2 path. |

**Minimal OIDC laptop check:**

```bash
export EDC_AUTH_MODE=oidc
export EDC_DEPLOYMENT_ENV=local
export EDC_OIDC_ISSUER="https://idp.test/realms/edc"
export EDC_OIDC_AUDIENCE="edc-api"
export EDC_OIDC_JWKS_JSON='{"keys":[…]}'   # real RSA JWK set
# then probe a protected route with Authorization: Bearer <RS256 token>
```

---

## Worker not claiming work

Workers consume durable queue work; sync CLI/API translate can finish
in-process without a worker. Supported queue backends: `local`, `postgres`,
`kafka` only. Entrypoint: `edc-translation-worker` /
`python -m edc_translation.worker`.

| Symptom | Cause | Fix |
|---|---|---|
| Worker runs but never claims jobs | Queue backend mismatch: API enqueues to one store; worker polls another | Align backends. Single-machine compose: both use `EDC_TRANSLATION_JOB_BACKEND=postgres` and the same `EDC_TRANSLATION_POSTGRES_DSN`; worker starts with `--queue-backend postgres`. See [../setup/02-docker-compose.md](../setup/02-docker-compose.md). |
| Worker idle on Kafka data-plane | API/outbox not publishing or worker not on Kafka | Use `docker-compose.local-data-plane.yml` for the durable Kafka path (`EDC_TRANSLATION_QUEUE_BACKEND=kafka`). Ensure outbox-publisher + result-consumer + worker are up. Local default compose uses file job store—not multi-worker Kafka claim. |
| Worker cannot connect to Postgres | Wrong DSN, DB down, or host vs container hostname | In-container DSN must use service name `postgres:5432`, not host `127.0.0.1:15434`. Host tooling uses published ports. Apply migrations if tables missing ([../local-stack-runbook.md](../local-stack-runbook.md)). |
| Missing `psycopg` / Postgres client import in worker process | Optional `[postgres]` extra not installed in that env | `python -m pip install -e ".[postgres]"` (or `".[dev,postgres]"`) into the worker’s interpreter. |
| Lease repeatedly expires; work reappears | Processing slower than lease TTL / heartbeat off | Raise `EDC_TRANSLATION_LEASE_TTL_SECONDS` / align processing deadline; ensure heartbeat env is set (single-machine defaults: TTL 900s, heartbeat ~TTL/3 when auto). Heartbeat `0` disables renew. |
| `work item lease is no longer owned by this worker` | Another worker claimed after lease expiry, or double-ack | Unique `--worker-id` per process; fix clock/lease; do not run two workers against the same lease without understanding reaping. |
| `unsupported queue_backend` | Typo or unsupported name | Supported: `local`, `postgres`, `kafka` only. |
| `worker_id must be non-empty` | Empty or whitespace worker id | Pass a non-empty `--worker-id` (or env default). Farm hosts use host-scoped ids. |
| Worker claims nothing after successful sync translate | Job never entered the queue | Sync CLI/API translate paths may complete in-process. Submit **jobs** (async) to the backend the worker watches; confirm job status endpoints show queued work. |
| API job stays `queued` forever | No worker process, wrong backend, or worker crashed on claim | Start a worker-bearing compose (`single-machine`, `prod`, `local-data-plane`) or `edc-translation-worker --queue-backend <same as API>`. Inspect worker logs for claim/ack errors. |
| Farm host worker claim loop ignores expected bounds | Known multihost harness edge cases / max-items wiring | Prefer documented farm bed scripts and env from [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md); capture logs. Do not invent multi-DGX claims from farm claim counts. |
| No worker container in stack | Stack is API-only (e.g. base `docker-compose.local.yml` or default Helm values) | Start worker-bearing compose or enable worker in Helm values. Default chart is API-centric. |
| Helm worker not ready / runtime verification fails | Production-like values require verified worker adapter flags | For production-values preview: `--set worker.runtimeAdapterVerified=true` (and MCP flags when MCP is enabled). Template green ≠ live worker drain. |
| Kafka worker group lag never drains | Wrong consumer group / topic / bootstrap vs publisher | Align group (product default `edc-translation-workers`), consume topics, and bootstrap with outbox/publisher config. Install `[kafka]` extra. |
| Segment-worker vs job-worker confusion | Two topologies (document worker vs segment fanout) | Job worker group `edc-translation-workers`; segment fanout uses `edc-translation-segment-workers` when that topology is enabled. Match Helm/KEDA selection. |
| Worker health OK but no progress | Health proves process up, not that the API is enqueueing to the same store | Trace one job id from submit → queue row → claim log → result. Prefer `/api/v1/translation/jobs/{job_id}` status over health alone. |

**Compose orientation (workers):**

| Compose file | Job store | Worker queue |
|---|---|---|
| `docker-compose.local.yml` | File (API-centric) | No durable multi-worker claim by default |
| `docker-compose.single-machine.yml` / `prod.yml` | Postgres | `--queue-backend postgres` |
| `docker-compose.local-data-plane.yml` | Postgres + Kafka outbox | Kafka worker + outbox-publisher + result-consumer |

---

## Kafka / Redpanda

| Symptom | Cause | Fix |
|---|---|---|
| Kafka backend import or runtime fails without client | `[kafka]` extra not installed | `python -m pip install -e ".[kafka]"`. |
| Worker/API cannot reach broker | Wrong bootstrap host/port for network namespace | Host tooling often uses published ports; containers use compose service DNS. Worker defaults bootstrap via `KAFKA_BOOTSTRAP_SERVERS` / `REDPANDA_BOOTSTRAP_SERVERS` (code default shape `localhost:19092` when unset—override for your stack). |
| Topics missing | Topics not created on first boot | On local compose Redpanda: `rpk topic create -p 3 -r 1 translation-jobs translation-segments translation-results translation-events` then `rpk topic list`. See [../local-stack-runbook.md](../local-stack-runbook.md). |
| Consumer group lag / no progress | Wrong `KAFKA_CONSUMER_GROUP` / topic names vs publisher | Align group (`edc-translation-workers` is the product default) and consume topics with outbox/publisher config. |
| Helm render fails when `worker.queueBackend=kafka` | Chart **backend guards**: Kafka path requires Postgres ledger + data-plane components | Enable `keda.postgres.enabled`, `dataPlane.outboxPublisher.enabled`, and `dataPlane.resultConsumer.enabled` (see `helm/edc-translation/templates/backend-guard.yaml`). Set bootstrap/topic/consumer group. [../setup/05-helm-k8s.md](../setup/05-helm-k8s.md). |
| KEDA ScaledObject render fails | Missing Kafka lag scale inputs | Provide `keda.kafka.bootstrapServers`, topic, consumer group when KEDA Kafka scaling is enabled. |
| `/readyz` does not prove Kafka health | Readiness may not probe bootstrap/topics in all modes | Treat Kafka readiness as stack-specific. Use compose `ps`, `rpk topic list`, and worker logs—not only `/readyz`. |
| Strimzi templates render but cluster not Ready | CR shapes ≠ live operator cluster | `helm template` is not live Strimzi evidence. Capture operator cluster status separately; do not claim production Kafka HA from render alone. |

---

## Helm render / chart

| Symptom | Cause | Fix |
|---|---|---|
| `helm lint` / `helm template` not found | Helm CLI missing | Install Helm 3; `helm version --short`. Chart path: `helm/edc-translation/`. |
| Production values fail closed | Missing auth secret / runtime verification flags | Example: `helm template edc-translation-prod helm/edc-translation -f helm/edc-translation/values-production.yaml --set auth.existingSecret=edc-translation-auth --set worker.runtimeAdapterVerified=true --set mcp.runtimeHttpServerVerified=true`. See [../setup/05-helm-k8s.md](../setup/05-helm-k8s.md). |
| `required "… is required when …"` during template | Values incomplete for enabled feature (Kafka bootstrap, model cache claim, static auth secret keys, …) | Read the `required` message; set the named value or disable the feature. |
| Kafka backend guard fails | Kafka worker without Postgres ledger / outbox / result consumer | Enable the companion data-plane flags listed in the Kafka section above. |
| kind / k3d create fails | Local K8s control plane unavailable | Prefer Docker multi-host farm substitute for multi-host proof: `scripts/farm_multihost_docker_bed.py` + farm DSN. See [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md). |
| Deploy script: `ERROR: worktree is dirty; commit changes or set an explicit IMAGE_TAG` | Uncommitted changes block default image tag | Commit/stash, or export `IMAGE_TAG` explicitly for local experiments (`scripts/deploy-to-local-k8s.sh`). |
| Image pull errors on kind-local | Image not loaded / wrong pullPolicy | Build `edc-translation:local`, `kind load` as needed; `values-kind-local.yaml` uses `pullPolicy: Never`. |
| Chart `appVersion` / image tag mismatch confusion | Local `:local` vs release `1.2.0` | Keep release-shaped installs on **1.2.0**; kind-local uses `:local` and is not release proof. |

**Safe non-mutating checks:**

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation
helm template edc-translation-local helm/edc-translation \
  -f helm/edc-translation/values-kind-local.yaml
```

Renderability ≠ cluster Ready ≠ production BHS.

---

## OpenAPI / docs endpoints

Public Swagger UI is intentionally off. Machine-readable contract lives in
process (`app_json()` / `app.openapi()`) and as the checked-in release artifact
`docs/api/openapi.json` (must match product version **1.2.0**).

| Symptom | Cause | Fix |
|---|---|---|
| `GET /docs`, `/redoc`, or `/openapi.json` returns **404** | App disables stock FastAPI docs URLs (`docs_url=None`, `redoc_url=None`, `openapi_url=None`); middleware also short-circuits these paths | **Expected** for the product app. Do not “fix” by re-enabling public docs without a security review. Use code-level contract helpers or authenticated summary routes. |
| Need a machine-readable OpenAPI document | Stock URL is off; schema is generated in-process | From Python: `from edc_translation.api import app_json; print(app_json())` (canonical deterministic OpenAPI). Or call `app.openapi()` in a test harness. Checked-in copy: [`docs/api/openapi.json`](../api/openapi.json). |
| `GET /api/v1/translation/openapi-summary` returns **401/403** | Route is auth-scoped (`models:read`) | Authenticate with a principal that includes `models:read`, or use `EDC_AUTH_MODE=disabled` on laptop. Summary is a capability list, not full OpenAPI. |
| OpenAPI `info.version` wrong at runtime | Stale install or mixed interpreter | Runtime version comes from `edc_translation.version.VERSION` (**1.2.0**). Reinstall editable package; confirm with `python -c "from edc_translation.version import VERSION; print(VERSION)"`. |
| Checked-in `docs/api/openapi.json` version ≠ **1.2.0** | Stale regenerated artifact after version bump | Regenerate from the product app (`app_json()`) and commit. `python scripts/release_artifacts.py check-metadata` fails when OpenAPI version ≠ `project.version`. |
| Client codegen against wrong host/path | Using `/openapi.json` from another service or old fork | Prefer this repo’s `app_json()` / frozen `docs/api/openapi.json`. Paths live under `/api/v1/translation/…`. Health probes remain `/health`, `/healthz`, `/readyz`. |
| Middleware security schemes missing in hand-copied schema | Copied incomplete schema | Use `_canonical_openapi` / `app.openapi()` so security schemes and auth boundary annotations are included. |
| Expecting public `/openapi.json` in production ingress | Docs endpoints are hard-disabled for the product app | Publish a reviewed artifact (checked-in JSON or private operator export) instead of exposing Swagger on the API host. |
| OpenAPI regen differs only by key order | Non-canonical dump | Use `app_json()` (indent=2, `sort_keys=True`) so diffs stay deterministic. |
| Summary endpoint lists routes but client still 404s | Summary is not a live route probe; some features need compose/auth/backend | Hit the specific path with the right method/auth. Use OpenAPI or source routes as the source of truth for method/path. |

**Generate / inspect (local only):**

```bash
python -c "from edc_translation.api import app_json; print(app_json()[:200])"
# optional: write a candidate and diff against docs/api/openapi.json
python -c "from edc_translation.api import app_json; open('/tmp/openapi.json','w').write(app_json())"
diff -u docs/api/openapi.json /tmp/openapi.json || true
```

---

## Release metadata / wheels / dirty tree

Release identity for **1.2.0** is enforced by
`python scripts/release_artifacts.py check-metadata` (and related subcommands).
Local wheel build is **not** public publish. Operator gates
(`RELEASE_AUTHORIZED`, registry, tag, 40-char source revision) stay external.

### Metadata gate (`check-metadata`)

| Symptom | Cause | Fix |
|---|---|---|
| `check-metadata` → `ready: false` with Helm version errors | `helm/edc-translation/Chart.yaml` `version` / `appVersion` ≠ `pyproject` `project.version` | Align chart fields to **1.2.0** (or the intended semver) before release. |
| `default image tag must match project.version` | `helm/edc-translation/values.yaml` `image.tag` drift | Set default image tag to the same semver as `pyproject.toml`. Kind-local `:local` overrides are not the release default. |
| `packaged runtime version must match project.version` | `edc_translation/version.py` `VERSION` ≠ pyproject | Keep a single `VERSION = "1.2.0"` string; no symlink for that file. |
| Ansible default image tag mismatch | `ansible/group_vars/all.yml` → `edc_image.tag` drift | Align Ansible release defaults to project version. |
| `OpenAPI version must match project.version` | `docs/api/openapi.json` `info.version` stale | Regenerate OpenAPI from `app_json()` and commit (see OpenAPI section). |
| `checked-in OpenAPI release artifact is missing` / invalid | File deleted, symlink, or non-JSON | Restore a regular file at `docs/api/openapi.json` with valid `info.version`. |
| `CHANGELOG.md must retain an Unreleased section` | Heading removed | Keep `## [Unreleased]` plus a `## [1.2.0]` released heading. |
| `CHANGELOG.md must contain a released [1.2.0] heading` | Missing version section | Add `## [1.2.0]` with release notes before claiming the tag. |
| `final release notes are missing for v1.2.0` | `docs/releases/v1.2.0.md` absent | Restore release notes that identify `v1.2.0` and remove pre-release markers (`NOT RELEASED`, `FINAL VALIDATION PENDING`). |
| License / SPDX metadata errors | `project.license` / `license-files` incomplete or unbound | Ensure SPDX expression + matched license file containing `SPDX-License-Identifier: …`. |
| `direct-URL project/build requirements are forbidden` | Dependency pins use `package @ git+…` / URLs | Use pure PyPI/version requirements only in pyproject/build-system. |
| `project metadata missing …` | Empty `name` / `description` / `readme` / `requires-python` / `urls` | Fill required PEP 621 fields in `pyproject.toml`. |

```bash
python scripts/release_artifacts.py check-metadata
# expect JSON: {"ready": true, "errors": []} on a healthy tip
```

### Tag / policy / publish

| Symptom | Cause | Fix |
|---|---|---|
| `check-tag` rejects tag | Tag must be exactly `v{project.version}` | For this product: **`v1.2.0`**. Do not invent alternate tags. |
| `check-policy` → unsupported release path | Operator env vars not set to approved values | Set only under operator authority: `RELEASE_AUTHORIZED=true`, registry/visibility/signing/package mode, approved tag + 40-char source revision + license. Script does **not** choose these for you. |
| Public PyPI/GHCR publish blocked | Operator gate / `RELEASE_AUTHORIZED` | Local wheel build ≠ public publish. Leave push/tag to the operator. |
| Agents “finish the release” by pushing | Forbidden auto-publish pattern | Run metadata/build smoke only; stop before registry/PyPI. See [../agents/anti-patterns.md](../agents/anti-patterns.md). |

### Build wheel / sdist / dirty tree

| Symptom | Cause | Fix |
|---|---|---|
| Release/evidence script refuses dirty checkout | Script requires clean `git status` for revision-bound artifacts | `git status --porcelain` should be empty, or use the script’s explicit override if one exists (e.g. `IMAGE_TAG` for deploy). Dirty trees must not claim release evidence. |
| `python scripts/release_artifacts.py build …` fails / empty out dir required | Out directory not empty or export from dirty tree | Use an empty output directory; build exports a **clean revision** via git (`_export_clean_revision`). Commit first; pass the intended `--revision`. |
| `python -m build` fails with missing build backend | `build` / setuptools not in env | `python -m pip install -U build` (or use `".[dev]"` / release tooling). Run from repo root. |
| Wheel install missing schemas/static assets | Old packaging or incomplete package-data | v1.2.0 declares package data for `schemas/*.json` and `static/*.html`. Rebuild: `python -m build` then install the new wheel into a **fresh** venv and re-test `load_schema("document-bundle-v1")`. |
| Local `pip install -e .` works but wheel install fails contracts | Editable path masks missing package data | Always smoke-test from an isolated wheel install before release claims. |
| `scripts/local_release_image_inspection.sh` / image inspection errors on dirty tree | Clean worktree required for image inspection evidence | Commit or stash; re-run. Do not invent clean-tree evidence. |
| Browser security smoke refuses capture | Dirty checkout blocks revision-bound evidence | Commit or run without claiming revision-bound browser evidence (`scripts/run_browser_security_smoke.py`). |
| Offline wheelhouse build fails | Output dir not empty / network restricted / bad profile | Follow `release_artifacts.py` wheelhouse flow; empty target dir; profiles are only `base`, `ct2`, `production`. |
| Artifact name/version or Requires-Dist mismatch after build | Wheel/sdist metadata drifted from pyproject | Rebuild from clean export; `release_artifacts` smoke verifies metadata against project. |

**Local package smoke (not claimability):**

```bash
python scripts/release_artifacts.py check-metadata
python -m build
# install dist/*.whl into a clean venv and run:
# python -c "from edc_translation.contracts import load_schema; load_schema('document-bundle-v1')"
# python -m edc_translation.cli list-engines
```

---

## Farm / bootstrap secrets

Farm DSN and multi-host bootstrap. Beds prove **shared-queue lease fencing**
across Docker hostnames on one physical host. They are **not** multi-DGX and
**not** multi-node K8s production. Scripts fail closed when the farm DSN is
missing (no embedded passwords).

Required env: `EDC_TRANSLATION_POSTGRES_FARM_DSN`  
Guides: [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md)

| Symptom | Cause | Fix |
|---|---|---|
| Farm bed or multi-machine sim exits with `EDC_TRANSLATION_POSTGRES_FARM_DSN is required` | Farm scripts fail closed; no embedded default DSN/password | Start Postgres (typical: `docker compose -f docker-compose.single-machine.yml up -d postgres`), then export a real host DSN (example shape only): `export EDC_TRANSLATION_POSTGRES_FARM_DSN='postgresql://edc:<password>@127.0.0.1:15434/edc_translation'`. Prefer `python scripts/zrc_bootstrap_env.py` + `source .env.zrc`. |
| Full production validation multi-machine lane skipped / fail with `EDC_TRANSLATION_POSTGRES_FARM_DSN unset` | FPV multi-machine path is opt-in and DSN-gated | Set the farm DSN before `scripts/full_production_validation.py --require-multi-machine`. Without it, expect non-pass (honest skip/fail), not a silent default. Record `SKIPPED_GATES: farm_multihost_dsn: not_configured` when intentionally skipping. |
| Multiprocess bed also refuses to start without farm DSN | `farm_postgres_multiprocess_bed.py` shares the same fail-closed gate | Same DSN export as multi-host beds. Multiprocess ≠ multi-host label (`multi_host_docker_network_farm`). |
| `zrc_bootstrap_env.py` returns `ZRC_PG_PASSWORD unset and container POSTGRES_PASSWORD not readable` | Bootstrap no longer hardcodes a DB password | Export `ZRC_PG_PASSWORD` to match the running Postgres container, **or** ensure the container is up so Docker inspect can read `POSTGRES_PASSWORD`. Re-run bootstrap. |
| Farm workers cannot reach Postgres from containers even though host DSN works | Host-published port (e.g. `15434`) reused inside the Docker network | Keep host DSN for laptop tooling; workers use rewritten DSN: host = `EDC_TRANSLATION_FARM_PG_HOST` (default `postgres`), port forced to **`5432`**. Bed scripts perform the rewrite. |
| Farm bed cannot attach workers to the Postgres network | Wrong Docker network name | Inspect the running Postgres container network. Default: `EDC_TRANSLATION_FARM_DOCKER_NETWORK=edc_translation_default`. Bootstrap writes the detected name into `.env.zrc`. Override if your compose project name differs (`docker network ls`). |
| Auth failure / wrong password on farm DSN | Password mismatch vs container `POSTGRES_PASSWORD` | Re-read password from container inspect or compose env; regenerate `.env.zrc` via bootstrap. Do not paste secrets into docs or commits. |
| `psycopg` missing when running farm admin on host | Optional Postgres extra not installed | `python -m pip install -e ".[dev,postgres]"` into the host venv used by bed scripts. |
| Disposable DB create fails (`edc_mhfarm_*` / `edc_mmsim_*`) | Admin role lacks `CREATEDB`, or DSN points at a read-only replica | Use a superuser/app role that can create databases on the local compose Postgres; point DSN at the writable instance. |
| Docker daemon unavailable / `docker info` fails | Docker not running or no permission | Start Docker; confirm `docker info` succeeds before farm beds. |
| Worker image pull slow / fails | Default `EDC_TRANSLATION_FARM_WORKER_IMAGE=python:3.12-slim-bookworm` not pullable | Pre-pull the image or override `EDC_TRANSLATION_FARM_WORKER_IMAGE` to an accessible tag. |
| Farm PASS treated as multi-DGX or production BHS | Wrong evidence label | Keep label `multi_host_docker_network_farm` (or multi-machine sim label). `claimable_100` stays **false**. |

**Bootstrap sequence (host):**

```bash
docker compose -f docker-compose.single-machine.yml up -d postgres
python scripts/zrc_bootstrap_env.py && source .env.zrc
# confirm: echo "$EDC_TRANSLATION_POSTGRES_FARM_DSN" | sed 's/:[^@]*@/:***@/'
python scripts/farm_multihost_docker_bed.py
```

**Do not** commit real DSNs or passwords. `.env.zrc` is local-only (mode `0600`).

---

## Admin UI / browser session

Admin is a **local operator surface** (`edc_translation/static/admin.html`)
served at `GET /api/v1/translation/admin`. Login shell:
`GET /admin/login`. Protected admin requires an authenticated principal with
`audit:read` when auth is enabled. Admin workflows prove wiring and operator UX
locally—not production/live BHS. Language selectors are provider/source-aware
where a matrix is known; broad LLM families stay wide until a model publishes a
tighter matrix.

| Symptom | Cause | Fix |
|---|---|---|
| `GET /api/v1/translation/admin` returns **401** | Protected auth mode and no principal | Authenticate (Bearer or session cookie). For pure local operator work use `EDC_AUTH_MODE=disabled`. |
| Admin returns **403** after login/auth | Principal lacks `audit:read` | Expand scopes/roles to include `audit:read` (OIDC default read-only set includes it; custom tokens may not). |
| `GET /admin/login` works but admin data routes fail | Login page is public; admin HTML and APIs are protected | Complete session bootstrap (`POST /api/v1/translation/session` where used) or send Bearer on API calls from the page. |
| Browser mutations fail with CSRF / Origin errors | Session channel requires trusted `Origin` + `X-EDC-CSRF-Token` bound to the session | Use the admin UI as served (same origin); do not strip CSRF headers in proxies. See [../browser-security-evidence.md](../browser-security-evidence.md). |
| Session cookie not set / cleared immediately | Bootstrap rejected credentials or cookie flags blocked | Confirm HttpOnly / `SameSite=Strict` session path; mixed content or cross-site embedding will not receive a cookie. Prefer loopback same-origin. |
| Logout does not land on login | Client navigates to wrong path | Expect redirect/target `/admin/login`. Re-test with headless browser smoke when claiming browser evidence. |
| Admin HTML missing after wheel install | Package data for `static/*.html` not installed | Rebuild/install current v1.2.0 wheel; confirm `edc_translation/static/admin.html` is present in the install. |
| Env discovery shows no secrets / empty values | **Expected**: discovery is variable-name-only | Do not expect passwords/API keys in the UI. Configure secrets via env / secret manager outside the page. |
| Language selector shows broad language list for LLM providers | No published tighter matrix for that model family | Expected until a configured model publishes a matrix. Provider/source-aware selectors apply where known. |
| Batch paths rejected under protected auth | Batch tree outside `EDC_TRANSLATION_BATCH_ROOT` jail | Confine batch inputs under the configured batch root; do not unconfine paths in production-like auth. |
| Live smoke controls no-op / errors | Live gate off or keys missing | Opt-in with `EDC_TRANSLATION_LIVE_SMOKE=1` and provider keys; tiny inputs only. Absence is not a product defect. |
| Expecting production RBAC UX / durable audit browser | Local admin is not full production admin | Role-specific visibility, immutable production audit browser, and corporate IdP browser login remain residual. Do not claim production admin readiness from local page load. |
| CSP / inline script blocked in hardened browser | Admin pages use per-response CSP nonces | Serve via the product HTML routes (`secured_html_response`); do not copy static files behind a different server that strips nonces. |

**Local prove (auth disabled):**

```bash
# with API up (e.g. uvicorn or compose)
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:18080/admin/login
curl -sS -o /dev/null -w "%{http_code}\n" http://127.0.0.1:18080/api/v1/translation/admin
# expect 200 under EDC_AUTH_MODE=disabled
```

---

## Model cache recipe (`shell=True`)

| Symptom | Cause | Fix |
|---|---|---|
| Security review flags recipe runner using `shell=True` | Historical concern on recipe execution | **Fixed in v1.2.0.** `scripts/verify_model_cache_recipe.py` expands `${CACHE_PATH}` placeholders and runs via `shlex` argv with `shell=False`. No action required unless you forked an older copy of the script. |
| Recipe dry-run / reproduce exits non-zero | Schema, patch, gitignore, or hash mismatch | Read exit codes in the script header (1–6). Fix the manifest under R42; do not reintroduce `shell=True`. |

---

## Kubernetes (kind / k3d) vs multi-host Docker substitute

| Symptom | Cause | Fix |
|---|---|---|
| `kind` / `k3d` cluster create fails, nodes not ready, or no cluster binary | Local K8s control plane unavailable on the laptop | For multi-host **farm** proof, use the Docker multi-host substitute: `scripts/farm_multihost_docker_bed.py` with `EDC_TRANSLATION_POSTGRES_FARM_DSN` and the compose Postgres network. This is the supported adaptive multi-VM stand-in, not kind. See [../setup/03-farm-multihost.md](../setup/03-farm-multihost.md). |
| Helm deploy to local K8s hangs / image pull errors | Kind/k3d image load or context mismatch | Prefer Docker Desktop K8s or a working kind context; load `edc-translation:local` and use `helm/edc-translation/values-kind-local.yaml` only when the cluster is healthy. Otherwise stay on Compose ([../setup/02-docker-compose.md](../setup/02-docker-compose.md), [../local-stack-runbook.md](../local-stack-runbook.md)). |
| Multi-process farm confused with multi-host | Different bed scripts | `farm_postgres_multiprocess_bed.py` is multi-process on one host. Multi-host label is `multi_host_docker_network_farm` via `farm_multihost_docker_bed.py`. |

---

## BHS / claimability

| Symptom | Cause | Fix |
|---|---|---|
| `claimable_100: false` after local tests, farm PASS, or FPV | **Expected** for v1.2.0 without production packages + independent manual review | Do not invent production/approved_staging artifacts. See [../../BHS_STATUS.md](../../BHS_STATUS.md), [../releases/v1.2.0.md](../releases/v1.2.0.md). Local lane strength ≠ production/live claim. |
| Official BHS stays 0 despite green pytest | Lanes are separate; production/live needs operator/legal evidence | Use typed evidence templates under `docs/evidence-templates/` only with real operator inputs. |
| `bhs-run` exits non-zero | Fail-closed while not claimable | Expected at T2 laptop-max. Inspect manifest; keep `SKIPPED_GATES:` explicit. |

---

## GitHub Actions / CI billing

| Symptom | Cause | Fix |
|---|---|---|
| Hosted GitHub Actions fail before runner allocation / billing or spending limit errors | Account Actions billing/spend not funded | Operator action: fund or raise the Actions spending limit **if** hosted CI is required evidence. Otherwise use the **local clean-checkout matrix** as the authoritative automated gate ([../operator-unblock-packets.md](../operator-unblock-packets.md), [../setup/06-validation.md](../setup/06-validation.md)). Do not claim “hosted green” without a real run URL. |
| PR checks never start | Same billing/spend gate | Same fix; agents cannot bypass org billing. |

---

## Ports and Docker network names

| Symptom | Cause | Fix |
|---|---|---|
| Compose `port is already allocated` on 18080 / 18081 / 18082 | Another stack or process bound the host port | Stop the other consumer, or use the fallback process ports `18180` / `18181` / `18182` from [../local-stack-runbook.md](../local-stack-runbook.md). Local compose project is `edc-translation-local`. |
| Single-machine API conflict on 18084 or Postgres on 15434 | Overlap with another compose file or prior container | `docker compose -f docker-compose.single-machine.yml ps` / `down`; free `127.0.0.1:15434` and `127.0.0.1:18084`. |
| Farm bed cannot attach workers to the Postgres network | Wrong Docker network name | Inspect the running Postgres container network. Default farm env is `EDC_TRANSLATION_FARM_DOCKER_NETWORK=edc_translation_default` (Compose project-derived). Bootstrap writes the detected name into `.env.zrc`. Override explicitly if your project name differs. |
| `docker compose` project name surprises volume/network names | Compose project name differs from docs | Local stack uses `name: edc-translation-local` in `docker-compose.local.yml`. Farm defaults assume single-machine/default network naming — always verify with `docker network ls` and `docker inspect`. |
| API/MCP `/readyz` returns 503 with `local_provider` unavailable under mock LLM | Fail-closed readiness when only `edc-local-smoke` is configured | **Expected.** Health can be OK; readiness stays unavailable until an approved runtime is configured. See [../local-stack-runbook.md](../local-stack-runbook.md). |

### Port quick reference (local)

| Surface | Host bind (primary) | Fallback process |
|---|---|---|
| API | `127.0.0.1:18080` | `127.0.0.1:18180` |
| MCP HTTP | `127.0.0.1:18081` | `127.0.0.1:18181` |
| Mock / local OpenAI-compatible | `127.0.0.1:18082` | `127.0.0.1:18182` |
| Single-machine API | `127.0.0.1:18084` | — |
| Single-machine Postgres | `127.0.0.1:15434` → container `5432` | — |

---

## Live providers (opt-in only)

| Symptom | Cause | Fix |
|---|---|---|
| Live provider tests skipped | Opt-in gate off | Expected unless `EDC_TRANSLATION_LIVE_SMOKE=1` and provider keys/endpoints are set. See [../live-provider-setup.md](../live-provider-setup.md). |
| Live smoke returns errors / rate limits | Real network provider or misconfigured base URL | Use tiny inputs and token caps (≤64 tokens default smoke). Fix keys/base URL. Never treat live smoke as production BHS without external artifacts. |
| Deterministic provider “quality” questioned | `deterministic_ci` proves wiring, not quality | Expected. Use only for contract/path proof. |

---

## Quick recovery checklist

1. Activate `.venv` and confirm `python -c "import fastapi; from edc_translation.version import VERSION; print(VERSION)"` → `1.2.0`.  
2. Contract path: translate the valid DocumentBundle fixture with `deterministic_ci`.  
3. For **farm DSN**: Postgres up → `zrc_bootstrap_env.py` or export `EDC_TRANSLATION_POSTGRES_FARM_DSN` → correct Docker network / in-container host `postgres:5432`.  
4. For **OIDC**: issuer + audience + JWKS before `EDC_AUTH_MODE=oidc`; **401** = missing/invalid credentials; **403** = scope/tenant; **503** = incomplete OIDC config or local-only mode outside local/dev/test.  
5. For **workers**: match queue backend + DSN/bootstrap between API and worker; use a worker-bearing compose file; unique `--worker-id`; submit async jobs (not only sync translate).  
6. For Kafka: install `[kafka]`, create topics, align consumer group/bootstrap, satisfy Helm backend guards if rendering Kafka values.  
7. For Helm: start with `helm lint` / default `helm template`; add production flags only when previewing production values.  
8. For **OpenAPI**: do not expect `/docs` or `/openapi.json` (404 by design); use `app_json()`, checked-in `docs/api/openapi.json`, or authenticated `openapi-summary`.  
9. For **release metadata**: `python scripts/release_artifacts.py check-metadata` → align pyproject / `version.py` / Helm / OpenAPI / CHANGELOG / `docs/releases/v1.2.0.md`; clean worktree for builds; never auto-publish without `RELEASE_AUTHORIZED`.  
10. For **admin**: `/admin/login` is public; `/api/v1/translation/admin` needs `audit:read` when protected; CSRF/Origin required on session mutations; env discovery is name-only.  
11. Prefer Compose multi-host farm over broken kind/k3d for laptop multi-host proof.  
12. Treat `claimable_100: false` as correct until production packages and reviewed score exist.  
13. Resolve port/network collisions with `docker compose … ps`, `docker network ls`, and the high localhost ports above.

## Version

Document target: **EDC_TRANSLATION v1.2.0** (product identity; public claim /
`claimable_100` still operator-gated).
