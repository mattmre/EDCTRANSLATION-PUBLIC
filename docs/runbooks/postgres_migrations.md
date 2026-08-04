# Runbook: Postgres forward migrations

This runbook covers the application-owned schema lifecycle for
`edc_schema_migrations`. It is a local, testable operating procedure; it is not
evidence that a CNPG cluster, backup, or restore drill exists.

## Contract

- Migrations are immutable, ordered, and embedded in
  `edc_translation.postgres_backend.POSTGRES_MIGRATIONS`.
- `PostgresMigrationRunner.apply()` takes a transaction-scoped Postgres
  advisory lock, validates the complete recorded history, applies every missing
  migration in order, and commits once.
- An unknown/newer version, a non-prefix history, or a recorded checksum that
  differs from this build fails closed and rolls back the transaction.
- The legacy `2026_05_16_001` row did not record a checksum. The first lifecycle
  run recognizes that exact marker, records its checked-in checksum, and then
  applies later migrations. A missing checksum on any later known version is
  rejected; no other marker is adopted.
- Before any migration marker is inserted or the legacy checksum is backfilled,
  the runner verifies the live PostgreSQL catalog: every durable table and
  adapter column (type, nullability, and default), primary key, cascade foreign
  key, and required index definition must match. A partial object created under
  the expected name therefore fails closed instead of being blessed by
  `CREATE IF NOT EXISTS`.
- `migration_sql()` emits a `psql`-specific guarded transaction. Its `gexec`
  predicates execute only versions missing from `edc_schema_migrations`; it
  does not replay already-recorded migration SQL.
- There is no automated downgrade. Recovery is forward-fix or restore from a
  verified backup; never delete or edit migration rows to force startup.

Direct connections default to a 10-second connect timeout, 30-second statement
timeout, 10-second lock timeout, and 60-second idle-transaction timeout. The
bounded overrides are:

| Variable | Allowed range |
| --- | --- |
| `EDC_TRANSLATION_POSTGRES_CONNECT_TIMEOUT_SECONDS` | 1-120 seconds |
| `EDC_TRANSLATION_POSTGRES_STATEMENT_TIMEOUT_MS` | 100-600000 ms |
| `EDC_TRANSLATION_POSTGRES_LOCK_TIMEOUT_MS` | 100-120000 ms |
| `EDC_TRANSLATION_POSTGRES_IDLE_TRANSACTION_TIMEOUT_MS` | 1000-600000 ms |

CNPG deployments should use the chart's read/write PgBouncer `Pooler`. The
current adapters intentionally retain one connection and do not claim an
in-process pool.

## Pre-deployment drill

The operator supplies `EDC_TRANSLATION_POSTGRES_DSN` through the approved
secret mechanism. Do not place the DSN in shell history or evidence files.

1. Record the application revision and expected migration plan:

   ```powershell
   git rev-parse HEAD
   python -c "from edc_translation.postgres_backend import POSTGRES_MIGRATIONS; print(*[(m.version, m.name, m.checksum) for m in POSTGRES_MIGRATIONS], sep='\n')"
   ```

2. Confirm a completed backup and an independently reviewed restore path using
   [CNPG/Postgres data-plane evidence](cnpg_postgres.md) and
   [backup/restore](backup_restore.md). A dry-run/sample artifact is not enough.

3. On approved staging, query the current history before changing it:

   ```powershell
   psql $env:EDC_TRANSLATION_POSTGRES_DSN -v ON_ERROR_STOP=1 -c "SELECT version, name, checksum, applied_at FROM edc_schema_migrations ORDER BY version"
   ```

   A missing table is valid only for a fresh database. Stop on any unrecognized
   version, gap, or checksum mismatch.

4. Run the same application code used at startup:

   ```powershell
   python -c "from edc_translation.postgres_backend import connect, ensure_schema; c=connect(); ensure_schema(c); c.close()"
   ```

5. Query the history again and compare every version/checksum with step 1.
   Confirm the latest version equals `SCHEMA_VERSION`:

   ```powershell
   python -c "from edc_translation.postgres_backend import SCHEMA_VERSION; print(SCHEMA_VERSION)"
   psql $env:EDC_TRANSLATION_POSTGRES_DSN -v ON_ERROR_STOP=1 -c "SELECT version, name, checksum, applied_at FROM edc_schema_migrations ORDER BY version"
   ```

6. Run API submission -> worker claim -> result, token/revocation, audit export,
   and retry/dead-letter staging smokes before rolling application replicas.
   Capture command output separately from credentials.

## Failure and recovery

- If migration application raises, the runner rolls back the entire forward
  batch. Save the sanitized error and database/server logs, then stop rollout.
- If a newer version is present, deploy a build that knows that version; do not
  run an older binary and do not remove the marker.
- If a checksum differs, treat it as schema provenance drift. Compare the
  deployed revision and checked-in migration source. Do not overwrite the
  checksum.
- If a forward migration committed but application smoke fails, stop rollout.
  Prefer a compatible forward fix. Restore only through the approved CNPG
  recovery procedure, to an isolated target first, with the recovered latest
  schema version and durable table smoke independently reviewed.

## Evidence boundary and remaining operator work

Unit/fake-driver tests prove ordering, idempotence, fail-closed history checks,
and transaction rollback behavior. They do not prove live Postgres SQL
compatibility, CNPG advisory-lock behavior, PgBouncer capacity, production
latency, backup retention, or recovery. PHASE-12/13/14/15/34 remain dependent
on approved live Postgres/CNPG, end-to-end worker, backup/restore, policy, and
independent-review artifacts required by `phase-criteria.yaml`.
