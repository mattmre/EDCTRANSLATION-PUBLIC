# 09 — Providers and engines (v1.2.0)

**Audience:** operators and developers choosing a translation runtime for local
dev, lab smoke, or optional live probes.  
**Product version:** `1.2.0`  
**Evidence tier:** T2 laptop-max  
**`claimable_100`:** `false` until real operator packages, a strict `bhs-run`
pass, and a valid manual reviewed score artifact say otherwise

This page covers:

1. **Engines list** — built-in registry and how to inspect it  
2. **`deterministic_ci`** — default local / CI provider  
3. **Provider-aware language matrices** — how source/target lists narrow  
4. **Live smoke** — `EDC_TRANSLATION_LIVE_SMOKE=1` opt-in with tiny caps  

It does **not** certify translation quality, raise production/live BHS, or
authorize multi-DGX claims.

### Canonical live-provider detail

Full env examples, approved local GPU smoke, ranking, readiness, and surface
lists:

- [`docs/live-provider-setup.md`](../live-provider-setup.md)

### Related setup

| Doc | Role |
|---|---|
| [`01-local-dev.md`](01-local-dev.md) | Install, venv, first CLI smoke |
| [`02-docker-compose.md`](02-docker-compose.md) | Compose stack including `mock-llm` |
| [`06-validation.md`](06-validation.md) | Validation honesty / SKIPPED_GATES |
| [`07-cli-and-api.md`](07-cli-and-api.md) | CLI / HTTP / client surfaces |
| [`10-admin-and-browser.md`](10-admin-and-browser.md) | Admin UI language selectors |
| [`BHS_STATUS.md`](../../BHS_STATUS.md) | Claimability tip state |
| [`docs/releases/v1.2.0.md`](../releases/v1.2.0.md) | What 1.2.0 includes / refuses |

---

## Honesty boundaries (read first)

| Claim | Status at v1.2.0 |
|---|---|
| `deterministic_ci` / `stub` / `passthrough` for product wiring | **Yes** for contract smoke and CI — **not** human translation quality |
| Docker `mock-llm` + model id `edc-local-smoke` | **Product wiring fixture only** — not approved local GPU/runtime smoke evidence |
| Live provider smoke with real keys | **Opt-in only** (`EDC_TRANSLATION_LIVE_SMOKE=1`), tiny inputs, token caps |
| Production/live BHS lift from a smoke | **No** — smoke can support Product E2E when configured; production remains package-gated |
| `claimable_100=true` from engine list or mock translate | **Forbidden** |
| Multi-DGX / multi-node cluster proof from laptop engines | **Not claimed** |
| Language catalog / matrix as quality certification | **No** — operator aid for selection only |

Keep lanes separate: local tests and mocked providers ≠ production/live.

---

## Terminology

| Term | Meaning in this product |
|---|---|
| **Engine** | A registered translation backend (`edc_translation.engines`). Primary abstraction. |
| **Provider** | Compatibility name for the same registry (`edc_translation.providers`, CLI `--provider` / API `provider_id`). |
| **Provider family** | Coarse class used in bundles and policy: `passthrough`, `ct2_nmt`, `llm_local`, `llm_cloud`, etc. |
| **Language matrix** | Per-provider source/target capability metadata from `provider_language_matrices()` / `GET …/languages`. |
| **Configuration status** | Per-engine report of whether env/model dirs/keys make the engine runnable (not a quality score). |

Schemas and I/O remain contract-only: consume `DocumentBundle v1`, emit
`TranslationBundle v1`. Engine choice does not change those contracts.

---

## Engine families

| Family | Typical engines | Network | Default local use |
|---|---|---|---|
| **passthrough / draft** | `passthrough`, `stub`, `deterministic_ci` | No | CI, contract smoke, stand-up without models |
| **ct2_nmt** | `local_ct2_opus`, `local_ct2_nllb`, `local_ct2_madlad` | No (local models) | Optional NMT when `[ct2]` + model dirs are present |
| **llm_local** | `local_openai_compat` | Loopback / local host only | Local OpenAI-compatible runtime; live gate still required for real calls |
| **llm_cloud** | `openrouter_llm`, `google_gemini` | External APIs | Opt-in live smoke only; default tenant policy blocks cloud for normal routing |

