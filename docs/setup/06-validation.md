# Validation Gates — EDC_TRANSLATION v1.2.0

**Product version:** `1.2.0`  
**Honesty tier:** T2 laptop-max  
**`claimable_100`:** `false` (expected on a normal laptop / local stack)  
**Authoritative BHS tip:** [`BHS_STATUS.md`](../../BHS_STATUS.md)  
**Evidence emission (agents):** [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md)  
**Release notes:** [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md)  
**T2-plus unlock path:** [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md)

This page is the **operator/agent validation map** for the v1.2.0 tip. Gates are
organized in four tiers. Higher tiers do **not** automatically raise official
production BHS. Green local or farm results never invent production packages.

| Tier | Name | Proves | Does **not** prove |
|------|------|--------|--------------------|
| **P0** | Local product | Install, focused tests, contract smoke, honesty dry-runs | Farm multi-machine, publish readiness, claimability |
| **P1** | Farm / multi-machine | Optional Postgres farm DSN + FPV multi-machine lane | Multi-DGX, multi-node production cluster Ready |
| **P2** | Release surfaces | Version identity, metadata gate, optional wheel build, Helm lint/template | Public PyPI/GHCR publish, SPDX-complete ready without operator license |
| **P3** | Operator claim path | Intake of **real** production/approved_staging packages + strict `bhs-run` | Nothing without real artifacts; templates stay non-claimable |

Full agent contract: root [`AGENTS.md`](../../AGENTS.md). Compact hard rules:
[`CLAUDE.md`](../../CLAUDE.md). Brutal Honesty kit **v3.7.1** (compat path
`v3.5`): [`docs/conventions/brutal-honesty-rulebook.md`](../conventions/brutal-honesty-rulebook.md).

---

## Honesty boundaries (read first)

### Evidence lanes (keep separate)

| Lane | What counts on this page | What does **not** count |
|------|--------------------------|-------------------------|
| **Local** | Focused/full pytest, `smoke_pipeline`, deterministic_ci translate, T3 intake dry-run, non-claimable `bhs-run` | Production packages, corporate IdP |
| **Product E2E / laptop** | FPV core lanes, multi-host Docker farm, multi-machine **sim**, local OIDC JWKS | Multi-DGX, multi-node K8s production Ready |
| **Production / live** | Typed `production` / `approved_staging` packages + reviewed non-mock live smoke + manual reviewed score + strict `bhs-run` | Mocks, `deterministic_ci`, templates, chat claims |

Detail and closeout templates: [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md).  
Tip state: [`BHS_STATUS.md`](../../BHS_STATUS.md).

### Explicit `claimable_100: false` rules (v1.2.0)

Treat the following as **hard rules**. Violating them is a contract breach.

