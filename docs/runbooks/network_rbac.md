# Runbook: NetworkPolicy + RBAC production evidence

Captures the `network-rbac` production evidence artifact consumed by the strict
BHS gate via `TRANSLATION_NETWORK_RBAC_EVIDENCE`.

The artifact proves four runtime controls against a **real** cluster:

1. **RBAC matrix** — `kubectl auth can-i` for the workload ServiceAccount shows
   least privilege (sensitive verbs/resources are denied).
2. **Rendered NetworkPolicy** — a live default-deny NetworkPolicy exists in the
   namespace.
3. **Allow/deny connectivity probes** — an in-pod TCP probe reaches an allowed
   destination and is blocked from a denied destination.
4. **Pod securityContext** — the workload runs non-root with privilege
   escalation disabled.

The strict validator (`edc_translation/bhs_evidence.py`,
`_typed_artifact_invalid_reason`) requires the artifact to be typed JSON with
`artifact_type=edc_translation_production_evidence`, `requirement=network-rbac`,
`status` in `{passed, approved}`, `environment` in
`{production, approved_staging}`, a non-empty `reviewed_by` and `timestamp`, and
a `controls` list whose `id`s cover `default_deny_network_policy`,
`least_privilege_service_account`, and `rbac_reviewed`, each with `passed=true`,
a non-empty `evidence_ref`, and a non-empty `command`.

## Prerequisites

- **Tools:** `kubectl` on `PATH`. The in-pod probe uses `bash`/`/dev/tcp`, which
  is present in most base images; if the workload image lacks bash, run the
  probe from a debug pod in the same namespace/policy scope and pass that pod's
  selector.
- **Cluster / credentials:** a kubeconfig with a current context pointing at the
  **production or approved-staging** cluster, with permission to run
  `kubectl auth can-i --as=<sa>`, `get networkpolicy`, `get pod`, and
  `exec` into a workload pod.
- **Workload running:** at least one `Running` pod matching `--pod-selector` so
  the probe and securityContext checks have a live target.
- **Reachability targets:** a known allowed `host:port` and a known denied
  `host:port` for the connectivity probes.

If any prerequisite is absent the capture script **fails closed** (`MISSING:
<prereq>`, exit 2) and writes no artifact. It never fabricates values.

## Step-by-step

1. Confirm the cluster context is the intended production/approved-staging one:

   ```bash
   kubectl config current-context
   kubectl get networkpolicy -n edc-translation
   kubectl get pods -n edc-translation -l app=edc-translation-worker
   ```

2. Run the capture script (adjust namespace, ServiceAccount, selector, and the
   allow/deny targets to your cluster):

   ```bash
   python scripts/evidence-capture/capture_network_rbac.py \
     --out .local-stack/evidence/network-rbac.json \
     --namespace edc-translation \
     --service-account edc-translation-worker \
     --pod-selector app=edc-translation-worker \
     --allow-host postgres.edc-translation.svc:5432 \
     --deny-host 169.254.169.254:80 \
     --environment production \
     --reviewed-by "<operator-identity>"
   ```

   PowerShell form:

   ```powershell
   python scripts/evidence-capture/capture_network_rbac.py `
     --out .local-stack/evidence/network-rbac.json `
     --namespace edc-translation `
     --service-account edc-translation-worker `
     --pod-selector app=edc-translation-worker `
     --allow-host postgres.edc-translation.svc:5432 `
     --deny-host 169.254.169.254:80 `
     --environment production `
     --reviewed-by "<operator-identity>"
   ```

   On success it prints the exact `export` / `$env:` line for the next step. If
   any control cannot be proven from real output, it prints `MISSING: ...` and
   exits 2 — fix the underlying cluster condition rather than the artifact.

3. Inspect artifact shape WITHOUT a cluster (optional, non-evidence):

   ```bash
   python scripts/evidence-capture/capture_network_rbac.py \
     --out /tmp/network_rbac.json --dry-run
   ```

   This writes `/tmp/network_rbac.json.sample.json` marked `mock: true` and
   `environment: local-staging-candidate`. The strict validator **rejects** that
   environment, so the sample can never count as evidence. Do not export it.

## Plug the artifact into the gate

After a **real** capture, export the artifact path (the script prints these):

```bash
export TRANSLATION_NETWORK_RBAC_EVIDENCE=.local-stack/evidence/network-rbac.json
```

```powershell
$env:TRANSLATION_NETWORK_RBAC_EVIDENCE = ".local-stack/evidence/network-rbac.json"
```

The capture script does **not** set this variable for you — that is the
operator's deliberate action, taken only after a real capture.

## Confirm with the BHS CLI

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

- `bhs-check` lists production evidence prerequisites and their validity. The
  `network-rbac` requirement should report `valid: true` once the env var points
  at a real, passing artifact.
- `bhs-run` runs the lane-separated rubric. `network-rbac` becoming valid clears
  one `production_live` blocker; it does **not** by itself raise the official BHS
  score. `claimable_100` stays false until every production requirement is met
  AND the manual reviewed score artifact exists.

## Who can provide this

- **Operator / SRE:** runs the capture against the production / approved-staging
  cluster (holds kubeconfig + RBAC to exec and inspect policies).
- **Security / platform reviewer:** confirms the allow/deny targets and the
  least-privilege expectations are correct for the workload; recorded in
  `reviewed_by`.
- **Hardware / human reviewer:** not required for this evidence class beyond the
  reviewer identity.

## Honest statement

This runbook closes the `network-rbac` blocker **only with real evidence**
captured from a live production/approved-staging cluster. The `--dry-run` sample
is shape-only and is intentionally rejected by the strict validator. Local tests,
mocked output, or a hand-edited artifact do not satisfy the gate and must never
be exported via `TRANSLATION_NETWORK_RBAC_EVIDENCE`.
