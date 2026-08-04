# Release and publish — EDC_TRANSLATION v1.2.0

**Audience:** operators and agents preparing a **local** release-candidate
package for product identity `1.2.0`.  
**Product version:** `1.2.0`  
**Suggested tag (operator only):** `v1.2.0`  
**`claimable_100`:** `false` (local package smoke does not invent production
packages)  
**Release identity:** [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md)

This page covers **atomic version alignment**, **`scripts/release_artifacts.py`
gates**, the **SPDX / `check-metadata` operator gate**, and **local
wheel/sdist build**. It does **not** authorize a public PyPI/GHCR publish, a
git tag, or a claimability lift. There is **no auto-publish**. Publication
remains operator-gated.

| You need… | Section |
|-----------|---------|
| Version surfaces that must stay at `1.2.0` | [Atomic version surfaces](#atomic-version-surfaces-120) |
| Metadata / build / smoke tooling | [`release_artifacts.py`](#tooling-scriptsrelease_artifactspy) |
| Fail-closed metadata + SPDX | [Gate A](#gate-a--metadata-check-metadata) · [Gate B](#gate-b--spdx-license-operator-gate) |
| Local package proof | [Gate C](#gate-c--local-wheel--sdist-build) · [Gate D](#gate-d--isolated-artifact-smoke-smoke) |
| Why hosted CI is not the default | [GitHub Actions billing is external](#github-actions-billing-is-external) |
| Why nothing ships by itself | [No auto-publish](#no-auto-publish-without-operator) |

Validation map for broader gates: [`06-validation.md`](06-validation.md) (P2).

---

## Honesty boundaries (read first)

| Claim | When it is honest |
|-------|-------------------|
| Atomic surfaces aligned at `1.2.0` | After focused metadata tests / `check-metadata` version checks pass |
| Local wheel/sdist built from a clean revision | After `release_artifacts.py build` succeeds against that SHA |
| Isolated install smoke of that artifact | After `release_artifacts.py smoke` exits 0 |
| Metadata ready for public package publish | Only when `check-metadata` returns `ready: true` (includes SPDX license) |
| Public PyPI / GHCR / marketing release | Only with explicit operator authority and `RELEASE_AUTHORIZED=true` |
| Git tag `v1.2.0` | Operator-only; agents and local green gates must not cut it |
| Hosted GitHub Actions as the authoritative release gate | **Never by default** — billing/spend is external; local matrix is authoritative |
| Production BHS 100 / `claimable_100=true` | Never from packaging alone — see [`BHS_STATUS.md`](../../BHS_STATUS.md) |

Local green packaging proves **source-bound artifacts on a laptop**, not
production readiness and not multi-DGX.

---

## Atomic version surfaces (`1.2.0`)

Canonical product version for this tip is **`1.2.0`**. Runtime identity is a
single string:

```text
edc_translation.version.VERSION == "1.2.0"
```

These five surfaces are the **atomic release identity set**. They must move
together; partial bumps are a product identity regression. Enforced by
`tests/test_release_metadata.py` (core alignment) and
`scripts/release_artifacts.py check-metadata` (full metadata gate including
OpenAPI + CHANGELOG):

| # | Surface | Path / field | Expected at tip |
|---|---------|--------------|-----------------|
| 1 | Project metadata | `pyproject.toml` → `project.version` | `1.2.0` |
| 2 | Runtime constant | `edc_translation/version.py` → `VERSION` | `1.2.0` |
| 3 | Helm chart + image | `helm/edc-translation/Chart.yaml` → `version` + `appVersion`; `values.yaml` → `image.tag` | `1.2.0` |
| 4 | OpenAPI artifact | `docs/api/openapi.json` → `info.version` | `1.2.0` |
| 5 | Changelog | `CHANGELOG.md` | `## [1.2.0]` **and** retained `## [Unreleased]` |

### Extended surfaces (same identity line)

Also expected to match `1.2.0` when present; checked by metadata tests and/or
`check-metadata`:

| Surface | Path / field |
|---------|----------------|
| Installed distribution | `importlib.metadata.version("edc-translation")` |
| API app | FastAPI `app.version` |
| MCP HTTP app | MCP HTTP app version |
| Ansible default image | `ansible/group_vars/all.yml` → `edc_image.tag` |
| Release notes | `docs/releases/v1.2.0.md` (identifies `v1.2.0`; no pre-release markers) |
| Engine / provider metadata | runtime version fields defaulting from product identity |

Quick local probe after editable install:

```bash
.venv/bin/python -c "from edc_translation.version import VERSION; assert VERSION=='1.2.0'"
.venv/bin/python -m pytest -q tests/test_release_metadata.py
.venv/bin/python scripts/release_artifacts.py check-metadata
# exit 2 + SPDX-only errors is expected until the operator binds a license
```

Numeric product identity **is not** publication authority. See
[`docs/releases/v1.2.0.md`](../releases/v1.2.0.md).

---

## Tooling: `scripts/release_artifacts.py`

Primary operator script for package gates. Useful subcommands:

| Command | Purpose |
|---------|---------|
| `check-metadata` | Fail-closed metadata gate (atomic + extended version surfaces, changelog, notes, **SPDX**, packaging fields) |
| `check-tag <tag>` | Tag must equal `v{project.version}` (e.g. `v1.2.0`) |
| `check-policy` | Validates explicit `RELEASE_*` env choices against supported release path |
| `build <dir> --revision <sha>` | Build wheel + sdist from a clean git export of that full SHA |
| `manifest <dir> --revision <sha> --output <json>` | Inventory built artifacts |
| `wheelhouse <dir> --install-profile base\|ct2\|production` | Offline dependency wheelhouse |
| `wheelhouse-manifest ...` | Inventory wheelhouse |
| `smoke <artifact> --wheelhouse ... --wheelhouse-manifest ... --install-profile ...` | Isolated install + uninstall smoke |

Install profiles: `base`, `ct2`, `production` (extras wired in the script).

Reference **local** parity flow (not hosted CI):
`scripts/local_ci_parity_matrix.sh` (build → manifest → wheelhouse → smoke).
That matrix states GitHub Actions are intentionally not used for this
repository; see [GitHub Actions billing is external](#github-actions-billing-is-external).

---

## Gate A — Metadata (`check-metadata`)

```bash
cd /path/to/EDC_TRANSLATION
.venv/bin/python scripts/release_artifacts.py check-metadata
```

Prints JSON:

```json
{"ready": false, "errors": ["..."]}
```

| Process exit | Meaning |
|--------------|---------|
| `0` | `ready: true` — no metadata errors |
| `2` | `ready: false` — one or more errors (see JSON) |

### What it checks (summary)

- Semver `project.version` and matching **atomic surfaces**: runtime
  `VERSION`, Helm chart/`appVersion`/`image.tag`, OpenAPI `info.version`,
  `CHANGELOG.md` (`## [Unreleased]` + `## [{version}]`)
- Extended: Ansible image tag; final notes at `docs/releases/v{version}.md`
  without `NOT RELEASED` / `FINAL VALIDATION PENDING`
- No direct-URL (non-PEP 508 index) project/build requirements
- Core project fields present (`name`, `description`, `readme`,
  `requires-python`, `urls`)
- **SPDX license binding** (operator gate — see Gate B)

### Honest expectation at v1.2.0 tip

`check-metadata` may remain **non-ready** until the operator selects and binds
an approved SPDX license. That failure is **expected** and documented in
[`docs/releases/v1.2.0.md`](../releases/v1.2.0.md). It does **not** invalidate
product smoke or contract path tests. It **does** block “metadata ready for
public package publish.”

Typical remaining blockers when atomic version surfaces already align:

| Error string | Meaning |
|--------------|---------|
| `project.license must contain the approved SPDX expression` | `pyproject.toml` `project.license` missing / empty |
| `project.license-files must identify the approved source license` | No `license-files` list |
| `project.license-files did not match a source license` | Glob matched nothing |
| `every project.license-files entry must be a regular source file` | Symlink or non-file match |
| `source license must bind the project SPDX expression` | License file lacks matching `SPDX-License-Identifier` |

**Interpretation for CI / agents:**

```text
check-metadata exit 2 + only SPDX/license errors  →  expected pre-license tip
check-metadata exit 2 + version/changelog/OpenAPI  →  product identity regression
check-metadata exit 0                               →  metadata ready for publish ceremony
```

Agents must **not** invent a license choice to force `ready: true`. Do not
delete or weaken the gate to get a green check.

---

## Gate B — SPDX license (operator gate)

Full metadata readiness requires an **operator legal decision**, not an agent
default:

1. `pyproject.toml` `project.license` is a non-empty **SPDX expression** string.  
2. `project.license-files` lists one or more real source files (not symlinks).  
3. At least one matched license file contains:

   ```text
   SPDX-License-Identifier: <same expression as project.license>
   ```

Until those three bind, treat public package metadata as **not ready**. Local
product work continues; public publish does not.

Related policy gate (`check-policy`) also requires
`RELEASE_APPROVED_SOURCE_LICENSE` to match the source SPDX expression when a
release path is exercised.

---

## Gate C — Local wheel / sdist build

Build only from a **clean, full 40-character Git SHA**. The script exports that
revision via `git archive` and runs `python -m build` in the export; the out
directory must start empty.

```bash
REV="$(git rev-parse HEAD)"
OUT="/tmp/edc-1.2.0-dist"
rm -rf "$OUT"
mkdir -p "$OUT"

.venv/bin/python scripts/release_artifacts.py build "$OUT" --revision "$REV"
```

Expect one wheel and one sdist under `$OUT` for version `1.2.0` (names follow
`edc_translation` / `edc-translation` packaging conventions).

Optional inventory:

```bash
.venv/bin/python scripts/release_artifacts.py manifest "$OUT" \
  --revision "$REV" \
  --output /tmp/edc-1.2.0-release-artifacts.json
```

### Clean-venv install (manual)

Packaging smoke should use a disposable venv, not the editable workspace:

```bash
python3.11 -m venv /tmp/edc-1.2.0-smoke-venv
/tmp/edc-1.2.0-smoke-venv/bin/pip install --upgrade pip
/tmp/edc-1.2.0-smoke-venv/bin/pip install "$OUT"/edc_translation-1.2.0-*.whl
/tmp/edc-1.2.0-smoke-venv/bin/python -c \
  "from edc_translation.version import VERSION; assert VERSION=='1.2.0'"
/tmp/edc-1.2.0-smoke-venv/bin/edc-translation --help
```

This is a **local install proof**. It is not PyPI publication.

---

## Gate D — Isolated artifact smoke (`smoke`)

Preferred automated path (matches local CI parity):

```bash
REV="$(git rev-parse HEAD)"
ART="/tmp/edc-1.2.0-dist"
WH="/tmp/edc-1.2.0-wheelhouse"
rm -rf "$ART" "$WH"
mkdir -p "$ART" "$WH"

.venv/bin/python scripts/release_artifacts.py build "$ART" --revision "$REV"
.venv/bin/python scripts/release_artifacts.py wheelhouse "$WH" \
  --install-profile base
.venv/bin/python scripts/release_artifacts.py wheelhouse-manifest "$WH" \
  --install-profile base --revision "$REV" \
  --output /tmp/edc-1.2.0-wheelhouse-manifest.json

WHEEL="$(ls "$ART"/*.whl)"
.venv/bin/python scripts/release_artifacts.py smoke "$WHEEL" \
  --wheelhouse "$WH" \
  --wheelhouse-manifest /tmp/edc-1.2.0-wheelhouse-manifest.json \
  --install-profile base
```

Optionally smoke the sdist the same way. Smoke proves install, console scripts,
runtime import, and clean uninstall in isolation — still not a public release.

---

## What `RELEASE_AUTHORIZED` means

`RELEASE_AUTHORIZED` is an **explicit operator release-policy variable**, not a
developer convenience flag.

| Fact | Detail |
|------|--------|
| Supported value for the authorized path | exact lowercase string `true` |
| Meaning when set | Operator has authorized the **supported** release policy path for a specific tag + source SHA + visibility/registry choices |
| Meaning when unset / not `true` | No authorized public release path; package may still be built and smoked locally |
| Not implied by | Green pytest, local wheel, compose, Helm template, farm sim, local CI parity, or version bump to `1.2.0` |

Policy validation (operator CI / release ceremony — only when the operator
chooses to exercise it):

```bash
export RELEASE_AUTHORIZED=true
# plus the rest of RELEASE_* variables required by release_policy_errors()
.venv/bin/python scripts/release_artifacts.py check-policy \
  --tag v1.2.0 \
  --source-revision "$(git rev-parse HEAD)" \
  --repository-owner "<org>" \
  --repository-visibility public
```

Supported policy defaults (script acceptlist; operator must still set them
explicitly):

| Variable | Supported value (when exercising that path) |
|----------|-----------------------------------------------|
| `RELEASE_AUTHORIZED` | `true` |
| `RELEASE_REGISTRY` | `ghcr.io` |
| `RELEASE_REPOSITORY_VISIBILITY` | `public` |
| `RELEASE_CONTAINER_VISIBILITY` | `public` |
| `RELEASE_SIGNING_MODE` | `sigstore-keyless-oidc` |
| `RELEASE_PACKAGE_MODE` | `local-artifact-retention` |

Also required on that path: `RELEASE_IMAGE_REPOSITORY`,
`RELEASE_INSTALL_PROFILE`, `RELEASE_APPROVED_TAG`,
`RELEASE_APPROVED_SOURCE_REVISION` (full lowercase 40-char SHA matching the
trigger), and `RELEASE_APPROVED_SOURCE_LICENSE` matching project SPDX.

Agents must **not** set `RELEASE_AUTHORIZED=true` in docs, CI defaults, or
evidence packages to force a publish story. Fail-closed is correct.

---

## No auto-publish without operator

At v1.2.0 the product **refuses automatic public marketing publication**. There
is no merge-to-main or local-green path that publishes wheels, images, or tags
by itself.

Operator-only actions (never agent-automated without authority):

- Publish to **PyPI** (or any public package index)  
- Push images to **GHCR** / other registries  
- Flip repository or container visibility for a public release  
- Cut release notes on a public channel as “official published 1.2.0”  
- Create git tag `v1.2.0`  
- Set `RELEASE_AUTHORIZED=true` for a supported release policy path  

Local artifact retention (`RELEASE_PACKAGE_MODE=local-artifact-retention`) and
laptop wheel smoke are **not** public publish. Version number `1.2.0` is
product identity, not an instruction to ship to the world.

If asked to publish without operator authority: stop, cite this page and
[`docs/releases/v1.2.0.md`](../releases/v1.2.0.md), and leave the path blocked.

---

## GitHub Actions billing is external

**Hosted GitHub Actions are not the default or authoritative release gate for
this repository.** Billing, spending limits, and runner allocation are
**external operator account concerns**. Agents must not treat missing hosted CI
green as a product defect or invent a hosted workflow to “complete” release.

| Fact | Detail |
|------|--------|
| Default authority | **Local** validation: pytest, `smoke_pipeline.py`, `release_artifacts.py`, `local_ci_parity_matrix.sh`, optional `local_validation_gate.py` |
| Hosted GHA | Intentionally not required; matrix scripts document that GHA is not used |
| Billing / spend | Operator decision outside the product tree (account limits, org policy) |
| When hosted CI may run | Only if the **operator** funds allocation and chooses to run it |
| What hosted green would prove | Runner wiring only — still not auto-publish, SPDX choice, or `claimable_100` |
| What to record when skipped | `SKIPPED_GATES: hosted_ci: billing/spend external or not allocated` |

Related honesty notes:

- [`scripts/local_ci_parity_matrix.sh`](../../scripts/local_ci_parity_matrix.sh) —
  “GitHub Actions are intentionally not used for this repository”
- [`docs/local-validation-gate-2026-05-26.md`](../local-validation-gate-2026-05-26.md) —
  local gate is authoritative
- Release note operator checklist: hosted CI only if billing/spending allows
  ([`docs/releases/v1.2.0.md`](../releases/v1.2.0.md))

Do **not** claim “CI blocked the release” solely because hosted GHA did not
start. Run the local gates on this page and on [`06-validation.md`](06-validation.md).

---

## Git tag `v1.2.0` is operator-only

| Rule | Detail |
|------|--------|
| Expected tag form | `v1.2.0` exactly (`v` + `project.version`) |
| Who may create it | **Operator only** |
| Who must not create it | Agents, local scripts, opportunistic CI without authority |
| Check helper | `python scripts/release_artifacts.py check-tag v1.2.0` |

### Local release-testing checklist (no publish)

- [ ] Atomic surfaces at `1.2.0` (pyproject, `VERSION`, Helm, OpenAPI, CHANGELOG)  
- [ ] `python scripts/release_artifacts.py check-metadata`  
      (SPDX may still fail until operator selects license)  
- [ ] Local wheel build + clean-venv install / isolated `smoke`  
- [ ] Focused pytest: release metadata, OIDC, scale  
- [ ] Product smoke: `scripts/smoke_pipeline.py`  
- [ ] Optional: FPV / multi-machine with farm DSN  
- [ ] Optional: Helm template with chart `1.2.0`  
- [ ] Hosted CI only if operator billing/spending allows (otherwise record skip)  

**After** operator release testing and legal/metadata readiness, the operator
may authorize tag + `RELEASE_AUTHORIZED` + registry/PyPI steps. Until then,
treat `v1.2.0` as a **suggested** tag name only.

Do not soft-claim “released” because the version string is `1.2.0` on `main`.

---

## Related commands (local product path, not publish)

```bash
# Everyday product smoke (not packaging)
.venv/bin/python scripts/smoke_pipeline.py

# Contract translate
.venv/bin/python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci

# Honesty: claimability remains false without real production packages
.venv/bin/python -m edc_translation.cli bhs-run --out /tmp/bhs-manifest.json
.venv/bin/python scripts/t3_intake_dry_run.py
```

Broader validation map: [`06-validation.md`](06-validation.md).  
Stand-up map: [`00-overview.md`](00-overview.md).

---

## Related documents

| Doc | Role |
|-----|------|
| [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) | Authoritative product release identity and publication authority |
| [`docs/releases/v1.0.0-draft.md`](../releases/v1.0.0-draft.md) | Historical public-v1 ceremony gates (numeric product version is now 1.2.0) |
| [`BHS_STATUS.md`](../../BHS_STATUS.md) | Claimability tip state |
| [`AGENTS.md`](../../AGENTS.md) | Hard rules: no invent packages, no public publish without operator |
| [`06-validation.md`](06-validation.md) | Local validation gates including P2 release surfaces |
| [`docs/local-validation-gate-2026-05-26.md`](../local-validation-gate-2026-05-26.md) | Local gate authority vs hosted GHA |
| `scripts/release_artifacts.py` | Implementation of metadata / build / smoke / policy gates |
| `scripts/local_ci_parity_matrix.sh` | Local CI parity (GHA intentionally unused) |
| `tests/test_release_artifacts.py` | Unit coverage for those gates |
| `tests/test_release_metadata.py` | Cross-surface version alignment |

---

## Version stamp

| Field | Value |
|-------|--------|
| Product version | **1.2.0** |
| Atomic surfaces | pyproject · `VERSION` · Helm · OpenAPI · CHANGELOG |
| Suggested tag | **v1.2.0** (operator only) |
| Honesty tier | T2 laptop-max |
| `claimable_100` | **false** without strict `bhs-run` + real packages + manual review |
| `check-metadata` / SPDX | Operator license bind required for `ready: true` |
| Auto-publish | **None** — operator-gated only |
| Hosted GitHub Actions | **External billing/spend**; local matrix authoritative |
| Public publish | **Operator-gated**; requires SPDX + `RELEASE_AUTHORIZED` + tag authority |

When in doubt: build and smoke locally, leave SPDX and tag decisions to the
operator, skip hosted CI when billing is external, and under-claim.