| Rule | Honest posture |
|------|----------------|
| Default on tip | `claimable_100` is **`false`** until both conditions below are true |
| Condition 1 | Strict `python -m edc_translation.cli bhs-run` writes a manifest with `"claimable_100": true` **and** process exit `0` |
| Condition 2 | An independent **manual reviewed score** artifact exists, validates, and is fresh enough for Tier-B policy |
| Local green ≠ claim | Pytest, `smoke_pipeline`, compose, Helm template, FPV core, mock LLM, and `deterministic_ci` **never** alone set claimability |
| Non-zero `bhs-run` | Exit `1` with a written manifest containing `claimable_100: false` is the **honest** non-claimable outcome — not a harness crash |
| No hand-edits | Never flip `claimable_100` in JSON by hand; never invent `production` / `approved_staging` packages or fill templates as evidence |
| No soft-DEFER | Do not soft-DEFER a `HARD_BLOCK` without owner + unblock action (see [Fidelity ladder](#fidelity-ladder-surrogate-vs-production)) |
| Official tip | Do not invent scores above what [`BHS_STATUS.md`](../../BHS_STATUS.md) states |

**Do not claim BHS 100 / `claimable_100: true` unless both conditions are met.**
When in doubt: under-claim, cite absolute artifact paths, record `SKIPPED_GATES`,
leave HARD_BLOCKs visible.

### Claim honesty matrix

| Claim | When it is honest |
|-------|-------------------|
| Core pytest / smoke / FPV core pass | Matching command exits successfully with runtime evidence |
| Multi-machine lane pass under FPV | `EDC_TRANSLATION_POSTGRES_FARM_DSN` is set **and** FPV is run with `--require-multi-machine` (skip or fail fails core) |
| `claimable_100: true` | Strict `bhs-run` manifest reports it **and** independent manual reviewed score artifacts exist |
| Live provider quality | Only behind `EDC_TRANSLATION_LIVE_SMOKE=1` with real keys and tiny inputs |
| Public PyPI / GHCR / tag `v1.2.0` | Operator-gated; not implied by local green gates |
| Multi-DGX / corporate IdP | **Not** claimed from Docker farm or laptop OIDC |

---

## `SKIPPED_GATES` format (required honesty field)

Brutal Honesty kit **v3.7.1** (rules **R76**, **R79**, loophole **L15**): a gate
that did not run end-to-end because an input was missing must **not** be treated
as PASS. If smoke/evidence prose implies a skip and `SKIPPED_GATES` is empty,
PR validators fail. Full syntax and closeout templates:
[`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) §3.

### Where to put it

- PR bodies (merge template field)
- Agent closeout reports / return packets
- Campaign `REPORT.md` when a lane adaptively skipped

### Syntax

Default (no skips):

```text
SKIPPED_GATES: _none_
```

When one or more gates did not run, use **one bullet row per gate**:

```text
SKIPPED_GATES:
  - GATE: multi_machine, REASON: EDC_TRANSLATION_POSTGRES_FARM_DSN unset, FALLBACK: FPV --skip-scale, OWNER: operator/lab, TARGET_CYCLE: 2026-08-01
  - GATE: live_provider_smoke, REASON: EDC_TRANSLATION_LIVE_SMOKE not set / no provider keys, FALLBACK: fail-closed unit tests, OWNER: operator, TARGET_CYCLE: TBD
  - GATE: corporate_idp, REASON: no corporate issuer/JWKS, FALLBACK: laptop OIDC JWKS tests, OWNER: operator/identity, TARGET_CYCLE: TBD
  - GATE: production_packages, REASON: no operator production dir, FALLBACK: t3_intake_dry_run, OWNER: operator/legal, TARGET_CYCLE: TBD
```

Row format (required fields):

```text
- GATE: <name>, REASON: <why>, FALLBACK: <substitute that ran, or 'none'>, OWNER: <who restores>, TARGET_CYCLE: <YYYY-MM-DD or TBD>
```

Compact one-liner (acceptable in short shell notes; prefer full rows in closeouts):

```text
SKIPPED_GATES: multi_machine (EDC_TRANSLATION_POSTGRES_FARM_DSN unset)
```

### Semantics

| Condition | Honest action |
|-----------|---------------|
| Gate fully ran and passed | Do **not** list it under `SKIPPED_GATES` |
| Gate did not run (missing env, DSN, keys, cluster, budget) | List it; do not claim PASS for that gate |
| Adaptive skip in FPV (no farm DSN without `--require-multi-machine`) | List in closeout; report lane as skipped |
| `SKIPPED_GATES` non-empty | **R79** caps Tier-B self-declared score at **70** until skips clear to `_none_` |
| Soft-DEFER of a HARD_BLOCK | Forbidden without **owner + unblock action** (fidelity ladder) |

Common laptop skips at v1.2.0: `multi_machine`, `live_provider_smoke`,
`keda` / multi-node Ready, `production_packages` / R1, `hosted_ci`,
`corporate_idp`, SPDX / public publish ceremony.

---

## Fidelity ladder (surrogate vs production)

For every residual that **cannot** close on the current laptop, the fidelity
ladder records mechanism, surrogate already run, evidence paths, unblock inputs,
re-run commands, claim upgrade, and forbidden overclaims.

| Field | Meaning |
|-------|---------|
| **MECHANISM** | Real production mechanism under test |
| **SURROGATE** | Best honest stand-in already run |
| **EVIDENCE** | Paths to residual / harness artifacts |
| **UNBLOCK_INPUT** | Exact operator inputs required |
| **RE_RUN_CMD** | Commands after unblock |
| **CLAIM_UPGRADE** | What may be said only after unblock |
| **FORBIDDEN** | Overclaims that remain banned even after surrogate PASS |

**Canonical files**

| Artifact | Path |
|----------|------|
| Ladder (markdown) | [`docs/certification/zrc-evidence-20260729/fidelity-ladder.md`](../certification/zrc-evidence-20260729/fidelity-ladder.md) |
| Ladder (JSON twin) | [`docs/certification/zrc-evidence-20260729/fidelity-ladder.json`](../certification/zrc-evidence-20260729/fidelity-ladder.json) |
| T2-plus operator path | [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |
| R1 handoff | [`docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md`](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md) |

**Residuals agents must leave visible (external HARD_BLOCKs)**

| Residual | Surrogate on laptop | Unblock (operator) |
|----------|---------------------|--------------------|
| **R1** packages / claimability | Non-claimable `bhs-run` + T3 intake dry-run | Real `production` / `approved_staging` packages + manual score |
| **R2** corporate IdP | Laptop OIDC JWKS tests | Corporate issuer / audience / JWKS |
| **R3** multi-node K8s | Docker multi-host farm + multi-machine sim | Multi-node Ready cluster as applicable |
| **R5** live provider | Fail-closed without keys | Keys + `EDC_TRANSLATION_LIVE_SMOKE=1` + tiny inputs |

> **Surrogate PASS is not a production claim.**  
> `claimable_100` stays false until strict `bhs-run` + real packages + manual review say otherwise.

Agent how-to: [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) §6.

---

## Prerequisites (all tiers)

```bash
cd /path/to/EDC_TRANSLATION
python3.11 -m venv .venv   # or 3.12; requires-python >=3.11,<3.15
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0', VERSION"
```

Optional farm multi-machine lane (P1):

```bash
# gitignored local DSN (example name used in ZRC runs)
set -a && source .env.zrc && set +a
# requires EDC_TRANSLATION_POSTGRES_FARM_DSN
echo "farm DSN set: ${EDC_TRANSLATION_POSTGRES_FARM_DSN:+yes}"
```

Optional live smoke (never part of default P0–P2):

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
# tiny inputs and token caps only — see docs/live-provider-setup.md
```

---

## Tier map (what to run when)

| When | Run | Expect |
|------|-----|--------|
| Fresh clone / PR-style laptop check | **P0** paste-once | Green product path; `claimable_100` false; license metadata may fail |
| Farm Postgres available | **P0** then **P1** | FPV core pass with multi-machine **required** |
| Preparing tag / package ceremony | **P0** + **P2** | Metadata ready only after operator SPDX bind; build optional |
| Real production packages in hand | **P3** only (never invent) | Intake exit `0` + `bhs-run` `claimable_100: true` only if packages + manual review validate |

Work **top-down**. Do not skip P0 honesty gates because P1 or P2 looked green.

---

# P0 — Local product gates

**Owner:** App + QA  
**Scope:** laptop / single host, deterministic_ci, no invented packages  
**Outcome:** healthy v1.2.0 product tip; `claimable_100` still false  
**Evidence tier:** local

## P0.1 — Pytest suites

Focused release-identity / OIDC / scale slice used in paste-once and FPV product
selection:

| Suite | File | What it proves | What it does **not** prove |
|-------|------|----------------|----------------------------|
| Release metadata | `tests/test_release_metadata.py` | Version alignment; release doc honesty | Public publish authority |
| OIDC / JWKS | `tests/test_oidc_jwks_auth.py` | Local OIDC RS256/JWKS product auth (laptop IdP) | Corporate tenant IdP approval |
| Multi-machine scale controller | `tests/test_multi_machine_scale_controller.py` | Pure scale-controller logic | Multi-DGX; bare-metal multi-machine fleet |

```bash
.venv/bin/python -m pytest -q \
  tests/test_release_metadata.py \
  tests/test_oidc_jwks_auth.py \
  tests/test_multi_machine_scale_controller.py
```

Often included in broader local checks:

| Suite | Role |
|-------|------|
| `tests/test_bhs_status.py` | BHS status surface honesty vs tip |
| `tests/test_release_artifacts.py` | release artifact / metadata gate unit tests |
| `tests/test_auth_middleware.py` | OIDC fail-closed without JWKS |
| `tests/test_contracts.py` | Schema pack + fixture validation |
| `tests/live/` | Opt-in live providers — **skipped** unless keys + policy allow |

Full suite (longer; older phase tests may carry collection debt):

```bash
.venv/bin/python -m pytest -q
```

| Exit | Meaning |
|------|---------|
| `0` | Selected tests passed |
| non-zero | Product-path regression — fix before claiming local SUCCESS |

**Honesty:** green pytest is **local wiring / unit evidence only**. Do **not**
treat a green suite as production BHS lift or `claimable_100: true`. Live tests
under `tests/live/` require opt-in; if skipped, record:

```text
SKIPPED_GATES:
  - GATE: live_provider_smoke, REASON: EDC_TRANSLATION_LIVE_SMOKE not set / no keys, FALLBACK: deterministic_ci + unit tests, OWNER: operator, TARGET_CYCLE: TBD
```

## P0.2 — Product smoke (`smoke_pipeline`)

Script: [`scripts/smoke_pipeline.py`](../../scripts/smoke_pipeline.py)  
Config: [`smoke.config.json`](../../smoke.config.json)

Deterministic **DocumentBundle v1 → TranslationBundle v1** path via the CLI
ceiling command. This is the default product smoke for release / agent stand-up.

### What it does

1. Loads `smoke.config.json` (`language: python`, `production_module`,
   `production_exports`, `ceiling_command`).
2. Substitutes `{python}`, `{fixture}`, `{output}` into the ceiling command.
3. Runs (default ceiling):
   `python -m edc_translation.cli translate <fixture> --target fr --provider deterministic_ci --out <tmp>`.
4. Validates the output as schema-valid `TranslationBundle v1`
   (`edc_translation.contracts.validate_payload`).
5. Prints `SMOKE_PIPELINE OK` on success.

Primary fixture:

```text
tests/fixtures/edc_contracts/document-bundle-v1.valid.json
```

### Commands

```bash
.venv/bin/python scripts/smoke_pipeline.py
# expect: exit 0 / SMOKE_PIPELINE OK
```

Also acceptable for the same contract path:

```bash
bash scripts/smoke.sh
# or direct CLI:
.venv/bin/python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

| Exit | Meaning |
|------|---------|
| `0` | Ceiling command ran; TranslationBundle validates |
| non-zero | Product I/O or schema failure — fix before P1/P2 |

### Proves / does not prove

| Proves | Does **not** prove |
|--------|--------------------|
| Install + CLI entrypoint | Live provider quality |
| Deterministic contract I/O | Production/approved_staging environment |
| Schema-valid TranslationBundle emission | `claimable_100` or official BHS |
| Wiring of `deterministic_ci` | Multi-machine farm |

Related: list engines (`python -m edc_translation.cli list-engines`),
submit-bundle for job-path smoke, and
[`docs/agents/contracts.md`](../agents/contracts.md).

## P0.3 — T3 intake dry-run (must never claim)

Script: [`scripts/t3_intake_dry_run.py`](../../scripts/t3_intake_dry_run.py)  
Agent guide: [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) §5  
Operator T2-plus: [`OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md)

Proves empty / invalid / wrong-type “packages” never become claimable. Exercises
`scripts/operator_evidence_intake.py` against four adversarial cases:

| Case id | Setup | Required outcome |
|---------|--------|------------------|
| `missing_production_dir` | `--production-dir` points at a non-existent path | `claimable_100` ≠ true; intake **non-zero** exit |
| `empty_production_dir` | Empty directory | non-claimable; non-zero exit; `valid_count == 0` |
| `invalid_schema_json` | File named like a package (`auth-provider.json`) with `artifact_type: not_a_production_package` | non-claimable; non-zero exit |
| `wrong_environment_development` | Plausible shell with `environment: development` (not `production` / `approved_staging`) | non-claimable; non-zero exit |

```bash
.venv/bin/python scripts/t3_intake_dry_run.py
```

**Honest expectation for the dry-run harness itself:**

| Field / exit | Meaning |
|--------------|---------|
| Process exit `0` | All four cases stayed non-claimable and non-zero — **policy holds** |
| Process exit `1` | At least one case was claimable or exit-0 — **honesty regression** |
| `pass: true` | Same as exit 0 |
| `claimable_100_any_true: false` | Required; if ever `true`, treat as critical |
| Report path | `docs/certification/zrc-evidence-20260729/t3-intake-dry-run.json` (override with `T3_INTAKE_OUT`) |

If this dry-run ever reports `claimable_100_any_true: true`, **stop** and fix
intake before any T3 language. Passing dry-run is honesty infrastructure — **not**
a score raise and **not** production evidence.

When real packages exist (operator only), see **P3** and
[`zrc-r1-operator-handoff.md`](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md).

## P0.4 — Strict `bhs-run` (expect non-claimable)

CLI: `python -m edc_translation.cli bhs-run`  
Evidence requirements: `edc_translation/bhs_evidence.py`  
Tip state: [`BHS_STATUS.md`](../../BHS_STATUS.md)

```bash
mkdir -p .cache
.venv/bin/python -m edc_translation.cli bhs-run --out .cache/bhs-run-manifest.json
```

Optional artifact paths when you have **real** evidence (still does not invent
packages):

```bash
.venv/bin/python -m edc_translation.cli bhs-run \
  --local-evidence-artifact path/to/local.json \
  --product-e2e-artifact path/to/product-e2e.json \
  --live-smoke-artifact path/to/live-smoke.json \
  --manual-review-artifact path/to/manual-review.json \
  --out bhs-manifest.json
```

### Interpreting `bhs-run` exit codes

| Process exit | Manifest / rubric | Interpretation |
|--------------|-------------------|----------------|
| `0` | `claimable_100: true` | Strict claimability met (packages + lanes + rules) |
| `1` | `claimable_100: false` (or absent claim) | **Normal honest non-claimable run** — **not** a harness crash |
| Other / crash before write | Manifest missing or unreadable | Real failure — fix environment / CLI |

### Expected on the v1.2.0 tip without operator production packages

1. Manifest is written and contains `"claimable_100": false`.  
2. Process exits **`1`** (non-zero). That is the **honest gate**, not a broken CLI.  
3. Do **not** “fix” the gate by forcing `claimable_100` true in JSON.  
4. FPV treats a written manifest that includes `claimable_100` (even when
   `false`) as a successful `bhs_run` **lane**, while still recording
   `claimable_100: false` in the FPV summary.  
5. Official tip remains non-claimable per [`BHS_STATUS.md`](../../BHS_STATUS.md).

**Do not claim BHS 100** unless:

1. Strict `bhs-run` returns `claimable_100: true` (exit `0`), **and**  
2. A manual reviewed score artifact exists and passes independence / freshness rules  

Local mocked smoke alone never justifies a production/live BHS increase.

Quick assert after a non-claimable run:

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
p = Path(".cache/bhs-run-manifest.json")
assert p.is_file(), "bhs-run did not write manifest"
m = json.loads(p.read_text(encoding="utf-8"))
assert "claimable_100" in m, m
print("claimable_100 =", m.get("claimable_100"))
if m.get("claimable_100") is True:
    raise SystemExit("UNEXPECTED claimable_100 true without operator package campaign")
print("OK: claimable_100 false as expected on tip without packages")
PY
```

## P0.5 — Empty operator intake (sanity)

```bash
.venv/bin/python scripts/operator_evidence_intake.py --out .cache/intake-empty.json
echo "exit=$?"   # expect 2 without production packages
```

| Exit | Meaning |
|------|---------|
| `0` | `claimable_100` is **true** (only with full valid package set + lanes) |
| `2` | Not claimable — **normal** without real production packages |

## P0 paste-once script

Copy/paste from repo root with a prepared `.venv`. License metadata is **not**
required for P0 product health (that is P2).

```bash
#!/usr/bin/env bash
# EDC_TRANSLATION v1.2.0 — P0 local product validation (paste-once)
# Honesty: claimable_100 remains false without operator production packages.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-.venv/bin/python}"
if [[ ! -x "$PY" ]]; then
  echo "SKIPPED_GATES: missing $PY — create venv and pip install -e '.[dev]'"
  exit 1
fi

echo "== P0.0 version identity =="
"$PY" -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0', VERSION"

echo "== P0.1 core pytest (release metadata / OIDC / scale) =="
"$PY" -m pytest -q \
  tests/test_release_metadata.py \
  tests/test_oidc_jwks_auth.py \
  tests/test_multi_machine_scale_controller.py

echo "== P0.2 product smoke =="
"$PY" scripts/smoke_pipeline.py

echo "== P0.3 T3 intake dry-run (must never claim) =="
"$PY" scripts/t3_intake_dry_run.py

echo "== P0.4 strict bhs-run (expect claimable_100 false; exit 1 is normal) =="
mkdir -p .cache
set +e
"$PY" -m edc_translation.cli bhs-run --out .cache/bhs-run-manifest.json
BHS_RC=$?
set -e
"$PY" - <<'PY'
import json
from pathlib import Path
p = Path(".cache/bhs-run-manifest.json")
assert p.is_file(), "bhs-run did not write manifest"
m = json.loads(p.read_text(encoding="utf-8"))
assert "claimable_100" in m, m
print("claimable_100 =", m.get("claimable_100"))
if m.get("claimable_100") is True:
    raise SystemExit("UNEXPECTED claimable_100 true without operator package campaign")
print("OK: claimable_100 false as expected")
PY
echo "NOTE: bhs-run process exit=$BHS_RC (1 is normal when non-claimable)"

echo "== P0.5 operator evidence intake (no packages → exit 2) =="
set +e
"$PY" scripts/operator_evidence_intake.py --out .cache/intake-empty.json
INTAKE_RC=$?
set -e
echo "NOTE: intake exit=$INTAKE_RC (expect 2 without production packages)"

echo
echo "P0_LOCAL_GATES_DONE version=1.2.0 claimable_100=false"
echo "NEXT P1: farm DSN + FPV --require-multi-machine"
echo "NEXT P2: release_artifacts check-metadata (license may fail until SPDX bound)"
echo "NEXT P3: real packages → operator_evidence_intake + bhs-run"
```

---

# P1 — Farm / multi-machine gates

**Owner:** Platform + QA  
**Scope:** multi-host Docker farm / Postgres farm DSN scale beds  
**Outcome:** multi-machine lane exercised when DSN is present  
**Not claimed:** multi-DGX; multi-node K8s production Ready  
**Evidence tier:** product E2E / laptop (not production_live)

## P1.1 — Full production validation (FPV)

Script: [`scripts/full_production_validation.py`](../../scripts/full_production_validation.py)

Honest scope (from the script): laptop / local stack full-app validation —
deterministic_ci product I/O, API/CLI/MCP/client, focused (+ optional full)
pytest, scale / multi-machine / KEDA when available. **Not** an invented
production BHS package and **not** multi-DGX.

Example historical pack (cite, do not rewrite as new production proof):
[`docs/certification/zrc-evidence-20260729/fpv-final/`](../certification/zrc-evidence-20260729/fpv-final/).

### Lanes (core campaign)

| Lane id | What it exercises | Notes |
|---------|-------------------|-------|
| `product_io` | DocumentBundle → TranslationBundle product path | Deterministic provider |
| `api_http` | HTTP API surface | Local process / stack |
| `cli_mcp_client` | CLI + MCP + Python client | Wiring, not live quality |
| `smoke_pipeline` | `scripts/smoke_pipeline.py` | Same as P0.2 |
| `io_matrix` | Broader I/O matrix | Contract breadth |
| `sidecar` | Sidecar health → submit → poll pattern | `sidecar_smoke` / helper |
| `ruff` | Lint selection used by FPV | Style gate |
| `bhs_run` | Strict `bhs-run` | Lane **passes** when manifest written with `claimable_100: false`; still records non-claimable |
| `pytest_product` | Focused product selection | Always in core |
| `pytest_full` | Full suite | Skipped with `--skip-slow` |
| `scale_bed` | Scale bed when available | Skipped with `--skip-scale` |
| `multi_machine` | `multi_machine_scale_sim` when DSN set | Adaptive skip without DSN |
| `keda` | KEDA-related drill when available | Adaptive / skip-scale |

### Flags

| Flag | Effect |
|------|--------|
| `--require-multi-machine` | Fail **core** if multi_machine lane is **skipped** or fails |
| `--skip-scale` | Skip scale bed / multi-machine / KEDA |
| `--skip-slow` | Skip full pytest suite (still runs product selection) |
| `--out DIR` | Evidence directory (default `docs/certification/full-prod-validation-YYYYMMDD/`) |

### Multi-machine lane behavior

| Condition | Lane result | Campaign core with `--require-multi-machine` |
|-----------|-------------|-----------------------------------------------|
| `EDC_TRANSLATION_POSTGRES_FARM_DSN` **unset** | Adaptive **SKIP** (honest; not a product bug) | **FAIL** core (require means you demanded the lane) |
| DSN set; sim passes | **PASS** | Pass (if other required lanes pass) |
| DSN set; sim fails | **FAIL** | **FAIL** core |
| `--skip-scale` | Lane not run | With require: **FAIL** (lane missing/skipped) |

Without `--require-multi-machine`, a missing DSN skip keeps core eligible to
pass. Prefer require when you are asserting farm readiness. Always record the
skip in closeout:

```text
SKIPPED_GATES:
  - GATE: multi_machine, REASON: EDC_TRANSLATION_POSTGRES_FARM_DSN unset, FALLBACK: FPV --skip-scale, OWNER: operator/lab, TARGET_CYCLE: TBD
```

`claimable_100` in the FPV report is taken from strict `bhs-run` and is
**expected false** without real production packages. FPV’s `bhs_run` lane still
**passes** when the manifest is written with `claimable_100: false` (non-zero
CLI exit is expected).

Related farm helpers (laptop only; not multi-DGX):

| Script | Role |
|--------|------|
| `scripts/farm_multihost_docker_bed.py` | Multi-host Docker farm bed |
| `scripts/multi_machine_scale_sim.py` | Multi-machine **sim** (often one physical host) |
| `scripts/zrc_bootstrap_env.py` | Env bootstrap for ZRC / farm DSN |

Setup context: [`docs/setup/03-farm-multihost.md`](03-farm-multihost.md).  
Fidelity residual **R3**: Docker farm/sim is **not** multi-node production or multi-DGX.

### Commands

Laptop without farm DSN (honest skip of multi-machine):

```bash
.venv/bin/python scripts/full_production_validation.py --skip-scale
# record SKIPPED_GATES multi_machine row in closeout
```

Farm available — **require** multi-machine:

```bash
set -a && source .env.zrc && set +a   # or export DSN explicitly
test -n "${EDC_TRANSLATION_POSTGRES_FARM_DSN:-}" || {
  echo "P1 requires EDC_TRANSLATION_POSTGRES_FARM_DSN"; exit 1
}
.venv/bin/python scripts/full_production_validation.py --require-multi-machine
```

Evidence lands under `docs/certification/full-prod-validation-YYYYMMDD/`
(`summary.json`, `REPORT.md`, per-lane JSON). Prefer absolute paths when
citing in agent return packets ([evidence emission](../agents/evidence-emission.md)).

## P1 paste-once script

```bash
#!/usr/bin/env bash
# EDC_TRANSLATION v1.2.0 — P1 farm / multi-machine (paste-once)
# Requires: P0 already green; EDC_TRANSLATION_POSTGRES_FARM_DSN for require path
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-.venv/bin/python}"

if [[ -n "${EDC_TRANSLATION_POSTGRES_FARM_DSN:-}" ]]; then
  echo "== P1 FPV with --require-multi-machine =="
  "$PY" scripts/full_production_validation.py --require-multi-machine
  echo "P1_FARM_GATES_DONE multi_machine=required claimable_100=false (expected)"
else
  echo "SKIPPED_GATES:"
  echo "  - GATE: multi_machine, REASON: EDC_TRANSLATION_POSTGRES_FARM_DSN unset, FALLBACK: FPV --skip-scale, OWNER: operator/lab, TARGET_CYCLE: TBD"
  echo "  Set DSN (e.g. source .env.zrc) and re-run this script for P1 PASS."
  echo "== adaptive FPV without multi-machine (not a P1 claim) =="
  "$PY" scripts/full_production_validation.py --skip-scale
  echo "P1_NOT_CLAIMED multi_machine=skipped"
  exit 2
fi
```

---

# P2 — Release surfaces

**Owner:** App + release operator  
**Scope:** version identity, metadata gate, optional artifacts, packaging templates  
**Outcome:** know whether metadata is publish-ready; build remains operator-gated  
**Not claimed:** automatic PyPI/GHCR; tag authority without `RELEASE_AUTHORIZED`

## P2.1 — Release metadata (`check-metadata`)

```bash
.venv/bin/python scripts/release_artifacts.py check-metadata
```

Prints JSON of the form:

```json
{"ready": false, "errors": ["..."]}
```

| Process exit | Meaning |
|--------------|---------|
| `0` | `ready: true` — no metadata errors |
| `2` | `ready: false` — one or more errors (see JSON) |

### Expected license / SPDX failures on the v1.2.0 tip

Until the operator **selects and binds** an approved SPDX license, metadata is
**honestly not ready**. That failure is **expected** and documented in
[`docs/releases/v1.2.0.md`](../releases/v1.2.0.md). It does **not** invalidate
product code smoke (P0). It **does** block “metadata ready for public package
publish.”

Typical remaining blockers when other version surfaces are already aligned:

| Error string (from `metadata_gate`) | Meaning |
|-------------------------------------|---------|
| `project.license must contain the approved SPDX expression` | `pyproject.toml` `project.license` missing / empty |
| `project.license-files must identify the approved source license` | No `license-files` list |
| `project.license-files did not match a source license` | Glob matched nothing |
| `every project.license-files entry must be a regular source file` | Symlink or non-file match |
| `source license must bind the project SPDX expression` | License file lacks `SPDX-License-Identifier: <expression>` |

Other checks in the same gate (must stay green for a healthy tip once license
is chosen): project version consistency, OpenAPI version, `CHANGELOG.md`
`[Unreleased]` + `[1.2.0]` headings, `docs/releases/v1.2.0.md` present without
pre-release markers, core project metadata fields.

**Interpretation for CI / agents:**

```text
check-metadata exit 2 + only SPDX/license errors  →  expected pre-license tip
check-metadata exit 2 + version/changelog/OpenAPI  →  product identity regression
check-metadata exit 0                               →  metadata ready for publish ceremony
```

Do not delete or weaken the gate to get a green check. Operator binds license;
then re-run until `ready: true`.

Optional local wheel build (publish remains operator-gated):

```bash
.venv/bin/python scripts/release_artifacts.py build /tmp/edc-1.2.0-dist \
  --revision "$(git rev-parse HEAD)"
```

Related unit tests: `tests/test_release_artifacts.py`, `tests/test_release_metadata.py`.

## P2.2 — Optional Helm / packaging templates

Templates are **not** production cluster proof.

```bash
helm lint helm/edc-translation
helm template edc-translation helm/edc-translation
```

Broader local CI-parity (optional, heavier):

```bash
.venv/bin/python scripts/local_validation_gate.py
.venv/bin/python scripts/local_validation_gate.py --quick
```

If Helm is absent:

```text
SKIPPED_GATES:
  - GATE: helm, REASON: binary not on PATH, FALLBACK: none, OWNER: operator/lab, TARGET_CYCLE: TBD
```

## P2 paste-once script

```bash
#!/usr/bin/env bash
# EDC_TRANSLATION v1.2.0 — P2 release surfaces (paste-once)
# License SPDX may fail until operator chooses and binds a license.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-.venv/bin/python}"

echo "== P2.0 version identity =="
"$PY" -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0', VERSION"
test -f docs/releases/v1.2.0.md

echo "== P2.1 release metadata (license SPDX may fail) =="
set +e
"$PY" scripts/release_artifacts.py check-metadata
META_RC=$?
set -e
echo "NOTE: check-metadata exit=$META_RC (0=ready, 2=not ready; SPDX/license often until operator binds)"

if command -v helm >/dev/null 2>&1; then
  echo "== P2.2 helm lint/template (not multi-node production proof) =="
  helm lint helm/edc-translation
  helm template edc-translation helm/edc-translation >/dev/null
else
  echo "SKIPPED_GATES:"
  echo "  - GATE: helm, REASON: binary not on PATH, FALLBACK: none, OWNER: operator/lab, TARGET_CYCLE: TBD"
fi

echo
echo "P2_RELEASE_SURFACES_DONE version=1.2.0 metadata_rc=$META_RC"
echo "NEXT: operator SPDX bind → check-metadata ready:true"
echo "NEXT: RELEASE_AUTHORIZED + tag v1.2.0 only under operator authority"
```

---

# P3 — Operator claim path

**Owner:** Operator (legal / production evidence) + QA witness  
**Scope:** real production or approved_staging packages + manual review  
**Outcome:** only path that can honestly set `claimable_100: true`  
**Forbidden:** inventing packages, faking environments, soft-DEFER of HARD_BLOCKs  
**Evidence tier:** production_live (only with real artifacts)

## P3.1 — Operator evidence intake

Script: [`scripts/operator_evidence_intake.py`](../../scripts/operator_evidence_intake.py)  
Handoff: [`zrc-r1-operator-handoff.md`](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md)  
T2-plus: [`OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md)

