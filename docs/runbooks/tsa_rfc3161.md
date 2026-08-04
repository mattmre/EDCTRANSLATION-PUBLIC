# Runbook: RFC3161 TSA timestamp evidence (`TRANSLATION_TSA_URL`)

Evidence class: **`tsa_rfc3161`**. This runbook captures a REAL RFC3161
timestamp request/response round-trip over an evidence digest and produces the
typed production-evidence artifact that gates the BHS `live-tsa` requirement via
the `TRANSLATION_TSA_URL` environment variable.

This closes the `live-tsa` blocker **only** with real evidence: a genuine
round-trip against an approved Time-Stamp Authority (TSA), a verified RFC3161
token, and a reviewed legal/security approval reference. There is no shortcut.
The capture script fails closed and never fabricates digests, tokens, or a
"verified" result.

## What the strict gate requires

`edc_translation/bhs_evidence.py` (requirement `live-tsa`) validates that the
file pointed to by `TRANSLATION_TSA_URL`:

- has `artifact_type == "edc_translation_production_evidence"`,
- has `requirement == "live-tsa"`,
- has `status` in `{passed, approved}`,
- has `environment` in `{production, approved_staging}`,
- has non-blank `reviewed_by` and `timestamp`,
- has `controls` where every control has `passed == true`, a non-blank
  `evidence_ref`, and a non-blank `command`,
- includes the controls `tsa_url_reviewed`, `timestamp_roundtrip_verified`,
  and `legal_tsa_approval_recorded`.

The capture script emits exactly this shape and additionally records the richer
RFC3161 round-trip detail (request/response/token digests, ordered timestamps,
redacted command transcripts) under `rfc3161_roundtrip` and
`command_transcripts`.

## Prerequisites

Tools (the script fails closed with `MISSING: <tool>` if any are absent):

- `openssl` with the `ts` subcommand (RFC3161 query/reply/verify support).
- `curl` (HTTPS POST of the timestamp request).
- Python 3.11+ to run the capture script.

Inputs / credentials / human review (all real, none fabricated):

- An **approved production TSA endpoint** — HTTPS RFC3161 service URL. Supply
  via `--tsa-url` or `TRANSLATION_TSA_ENDPOINT_URL`.
- The **TSA CA / certificate chain** as a PEM file, used both for the HTTPS
  trust anchor and for `openssl ts -verify`. Supply via `--tsa-ca-file` or
  `TRANSLATION_TSA_CA_FILE`.
- The **evidence to be timestamped**: either the real evidence bundle file
  (`--digest-file`) or its SHA-256 (`--digest-hex sha256...`).
- A **reviewed legal/security TSA approval reference** (`--legal-approval-ref`).
  This is the artifact/ticket that records that legal and security approved this
  TSA endpoint for production evidence anchoring. The script will not invent it.
- A **named accountable reviewer/operator** (`--reviewed-by`).

## Who can provide this

- **Operator / platform owner**: the approved TSA endpoint URL, the TSA CA PEM,
  and network egress to the TSA from the capture host.
- **Legal / security**: the reviewed approval that the TSA endpoint is
  acceptable for production evidence anchoring (`--legal-approval-ref`), plus
  legal-hold and retention context tracked in the PHASE-42 acceptance packet.
- **Human reviewer**: signs off as `--reviewed-by` and, separately, produces the
  manual reviewed score artifact required before any BHS 100 claim.

No combination of local tests, mocks, or sample files substitutes for these.

## Step-by-step

### 0. Shape-test the artifact (no TSA contact)

```bash
python scripts/evidence-capture/capture_tsa_rfc3161.py \
  --dry-run \
  --out /tmp/tsa_rfc3161.json
```

This writes `/tmp/tsa_rfc3161.json.sample.json` with `mock: true` and
`environment: "local-staging-candidate"`. The strict `live-tsa` validator
**rejects** this sample — it is for inspecting the JSON shape only. Never point
`TRANSLATION_TSA_URL` at a `*.sample.json` file.

### 1. Real capture

```bash
python scripts/evidence-capture/capture_tsa_rfc3161.py \
  --out "$PWD/.local-stack/evidence/tsa_rfc3161.production.json" \
  --tsa-url   "https://<approved-production-tsa-host>/tsa" \
  --tsa-ca-file "/path/to/approved-tsa-ca-chain.pem" \
  --digest-file "/path/to/real-evidence-bundle" \
  --reviewed-by "<accountable-operator-or-reviewer>" \
  --legal-approval-ref "<reviewed-legal-security-tsa-approval-ref>" \
  --environment production
```

PowerShell form:

```powershell
python scripts/evidence-capture/capture_tsa_rfc3161.py `
  --out "$PWD\.local-stack\evidence\tsa_rfc3161.production.json" `
  --tsa-url "https://<approved-production-tsa-host>/tsa" `
  --tsa-ca-file "C:\path\to\approved-tsa-ca-chain.pem" `
  --digest-file "C:\path\to\real-evidence-bundle" `
  --reviewed-by "<accountable-operator-or-reviewer>" `
  --legal-approval-ref "<reviewed-legal-security-tsa-approval-ref>" `
  --environment production
```

Internally the script:

1. builds the timestamp request: `openssl ts -query -data <evidence> -sha256
   -cert` (nonce on by default);
2. POSTs it: `curl --data-binary @request.tsq --cacert <ca> <tsa-url>`;
3. parses the reply: `openssl ts -reply -in response.tsr -text` and extracts the
   token via `-token_out`;
4. verifies: `openssl ts -verify -data <evidence> -in response.tsr -CAfile
   <ca>` and requires `Verification: OK`;
5. records real SHA-256 digests for the message, request, response, and token,
   ordered ISO-8601 timestamps, and redacted command transcripts.

If any tool is missing, any command fails, the TSA does not grant the timestamp,
or verification is not OK, the script prints `MISSING: ...` / `FAILED: ...` and
exits non-zero **without writing** a real artifact.

### 2. Wire the artifact into the BHS gate (operator action)

The script prints the exact export to run. The capture script does **not** set
the variable for you.

```bash
export TRANSLATION_TSA_URL="$PWD/.local-stack/evidence/tsa_rfc3161.production.json"
```

```powershell
$env:TRANSLATION_TSA_URL = "$PWD\.local-stack\evidence\tsa_rfc3161.production.json"
```

### 3. Confirm

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-check` should now show the `live-tsa` requirement as present and valid (its
env `TRANSLATION_TSA_URL` resolves to a validated typed artifact). `bhs-run`
reflects it in the production lane requirement status.

## Honesty boundary

This artifact closes only the `live-tsa` evidence requirement, and only when the
captured round-trip is real and verified against the approved TSA chain. It does
**not** by itself produce a claimable BHS 100: the other production evidence
requirements, the product/E2E and live-smoke lanes, and a separate manual
reviewed score artifact remain required (see `BHS_STATUS.md` and
`edc_translation/bhs_evidence.py`). Do not claim BHS 100 unless the strict
`bhs-run` manifest returns `claimable_100: true`.
