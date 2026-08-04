# Contributing to EDC_TRANSLATION

EDC_TRANSLATION is currently a private pre-release project. Coordinate with the
repository owner before starting broad or externally visible work.

## Development setup

Use Python 3.11 or newer:

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

## Required local checks

Run focused tests while editing, then the release-facing gates before review:

```bash
python -m ruff check .
python -m mypy --no-incremental edc_translation scripts/smoke_pipeline.py
python scripts/validate_phase_foundation.py
python scripts/validate_aggregate_breakdown.py --file out/bhs-aggregate-breakdown.json
python scripts/smoke_pipeline.py
python -m pytest -q
python -m build
helm lint helm/edc-translation
```

Live provider tests are opt-in. Never enable them with credentials or paid
services unless the operator explicitly authorizes the run.

## Pull requests

- Keep OCR interaction contract-only: `DocumentBundle v1` in and
  `TranslationBundle v1` out.
- Preserve tenant, authorization, provenance, custody, and evidence boundaries.
- Add regression tests for confirmed failures and run an adversarial review.
- Follow `CLAUDE.md` and the installed Brutal Honesty rulebook. Keep local,
  hosted, staging, production, legal, and independent-review evidence separate.
- Do not claim BHS 100 or production readiness from local tests, templates, or
  mock/deterministic provider output.

## Security reports

Do not disclose a suspected vulnerability or credential in a public issue.
No confidential reporting channel is established yet. The operator must
publish `SECURITY.md` with a usable confidential channel before changing the
repository to public visibility; until then, do not submit vulnerability
details through repository issues or discussions.
