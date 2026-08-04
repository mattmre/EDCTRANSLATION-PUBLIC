# Runbook: generic incident response

This runbook gives responders a repository-grounded first path for service,
dependency, and data incidents. The operating organization must supply its own
incident commander, contacts, severity policy, communication channels, SLOs,
and authorization boundaries; none are approved or implied here.

## Declare and contain

1. Record start time, reporter, affected environment, observed impact, current
   application/image revision, and the last known-good revision.
2. Assign an incident commander and operator using the organization's real
   process. If none is available, avoid destructive changes and escalate through
   the organization's established channel.
3. Pause deployments. If integrity or duplicate processing is possible, stop
   new workload admission using an approved platform control while preserving
   queues, audit records, logs, and evidence.
4. Never paste tokens, DSNs, document contents, or secret environment values
   into the incident log.

## Triage

Check from inside the same network boundary used by real traffic:

```text
GET /healthz   # process liveness only
GET /readyz    # configured dependency readiness, coarse and secret-safe
```

- `/healthz` failure: inspect process/container lifecycle and the most recent
  deployment before restarting anything.
- `/healthz` healthy and `/readyz` unavailable: use the returned coarse check
  names to inspect configured Postgres, Kafka, identity, browser-security, or
  model-runtime dependencies. Do not treat liveness as readiness.
- Text-file batch returns `503 text_file_batch_unavailable`: this is expected
  outside local/dev/test. It is a process-local filesystem/thread capability,
  not a production queue. Do not bypass the guard or copy host paths into a
  production workload.
- Translation failures with healthy dependencies: correlate sanitized request,
  work, causation, and provider identifiers. Preserve retry/dead-letter state
  before replay.

Capture timestamps, revision/digest, coarse readiness output, sanitized logs,
deployment history, migration history, and queue/dead-letter counts. Preserve
original evidence; work from copies when investigating.

## Mitigate and recover

- For a suspected application/configuration regression, follow
  [generic upgrade and rollback](upgrade_rollback.md).
- For migration history, checksum, or schema failures, stop writes and follow
  [Postgres forward migrations](postgres_migrations.md). Never edit migration
  rows to make an older binary start.
- For suspected data loss/corruption, preserve the source system and restore to
  an isolated target using [backup/restore](backup_restore.md) before choosing
  a production recovery action.
- For Kafka broker, retry, or dead-letter problems, use the
  [Strimzi/Kafka runbook](strimzi_kafka.md) and verify idempotency before replay.
- For credential exposure, revoke/rotate through the approved secret and
  identity systems; do not commit replacement credentials to this repository.

Recovery requires `/healthz`, `/readyz`, the approved critical-path smoke, and
verification that durable queue/result/schema state is coherent. Continue
monitoring for the operator-defined observation window.

## Closeout

Record impact, timeline, root cause or current hypothesis, mitigation, recovery
proof, remaining risk, and follow-up owners. Link sanitized immutable evidence
and preserve unresolved questions. A local test, runbook walkthrough, or mock
artifact is not proof of a resolved staging/production incident.
