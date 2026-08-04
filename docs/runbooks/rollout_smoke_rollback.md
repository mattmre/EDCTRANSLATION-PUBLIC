# Runbook: rollout / in-cluster smoke / rollback evidence

BHS requirement: `rollout-smoke-rollback`
Env var the strict gate reads: `TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE`
Capture script: `scripts/evidence-capture/capture_rollout_smoke_rollback.py`

This runbook produces ONE real, reviewable evidence artifact proving that, on an
approved cluster, a Helm upgrade rolled out cleanly, an in-cluster smoke through
the deployed service path succeeded, and a Helm rollback was actually exercised.
The artifact also records the cluster identity (context, cluster UID, API
server).

> Honesty boundary: this artifact closes the `rollout-smoke-rollback` blocker
> **only with real evidence** captured against a real, approved cluster, and
> **only after an independent reviewer accepts it**. Running the capture script
> by itself does not raise the official/production BHS lane, and it never claims
> BHS 100. Local tests, mocked providers, and the `--dry-run` sample do not
> count. See `BHS_STATUS.md` for the full lane policy.

## What the strict validator requires

`edc_translation.bhs_evidence._typed_artifact_invalid_reason` will accept the
artifact pointed at by `TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE` only when:

- `artifact_type` == `edc_translation_production_evidence`
- `requirement` == `rollout-smoke-rollback`
- `status` ∈ {`passed`, `approved`}
- `environment` ∈ {`production`, `approved_staging`}
- `reviewed_by` is non-blank
- `timestamp` is non-blank
- `controls` is a list; every control has `passed: true`, a non-blank
  `evidence_ref`, and a non-blank `command`
- the control ids include all of: `rollout_completed`,
  `production_smoke_passed`, `rollback_test_recorded`

The capture script assembles exactly this shape from REAL command output. It
fails closed (`MISSING: ...`, exit 2) instead of fabricating any field.

## Prerequisites

Tools on PATH (the script checks each with `shutil.which` and fails closed if
absent):

- `kubectl`
- `helm`
- `git` (optional; only used to bind the artifact to the current commit)

Cluster / credentials / hardware:

- An **approved** external staging/pre-prod or production Kubernetes cluster
  (NOT a throwaway local kind cluster — that yields
  `environment: local-staging-candidate`, which the strict validator rejects).
- A working `kubeconfig` and a kube-context with permission to:
  - read namespaces and deployments,
  - run `helm upgrade` / `helm rollback` in the target namespace,
  - `kubectl exec`/`run` for the in-cluster smoke.
- The chart already installed at least once in the release history is required
  for a real rollback (the script fails closed if `helm history` has fewer than
  two revisions).
- Any GPU / model / datastore prerequisites the chart needs to become Ready in
  the target environment.

## Step-by-step

1. Confirm tooling and context.

   ```bash
   kubectl config get-contexts "$KUBE_CONTEXT"
   helm version --short
   ```

2. (Optional, recommended) Inspect the artifact shape without a cluster:

   ```bash
   python scripts/evidence-capture/capture_rollout_smoke_rollback.py \
     --dry-run --out ./.local-stack/evidence/rollout_smoke_rollback.json
   ```

   This writes `./.local-stack/evidence/rollout_smoke_rollback.json.sample.json`,
   a clearly-marked NON-evidence sample (`mock: true`,
   `environment: local-staging-candidate`, `status: template_non_evidence`) that
   the strict validator rejects. It runs no commands.

3. Run the REAL capture against the approved cluster. Replace placeholders with
   your real release/namespace/context/deployments and the real in-cluster smoke
   command. The smoke must run INSIDE the cluster (via `kubectl exec`/`run`) and
   print usable output.

   ```bash
   python scripts/evidence-capture/capture_rollout_smoke_rollback.py \
     --out ./.local-stack/evidence/rollout_smoke_rollback.json \
     --environment approved_staging \
     --status passed \
     --reviewed-by "<independent-reviewer-id>" \
     --context "$KUBE_CONTEXT" \
     --namespace edc-translation \
     --release edc-translation \
     --chart helm/edc-translation \
     --values helm/edc-translation/values-staging.yaml \
     --deployments edc-translation-edc-translation,edc-translation-edc-translation-mcp \
     --smoke-exec "exec deploy/edc-translation -- curl -sf http://localhost:8080/api/v1/translation/jobs/text -X POST -d @/smoke/payload.json"
   ```

   The script will, in order:
   - record the kube-context, cluster UID, cluster API server, and operator
     access (`kubectl auth can-i --list`);
   - run the real `helm upgrade --install --wait`;
   - assert each deployment's `rollout status` succeeds and
     `availableReplicas >= replicas`;
   - run the in-cluster smoke and require non-empty output (digested with
     sha256);
   - capture `helm history` (requires ≥2 revisions), run the real
     `helm rollback` to the prior revision, re-capture history, and re-assert
     post-rollback rollout status.

   Every command's stdout/stderr is written to a transcript under
   `<out>.transcripts/` and sha256-digested; each control's `evidence_ref`
   points at a real transcript file. If any tool is missing, any command fails,
   any deployment is not fully available, history lacks a prior revision, or the
   smoke returns no data, the script prints `MISSING: <prereq>` and exits 2 —
   it never writes a partial or fabricated real artifact.

4. On success the script prints the exact export lines. The **operator** runs
   them only after review (the script never sets the env var itself):

   ```bash
   export TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE=/abs/path/to/rollout_smoke_rollback.json
   ```

   ```powershell
   $env:TRANSLATION_ROLLOUT_SMOKE_ROLLBACK_EVIDENCE = "C:\abs\path\to\rollout_smoke_rollback.json"
   ```

## Confirming the artifact plugs in

With the env var exported, confirm the gate sees valid evidence:

```bash
python -m edc_translation.cli bhs-check
```

The `production_live.requirements` entry for `rollout-smoke-rollback` should show
`"valid": true` / `"reason": "typed production evidence artifact validated"`.

Then run the lane-separated rubric:

```bash
python -m edc_translation.cli bhs-run
```

`bhs-run` still returns non-zero (and `claimable_100: false`) until **all**
production requirements are satisfied AND a manual reviewed score artifact is
supplied via `--manual-review-artifact`. This artifact removes only the
`rollout-smoke-rollback` blocker; it does not by itself make BHS 100 claimable.

## Who can provide this

- **Operator / SRE** — owns the approved cluster, kubeconfig/context, and runs
  the `helm upgrade` / `helm rollback` and in-cluster smoke. Exports the env var
  after review.
- **Hardware / platform** — provides the approved external staging/pre-prod or
  production cluster and any GPU/datastore capacity the chart needs to be Ready.
- **Independent human reviewer** — must inspect the artifact and its transcripts
  and accept them (`reviewed_by`, and the separate manual reviewed score
  artifact used by `bhs-run`). The reviewer must not be the author of the change
  under test.
- **Legal** — not required for this specific artifact, but legal-owned evidence
  (TSA, residency/BAA) is required for other production-lane requirements before
  any BHS 100 claim.

Honest statement: this runbook + artifact closes the `rollout-smoke-rollback`
blocker **only** when the real tools, real approved cluster, and real
credentials are present, the real commands succeed, and an independent reviewer
accepts the captured evidence. Absent any of those, the capture script fails
closed and no blocker is closed.
