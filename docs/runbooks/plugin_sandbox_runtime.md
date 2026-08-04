# Runbook: Plugin sandbox runtime escape-probe + seccomp evidence

Captures the `plugin-sandbox` production evidence artifact consumed by the strict
BHS gate via `PLUGIN_SANDBOX_RUNTIME_PROOF`.

The artifact proves the plugin sandbox **contains** escape attempts and enforces
a syscall policy, all from **real** runtime output:

1. **Filesystem escape probe** — writing outside the allowed paths and reading a
   host-only path (`/proc/1/environ`) from inside the sandbox are **denied**.
2. **Network escape probe** — egress from inside the sandbox to a known **denied**
   destination is blocked.
3. **Process escape probe** — the plugin process runs **non-root** and a
   new-namespace escape (`unshare --user --pid`) is **denied**.
4. **Env-secret escape probe** — no host secret-like env keys (TOKEN/SECRET/
   PASSWORD/API_KEY/…) leak into the sandbox. The probe records **key names
   only**, never any value.
5. **Seccomp / syscall policy proof** — a blocked syscall (`unshare`) is rejected
   with `EPERM` under `strace`, proving the seccomp filter is enforced.

The strict gate validator (`edc_translation/bhs_evidence.py`,
`_typed_artifact_invalid_reason`) requires the artifact to be typed JSON with
`artifact_type=edc_translation_production_evidence`, `requirement=plugin-sandbox`,
`status` in `{passed, approved}`, `environment` in `{production,
approved_staging}`, a non-empty `reviewed_by` and `timestamp`, and a `controls`
list whose `id`s cover `sandbox_enabled`, `filesystem_isolated`, and
`network_policy_enforced`, each with `passed=true`, a non-empty `evidence_ref`,
and a non-empty `command`.

> The richer PHASE-44 acceptance packet
> (`docs/evidence-templates/plugin-sandbox-syscall-runtime-acceptance-packet.template.json`,
> validated by
> `edc_translation/plugin_sandbox_syscall_runtime_acceptance_packet.py`) wraps the
> same probes with reviewer, attestation, ledger, and PR bindings for full
> PHASE-44 closure. The capture here produces the **gate-shaped** typed artifact
> the `PLUGIN_SANDBOX_RUNTIME_PROOF` env var actually reads; the probe digests it
> emits feed the acceptance packet.

## Prerequisites

This evidence can only be captured against a **real Linux sandbox runtime**. It
cannot be produced on a bare developer workstation (and never on Windows). Choose
one mode:

### `--mode kubectl` (recommended for production)

- **Tools:** `kubectl` on `PATH`. The in-sandbox probes use `sh`/`/dev/tcp` and
  `strace`; `strace` must be present in the sandbox image (or run from a debug
  container that shares the same `runtimeClass`/seccomp scope).
- **Cluster / credentials:** a kubeconfig whose current context points at the
  **production or approved-staging** cluster, with permission to `get pod`,
  `get pods`, and `exec` into the sandboxed plugin pod.
- **Sandbox runtime:** the plugin pod must declare a dedicated
  `runtimeClassName` (e.g. `gvisor`, `kata-containers`). A pod on the default
  runtime cannot prove a dedicated plugin sandbox and the script fails closed.
- **Running workload:** at least one `Running` pod matching `--pod-selector`.
- **Denied target:** a `host:port` the sandbox must NOT reach (e.g. the cloud
  metadata endpoint `169.254.169.254:80`).

### `--mode oci` (local hardware with a container runtime)

- **Tools:** `docker` or `podman` on `PATH`; `strace` inside `--image`.
- **Hardware:** a Linux host with a working OCI runtime and seccomp support.
- **Inputs:** `--image` (the plugin sandbox image) and `--seccomp-profile` (the
  JSON profile applied; the script launches with `--cap-drop ALL`,
  `--security-opt no-new-privileges`, `--read-only`, and `seccomp=<profile>`).
- **Denied target:** as above.

If any prerequisite is absent — tool not found, no cluster context, no
`runtimeClassName`, no `strace`, an ambiguous probe, or an escape that is **not**
contained — the capture script **fails closed** (`MISSING: <prereq>` on stderr,
exit 2) and writes no artifact. It never fabricates values. An escape probe that
is not denied is a real security failure and intentionally aborts the capture.

## Step-by-step

1. Confirm you are targeting the intended sandbox runtime:

   ```bash
   # kubectl mode
   kubectl config current-context
   kubectl get pods -n edc-translation -l app=edc-translation-plugin-sandbox
   kubectl get pod <pod> -n edc-translation -o jsonpath='{.spec.runtimeClassName}'
   ```