Cloud engines remain **blocked by the default tenant policy** for ordinary
routing. Explicit live-smoke tooling and admin/policy changes are separate from
“list engines and pick something for CI.”

---

## Built-in engines (v1.2.0 registry)

Registered in `edc_translation.engines` (import side-effect of the package):

| Engine id | Family | Local? | Cloud? | Purpose |
|---|---|---|---|---|
| `passthrough` | passthrough | yes | no | Returns source text unchanged |
| `stub` | passthrough | yes | no | Prefixes text with `[stub:target]` for skeleton checks |
| `deterministic_ci` | passthrough | yes | no | Appends `[src->tgt]`; **default CI / smoke provider** |
| `local_ct2_opus` | ct2_nmt | yes | no | Optional OPUS-MT CT2+SentencePiece adapter |
| `local_ct2_nllb` | ct2_nmt | yes | no | Optional NLLB-200 CT2 adapter (NC license) |
| `local_ct2_madlad` | ct2_nmt | yes | no | Optional MADLAD-400 CT2 adapter |
| `local_openai_compat` | llm_local | yes | no | Local OpenAI-compatible chat translation |
| `openrouter_llm` | llm_cloud | no | yes | OpenRouter chat API |
| `google_gemini` | llm_cloud | no | yes | Google Gemini API |

Exact capability fields (license, retention class, quality_class, deployment
envs) are reported by `list-engines`. Treat that JSON as authoritative for the
running build.

---

## List engines

```bash
python -m edc_translation.cli list-engines
# or
edc-translation list-engines
```

Output is JSON: each engine includes id, family, local/cloud flags, license,
retention class, quality/latency class, and a `configuration` block
(`configured` + `reason`).

Optional auto-routing diagnostics for a language pair:

```bash
python -m edc_translation.cli list-engines \
  --include-routing-diagnostics \
  --source en --target fr
```

HTTP equivalent (when the API is up):

```bash
curl -sS 'http://127.0.0.1:8080/api/v1/translation/engines'
curl -sS 'http://127.0.0.1:8080/api/v1/translation/engines?include_routing_diagnostics=true&source=en&target=fr'
```

Use list-engines to see **what is installed and configured**, not to claim
quality or production readiness.

---

## Deterministic engines (default local path)

For stand-up, CI, and contract validation, prefer **`deterministic_ci`**.

```bash
python -m edc_translation.cli translate \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

Also valid for text / job submission:

```bash
python -m edc_translation.cli submit-text "Hello world." \
  --source en --target fr --engine deterministic_ci

python -m edc_translation.cli submit-bundle \
  tests/fixtures/edc_contracts/document-bundle-v1.valid.json \
  --target fr --provider deterministic_ci
```

| Engine | Behavior | Honest claim |
|---|---|---|
| `deterministic_ci` | Stable, predictable transform (`text [src->tgt]`) | Contract + product path wiring |
| `stub` | Visible stub marker in output | Manual skeleton checks |
| `passthrough` | Identity | Routing/plumbing only |

**Non-claim:** success with these engines is **not** human-quality translation
evidence and does **not** raise production/live BHS.

Product smoke scripts (`scripts/smoke_pipeline.py`, `scripts/smoke.sh`) use this
lane. See [`06-validation.md`](06-validation.md).

---

## Provider-aware language matrices

Language selection is **provider- and source-aware** where a matrix is known
(same product rule as root `CLAUDE.md` / `AGENTS.md`). Implementation:
`edc_translation/language_catalog.py` (`provider_language_matrices()`).

### Discovery

```bash
# HTTP
curl -sS 'http://127.0.0.1:8080/api/v1/translation/languages'

