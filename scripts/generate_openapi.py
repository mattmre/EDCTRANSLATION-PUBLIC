#!/usr/bin/env python3
"""Generate or check the deterministic checked-in OpenAPI contract."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from edc_translation.api import app_json  # noqa: E402


DEFAULT_OUTPUT = ROOT / "docs" / "api" / "openapi.json"
# Secondary docs-tree snapshot kept in lockstep with the release artifact so
# dual-path consumers cannot drift after a solo regen of docs/api/openapi.json.
MIRROR_OUTPUT = ROOT / "docs" / "openapi.json"


def _check_artifact(path: Path, rendered: str, label: str) -> None:
    if not path.is_file():
        raise SystemExit(f"OpenAPI {label} is missing: {path}")
    if path.read_text(encoding="utf-8") != rendered:
        raise SystemExit(
            f"OpenAPI {label} drifted; run scripts/generate_openapi.py"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Fail when the checked-in artifact differs from generated output.",
    )
    args = parser.parse_args()
    output = args.output.resolve()
    rendered = app_json()
    using_default = output == DEFAULT_OUTPUT.resolve()

    if args.check:
        _check_artifact(output, rendered, "artifact")
        # Always dual-check the docs-tree mirror when validating the canonical
        # release path so OPENAPI_MIRROR drift cannot hide behind a green primary.
        if using_default:
            _check_artifact(MIRROR_OUTPUT.resolve(), rendered, "mirror snapshot")
        return 0

    targets = [output]
    if using_default:
        targets.append(MIRROR_OUTPUT.resolve())
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(rendered, encoding="utf-8", newline="\n")
        print(target.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