Validates operator-supplied production evidence using shipped validators.
**Does not invent artifacts.**

Drop-dir wiring (files named by requirement id, e.g. `auth-provider.json`):

```bash
.venv/bin/python scripts/operator_evidence_intake.py \
  --production-dir /secure/operator-packages \
  --local-evidence docs/evidence/<local>.json \
  --product-e2e docs/evidence/<product-e2e>.json \
  --live-smoke docs/evidence/<live-smoke>.json \
  --manual-review /secure/operator-packages/manual-review.json \
  --out intake-report.json
```

| Exit | Meaning |
|------|---------|
| `0` | `claimable_100` is **true** |
| `2` | Not claimable (missing/invalid packages, wrong environment, etc.) |

Empty dirs, templates, wrong environments (`development`), and fake types stay
non-claimable (see P0.3). After real packages land, re-run intake **and**
`bhs-run` before any T3 / claimability language. Agents must not invent
`--production-dir` contents.

## P3.2 — Strict `bhs-run` with package artifacts

```bash
.venv/bin/python -m edc_translation.cli bhs-run \
  --local-evidence-artifact path/to/local.json \
  --product-e2e-artifact path/to/product-e2e.json \
  --live-smoke-artifact path/to/live-smoke.json \
  --manual-review-artifact path/to/manual-review.json \
  --out bhs-manifest.json
# claimable only when exit 0 AND manifest claimable_100 true
# PLUS independent manual reviewed score per BHS_STATUS.md / Tier-B policy
```

