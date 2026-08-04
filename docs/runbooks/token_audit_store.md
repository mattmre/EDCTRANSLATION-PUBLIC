# Runbook: durable token/audit store evidence (`token_audit_store`)

Gate env var: **`TRANSLATION_TOKEN_AUDIT_STORE_EVIDENCE`**
Capture script: `scripts/evidence-capture/capture_token_audit_store.py`
Evidence class: `token_audit_store`

This runbook captures REAL durable token/audit store evidence and plugs it into
the strict Brutal-Honesty (BHS) gate. It closes the `token-audit-store` blocker
**only** with real, reviewed evidence from an approved production (or
approved-staging) PostgreSQL store. Local source inspection, mocks, and dry-run
samples do **not** close it.

The capture script **fails closed**: if `psql` is missing, the DSN/credentials
are absent, any query fails, or the durability probe does not survive a client
reconnect, it prints `MISSING: <prereq>` and exits nonzero. It never fabricates,
stubs, or fills placeholder values into a real artifact.

---

## 1. What the artifact must prove

The single JSON artifact produced satisfies the strict BHS gate
(`_typed_artifact_invalid_reason` in `edc_translation/bhs_evidence.py`), which
requires `artifact_type = edc_translation_production_evidence`,
`requirement = token-audit-store`, `status in {passed, approved}`,
`environment in {production, approved_staging}`, `reviewed_by`, `timestamp`, and
three controls — each with `passed=true`, an `evidence_ref`, and a `command`:

- `token_hashing_enabled`
- `revocation_enforced`
- `audit_events_persisted`

Concretely the capture covers the GOAL — durable token/audit store persistence:
**write+read-back across restart, immutability, retention proof** — via:

1. **Store identity + durability** — `psql` confirms the backend is PostgreSQL
   and that `auth_tokens` is a `permanent` (not temp/unlogged) table
   (`pg_class.relpersistence = 'p'`). An unlogged/temp table fails closed.
2. **Token hashing** (`token_hashing_enabled`) — every row in `auth_tokens`
   stores `token_hash` under the `pbkdf2_sha256$...` scheme, no plaintext-like
   column exists, and a sample hash matches the expected structure. Only the
   **sha256 digest** of the sample hash is recorded; no hash or token value is
   ever written to the artifact.
3. **Revocation** (`revocation_enforced`) — the `revoked_at` column exists, at
   least one token is revoked, no revocation is future-dated, and the active
   token predicate (`revoked_at IS NULL AND (expires_at IS NULL OR expires_at >
   now())`) is recorded.
4. **Audit persistence + immutability + retention** (`audit_events_persisted`):
   - **Write+read-back across restart** — a uniquely-marked durability-probe
     row is `INSERT`ed through one `psql` process and read back through a
     **separate** `psql` process (a fresh client + a fresh server backend). If
     the row is not visible after reconnect, the script fails closed.
   - **Immutability** — the named application DB role is checked against
     `information_schema.role_table_grants`; it must hold `INSERT` but **not**
     `UPDATE` / `DELETE` / `TRUNCATE` on `audit_events` (append-only).
   - **Retention** — the reviewed retention policy plus the oldest/newest
     persisted `created_at` bound the retained window.

---

## 2. Prerequisites

Tools (must be on `PATH`):

- `psql` (libpq client) configured to reach the approved production/staging
  PostgreSQL store.

Cluster / credentials / hardware:

- An **approved** durable PostgreSQL store (e.g. the CNPG cluster) holding the
  `auth_tokens` and `audit_events` tables from
  `edc_translation/postgres_backend.py`, with persisted real data:
  - at least one issued token (so hashing can be proven on real rows), and
  - at least one **revoked** token, and
  - at least one persisted audit event (the table must not be empty).
- A Postgres **DSN** with credentials that can read `information_schema`,
  `pg_class`, `auth_tokens`, and `audit_events`, and `INSERT` into
  `audit_events` (for the durability probe).
