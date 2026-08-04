# Runbook: CT2 model-directory production evidence (`TRANSLATION_CT2_MODEL_DIR`)

This runbook captures **real** CT2 model-directory provenance + a real
CTranslate2 load/translate smoke, assembles the gate-consumable evidence
artifact, and wires it into the strict BHS gate via `TRANSLATION_CT2_MODEL_DIR`.

> **Honesty statement.** Running this runbook closes the `ct2-model` blocker
> **only with real evidence**: a real approved CT2 model directory, a real
> `sha256sum` of `model.bin` that matches `provenance.json`, a real
> `ctranslate2` load + translate, and independent provenance/license review
> references. If any of these is absent the capture script **fails closed**
> (`MISSING: <prereq>`, exit 2) and emits nothing. Local tests, mocked
> providers, or the `--dry-run` sample **never** raise the production/live BHS
> lane.

---

## 1. What the gate requires

The strict gate (`edc_translation.bhs_evidence`) reads the JSON file pointed to
by `TRANSLATION_CT2_MODEL_DIR` and accepts it only when **all** of the following
hold (`_typed_artifact_invalid_reason` for `ct2-model`):

- `artifact_type` = `edc_translation_production_evidence`
- `requirement` = `ct2-model`
- `status` ∈ {`passed`, `approved`}
- `environment` ∈ {`production`, `approved_staging`}
- `reviewed_by` and `timestamp` are non-empty
- `controls` is a list where every control has `passed: true`, a non-empty
  `evidence_ref`, and a non-empty `command`, and the control `id`s cover:
  - `model_directory_validated`
  - `model_provenance_verified`
  - `model_license_approved`

The capture script embeds the **real** captured digests and runtime-smoke
transcript into those controls and into non-gate metadata blocks
(`model_digest_provenance`, `runtime_load_translation_smoke`) for human review.

The deeper PHASE-23 acceptance packet
(`docs/evidence-templates/ct2-model-directory-runtime-acceptance-packet.template.json`)
— registry activation/swap, independent review, PR/check refs — remains a
separate operator/legal/human-reviewed artifact. This script captures the
machine-verifiable runtime/provenance portion and **refers** to the review
artifacts by ref; it does not fabricate those approvals.

---

## 2. Prerequisites

**Tools (must be on PATH; the script fails closed otherwise):**

- `python` (or `python3`) with the `ctranslate2` package importable
  (`python -c "import ctranslate2"`).
- `sha256sum` (GNU coreutils; on Windows it ships with Git for Windows under
  `…\Git\usr\bin\sha256sum.exe`).

**Model + hardware:**

- An **approved** CT2 model directory containing all required files:
  `model.bin`, `config.json`, `source.spm`, `target.spm`, `provenance.json`.
- `provenance.json` must contain non-empty: `weights_sha256`, `license`,
  `runtime_version`, `slsa_provenance_uri`, `intoto_attestation_sha256`,
  `sbom_sha256`. The three hash fields must be 64-hex SHA-256 digests, and
  `weights_sha256` must equal `sha256sum model.bin`.
- A machine able to load the model on CPU with CTranslate2 (the smoke runs on
  `device='cpu'`; use a GPU host if the model requires it and adjust the smoke).

**Review references (provided by humans, not this script):**

- `--provenance-review-ref`: an independent review confirming the model
  provenance / SLSA / in-toto / SBOM digests.
- `--license-review-ref`: an operator/legal review approving the license for
  production use (non-commercial licenses are rejected automatically).

---

## 3. Who can provide this

| Input | Owner |
| --- | --- |
| Approved CT2 model directory + `provenance.json` digests | Model / ML engineering operator |
| SLSA / in-toto / SBOM attestations | Supply-chain / release engineering |
| License approval for production (`--license-review-ref`) | Legal |
| Provenance review sign-off (`--provenance-review-ref`) | Independent (Tier-B) human reviewer |
| Load/translate host (CPU/GPU) | Platform / hardware operator |

This runbook produces evidence **only** when those owners have supplied the
real artifacts. There is no path to a passing gate without them.

---

## 4. Inspect the artifact shape (no evidence produced)

```bash
python scripts/evidence-capture/capture_ct2_model_dir.py \
  --dry-run --out artifacts/ct2_model_dir.json
```

This writes `artifacts/ct2_model_dir.json.sample.json` — a clearly-marked
NON-EVIDENCE sample (`mock: true`, `environment: "local-staging-candidate"`).
The strict gate **rejects** it. Use it only to see the JSON shape.

---

## 5. Capture real evidence

Run on the host that has the approved model directory and the `ctranslate2`
runtime:

```bash
python scripts/evidence-capture/capture_ct2_model_dir.py \
  --out artifacts/ct2_model_dir.json \
  --model-dir /path/to/approved-ct2-model-dir \
  --engine-id local_ct2_opus \
  --model-id <approved-model-id> \
  --reviewed-by <operator-identity> \
  --environment approved_staging \
  --provenance-review-ref evidence://review/ct2-provenance/<id> \
  --license-review-ref evidence://legal/ct2-license/<id>
```

(`--model-dir` may instead be supplied via the `CT2_MODEL_DIR` environment
variable. `--environment` must be `production` or `approved_staging`.)

The script will, in order, fail closed (`MISSING: …`, exit 2) if any step
cannot be satisfied:

1. `python`/`python3`, `sha256sum`, and the `ctranslate2` runtime are present.
2. All required review args are supplied and the environment is valid.
3. The model directory exists and contains all required files.
4. `provenance.json` parses and has all required, non-placeholder fields with
   valid SHA-256 hash fields.
5. `sha256sum model.bin` is recomputed and **matches** `weights_sha256`.
6. The license is **not** non-commercial.
7. A **real** `ctranslate2.Translator` load succeeds and a translate batch
   returns non-empty output.
8. The assembled artifact is re-validated against the real gate validator (when
   the package is importable) before it is written.

On success it prints the exact env-var export the operator must run. No
artifact is ever written on failure.

---

## 6. Wire it into the gate and confirm

> Do this **only after** independent review of the captured artifact. The
> capture script intentionally does **not** set `TRANSLATION_CT2_MODEL_DIR`.

```bash
# bash / POSIX
export TRANSLATION_CT2_MODEL_DIR=/abs/path/to/artifacts/ct2_model_dir.json
```

```powershell
# PowerShell
$env:TRANSLATION_CT2_MODEL_DIR = "D:\abs\path\to\artifacts\ct2_model_dir.json"
```

Then confirm the gate consumes it:

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

- `bhs-check` should now show the `ct2-model` / `TRANSLATION_CT2_MODEL_DIR`
  requirement as `valid` (no longer in `production_live.missing`).
- `bhs-run` still reports `claimable_100: false` until **every** production
  evidence requirement plus the manual reviewed score artifact are present.
  Closing this one blocker does not by itself claim BHS 100.

---

## 7. Fail-closed guarantees (summary)

- Missing tool / model file / digest mismatch / failed CT2 load /
  non-commercial license / missing review ref ⇒ `MISSING: <prereq>` on stderr,
  exit 2, **no artifact written**.
- `--dry-run` ⇒ clearly-marked non-evidence `*.sample.json` the strict gate
  rejects, exit 0.
- The script never sets `TRANSLATION_CT2_MODEL_DIR`, never weakens the
  validator, and never fabricates digests, smoke results, or approvals.
