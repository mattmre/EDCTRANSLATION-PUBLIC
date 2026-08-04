# E2E Demo Translation Data

This folder contains a tiny CC0 smoke fixture for deterministic end-to-end
testing and records two larger free datasets suitable for broader manual or
CI-gated evaluation:

- FLORES-200 on Hugging Face: CC-BY-SA-4.0, multilingual translation benchmark.
- Tatoeba text downloads: CC-BY 2.0 FR, multilingual sentence and translation
  collection requiring attribution.

The checked-in fixture is intentionally project-authored CC0 text so local tests
do not need network access, API keys, or external corpus downloads. Use FLORES
or Tatoeba for broader model-quality evaluation runs where attribution and
share-alike requirements are handled in the generated evidence artifact.