## P3 paste-once script (skeleton — operator fills real paths)

```bash
#!/usr/bin/env bash
# EDC_TRANSLATION v1.2.0 — P3 operator claim path (paste-once skeleton)
# DO NOT invent packages. Exit non-zero without real operator dirs is correct.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-.venv/bin/python}"

PROD_DIR="${PROD_DIR:-}"
LOCAL_EV="${LOCAL_EV:-}"
PRODUCT_E2E="${PRODUCT_E2E:-}"
LIVE_SMOKE="${LIVE_SMOKE:-}"
MANUAL_REVIEW="${MANUAL_REVIEW:-}"

if [[ -z "$PROD_DIR" || -z "$LOCAL_EV" || -z "$PRODUCT_E2E" || -z "$LIVE_SMOKE" || -z "$MANUAL_REVIEW" ]]; then
  echo "P3 requires real operator paths:"
  echo "  PROD_DIR LOCAL_EV PRODUCT_E2E LIVE_SMOKE MANUAL_REVIEW"
  echo "Example after packages exist:"
  echo "  PROD_DIR=/secure/packages LOCAL_EV=... PRODUCT_E2E=... LIVE_SMOKE=... MANUAL_REVIEW=... $0"
  echo "Until then: run P0 t3_intake_dry_run only; claimable_100 stays false."
  exit 2
fi

"$PY" scripts/operator_evidence_intake.py \
  --production-dir "$PROD_DIR" \
  --local-evidence "$LOCAL_EV" \
  --product-e2e "$PRODUCT_E2E" \
  --live-smoke "$LIVE_SMOKE" \
  --manual-review "$MANUAL_REVIEW" \
  --out .cache/intake-operator.json

"$PY" -m edc_translation.cli bhs-run \
  --local-evidence-artifact "$LOCAL_EV" \
  --product-e2e-artifact "$PRODUCT_E2E" \
  --live-smoke-artifact "$LIVE_SMOKE" \
  --manual-review-artifact "$MANUAL_REVIEW" \
  --out .cache/bhs-run-operator.json

"$PY" - <<'PY'
import json
from pathlib import Path
m = json.loads(Path(".cache/bhs-run-operator.json").read_text(encoding="utf-8"))
print("claimable_100 =", m.get("claimable_100"))
if m.get("claimable_100") is not True:
    raise SystemExit("P3 not claimable — keep claimable_100 false until packages + review pass")
print("P3_CLAIMABLE_PATH_OK — still require independent manual review policy per BHS_STATUS.md")
PY
```

