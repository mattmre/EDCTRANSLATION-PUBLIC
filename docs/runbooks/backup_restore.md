# Runbook: Backup / Restore Drill Evidence

This runbook captures **real** backup-creation, recovery-point, and
restore-drill evidence (with a post-restore verification query) for the strict
BHS gate driven by the `TRANSLATION_BACKUP_RESTORE_EVIDENCE` environment
variable.

The gate contract is enforced by
`edc_translation.bhs_evidence._typed_artifact_invalid_reason`. The captured
artifact is a typed JSON object with `artifact_type =
edc_translation_production_evidence`, `requirement = backup-restore`, and three
required controls: `backup_completed`, `restore_drill_passed`,
`recovery_point_recorded`.

> **Honesty boundary.** This procedure closes the backup/restore blocker **only
> with real evidence** captured against an approved external cluster. The
> capture script fails closed (prints `MISSING: <prereq>`, exits 2) whenever a
> tool, credential, cluster, or command result is absent. The `--dry-run`
> sample is explicitly non-evidence and the strict gate rejects it. Do not set
> `TRANSLATION_BACKUP_RESTORE_EVIDENCE` until a real capture has succeeded.

## Who can provide this

- **Operator / SRE** — holds the approved external (staging or production)
  `kubeconfig`/context, runs the CNPG backup, performs the restore drill, and
  executes the capture script. Records their identity in `--reviewed-by`.
- **Data-plane owner (DBA)** — confirms the restored database is correct (owns
  the verification query semantics: which tables/rows prove a real restore).
- **Hardware / platform** — the CNPG cluster, object storage (backup target),
  and the restore-target namespace must already exist and be reachable.
- **Human reviewer (independent)** — reviews the captured artifact and the
  command transcripts before any BHS movement; the reviewer must not be the
  implementer.

This is necessary because the script never fabricates data: it can only emit a
real artifact when a real backup completed and a real restore verified.

## Prerequisites

Tools on `PATH` (the script checks these and fails closed if missing):

- `kubectl` (required) — drives CloudNativePG (CNPG) backup/restore objects.
- one of `psql` / `pg_dump` (required) — for the post-restore verification
  query / logical dump path.

Cluster / credentials / hardware:

- An **approved external** kube context (not local/dev/kind/minikube). The
  artifact `environment` must be `production` or `approved_staging`.
- A completed CNPG `Backup` object (default name
  `edc-translation-postgres-manual`) with `status.phase = completed` and a
  recorded `status.stoppedAt` (the recovery point).
- A restored CNPG `Cluster` object (default name
  `edc-translation-postgres-restore`) created from that backup via
  `spec.bootstrap.recovery`, reporting healthy / `readyInstances >= 1`.
- Network access from where you run the script to the cluster API.

## Step-by-step

### 1. Create a backup (recovery point)

Trigger an on-demand CNPG backup (or confirm a scheduled one completed):

```sh
kubectl --context "$CTX" -n edc-translation-platform apply -f - <<'YAML'
apiVersion: postgresql.cnpg.io/v1
kind: Backup
metadata:
  name: edc-translation-postgres-manual
spec:
  cluster:
    name: edc-translation-postgres
YAML

# Wait until completed; this stamps status.stoppedAt (the recovery point).
kubectl --context "$CTX" -n edc-translation-platform \
  get backup.postgresql.cnpg.io edc-translation-postgres-manual \
  -o jsonpath='{.status.phase}{"\n"}'
```

### 2. Perform the restore drill

Create a new CNPG cluster that bootstraps from the backup, then wait until it is
healthy:

```sh
kubectl --context "$CTX" -n edc-translation-platform apply -f - <<'YAML'
apiVersion: postgresql.cnpg.io/v1
kind: Cluster
metadata:
  name: edc-translation-postgres-restore
spec:
  instances: 1
  bootstrap:
    recovery:
      backup:
        name: edc-translation-postgres-manual
  storage:
    size: 10Gi
YAML

kubectl --context "$CTX" -n edc-translation-platform \
  get cluster.postgresql.cnpg.io edc-translation-postgres-restore \
  -o jsonpath='{.status.phase}{"\n"}'
```

### 3. Verification query (proves data restored)

The capture script runs this for you, but you can sanity-check first:

```sh
kubectl --context "$CTX" -n edc-translation-platform \
  exec edc-translation-postgres-restore-1 -- \
  psql -U postgres -d edc_translation -Atc \
  "select count(*) from information_schema.tables where table_schema='public'"
```

A non-zero table count is required; the script refuses to emit evidence if the
restored database has no tables.

### 4. Run the capture script

```sh
python scripts/evidence-capture/capture_backup_restore.py \
  --context "$CTX" \
  --namespace edc-translation-platform \
  --backup-name edc-translation-postgres-manual \
  --restore-cluster edc-translation-postgres-restore \
  --restore-pod edc-translation-postgres-restore-1 \
  --db edc_translation \
  --db-user postgres \
  --environment approved_staging \
  --reviewed-by "<operator-id>" \
  --out .local-stack/evidence/backup-restore.json
```

On success the script prints the recovery point, the verified table count, and
the exact `export` / `$env:` line for the operator. On any missing prerequisite
or failed/empty command it prints `MISSING: <what>` and exits `2` **without
writing an artifact**.

Shape-only inspection (no cluster, non-evidence):

```sh
python scripts/evidence-capture/capture_backup_restore.py \
  --dry-run --out .local-stack/evidence/backup-restore.json
# -> writes .local-stack/evidence/backup-restore.json.sample.json (mock:true)
```

## Plug the artifact into the BHS gate

After a **real** capture only, the operator sets the env var:

```sh
export TRANSLATION_BACKUP_RESTORE_EVIDENCE=.local-stack/evidence/backup-restore.json
```

PowerShell:

```powershell
$env:TRANSLATION_BACKUP_RESTORE_EVIDENCE = ".local-stack/evidence/backup-restore.json"
```

The capture script does **not** set this variable for you — that is a deliberate
operator step after real evidence exists.

## Confirm

```sh
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` reports the `backup-restore` requirement as `valid: true` once the
env var points at the real artifact. `bhs-run` evaluates the rubric; note that
`claimable_100` still requires **all** production evidence requirements plus the
independent manual reviewed score artifact — this runbook closes only the
backup/restore requirement, with real evidence.

## What this does NOT do

- It does not weaken any validator or the BHS gate.
- It does not auto-set the real env var.
- It does not let the `--dry-run` sample satisfy the strict gate (the gate
  rejects it: `status`/`environment` are non-evidence values).
- It does not, by itself, raise the official BHS score or claim BHS 100.