# Python client
python -c "from edc_translation.client import TranslationClient; \
  import json; print(json.dumps(TranslationClient().list_languages(), indent=2)[:2000])"
```

Payload highlights:

| Field | Meaning |
|---|---|
| `languages` | UI catalog options (common tags + FLORES/NLLB script-qualified tags + `auto`) |
| `language_count` | Catalog size (about **339** selectable source entries including `auto`) |
| `free_form_supported` | Catalog is **not** a hard API limit; engines decide real pair support |
| `provider_language_matrices` | Per-`provider_id` matrix metadata for admin / routing aids |
| `provider_capabilities` | Coarse family ranges (fastText LID 176, NLLB-200, MADLAD-400-family 419) |
| `equivalent_codes` | Common ↔ FLORES/NLLB equivalents (e.g. `et` ↔ `est_Latn`) |

### Matrix behavior by provider

| Provider id | `known_matrix` | `matrix_type` (typical) | Target / pair behavior |
|---|---|---|---|
| `passthrough` | yes | `same_language` | `target_strategy: same_as_source` — same-language flows only |
| `deterministic_ci`, `stub` | yes | `test_any` | Accepts any catalog pair (test wiring) |
| `local_ct2_nllb` | yes | `many_to_many` | FLORES/NLLB many-to-many codes |
| `local_ct2_opus` | when pairs published | `configured_model_specific` / `configured_model_pairs` | Concrete pairs from model dir metadata (e.g. `et → en`); broad until configured |
| `local_ct2_madlad` | no until model publishes | `provider_family_broad` | Broad until tokenizer matrix is published |
| `local_openai_compat`, `openrouter_llm`, `google_gemini`, `auto` | no (model-dependent) | `provider_model_dependent` | **Broad** until a configured model publishes a tighter matrix |

Admin selectors also **narrow targets by source code family** (common tags for
`fr`, FLORES/NLLB for `fra_Latn`) and default toward English. Details for the
browser UI: [`10-admin-and-browser.md`](10-admin-and-browser.md).

### Operator notes

- `source_language=auto` is allowed for detection on text/batch paths; **target
  must be concrete** — `auto` as target fails closed.
- Broader engine ranges (fastText LID, NLLB-200, MADLAD-400-family when approved
  and configured) can exceed any single dropdown.
- Treat matrices as an **operator aid**, not as production language
  certification or quality proof.

---

## CT2 engines (optional local NMT)

Install the optional extra, then point each engine at a **verified model
directory**:

```bash
python -m pip install -e ".[ct2]"
```

| Engine | Model directory env |
|---|---|
| `local_ct2_opus` | `EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR` |
| `local_ct2_nllb` | `EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR` |
| `local_ct2_madlad` | `EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR` |

Shared CT2 runtime knobs (when used):

| Variable | Role |
|---|---|
| `EDC_TRANSLATION_CT2_DEVICE` | Device selection (default path uses `cpu` if unset) |
| `EDC_TRANSLATION_MODEL_CACHE_DIR` | Optional model cache location |
| `EDC_TRANSLATION_MODEL_TRUST_MANIFEST` / `…_SHA256` | Trust-manifest path and digest when enforcing provenance |

Runtime bundles are expected to include artifacts such as `source.spm`,
`target.spm`, `model.bin`, `config.json`, and `provenance.json` (see
`edc_translation.engines.ct2_sentencepiece`). Without a valid directory, the
engine reports unconfigured status and will not pretend to translate.

**Notes:**

- `local_ct2_nllb` is licensed **CC-BY-NC-4.0**; non-commercial routing may need
  explicit allow flags on routing diagnostics / auto-route.
- CT2 success on a laptop is **local NMT wiring**, not production model-
  provenance or multi-GPU farm proof. Production CT2 evidence uses separate
  operator artifacts (for example `TRANSLATION_CT2_MODEL_DIR` in
  [`docs/live-provider-setup.md`](../live-provider-setup.md)).

---

## LLM providers

### Local OpenAI-compatible (`local_openai_compat`)

Talks to a **loopback or explicit local host** OpenAI-compatible chat endpoint.
Allowed hosts include `localhost`, `127.0.0.1`, `::1`, and
`host.docker.internal` (Docker bridge to the host). Non-local base URLs fail
closed for the local-only retention promise.

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LIVE_SMOKE=1` | **Required** for real local provider calls |
| `EDC_TRANSLATION_LOCAL_LLM_BASE_URL` | Base URL (e.g. `http://127.0.0.1:1234` or `…/v1`) |
| `EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS` | Comma-separated model ids (first used for translate) |
| `EDC_TRANSLATION_LOCAL_LLM_API_KEY` | Optional local token |

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
export EDC_TRANSLATION_LOCAL_LLM_BASE_URL=http://127.0.0.1:1234
export EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=your-exact-model-id

