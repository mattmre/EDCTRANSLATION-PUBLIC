# Runbook: cluster_kubeconfig evidence (KUBECONFIG)

Capture **real** cluster identity evidence for the `kubeconfig` production BHS
requirement. The strict gate in `edc_translation/bhs_evidence.py`
(`PRODUCTION_EVIDENCE_REQUIREMENTS["kubeconfig"]`, env var `KUBECONFIG`) accepts
this evidence only when it is a typed JSON artifact backed by real `kubectl`
output and confirmed by a human reviewer.

This runbook closes the `KUBECONFIG` blocker **only with real evidence** captured
against an approved cluster. A sample/dry-run artifact does not, and cannot,
satisfy the strict validator.

## What this evidence proves

- Cluster identity (`kubectl cluster-info`)
- Active context (`kubectl config current-context`)
- Node identity + allocatable resources (`kubectl get nodes -o json`)
- Server version (`kubectl version -o json` -> `serverVersion.gitVersion`)
- Operator access / RBAC self-check (`kubectl auth whoami` / `kubectl auth can-i --list`)

These map to the three required controls the strict validator checks:
`cluster_identity_recorded`, `kubectl_context_verified`,
`operator_access_reviewed` (each with `passed=true`, an `evidence_ref` digest,
and the exact `command`).

## Prerequisites

- **Tools:** `kubectl` on `PATH`, plus Python 3.11+ (for the capture script and
  the `edc_translation` CLI).
- **Cluster / credentials:** a reachable, **approved** Kubernetes cluster
  (production or approved staging) and a kubeconfig with credentials that allow
  at minimum `cluster-info`, `get nodes`, and an auth self-check. Read-only is
  sufficient.
- **Hardware:** none beyond a workstation that can reach the cluster API server.
- **Human reviewer:** a person authorized to confirm the environment is approved
  and to sign off as `reviewed_by` (see "Who can provide this").

## Step-by-step

1. Point `kubectl` at the approved cluster's kubeconfig and confirm reachability:

   ```bash
   export KUBECONFIG=/abs/path/to/approved-cluster.kubeconfig   # bash/zsh
   kubectl config current-context
   kubectl cluster-info
   ```

   PowerShell form:

   ```powershell
   $env:KUBECONFIG = "C:\abs\path\to\approved-cluster.kubeconfig"
   kubectl config current-context
   kubectl cluster-info
   ```

2. Set the reviewer identity. This is **required** for the artifact to pass the
   strict gate: without it the script writes `status: "pending_review"`, which
   the strict validator rejects (it requires `passed`/`approved`).

   ```bash
   export EDC_EVIDENCE_REVIEWER="jane.operator@example.com"
   ```

3. Run the capture script (writes the real artifact to `--out`):

   ```bash
   python scripts/evidence-capture/capture_cluster_kubeconfig.py \
     --out .local-stack/evidence/cluster_kubeconfig.json
   ```

   - If `kubectl` is missing, or the cluster is unreachable, or any required
     command returns no data, the script prints `MISSING: <prereq>` and exits
     non-zero (2). It writes nothing in that case and never fabricates values.
   - On success it prints the captured context, server version, node count, and
     the exact `export` / `$env:` lines to wire the artifact into the gate.

4. **Human review (required).** A reviewer must confirm the captured
   `current_context` / `cluster_info` belong to an approved environment. If you
   ran step 3 without `EDC_EVIDENCE_REVIEWER`, the artifact has
   `status: "pending_review"` and the gate rejects it — re-run with the reviewer
   set (or edit `reviewed_by` and set `status: "passed"`). Set `environment` to
   `production` if this is production rather than approved staging.

## Shape-test only (no cluster needed)

To inspect the artifact shape without a cluster, use `--dry-run`. This writes a
clearly-marked **non-evidence** sample to `<out>.sample.json`
(`environment: "local-staging-candidate"`, `mock: true`) that the strict gate
**rejects**:

```bash
python scripts/evidence-capture/capture_cluster_kubeconfig.py \
  --out .local-stack/evidence/cluster_kubeconfig.json --dry-run
```

## Where the artifact plugs in (KUBECONFIG)

Export `KUBECONFIG` to the **artifact path** (the strict gate reads typed JSON
evidence from this env var) and confirm:

```bash
export KUBECONFIG=$(pwd)/.local-stack/evidence/cluster_kubeconfig.json   # bash/zsh
```

```powershell
$env:KUBECONFIG = "$PWD\.local-stack\evidence\cluster_kubeconfig.json"   # PowerShell
```

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` reports the `kubeconfig` requirement as valid once the artifact
passes the strict validator. `bhs-run` will still not claim 100 until every
other production requirement and the manual reviewed score artifact are present;
this runbook closes the single `KUBECONFIG` blocker only.

> Note: `KUBECONFIG` is overloaded. For *capture* it points `kubectl` at the
> real cluster kubeconfig; for the *gate* it points at the captured evidence
> JSON. Do both in sequence: capture first, then re-point `KUBECONFIG` at the
> artifact for `bhs-check` / `bhs-run`. The capture script never sets either for
> you.

## Who can provide this

- **Operator** (cluster admin / platform SRE): provides the approved kubeconfig,
  cluster access, and runs the capture.
- **Human reviewer** (independent of the implementer): confirms the environment
  is approved and signs off as `reviewed_by`.
- **Legal / hardware:** not required for this evidence class.

**Honest statement:** this closes the `KUBECONFIG` blocker **only** with real
`kubectl` output captured against an approved cluster and confirmed by a human
reviewer. The `--dry-run` sample, any placeholder, mock, or local-only artifact
does not raise the production/live BHS lane and is rejected by the strict gate.
