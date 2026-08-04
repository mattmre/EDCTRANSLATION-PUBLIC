# Runbook: CNPG/Postgres data-plane evidence (`cnpg_postgres`)

Gate env var: **`TRANSLATION_CNPG_POSTGRES_EVIDENCE`**
Capture script: `scripts/evidence-capture/capture_cnpg_postgres.py`
Evidence class: `cnpg_postgres`

Application migration lifecycle and failure handling:
[`postgres_migrations.md`](postgres_migrations.md).

This runbook captures REAL CloudNativePG (CNPG) / Postgres production
data-plane evidence and plugs it into the strict Brutal-Honesty (BHS) gate.
It closes the `cnpg-postgres` blocker **only** with real, reviewed evidence
from an approved production (or approved-staging) CNPG cluster. Local source
inspection, mocks, and dry-run samples do **not** close it.

The capture script **fails closed**: if any required tool, cluster object,
credential, or row of data is missing, it prints `MISSING: <prereq>` and exits
nonzero. It never fabricates, stubs, or fills placeholder values into a real
artifact.

---

## 1. What the artifact must prove

The single JSON artifact produced satisfies BOTH validators in this repo:

- The strict BHS gate (`_typed_artifact_invalid_reason` in
  `edc_translation/bhs_evidence.py`), which requires
  `artifact_type = edc_translation_production_evidence`,
  `requirement = cnpg-postgres`, `status in {passed, approved}`,
  `environment in {production, approved_staging}`, `reviewed_by`, `timestamp`,
  and three controls (`migrations_applied`, `connection_pooling_configured`,
  `retention_policy_reviewed`), each with `passed=true`, an `evidence_ref`,
  and a `command`.
- The richer PHASE-34 typed validator
  (`validate_cnpg_postgres_evidence_artifact` in
  `edc_translation/cnpg_evidence.py`), carried in the nested `data_plane`
  block, which requires populated `sections`:
  `cluster`, `migrations`, `pooler`, `retention`, `backup`, `restore`.

Concretely the capture covers:

1. **CNPG Cluster status** — `kubectl get cluster <name> -n <ns> -o json`,
   parsed for instances / readyInstances / primary / image / storage, with a
   sha256 digest of the raw status.
2. **Pooler readiness** — `kubectl get pooler <name> -n <ns> -o json`, plus a
   live `psql` connection test routed through the pooler service.
3. **Migration run** — `psql` against the primary to read the applied schema
   version from `edc_schema_migrations` and confirm the durable-table count.
4. **Backup object reference** — `kubectl get backup <name> -n <ns> -o json`
   (must be `Completed`) and its owning `ScheduledBackup`, with retention
   policy.
5. **Restore drill** — supplied as a reviewed external artifact via
   `--restore-drill-artifact`; the recovered schema version must match the
   migrated schema version.

---

## 2. Prerequisites

Tools (must be on `PATH`):

