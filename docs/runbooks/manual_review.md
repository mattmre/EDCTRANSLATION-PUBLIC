# Runbook: manual_review evidence (independent reviewed score artifact)

Closes the BHS blocker gated by `TRANSLATION_MANUAL_REVIEW_ARTIFACT`
(requirement `manual-reviewed-score-artifact`).

This is the one evidence class that **cannot be automated**. The strict gate
requires a *human or independent Tier-B reviewer* to attest the repository is at
BHS 100. A script cannot produce that attestation without self-attesting, which
the Brutal Honesty Kit forbids. So the tooling here is a **generator**:

- `scripts/evidence-capture/capture_manual_review.py` assembles a **reviewer
  packet** (real HEAD SHA, reviewed range, verbatim BHS validator transcripts +
  sha256 digests) and an **independence-attestation intake form** with the
  reviewer slots left **empty**.
- A human reviewer fills the form by hand and produces a **separate signed
  artifact**. Only then does the operator point the env var at it.

The signed artifact's content contract is enforced by
`edc_translation.manual_review_evidence.validate_manual_review_score_artifact`
(artifact_type `edc_translation_manual_review_score`,
schema `phase30-manual-review-evidence-v1`).

> HONEST SCOPE: this runbook + the generator close the blocker **only with real
> independent review**. The generator never signs, never self-attests, and the
> unsigned packet it writes is rejected by the strict gate by design. If no real
> independent reviewer signs, the blocker stays open.

---

## 1. Prerequisites

| Prerequisite | Why | Owner |
| --- | --- | --- |
| `git` on PATH, repo with a HEAD commit | real `review_subject.commit_sha` + reviewed range | operator |
| `python` + repo deps (pytest, `edc_translation` importable) | run the BHS validator commands for real transcripts | operator |
| A reviewed commit range `<base>..<head>` | binds the review to a real diff | operator |
| **An independent reviewer** (different model OR different platform OR a human) | the attestation itself; `reviewer.id != implementer_id` | human reviewer / independent Tier-B reviewer |
| A real signature reference (signed commit / PR approval / GPG / signed ledger row) | `independence_attestation_form.signature` | human reviewer |

The reviewer is the load-bearing prerequisite. Everything the script collects is
just the **inputs** the reviewer needs; the script cannot supply the reviewer.

---

## 2. Shape-test the packet (no real review needed)

```bash
python scripts/evidence-capture/capture_manual_review.py \
  --dry-run \
  --out /tmp/manual_review.json
# writes /tmp/manual_review.json.sample.json
```

The sample is marked `"mock": true`, `"environment": "local-staging-candidate"`,
uses the **unsigned** packet `artifact_type`, and has an **empty reviewer slot**.
The strict gate rejects it. It is for inspecting structure only. Do **not** point
`TRANSLATION_MANUAL_REVIEW_ARTIFACT` at a `*.sample.json` file.

---

## 3. Generate the real reviewer packet

Run from the repo root, on the revision under review:

```bash
python scripts/evidence-capture/capture_manual_review.py \
  --out "$HOME/evidence/manual_review_packet.json" \
  --commit-range "<base-sha>..<head-sha>" \
  --implementer-id "codex-worker-phaseXX"
```

What it does (all REAL, no fabrication):

1. Runs `git rev-parse HEAD` and resolves the reviewed range (from
   `--commit-range`, or derived from the `main`/`master` merge-base). A missing
   git, a non-repo, or an unresolvable range → `MISSING: ...`, exit 2.
2. Runs the BHS validator commands for real and embeds each verbatim transcript
   plus its sha256:
   - `python -m edc_translation.cli bhs-run` (strict; **expected to exit 1** —
     nonclaiming until a signed review exists; this is the proof the gate is
     real)
   - `python -m edc_translation.cli bhs-check`
   - `pytest -q tests/test_bhs_rubric.py`
   - `pytest -q tests/test_phase30_manual_review_evidence.py`
   A command that produces **no output** → `MISSING: ...`, exit 2.
3. Writes an **unsigned** packet (`artifact_type:
   manual_review_reviewer_packet_unsigned`, `status: draft`,
   `claimable_100: false`, empty reviewer slot) that the strict gate rejects.
4. Prints the by-hand signing instructions. It does **not** set the env var and
   does **not** sign.

---

## 4. Independent review + signing (BY HAND — cannot be scripted)

The reviewer must be independent of the implementer: a **different model**, a
**different platform**, or a **human** reviewer. The implementer must not sign
their own review.

1. Read `validator_transcripts` and `review_subject` in the packet.
2. **Independently attempt to disprove** the "repo is at BHS 100" claim. Record
   the method and outcome.
3. Fill `independence_attestation_form.reviewer`:
   `id` (distinct from `implementer_id`), `independent: true`,
   `separation` (`different-model` / `different-platform`), `reviewed_at`
   (ISO-8601 UTC), `disproof_attempted: true`, `disproof_summary` (>= 20 chars),
   and a real `signature`.
4. Produce a **separate** signed file matching `signed_artifact_target_shape`,
   with `artifact_type: edc_translation_manual_review_score`,
   `schema_version: phase30-manual-review-evidence-v1`, every `aggregate.*`
   score genuinely 100, `aggregate.claimable_100: true`, non-empty
   `production_live.artifact_refs`, empty `production_live.blocked_artifacts`,
   and the three `evidence_refs` populated.

If any lane is **not** genuinely 100, leave `claimable_100: false`, do **not**
fabricate the signed artifact, and keep the blocker open. That is the honest
outcome.

---

## 5. Plug the signed artifact into the gate

After the reviewer produces the **signed** file, the **operator** (not the tool)
sets the env var to that signed file — never to the draft packet or a
`*.sample.json`:

```bash
# bash / POSIX
export TRANSLATION_MANUAL_REVIEW_ARTIFACT="$HOME/evidence/signed-manual-review.json"
```

```powershell
# PowerShell
$env:TRANSLATION_MANUAL_REVIEW_ARTIFACT = "C:\Users\<you>\evidence\signed-manual-review.json"
```

---

## 6. Confirm

```bash
python -m edc_translation.cli bhs-check
python -m edc_translation.cli bhs-run
```

`bhs-run` reads `--manual-review-artifact` / the gate env var and folds the
manual review into the rubric. The signed artifact's **content** is validated by
`validate_manual_review_score_artifact`: a stale SHA, a wrong range, a
self-review (`reviewer.id == implementer_id`), an insufficient separation, a
missing disproof summary, or `claimable_100 != true` all keep official BHS at 0.
A single requirement does not by itself yield `claimable_100: true`; that needs
the full production-evidence set **plus** this signed manual review (see
`BHS_STATUS.md`).

---

## 7. Who can provide this

- **Operator** — runs the generator, supplies the reviewed range, sets the env
  var after a real signing.
- **Human reviewer / independent Tier-B reviewer** — performs the review,
  attempts the disproof, fills the attestation form, and signs. This is the
  irreplaceable role.
- **Legal** — where the review touches license/retention claims, confirms those
  references are real (feeds `production_live.artifact_refs`).
- **Hardware** — not applicable to this evidence class.

This blocker is closed **only** by a real independent reviewer signing a real
`edc_translation_manual_review_score` artifact for the current HEAD and range.
The generator and this runbook prepare the packet; they cannot substitute for
the reviewer. If no independent reviewer signs, the blocker stays open — by
design.
