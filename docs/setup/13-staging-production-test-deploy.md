# Staging / production-test deploy checklist

**Product:** EDC_TRANSLATION **1.2.0**  
**Purpose:** Put a **real or staging** stack under load for production live
testing. This is **not** a BHS 100 / `claimable_100` claim.

Related: [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md),
[`docs/live-provider-setup.md`](../live-provider-setup.md),
Helm chart under `helm/edc-translation/`.

---

## 1. Preconditions

- [ ] Checkout tip at version **1.2.0** (`python -c "from edc_translation.version import VERSION; print(VERSION)"`)
- [ ] Local gates green on that tip: ruff, pytest, `scripts/smoke_pipeline.py`, Helm lint/template
- [ ] Staging cluster or host with Docker/Kubernetes access
- [ ] Secrets available **out of band** (never commit): Postgres DSN, auth
      material, optional model API keys

---

## 2. Auth mode for the test environment

Pick one:

| Mode | When | Required env / values |
|------|------|------------------------|
| `static` | Early staging smoke | Static API key / secret per chart docs |
| `standalone_jwt` | Lab JWT without IdP | JWT secret + issuer claims |
| `oidc` | Production-like | `EDC_AUTH_MODE=oidc` + JWKS URL or inline JWKS |

Corporate tenant IdP registration is **operator-gated** and not required to
begin live testing with lab/static OIDC.

---

## 3. Durable queue (required for bulk)

- [ ] Postgres reachable from API **and** workers  
- [ ] `EDC_TRANSLATION_JOB_BACKEND=postgres` (or chart equivalent)  
- [ ] `EDC_TRANSLATION_POSTGRES_DSN` / farm DSN set  
- [ ] `worker.enabled=true` (one or more replicas)  
- [ ] Optional: `keda.enabled=true` only after queue metrics path is proven  

Bulk (tens of thousands of documents) goes through **batch + queue + workers**,
not HTTP firehose. Tune:

- `EDC_TRANSLATION_SUBMIT_RATE_*` / Helm `rateLimits` only for trusted gateways  
- Prefer filesystem batch under `EDC_TRANSLATION_BATCH_ROOT` when auth is on  

---

## 4. Model / provider runtime

- [ ] Wire real staging model (local OpenAI-compatible, CT2, or approved cloud)  
- [ ] Do **not** use deterministic_ci / mock for quality judgments  
- [ ] Live calls opt-in: `EDC_TRANSLATION_LIVE_SMOKE=1` with tiny caps for smoke  
- [ ] Production-like soak: use normal job submit without inventing BHS packages  

---

## 5. Helm-oriented deploy (illustrative)

```bash
# Render and review (no secrets in values committed to git)
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation \
  -f helm/edc-translation/values.yaml \
  -f path/to/values-staging.local.yaml >/tmp/edc-render.yaml

# Apply with your cluster process (kubectl/helm upgrade --install)
# Ensure secrets via Secret objects / sealed secrets / external secrets — not git
```

Minimum staging values to decide:

- `auth.mode`
- `worker.enabled` / replica count  
- Postgres DSN secret ref  
- `rateLimits` (keep defaults until trusted bulk path exists)  
- Image tag / digest for **1.2.0** once cut  

---

## 6. Smoke then soak

```bash
# Health
curl -fsS "$BASE/healthz"
curl -fsS "$BASE/readyz"

# Deterministic wiring job (or approved staging provider)
# then poll job status → bundle

# Longer soak: pace submits under rate limits, or use batch/queue
```

Record: git SHA, image digest, auth mode, provider id, job counts, failures,
and absolute log/artifact paths. Do **not** invent `production` packages.

---

## 7. Explicit non-goals for this checklist

- `claimable_100=true`  
- Multi-DGX proof from laptop Docker farm  
- Corporate IdP SSO approval  
- Public PyPI/GHCR without `RELEASE_AUTHORIZED`  

---

## 8. Public mirror note

Operator-facing product surfaces may be mirrored to the public release repo via
`scripts/sync_public_release.py`. That export **denies** internal remediation
campaigns, agent notes, local evidence packages, and secrets.