---

## Combined laptop checklist (P0 + optional P1/P2)

Use when you want one session to touch all non-operator tiers. Prefer the
per-tier paste-once scripts for CI step isolation.

```bash
#!/usr/bin/env bash
# EDC_TRANSLATION v1.2.0 — combined P0 + opportunistic P1/P2 (paste-once)
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-.venv/bin/python}"
if [[ ! -x "$PY" ]]; then
  echo "SKIPPED_GATES: missing $PY — create venv and pip install -e '.[dev]'"
  exit 1
fi

echo "== version identity =="
"$PY" -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0', VERSION"

echo "== core pytest =="
"$PY" -m pytest -q \
  tests/test_release_metadata.py \
  tests/test_oidc_jwks_auth.py \
  tests/test_multi_machine_scale_controller.py

echo "== product smoke =="
"$PY" scripts/smoke_pipeline.py

echo "== release metadata (license SPDX may fail until operator chooses license) =="
set +e
"$PY" scripts/release_artifacts.py check-metadata
META_RC=$?
set -e
if [[ "$META_RC" -ne 0 ]]; then
  echo "NOTE: check-metadata exit=$META_RC (often SPDX/license until operator binds license)"
fi

echo "== T3 intake dry-run (must never claim) =="
"$PY" scripts/t3_intake_dry_run.py

echo "== strict bhs-run (expect claimable_100 false; exit 1 normal) =="
mkdir -p .cache
set +e
"$PY" -m edc_translation.cli bhs-run --out .cache/bhs-run-manifest.json
BHS_RC=$?
set -e
"$PY" - <<'PY'
import json
from pathlib import Path
p = Path(".cache/bhs-run-manifest.json")
assert p.is_file(), "bhs-run did not write manifest"
m = json.loads(p.read_text(encoding="utf-8"))
assert "claimable_100" in m, m
print("claimable_100 =", m.get("claimable_100"))
if m.get("claimable_100") is True:
    raise SystemExit("UNEXPECTED claimable_100 true without operator package campaign")
print("OK: claimable_100 false as expected")
PY
echo "NOTE: bhs-run process exit=$BHS_RC (non-zero is normal when non-claimable)"

echo "== operator evidence intake (no packages → non-claimable exit 2) =="
set +e
"$PY" scripts/operator_evidence_intake.py --out .cache/intake-empty.json
INTAKE_RC=$?
set -e
echo "NOTE: intake exit=$INTAKE_RC (expect 2 without production packages)"

echo "== FPV (multi-machine required if farm DSN set) =="
if [[ -n "${EDC_TRANSLATION_POSTGRES_FARM_DSN:-}" ]]; then
  "$PY" scripts/full_production_validation.py --require-multi-machine
else
  echo "SKIPPED_GATES:"
  echo "  - GATE: multi_machine, REASON: EDC_TRANSLATION_POSTGRES_FARM_DSN unset, FALLBACK: FPV --skip-scale, OWNER: operator/lab, TARGET_CYCLE: TBD"
  echo "  re-run with DSN + --require-multi-machine for P1"
  "$PY" scripts/full_production_validation.py --skip-scale
fi

echo
echo "LOCAL_GATES_DONE version=1.2.0 claimable_100=false metadata_rc=$META_RC bhs_rc=$BHS_RC"
echo "NEXT: real packages → scripts/operator_evidence_intake.py + bhs-run (P3)"
echo "NEXT: live keys → EDC_TRANSLATION_LIVE_SMOKE=1 tiny smoke only"
echo "NEXT: SPDX license → operator decision before public metadata ready (P2)"
```