- `kubectl` configured against the approved production/staging cluster.
- The `kubectl cnpg` plugin
  (<https://cloudnative-pg.io/documentation/current/kubectl-plugin/>).
- `psql` (libpq client).

Cluster / credentials / hardware:

- An **approved** CNPG `Cluster` deployed in the production (or approved
  staging) namespace, with `readyInstances >= instances`.
- A CNPG `Pooler` (read/write) that is ready.
- A **Completed** CNPG `Backup` object and its owning `ScheduledBackup`,
  backed by a real object store (the chart sets WAL/object-store retention).
- A direct (primary) Postgres DSN and a pooler-routed DSN with credentials
  that can read `edc_schema_migrations` and `information_schema.tables`.
- A **reviewed restore-drill artifact** (JSON) produced from a real recovery
  drill on an isolated target.
- An **independent human reviewer** (not the author) and the reviewed
  **legal-hold status** (must NOT be inferred from Helm defaults).

> The retention `legal_hold_status` and `review_ref` are deliberately left for
> the human reviewer to supply via flags. The script will not invent them.

---

## 3. Capture steps

### 3.1 (Optional) shape-test with a dry-run sample

This writes a CLEARLY-MARKED non-evidence sample (`mock:true`,
`environment:"local-staging-candidate"`, `status:"sample"`) that the strict
gate **rejects**. Use it only to inspect the artifact shape.

```bash
python scripts/evidence-capture/capture_cnpg_postgres.py \
  --dry-run --out /tmp/cnpg_postgres.json
# -> writes /tmp/cnpg_postgres.json.sample.json  (NON-EVIDENCE)
```

### 3.2 Restore-drill artifact

Produce (or obtain a reviewed) restore-drill JSON with these fields:

```json
{
  "restore_drill_id": "...",
  "source_backup_name": "...",
  "target_cluster_name": "...",
  "restore_started_at": "<iso-8601>",
  "restore_completed_at": "<iso-8601>",
  "recovered_schema_version": "<must match migrations schema_version>",
  "post_restore_smoke_ref": "..."
}
```

### 3.3 REAL capture

Run against the approved cluster. Every flag below is required for a real
capture; omitting any makes the script fail closed:

```bash
python scripts/evidence-capture/capture_cnpg_postgres.py \
  --out evidence/cnpg_postgres.production.json \
  --namespace edc-translation \
  --cluster edc-translation-postgres \
  --pooler edc-translation-postgres-pooler-rw \
  --dsn "$EDC_PRIMARY_DSN" \
  --pooler-dsn "$EDC_POOLER_DSN" \
  --backup <completed-backup-name> \
  --scheduled-backup <scheduledbackup-name> \
  --app-revision "$(git rev-parse HEAD)" \
  --repository-revision "$(git rev-parse HEAD)" \
  --reviewer-id "<independent-reviewer-id>" \
  --review-ref "<path-or-url-to-review-artifact>" \
  --legal-hold-status "<reviewed-legal-hold-status>" \
  --external-retention-policy-ref "<path-or-url-to-reviewed-snapshot-retention-policy>" \
  --restore-drill-artifact path/to/restore-drill.json
```

On success the script prints the exact `export` / `$env:` line to set the gate
env var.

---

## 4. Wire the artifact into the gate

After **independent review**, the operator (not the script) sets the env var:

```bash
# bash / Linux
export TRANSLATION_CNPG_POSTGRES_EVIDENCE=/abs/path/to/cnpg_postgres.production.json
```

```powershell
# PowerShell / Windows
$env:TRANSLATION_CNPG_POSTGRES_EVIDENCE = 'D:\abs\path\to\cnpg_postgres.production.json'
```

Then confirm:

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` returns exit 0 once the `production_live` lane is
`ready_for_review`; `bhs-run` reports the rubric status. Neither command — and
no part of this capture — claims BHS 100. A BHS 100 claim additionally
requires the manual reviewed score artifact and a strict `bhs-run` manifest
with `claimable_100: true`, per `BHS_STATUS.md`.

---

## 5. Who can provide this

| Input | Provider |
| --- | --- |
| Cluster, pooler, backup, DSNs, kubectl/cnpg/psql access | **Operator** with production cluster access |
| Reviewed restore-drill artifact + post-restore smoke | **Operator** running a real recovery drill |
| Legal-hold status and review (`--legal-hold-status`, `--review-ref`) | **Legal / data-governance** |
| Actual external snapshot-retention policy (`--external-retention-policy-ref`) | **Storage operator + legal / data-governance reviewer** |
| Hardware (production CNPG nodes + object store) | **Infra / hardware owner** |
| Independent review / acceptance (`--reviewer-id`) | **Human reviewer** (not the author) |

---

## 6. Honest statement

This runbook closes the `cnpg-postgres` blocker **only** with real,
independently reviewed evidence captured from an approved production (or
approved-staging) CNPG cluster. The `--dry-run` sample is explicitly
non-evidence and is rejected by the strict gate. Do not set
`TRANSLATION_CNPG_POSTGRES_EVIDENCE` to any sample, mock, or hand-edited file.