python -m edc_translation.cli live-smoke \
  --provider local_openai_compat --source en --target fr
```

Bounded smoke (tiny text + hard token cap):

```bash
python -m edc_translation.cli live-smoke \
  --provider local_openai_compat --source en --target fr \
  --text "Hello." --max-tokens 32
```

GPU readiness probe without loading models:

```bash
python -m edc_translation.cli runtime-readiness --provider local_openai_compat
```

### Cloud OpenRouter (`openrouter_llm`)

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LIVE_SMOKE=1` | Required |
| `OPENROUTER_API_KEY` | API key (never commit) |
| `EDC_TRANSLATION_OPENROUTER_MODEL_IDS` | Model id(s); smoke helpers may discover free models if unset |

### Cloud Google Gemini (`google_gemini`)

| Variable | Purpose |
|---|---|
| `EDC_TRANSLATION_LIVE_SMOKE=1` | Required |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | API key |
| `EDC_TRANSLATION_GOOGLE_MODEL_ID` | Model id (smoke may prefer a Flash-style model if unset) |

Full env examples (PowerShell and interpretation notes) live in
[`docs/live-provider-setup.md`](../live-provider-setup.md).

---

## Live smoke opt-in (hard rule)

**No live provider or network model call** runs unless:

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
```

Safety contract (product defaults from `edc_translation.llm_live` /
service/CLI):

| Rule | Value |
|---|---|
| Opt-in env | `EDC_TRANSLATION_LIVE_SMOKE` must equal exactly `1` |
| Default smoke text | One short sentence: `Translate this sentence.` |
| Token cap | **64** tokens max (`DEFAULT_MAX_TOKENS`); prefer lower (e.g. 32) |
| Requests | One translation request per selected model/provider for smoke |
| Env discovery | Reports **names/paths only**, never secret values |

Optional pytest live suite:

```bash
export EDC_TRANSLATION_LIVE_SMOKE=1
# plus provider keys / base URLs per docs/live-provider-setup.md
python -m pytest tests/live
```

If keys or opt-in are absent:

```text
SKIPPED_GATES: live_provider_smoke: no keys / EDC_TRANSLATION_LIVE_SMOKE unset
```

Do **not** enable live smoke in default CI or casual agent loops. Prefer
`deterministic_ci` unless you have keys, budget, and a reason to probe.

Canonical command and env reference:
[`docs/live-provider-setup.md`](../live-provider-setup.md).

---

## Mock vs real

| Path | What it is | What it is not |
|---|---|---|
| `deterministic_ci` / `stub` / `passthrough` | In-process draft engines | Real MT/LLM quality |
| Compose **`mock-llm`** (`:18082`) + model **`edc-local-smoke`** | OpenAI-compatible **wiring fixture** for product E2E | Approved local GPU/runtime smoke; non-mock BHS live evidence |
| Real local runtime (vLLM, LM Studio, Ollama-compat, etc.) on loopback | Candidate for opt-in `local_openai_compat` live-smoke | Production multi-node / multi-DGX proof by itself |
| OpenRouter / Gemini with real keys | Cloud live smoke under opt-in | Default tenant-approved cloud routing or quality certification |
| CT2 with operator model dirs | Local NMT when extras + bundles are valid | Automatic production CT2 provenance package |

BHS workstream guidance: do **not** use `mock-llm` / `edc-local-smoke` as the
approved local GPU live-smoke artifact. Requirements for non-mock local GPU
smoke (`nvidia-smi`, real base URL, real model ids, reviewed template) are in
[`docs/live-provider-setup.md`](../live-provider-setup.md) under **Approved Local
GPU Runtime Smoke**.

---

## Quality non-claims

| Surface | Honest reading |
|---|---|
| `quality_class` on an engine | Capability **label** (e.g. `draft` / `standard`), not a measured benchmark |
| Confidence floats from engines | Adapter heuristics; not audited human evaluation |
| `quality_scores` in bundles when mean is `None` | Quality was **not measured** — do not treat `below_threshold_count == 0` as a pass |
| Green `list-engines` / smoke / pytest | Wiring and contracts, not language-pair quality certification |
| Live smoke success | Reachability + one tiny translate; **not** production quality or BHS 100 |
| Language matrix / catalog | Selection aid; **not** certified language coverage |
| Quality estimation / benchmark packets | Separate phases and external review — not implied by this setup page |

Never write or imply “production quality validated” from mock or deterministic
output. Live quality claims require keys, `EDC_TRANSLATION_LIVE_SMOKE=1`, tiny
inputs, and the evidence lanes in `BHS_STATUS.md` / certification docs — not
this guide alone.

---

## Surfaces that list or smoke providers

| Surface | Examples |
|---|---|
| CLI | `list-engines`, `live-smoke`, `rank-local-models`, `runtime-readiness`, `discover-env` |
| HTTP API | `GET /engines`, `GET /languages`, live-smoke and ranking endpoints |
| MCP tools | `translation_live_smoke`, `translation_rank_local_models`, … |
| Python client | `TranslationClient.list_engines()`, `list_languages()`, `live_smoke(...)`, … |

Details and full endpoint lists:
[`docs/live-provider-setup.md`](../live-provider-setup.md) ·
CLI/API map: [`07-cli-and-api.md`](07-cli-and-api.md).

---

## Day-one recommended path

1. Install with dev extras: `python -m pip install -e ".[dev]"`.  
2. `python -m edc_translation.cli list-engines` — confirm registry.  
3. Translate a contract fixture with `--provider deterministic_ci`.  
4. Run `python scripts/smoke_pipeline.py`.  
5. Optionally inspect language matrices:
   `GET /api/v1/translation/languages` (API up) or admin selectors
   ([`10-admin-and-browser.md`](10-admin-and-browser.md)).  
6. **Only if needed:** install `.[ct2]` and set model dirs, **or** set
   `EDC_TRANSLATION_LIVE_SMOKE=1` with tiny caps and follow
   [`docs/live-provider-setup.md`](../live-provider-setup.md).  
7. Keep `claimable_100` **false** unless strict `bhs-run` + real packages +
   manual review say otherwise.

---

## Where to go next

| Need | Document |
|---|---|
| Env vars and live commands | [`docs/live-provider-setup.md`](../live-provider-setup.md) |
| Workstation install | [`01-local-dev.md`](01-local-dev.md) |
| mock-llm compose wiring | [`02-docker-compose.md`](02-docker-compose.md) |
| CLI / API / client | [`07-cli-and-api.md`](07-cli-and-api.md) |
| Admin language selectors | [`10-admin-and-browser.md`](10-admin-and-browser.md) |
| Validation gates / SKIPPED_GATES | [`06-validation.md`](06-validation.md) |
| BHS / claimability | [`BHS_STATUS.md`](../../BHS_STATUS.md) |
| T2-plus unlock (real packages only) | [`docs/certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md`](../certification/zrc-evidence-20260729/OPERATOR_T2PLUS.md) |

---

*Document scope: providers and engines for EDC_TRANSLATION v1.2.0. Local green
and mock success are not production green.*