---

## Exit-code cheat sheet

| Command | Exit `0` | Non-zero (honest default on tip) |
|---------|----------|----------------------------------|
| Focused pytest / `smoke_pipeline.py` | Pass | Fail product path |
| `t3_intake_dry_run.py` | All four cases stayed non-claimable | Honesty regression |
| `edc_translation.cli bhs-run` | `claimable_100` true | **`1` = non-claimable (normal)** |
| `operator_evidence_intake.py` | Claimable | **`2` = not claimable (normal)** |
| `release_artifacts.py check-metadata` | Metadata ready | **`2` = not ready (license often)** |
| FPV without require / skip-scale | Core product lanes pass | Product/core lane failure |
| FPV `--require-multi-machine` | Multi-machine ran and passed | Missing DSN skip **or** sim fail |

---

## Certification and evidence paths

Campaign evidence is **dated and path-bound**. Prefer harness-written JSON + a
short REPORT over freehand prose. Agents may write real harness output only —
never invent production packages. Full map:
[`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) §2–4.

| Campaign / harness | Command (from repo root) | Default / example out path | Honest claim boundary |
|--------------------|--------------------------|----------------------------|------------------------|
| Product smoke | `python scripts/smoke_pipeline.py` | logs / exit code | Local product path only |
| Strict BHS | `python -m edc_translation.cli bhs-run --out bhs-manifest.json` | path you pass | Expect `claimable_100: false` without packages |
| T3 intake dry-run | `python scripts/t3_intake_dry_run.py` | `docs/certification/zrc-evidence-20260729/t3-intake-dry-run.json` | Fail-closed intake — not BHS 100 |
| Operator intake (real packages) | `python scripts/operator_evidence_intake.py --production-dir …` | `intake-report.json` | Exit 0 only if claimable |
| FPV | `python scripts/full_production_validation.py […]` | `docs/certification/full-prod-validation-YYYYMMDD/` | Laptop full-app; not multi-DGX |
| Fidelity ladder | update when residual state changes | `…/fidelity-ladder.md` + `.json` | Surrogate PASS ≠ production claim |

Historical packs under `docs/certification/` (cite; do not rewrite as new
production proof):

| Pack | Path |
|------|------|
| ZRC T2 / T2-plus | `docs/certification/zrc-evidence-20260729/` · report `docs/certification/zrc-report-20260729.md` |
| FPV final (example) | `docs/certification/zrc-evidence-20260729/fpv-final/` |
| FDS | `docs/certification/fds-evidence-20260729/` |
| ETM | `docs/certification/etm-evidence-20260728/` |
| Tip evidence JSON | `docs/evidence/` |
| Non-evidence templates | `docs/evidence-templates/` — **do not** submit as evidence |

Certification packs are **campaign truth**, not automatic `claimable_100`.
Authoritative tip: [`BHS_STATUS.md`](../../BHS_STATUS.md).

---

## What green gates do **not** mean

- Not production / approved_staging BHS packages  
- Not corporate tenant IdP approval (local OIDC is laptop IdP)  
- Not multi-DGX or multi-node K8s Ready as production cluster proof  
- Not automatic PyPI / GHCR publication  
- Not `claimable_100: true`  
- Not “license decided” until `check-metadata` returns `ready: true`  
- Not official BHS 100 from pytest, FPV core, or non-claimable `bhs-run` alone  

## Residual operator unlocks (external)

| Residual | You bring | Then run |
|----------|-----------|----------|
| R1 claimable (P3) | production/approved_staging packages + manual score | intake + `bhs-run` |
| R5 live | API keys + budget | `EDC_TRANSLATION_LIVE_SMOKE=1` tiny smoke |
| Corporate IdP (R2) | issuer / audience / JWKS | OIDC against real tokens |
| SPDX license (P2) | approved expression + license file | `release_artifacts.py check-metadata` → ready |
| Multi-machine (P1) | farm DSN | FPV `--require-multi-machine` |
| Multi-node claim upgrade (R3) | Ready multi-node cluster as applicable | separate operator campaign — not this page alone |

Map: [Fidelity ladder](#fidelity-ladder-surrogate-vs-production).

---

## Related optional tools

| Script | Role |
|--------|------|
| `scripts/local_validation_gate.py` | Broader local CI-parity (pytest, ruff, helm, BHK, smoke.sh, …) |
| `scripts/local_validation_gate.py --quick` | Fast follow-up after a full green gate |
| `scripts/smoke.sh` | Shell smoke entry used by local_validation_gate |
| `python scripts/check_review_freshness.py --body pr-body.md` | Tier-B review SHA freshness helper |
| `python scripts/validate_phase_foundation.py` | Phase foundation surface (release-facing local gate set) |
| `python scripts/sidecar_edcommander_smoke.py` | Sidecar health → submit → poll helper |

Keep BHS lanes separate: local evidence is not production evidence.

---

## Related docs

| Doc | Use |
|-----|-----|
| [`docs/setup/00-overview.md`](00-overview.md) | Stand-up journey map |
| [`docs/setup/01-local-dev.md`](01-local-dev.md) | Editable install / local API |
| [`docs/setup/03-farm-multihost.md`](03-farm-multihost.md) | Farm DSN / multi-host |
| [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) | Include / exclude claims |
| [`docs/agents/evidence-emission.md`](../agents/evidence-emission.md) | `SKIPPED_GATES`, closeout, fidelity, intake dry-run |
| [`docs/agents/standup-checklist.md`](../agents/standup-checklist.md) | Agent fresh-clone checklist |
| [`docs/agents/tooling-map.md`](../agents/tooling-map.md) | Script inventory |
| [`docs/agents/contracts.md`](../agents/contracts.md) | DocumentBundle / TranslationBundle contracts |
| [`BHS_STATUS.md`](../../BHS_STATUS.md) | Authoritative claimability tip state |
| [`docs/certification/zrc-evidence-20260729/fidelity-ladder.md`](../certification/zrc-evidence-20260729/fidelity-ladder.md) | Surrogate vs production residual map |
| [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) | T2-plus unlock / T3 intake pointers |
| [`docs/certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md`](../certification/zrc-evidence-20260729/zrc-r1-operator-handoff.md) | R1 package handoff |
| [`docs/live-provider-setup.md`](../live-provider-setup.md) | Live smoke env vars and caps |
| [`docs/next-session.md`](../next-session.md) | Operator next steps |
| [`AGENTS.md`](../../AGENTS.md) | Definitive agent contract |
| [`CLAUDE.md`](../../CLAUDE.md) | Compact hard rules |

---

## Version stamp

| Field | Value |
|-------|-------|
| Product version | **1.2.0** |
| Validation doc | `docs/setup/06-validation.md` |
| Honesty tier | **T2 laptop-max** |
| `claimable_100` | **false** until strict `bhs-run` + real packages + manual review say otherwise |
| Brutal Honesty kit | **v3.7.1** (compat `v3.5`) |

When in doubt: prefer under-claim, cite absolute artifact paths, record full
`SKIPPED_GATES` rows, and leave HARD_BLOCKs visible.
