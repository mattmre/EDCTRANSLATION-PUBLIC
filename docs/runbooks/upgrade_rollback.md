# Runbook: generic upgrade and rollback

This procedure connects the checked-in release, health, readiness, migration,
and rollback mechanics. It is a platform-neutral operator checklist, not proof
that an upgrade or rollback has run in staging or production.

## Before an upgrade

1. Record the current application revision, package/chart version, deployed
   image digest, configuration revision, and database schema version.
2. Select an exact candidate artifact. Do not infer a `v1.0` version or create a
   tag; release version and publication remain operator decisions.
3. Reproduce the package checks used by the release workflow:

   ```powershell
   python scripts/release_artifacts.py check-metadata
   python scripts/generate_openapi.py --check
   ```

4. Review configuration and secret references without printing secret values.
   Confirm `/healthz` is healthy and `/readyz` is ready on the current release.
5. If the candidate contains a Postgres migration, complete the backup and
   schema-history checks in [Postgres forward migrations](postgres_migrations.md).
   There is no automated schema downgrade.
6. Define an operator-owned observation window, success criteria, and rollback
   authority for this deployment. This repository does not define an approved
   SLO, on-call rota, or deployment platform.

## Upgrade

1. Deploy the exact candidate using the platform's reviewed deployment
   mechanism. For Helm, use reviewed values and an immutable image digest.
2. Wait for the platform rollout mechanism to report completion.
3. Check each deployed component's liveness and readiness endpoints. `/healthz`
   proves only that the process is alive; `/readyz` must also be ready before
   routing workload.
4. Run the smallest approved smoke that exercises submission, durable queue and
   result paths configured for that environment. Live provider calls remain
   opt-in and must follow the provider evidence policy.
5. Record the deployed revision, schema version, command transcript, timestamps,
   and sanitized results. Local execution is not production evidence.

## Stop or roll back

Stop the rollout when readiness fails, migration history/checksums differ,
durable work is not recoverable, or the approved smoke fails.

- If no migration committed, roll the application/configuration back to the
  recorded prior immutable revision using the deployment platform's native
  rollback.
- If a forward migration committed, do **not** delete/edit migration rows and do
  not assume the old binary is schema-compatible. Prefer a compatible forward
  fix. Use a database restore only through the reviewed
  [backup/restore procedure](backup_restore.md), first to an isolated target.
- Preserve failed-work and dead-letter records before remediation. Follow the
  relevant Kafka/Postgres runbook rather than replaying work blindly.

After any rollback, wait for rollout completion, require `/healthz` and
`/readyz`, repeat the approved smoke, and verify durable work/schema state.

## Evidence boundary

The real approved-cluster drill and its evidence are defined in
[rollout / in-cluster smoke / rollback evidence](rollout_smoke_rollback.md).
Completing this checklist locally does not establish a live platform, approved
rollback, production readiness, or BHS score.
