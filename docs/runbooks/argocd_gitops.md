# Runbook: ArgoCD / GitOps deployment evidence (`TRANSLATION_ARGOCD_EVIDENCE`)

This runbook captures **real** ArgoCD Application sync/health status, revision
history, and diff evidence and plugs it into the EDC_TRANSLATION strict BHS
gate via the `TRANSLATION_ARGOCD_EVIDENCE` environment variable.

- **Evidence class:** `argocd_gitops`
- **Gate env var:** `TRANSLATION_ARGOCD_EVIDENCE`
- **BHS requirement key:** `argocd-gitops`
  (`edc_translation/bhs_evidence.py` ->
  `PRODUCTION_EVIDENCE_REQUIREMENTS["argocd-gitops"]`)
- **Capture script:** `scripts/evidence-capture/capture_argocd_gitops.py`
- **Required controls:** `application_synced`, `drift_detection_enabled`,
  `rollback_revision_recorded`

The strict gate accepts only an
`artifact_type: "edc_translation_production_evidence"` JSON file whose
`requirement` is `argocd-gitops`, whose `environment` is `production` or
`approved_staging`, whose `status` is `passed`/`approved`, that names a real
`reviewed_by` and `timestamp`, and whose `controls` list includes all three
required control IDs, each with `passed: true`, a non-empty `evidence_ref`, and
a non-empty `command`. See `_typed_artifact_invalid_reason` in
`edc_translation/bhs_evidence.py` for the authoritative contract.

---

## 1. Prerequisites

You need **all** of the following. If any is missing, the capture script fails
closed (`MISSING: ...`, exit code 2) and you have **no** evidence — that is the
intended, honest behaviour.

### Tools
- **`argocd` CLI** (preferred), OR **`kubectl`** (fallback with
  `--use-kubectl`). The argocd CLI path additionally runs `argocd app diff` for
  a live desired-vs-live comparison; kubectl has no ArgoCD diff subcommand, so
  under `--use-kubectl` drift is derived from `spec.syncPolicy.automated.selfHeal`
  and the Application status.
- **Python 3.11+** (to run the capture script and the BHS CLI).

### Cluster / credentials / access
- Network access and credentials to an **approved** ArgoCD instance:
  - For `argocd`: a logged-in session (`argocd login <server>`), or
  - For `kubectl`: a kubeconfig whose **current context** points at the
    approved staging/production cluster running the ArgoCD CRDs
    (`application.argoproj.io`) in the `argocd` namespace.
- The ArgoCD Applications must already be deployed and reconciled. Known
  Application names (from `gitops/argocd/applications/`):
  `edc-translation-platform`, `edc-translation-operators`,
  `edc-translation-staging`, `edc-translation-prod`.
- The target Application must actually be **Synced + Healthy** with a recorded
  `status.history` revision and `automated.selfHeal: true`. If it is not, the
  capture fails closed — fix the deployment, do not edit the artifact.

### Hardware
- None beyond a workstation/CI runner with network reach to the cluster's API
  server / ArgoCD server.

---

## 2. Capture step-by-step

### 2a. (Optional) Inspect the artifact shape with a dry run

This contacts **no** cluster and writes a clearly-marked **non-evidence**
sample so you can see the JSON shape. The strict gate rejects this sample.

```bash
python scripts/evidence-capture/capture_argocd_gitops.py \
  --dry-run \
  --out .local-stack/argocd/argocd_gitops.json
# -> writes .local-stack/argocd/argocd_gitops.json.sample.json (mock:true)
```

### 2b. Log in to the approved ArgoCD instance

Using the argocd CLI (preferred):

```bash
argocd login <argocd-server-host> --grpc-web   # follow your org's auth flow
argocd app list                                # sanity check
```

Or, using kubectl, confirm the current context is the approved cluster:

```bash
kubectl config current-context
kubectl -n argocd get application.argoproj.io
```

### 2c. Run the real capture

argocd CLI path (captures `argocd app get -o json` + `argocd app diff`):

```bash
python scripts/evidence-capture/capture_argocd_gitops.py \
  --application edc-translation-staging \
  --environment approved_staging \
  --reviewed-by "<your-operator-id>" \
  --out .local-stack/argocd/argocd_gitops.json
```

kubectl fallback path (captures `kubectl get application.argoproj.io -o json`):

```bash
python scripts/evidence-capture/capture_argocd_gitops.py \
  --application edc-translation-staging \
  --argocd-namespace argocd \
  --environment approved_staging \
  --reviewed-by "<your-operator-id>" \
  --use-kubectl \
  --out .local-stack/argocd/argocd_gitops.json
```

On success the script:
- writes the typed evidence artifact to `--out`,
- writes supporting raw artifacts (Application JSON, history JSON, diff text,
  command transcripts) into a sibling `*.evidence/` directory, and
- prints the exact `export` / `$env:` lines for the next step.

For **production** evidence, use `--environment production` and the prod
Application (`--application edc-translation-prod`).

PowerShell form of the capture command:

```powershell
python scripts/evidence-capture/capture_argocd_gitops.py `
  --application edc-translation-staging `
  --environment approved_staging `
  --reviewed-by "<your-operator-id>" `
  --out .local-stack/argocd/argocd_gitops.json
```

---

## 3. Plug the artifact into the gate

Only after a **real** capture (and independent review — see section 5), point
the gate env var at the artifact. The script intentionally does **not** set
this for you.

```bash
export TRANSLATION_ARGOCD_EVIDENCE="$PWD/.local-stack/argocd/argocd_gitops.json"
```

PowerShell:

```powershell
$env:TRANSLATION_ARGOCD_EVIDENCE = "$PWD\.local-stack\argocd\argocd_gitops.json"
```

---

## 4. Confirm with the BHS CLI

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

- `bhs-check` reports per-requirement status; the `argocd-gitops` requirement
  should move from missing to `valid` once the env var points at a real,
  contract-conformant artifact.
- `bhs-run` evaluates the full rubric. A green `argocd-gitops` requirement is
  **necessary but not sufficient** for any BHS-100 claim — `claimable_100`
  stays false until every lane (including external operator/legal/human-review
  artifacts) is satisfied. Do not claim BHS 100 from this one artifact.

To prove the negative (gate correctly rejects non-evidence), point the env var
at the dry-run `*.sample.json` and run `bhs-check`: it must report the
`argocd-gitops` requirement as invalid.

---

## 5. Who can provide this / honesty statement

- **Operator / SRE** — must hold credentials to the approved ArgoCD instance
  and run the capture against a genuinely Synced+Healthy Application. They
  cannot manufacture sync/health/history; the script reads it live and fails
  closed otherwise.
- **Independent human reviewer** — must confirm the captured artifact and its
  `*.evidence/` transcripts before `TRANSLATION_ARGOCD_EVIDENCE` is exported in
  any gating context. The implementer of this harness must not be the reviewer.
- **Hardware** — none beyond cluster network access.
- **Legal** — not required for this specific evidence class (it is a deployment
  topology proof, not a contract/retention proof).

**Honest scope statement:** Running this capture and exporting
`TRANSLATION_ARGOCD_EVIDENCE` closes the ArgoCD/GitOps blocker **only with real
evidence** from an approved cluster — i.e. a live Application that is actually
Synced, Healthy, drift-protected (`selfHeal: true` / clean `argocd app diff`),
and has a recorded rollback revision. The dry-run sample, any local/kind/mock
cluster output, and any hand-edited artifact are **not** evidence and are
rejected by the strict gate. This artifact alone does **not** raise official BHS
to 100; it satisfies one production-evidence requirement among many.
