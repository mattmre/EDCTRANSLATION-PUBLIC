# Runbook: Secret Manager (External Secrets) Runtime Evidence

Evidence class: `secret_manager`
Gate env var: `TRANSLATION_SECRET_MANAGER_EVIDENCE`
Requirement id (in `edc_translation.bhs_evidence`): `secret-manager`
Capture script: `scripts/evidence-capture/capture_secret_manager.py`
PHASE: `PHASE-38`

## What this evidence proves

This runbook produces a typed JSON artifact that records, from a **running
approved cluster**:

1. **External Secrets controller status** — the External Secrets Operator
   Deployment is installed and has at least one available replica.
2. **ExternalSecret runtime status** — the `ExternalSecret` exists in the
   approved namespace, is in a `Ready`/synced condition, references a
   `SecretStore`/`ClusterSecretStore`, and produced the target `Secret`.
3. **SecretStore / ClusterSecretStore status** — the referenced store is
   `Ready` and its provider is recorded.
4. **Rotation proof** — a forced sync causes the target `Secret`
   `resourceVersion` to advance, and `status.refreshTime` is recorded. **No
   secret values are read or stored** — only metadata/version markers.
5. **No-plaintext scan of rendered manifests** — `helm template` output for
   `values.yaml` + `values-production.yaml` is scanned for `kind: Secret`,
   `stringData:`, and literal auth/DSN env values. The scan must be clean.

The artifact is shaped to satisfy the strict BHS gate
(`artifact_type: edc_translation_production_evidence`, `requirement:
secret-manager`, three passing controls) **and** carries the richer PHASE-38
runtime families with real SHA256 command-transcript digests.

> Honest scope: producing this artifact closes the `secret_manager` blocker
> **only with real evidence from a real cluster**. Local source inspection,
> mocked output, or the `--dry-run` sample do **not** raise the official BHS
> score. Shape validity is necessary but not sufficient — an independent
> reviewer must still accept the runtime artifact (see "Who can provide this").

## Prerequisites

Tools (must be on `PATH`; the script fails closed with `MISSING:` if absent):

- `kubectl` — with access to the External Secrets CRDs (`external-secrets.io`).
- `helm` — to render manifests for the no-plaintext scan.

Cluster / credentials / access:

- A valid `KUBECONFIG` pointing at the **approved staging or production**
  cluster (operator-provided; not a local kind cluster for production claims).
- RBAC permission to `get` `externalsecrets`, `secretstores`/
  `clustersecretstores`, `secrets` (metadata), and the External Secrets
  controller `deployment`, and to `annotate` the `ExternalSecret` to force a
  sync.
- External Secrets Operator already installed and the project `ExternalSecret`
  already applied and synced.
- A reviewed rotation-policy document reference (from the secret-manager
  provider / security owner).

No special hardware is required.

## Step-by-step

1. Point at the approved cluster and confirm context:

   ```bash
   export KUBECONFIG=/path/to/approved-kubeconfig
   kubectl config current-context
   kubectl get externalsecret -n edc-translation
   ```

2. (Optional) Validate artifact **shape** first with the non-evidence sample.
   This writes `<out>.sample.json`, which the strict gate **rejects**:

   ```bash
   python scripts/evidence-capture/capture_secret_manager.py \
     --dry-run --out /tmp/secret_manager.json
   ```

3. Run the **real** capture against the cluster. Provide an independent
   reviewer id and assert that the rotation policy has been reviewed:

   ```bash
   python scripts/evidence-capture/capture_secret_manager.py \
     --out /tmp/secret_manager_evidence.json \
     --namespace edc-translation \
     --controller-namespace external-secrets \
     --externalsecret-name edc-translation-auth \
     --chart-path helm/edc-translation \
     --release-name edc-translation \
     --values-file values.yaml \
     --values-file values-production.yaml \
     --environment production \
     --reviewed-by "<independent-reviewer-id>" \
     --rotation-policy-ref "<reviewed-rotation-policy-ref>" \
     --rotation-policy-reviewed
   ```

   The script runs the real `kubectl`/`helm` commands, parses their output,
   computes real SHA256 transcript digests, and writes the artifact. If any
   tool is missing, any command fails, any object is absent, the rotation
   version does not advance, or the rendered scan finds plaintext, it prints
   `MISSING: <prereq>` and exits `2` — it never fabricates.

   Flags: `--environment` accepts only `production` or `approved_staging`
   (both pass the gate). Adjust `--namespace`, `--externalsecret-name`, and
   `--values-file` to match your deployment.

4. Export the gate env var **only after a successful real capture** (the
   script prints these exact lines):

   ```bash
   export TRANSLATION_SECRET_MANAGER_EVIDENCE=/tmp/secret_manager_evidence.json
   ```

   PowerShell:

   ```powershell
   $env:TRANSLATION_SECRET_MANAGER_EVIDENCE = "C:\path\to\secret_manager_evidence.json"
   ```

   The capture script never sets this variable for you.

## Confirm the gate sees it

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` lists production evidence requirements; the `secret-manager`
requirement should report `present=true, valid=true` once
`TRANSLATION_SECRET_MANAGER_EVIDENCE` points at the real artifact. `bhs-run`
produces the bounded BHS manifest. Note that `bhs-run` will **not** report
`claimable_100: true` from this artifact alone — production/live BHS still
requires the full external operator/legal/human-reviewer artifact set listed
in `BHS_STATUS.md`.

## Where the artifact plugs in

- `edc_translation.bhs_evidence.PRODUCTION_EVIDENCE_REQUIREMENTS["secret-manager"]`
  defines the gate: env `TRANSLATION_SECRET_MANAGER_EVIDENCE`, controls
  `external_secret_source_configured`, `no_plaintext_secret_values`,
  `rotation_policy_reviewed`.
- The strict validator `_typed_artifact_invalid_reason` requires
  `artifact_type: edc_translation_production_evidence`, `requirement:
  secret-manager`, `status` in {`passed`, `approved`}, `environment` in
  {`production`, `approved_staging`}, non-empty `reviewed_by` and `timestamp`,
  and each control object with `passed: true`, `evidence_ref`, and `command`.
  The capture script emits exactly this shape.

## Who can provide this

- **Operator / SRE** — provides the approved `KUBECONFIG`, cluster access, and
  runs the capture against the live cluster. Owns the External Secrets
  controller, `ExternalSecret`, and `SecretStore` install.
- **Security owner / secret-manager provider** — owns and reviews the rotation
  policy (`--rotation-policy-ref`) and provider access policy referenced by
  the `SecretStore`.
- **Independent human reviewer** — must be different from the evidence author;
  reviews the runtime artifact, cluster identity, rotation proof, and
  staleness window. Their id goes in `--reviewed-by`.
- **Legal / hardware** — not required for this evidence class.

> Honest statement: this runbook + script close the `secret_manager` blocker
> **only** when run against a real approved cluster with real External Secrets
> objects and accepted by an independent reviewer. The `--dry-run` sample,
> mocked output, and local source inspection are explicitly **not** evidence
> and are rejected by the strict gate.