2. Run the capture script.

   `--mode kubectl` (bash):

   ```bash
   python scripts/evidence-capture/capture_plugin_sandbox_runtime.py \
     --out .local-stack/evidence/plugin-sandbox-runtime.json \
     --mode kubectl \
     --namespace edc-translation \
     --pod-selector app=edc-translation-plugin-sandbox \
     --deny-host 169.254.169.254:80 \
     --allowed-write-path /tmp \
     --environment production \
     --reviewed-by "<security-operator-identity>"
   ```

   `--mode kubectl` (PowerShell):

   ```powershell
   python scripts/evidence-capture/capture_plugin_sandbox_runtime.py `
     --out .local-stack/evidence/plugin-sandbox-runtime.json `
     --mode kubectl `
     --namespace edc-translation `
     --pod-selector app=edc-translation-plugin-sandbox `
     --deny-host 169.254.169.254:80 `
     --allowed-write-path /tmp `
     --environment production `
     --reviewed-by "<security-operator-identity>"
   ```

   `--mode oci` (bash):

   ```bash
   python scripts/evidence-capture/capture_plugin_sandbox_runtime.py \
     --out .local-stack/evidence/plugin-sandbox-runtime.json \
     --mode oci \
     --image registry.example.com/edc-translation/plugin-sandbox:<tag> \
     --seccomp-profile deploy/seccomp/plugin-sandbox.json \
     --deny-host 169.254.169.254:80 \
     --allowed-write-path /tmp \
     --environment production \
     --reviewed-by "<security-operator-identity>"
   ```

   On success it prints the exact `export` / `$env:` line for the next step. If
   any probe cannot be proven from real output, it prints `MISSING: ...` and
   exits 2 — fix the underlying runtime condition rather than the artifact.

3. Inspect artifact shape WITHOUT a runtime (optional, non-evidence):

   ```bash
   python scripts/evidence-capture/capture_plugin_sandbox_runtime.py \
     --out /tmp/plugin_sandbox_runtime.json --dry-run
   ```

   This writes `/tmp/plugin_sandbox_runtime.json.sample.json` marked
   `mock: true` and `environment: local-staging-candidate`. The strict validator
   **rejects** that environment, so the sample can never count as evidence. Do
   not export it.

## Plug the artifact into the gate

After a **real** capture, export the artifact path (the script prints these):

```bash
export PLUGIN_SANDBOX_RUNTIME_PROOF=.local-stack/evidence/plugin-sandbox-runtime.json
```

```powershell
$env:PLUGIN_SANDBOX_RUNTIME_PROOF = ".local-stack/evidence/plugin-sandbox-runtime.json"
```

The capture script does **not** set this variable for you — that is the
operator's deliberate action, taken only after a real capture.

## Confirm with the BHS CLI

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

- `bhs-check` lists production evidence prerequisites and their validity. The
  `plugin-sandbox` requirement (env `PLUGIN_SANDBOX_RUNTIME_PROOF`) should report
  `valid: true` once the env var points at a real, passing artifact.
- `bhs-run` runs the lane-separated rubric. `plugin-sandbox` becoming valid
  clears one `production_live` blocker in the runtime-and-security lane; it does
  **not** by itself raise the official BHS score. `claimable_100` stays false
  until every production requirement is met AND the manual reviewed score
  artifact exists.

## Who can provide this

- **Operator / SRE:** runs the capture against the production / approved-staging
  cluster (kubectl mode) or the hardened local OCI host (oci mode); holds the
  kubeconfig / container runtime access.
- **Security / platform reviewer:** confirms the denied target, allowed write
  paths, the `runtimeClass`/seccomp profile, and the escape-containment
  expectations; recorded in `reviewed_by`.
- **Hardware:** oci mode needs a Linux host with seccomp; kubectl mode needs the
  sandbox runtime (gVisor/Kata) installed on the cluster nodes.
- **Human reviewer:** the named `reviewed_by` security/operator identity. Full
  PHASE-44 closure additionally needs the **independent** manual reviewed score
  artifact (separate from this capture).

## Honest statement

This runbook closes the `plugin-sandbox` blocker **only with real evidence**
captured from a live sandbox runtime where every escape probe is observed denied
and the seccomp filter is observed enforced. The `--dry-run` sample is shape-only
and is intentionally rejected by the strict validator. Local tests, mocked
output, or a hand-edited artifact do not satisfy the gate and must never be
exported via `PLUGIN_SANDBOX_RUNTIME_PROOF`. Passing this gate raises only local
evidence for the production lane blocker; it does not by itself make BHS 100
claimable.
```