- The name of the **application DB role** whose grants encode the append-only
  audit policy (passed via `--immutability-role`). This role must already be
  configured with `INSERT` but not `UPDATE`/`DELETE`/`TRUNCATE` on
  `audit_events`; the script verifies, it does not configure.
- A **reviewed retention policy** value (passed via `--retention-policy`), e.g.
  `365d` or a regulatory reference. This is a reviewed input, not inferred.
- An **independent human reviewer** (not the author) and a `--review-ref`
  pointing at the review artifact.

> The retention policy, immutability role, and review reference are deliberately
> reviewed inputs supplied via flags. The script verifies them against the live
> store but will not invent them.

---

## 3. Capture steps

### 3.1 (Optional) shape-test with a dry-run sample

This writes a CLEARLY-MARKED non-evidence sample (`mock:true`,
`environment:"local-staging-candidate"`, `status:"sample"`) that the strict gate
**rejects**. Use it only to inspect the artifact shape.

```bash
python scripts/evidence-capture/capture_token_audit_store.py \
  --dry-run --out /tmp/token_audit_store.json
# -> writes /tmp/token_audit_store.json.sample.json  (NON-EVIDENCE)
```

### 3.2 REAL capture

Run against the approved store. Every flag below is required for a real capture;
omitting any makes the script fail closed:

```bash
python scripts/evidence-capture/capture_token_audit_store.py \
  --out evidence/token_audit_store.production.json \
  --dsn "$EDC_AUDIT_DSN" \
  --tenant-id "<tenant-id-for-probe-event>" \
  --retention-policy "<reviewed-retention-policy>" \
  --immutability-role "<application-db-role>" \
  --repository-revision "$(git rev-parse HEAD)" \
  --reviewer-id "<independent-reviewer-id>" \
  --review-ref "<path-or-url-to-review-artifact>"
```

On success the script prints the exact `export` / `$env:` line to set the gate
env var.

> Note: the durability probe **writes** one real audit row
> (`event_type = token_audit_store.durability_probe`) into `audit_events`. This
> is intentional — it proves a real durable write+read-back. Run against the
> approved store, not an unrelated database.

---

## 4. Wire the artifact into the gate

After **independent review**, the operator (not the script) sets the env var:

```bash
# bash / Linux
export TRANSLATION_TOKEN_AUDIT_STORE_EVIDENCE=/abs/path/to/token_audit_store.production.json
```

```powershell
# PowerShell / Windows
$env:TRANSLATION_TOKEN_AUDIT_STORE_EVIDENCE = 'D:\abs\path\to\token_audit_store.production.json'
```

Then confirm:

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` returns exit 0 once the `production_live` lane is `ready_for_review`
(which requires this and every other production evidence env var to validate);
`bhs-run` reports the rubric status. Neither command — and no part of this
capture — claims BHS 100. A BHS 100 claim additionally requires the manual
reviewed score artifact and a strict `bhs-run` manifest with
`claimable_100: true`, per `BHS_STATUS.md`.

---

## 5. Who can provide this

| Input | Provider |
| --- | --- |
| PostgreSQL store, DSN, `auth_tokens`/`audit_events`, `psql` access | **Operator** with production store access |
| Append-only audit role with `INSERT` but no `UPDATE`/`DELETE` (`--immutability-role`) | **Operator / DBA** who configured the grants |
| Reviewed retention policy (`--retention-policy`) | **Legal / data-governance** |
| Hardware (production PostgreSQL nodes + durable storage) | **Infra / hardware owner** |
| Independent review / acceptance (`--reviewer-id`, `--review-ref`) | **Human reviewer** (not the author) |

---

## 6. Honest statement

This runbook closes the `token-audit-store` blocker **only** with real,
independently reviewed evidence captured from an approved production (or
approved-staging) PostgreSQL token/audit store — including a durable
write+read-back that survives a client reconnect, an append-only immutability
check on the audit role, and a reviewed retention policy. The `--dry-run` sample
is explicitly non-evidence and is rejected by the strict gate. Do not set
`TRANSLATION_TOKEN_AUDIT_STORE_EVIDENCE` to any sample, mock, or hand-edited
file.
