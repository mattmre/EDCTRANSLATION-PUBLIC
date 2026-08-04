# Runbook: Image Supply-Chain Evidence

Evidence class: `image_supply_chain`
Gate env var: `TRANSLATION_IMAGE_SUPPLY_CHAIN_EVIDENCE`
Requirement id (strict BHS): `image-supply-chain`
Capture script: `scripts/evidence-capture/capture_image_supply_chain.py`

This runbook produces the typed JSON evidence artifact the strict BHS gate
(`edc_translation/bhs_evidence.py`, requirement `image-supply-chain`) consumes.
The artifact attests, for one immutable container image digest:

| Control id | Tool | What it proves |
| --- | --- | --- |
| `sbom_generated` | `syft` | A real SBOM (SPDX-JSON) with >0 packages was generated for the digest. |
| `image_signature_verified` | `cosign verify` | The image signature verifies against a trusted signing identity, pinned to the sha256 digest. |
| `critical_vulnerabilities_resolved` | `grype` or `trivy` | A real vulnerability scan shows **0 unresolved CRITICAL** findings. |

It also records SLSA / build-provenance attestation verification
(`cosign verify-attestation --type slsaprovenance`) as supporting transcript
data.

## Honesty statement

This runbook closes the `image-supply-chain` production blocker **only with real
evidence**. The capture script fails closed: if `syft`, `cosign`, a scanner, the
image, or the signing identity is missing — or any command fails or returns no
data — it prints `MISSING: <prereq>` and exits `2`. It never fabricates,
stubs, or fills placeholder values. A `--dry-run` mode exists **only** to show
the artifact shape; the sample it writes is `mock: true` /
`environment: "local-staging-candidate"`, which the strict validator rejects.

## Who can provide this

- **Operator / release engineer**: a pinned, signed, pushed container image
  (`repo@sha256:...`), registry pull access, and the cosign signing identity
  (`--certificate-identity`, `--certificate-oidc-issuer`).
- **Release engineer**: the SLSA build-provenance attestation must already be
  attached to the image by the approved local release procedure so
  `cosign verify-attestation` succeeds.
- **Security reviewer (human)**: confirms 0 unresolved CRITICAL findings (or an
  accepted waiver) and is recorded as `--reviewed-by`.
- **Hardware / cluster**: none required for capture itself; this evidence is
  about the image artifact, not a running cluster.

## Prerequisites

Tools on `PATH` (verified via `shutil.which`, not a shell shim):

- `syft` (Anchore) — SBOM generation.
- `cosign` (Sigstore) — signature and attestation verification.
- `grype` (Anchore) **or** `trivy` (Aqua) — vulnerability scanning.
- Optional `crane` — only if `--image` is a tag and must be resolved to a digest.

Inputs:

- A digest-pinned, signed image reference: `registry/repo@sha256:<64-hex>`.
  (A tag works only if `crane` is installed to resolve the immutable digest.)
- The cosign signing identity to trust: certificate identity + OIDC issuer.
- Registry credentials configured for `syft` / `cosign` / scanner pulls
  (e.g. `docker login`, or `cosign login`, or cloud auth helpers).

Verify tools quickly:

```bash
for t in syft cosign grype trivy; do command -v "$t" && "$t" version | head -1; done
```

## Step-by-step

### 1. (Optional) Inspect the artifact shape with a dry run

This runs no tools and writes only a clearly-marked non-evidence sample:

```bash
python scripts/evidence-capture/capture_image_supply_chain.py \
  --dry-run \
  --out ./evidence/image_supply_chain.json
# writes ./evidence/image_supply_chain.json.sample.json (mock=true) and exits 0
```

The `.sample.json` is rejected by the strict gate — never export it.

### 2. Run the REAL capture

```bash
python scripts/evidence-capture/capture_image_supply_chain.py \
  --out ./evidence/image_supply_chain.json \
  --image "registry.internal/edc-translation@sha256:<64-hex-digest>" \
  --cert-identity "<approved signing identity>" \
  --cert-oidc-issuer "<approved OIDC issuer>" \
  --reviewed-by "<your-operator-or-security-id>" \
  --environment approved_staging   # or: production
```

On success the script:

- resolves and validates the immutable `sha256` digest,
- runs `syft`, `cosign verify`, the scanner, and `cosign verify-attestation`,
- writes the raw tool outputs under `./evidence/image_supply_chain_artifacts/`,
- writes the typed evidence JSON to `--out`,
- prints the exact `export` / `$env:` line to run next.

If anything is missing it prints `MISSING: <prereq>` and exits `2`. Fix the
prereq and re-run; do not hand-edit the artifact.

### 3. Point the gate env var at the real artifact

Run the command the script printed. For example:

```bash
# bash / zsh
export TRANSLATION_IMAGE_SUPPLY_CHAIN_EVIDENCE=/abs/path/to/evidence/image_supply_chain.json
```

```powershell
# PowerShell
$env:TRANSLATION_IMAGE_SUPPLY_CHAIN_EVIDENCE = "C:\abs\path\to\evidence\image_supply_chain.json"
```

The capture script does **not** set this variable for you. The operator sets it
only after a real capture.

### 4. Confirm with the BHS CLI

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

- `bhs-check` lists production requirement status; the `image-supply-chain`
  requirement should now show `valid: true` with reason
  `typed production evidence artifact validated`.
- `bhs-run` recomputes the bounded BHS manifest. `image-supply-chain` drops out
  of `strict_blockers`. Note: a single evidence class does not by itself make
  BHS 100 claimable — `claimable_100` stays `false` until **all** production
  evidence env vars validate **and** the manual reviewed score artifact exists.

## Failure modes (all fail closed, exit 2)

| `MISSING: ...` message | Fix |
| --- | --- |
| `required tool 'syft' not found on PATH` | Install syft. |
| `no vulnerability scanner found on PATH` | Install grype or trivy. |
| `image ref is not digest-pinned ... and 'crane' is not available` | Pass `repo@sha256:...` or install crane. |
| `cosign verification requires --cert-identity and --cert-oidc-issuer` | Provide the signing identity. |
| `command failed (exit N): cosign verify ...` | Image is unsigned or identity mismatch; fix signing. |
| `... found N unresolved CRITICAL vulnerabilities` | Remediate (or apply a reviewed waiver) and rebuild/rescan. |
| `--reviewed-by ... is required` | Supply the operator/reviewer id. |

## Local release prerequisites

GitHub Actions are not used in this repository. The operator runs the clean
local matrix and local image-inspection gate on the exact candidate SHA before
any release action. The policy preflight in
[`operator-unblock-packets.md`](../operator-unblock-packets.md) requires each
release choice explicitly and fails closed for any unsupported selection.

The currently implemented policy retains Python packages locally and permits no
PyPI publication. It requires an approved generic OIDC keyless-signing identity
if a signed image is later authorized. Choosing a different registry, visibility,
signing mode, or package destination requires a separate implementation change.

The local inspection gate neither pushes an image nor claims a signature,
provenance, or publication. Any authorized registry mutation must be performed
by the release operator from the reviewed candidate digest, then independently
scanned, signed, attested, and recorded by this runbook before a public tag can
be considered.

Any future local promotion procedure must be idempotent: an existing version
tag at the verified digest is a no-op, while an existing version tag at any
other digest must fail before mutation.
The workflow rechecks immediately before creation and again afterward. GHCR
does not expose an atomic compare-and-swap operation for tag creation, so
repository/environment concurrency controls and restricted package write access
remain required to prevent an external writer racing that narrow interval.
Candidate tags do not rely on this release-tag concurrency boundary because each
workflow execution receives a unique run ID/attempt namespace.
