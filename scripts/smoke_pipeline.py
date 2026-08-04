#!/usr/bin/env python3
"""Deterministic release smoke for the EDC translation product path.

The separate ``smoke_pipeline_guardrails.py`` remains available for Brutal
Honesty Kit maintenance. This default runner exercises the application itself:
a real DocumentBundle fixture enters the CLI and a schema-valid
TranslationBundle leaves it.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any

from edc_translation.contracts import (
    TRANSLATION_BUNDLE_SCHEMA,
    canonical_json_sha256,
    validate_payload,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / "smoke.config.json"
FIXTURE_PRIMARY = (
    REPO_ROOT
    / "tests"
    / "fixtures"
    / "edc_contracts"
    / "document-bundle-v1.valid.json"
)


def _print(message: str) -> None:
    print(message, flush=True)


def _fail(reason: str) -> int:
    _print(f"SMOKE_PIPELINE FAIL: {reason}")
    return 1


def _ok(message: str) -> None:
    _print(f"  OK: {message}")


def _load_config() -> dict[str, Any]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    if config.get("language") != "python":
        raise ValueError("smoke.config.json language must be 'python'")
    module_name = config.get("production_module")
    if not isinstance(module_name, str) or not module_name:
        raise ValueError("smoke.config.json requires production_module")
    exports = config.get("production_exports", [])
    if not isinstance(exports, list) or not all(isinstance(item, str) for item in exports):
        raise ValueError("production_exports must be a string array")
    ceiling_command = config.get("ceiling_command")
    if not isinstance(ceiling_command, list) or not ceiling_command:
        raise ValueError("ceiling_command must be a non-empty string array")
    if not all(isinstance(item, str) and item for item in ceiling_command):
        raise ValueError("ceiling_command must contain only non-empty strings")
    return config


def _configured_ceiling_command(
    config: dict[str, Any],
    *,
    output_path: Path,
) -> list[str]:
    replacements = {
        "{python}": sys.executable,
        "{fixture}": str(FIXTURE_PRIMARY),
        "{output}": str(output_path),
    }
    command = [replacements.get(token, token) for token in config["ceiling_command"]]
    module_name = config["production_module"]
    expected_prefix = [sys.executable, "-m", module_name]
    if command[:3] != expected_prefix or "translate" not in command[3:]:
        raise ValueError(
            "ceiling_command must invoke the configured production_module "
            "with its translate command"
        )
    if str(FIXTURE_PRIMARY) not in command or str(output_path) not in command:
        raise ValueError("ceiling_command must consume {fixture} and produce {output}")
    return command


def _validate_translation_linkage(
    source: dict[str, Any],
    translated: dict[str, Any],
) -> None:
    """Reject schema-valid output that is not derived from the input fixture."""
    expected_top_level = {
        "document_id": source["document_id"],
        "source_ocr_sha256": source["source_ocr_sha256"],
        "source_bundle_sha256": canonical_json_sha256(source),
        "custody_chain_head": source["custody_chain_head"],
        "target_language": "fr",
        "certified": False,
    }
    for field, expected in expected_top_level.items():
        if translated.get(field) != expected:
            raise ValueError(
                f"TranslationBundle {field} is not linked to the source fixture"
            )

    source_span_rows = source["spans"]
    translated_span_rows = translated["translated_spans"]
    source_spans = {span["span_id"]: span for span in source_span_rows}
    translated_spans = {span["span_id"]: span for span in translated_span_rows}
    if len(source_spans) != len(source_span_rows):
        raise ValueError("source fixture contains duplicate span ids")
    if len(translated_spans) != len(translated_span_rows):
        raise ValueError("TranslationBundle contains duplicate span ids")
    if set(translated_spans) != set(source_spans):
        raise ValueError("TranslationBundle span ids do not match the source fixture")
    for span_id, source_span in source_spans.items():
        output_span = translated_spans[span_id]
        expected_fields = {
            "page_number": source_span["page_number"],
            "source_text": source_span["text"],
            "source_bbox": source_span["bbox"],
            "source_bboxes": source_span["bboxes"],
            "source_language": source_span["language"],
            "target_language": "fr",
            "engine_id": "deterministic_ci",
            "translated_text": f"{source_span['text']} [{source_span['language']}->fr]",
        }
        for field, expected in expected_fields.items():
            if output_span.get(field) != expected:
                raise ValueError(f"translated span {span_id} has incorrect {field}")
    if translated.get("engine_provider", {}).get("id") != "deterministic_ci":
        raise ValueError("TranslationBundle provider is not deterministic_ci")


def run_floor_smoke() -> int:
    """Import the configured production module and verify its public surface."""
    _print(f"smoke_pipeline.py (floor tier) — REPO_ROOT={REPO_ROOT}")
    try:
        config = _load_config()
        module_name = config["production_module"]
        module = importlib.import_module(module_name)
        missing = [
            name
            for name in config.get("production_exports", [])
            if not callable(getattr(module, name, None))
        ]
        if missing:
            return _fail(f"{module_name} missing callable exports: {missing}")
        _ok(f"imported {module_name}; callable exports verified")
        return 0
    except Exception as exc:  # noqa: BLE001 - smoke must surface every failure
        return _fail(f"production surface check raised {exc!r}\n{traceback.format_exc()}")


def run_ceiling_smoke() -> int:
    """Translate a real contract fixture through the production CLI."""
    if not FIXTURE_PRIMARY.is_file():
        return _fail(f"missing DocumentBundle fixture: {FIXTURE_PRIMARY}")

    with tempfile.TemporaryDirectory(prefix="edc-translation-smoke-") as temp_dir:
        run_dir = Path(temp_dir)
        output_path = run_dir / "translation-bundle.json"
        try:
            config = _load_config()
            command = _configured_ceiling_command(config, output_path=output_path)
            env = os.environ.copy()
            existing_pythonpath = env.get("PYTHONPATH", "")
            env["PYTHONPATH"] = os.pathsep.join(
                part for part in (str(REPO_ROOT), existing_pythonpath) if part
            )
            result = subprocess.run(
                command,
                cwd=run_dir,
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            return _fail(f"configured production command failed to start: {exc!r}")
        if result.returncode != 0:
            return _fail(
                f"production CLI exited {result.returncode}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        if not output_path.is_file():
            return _fail("production CLI did not create a TranslationBundle")

        try:
            source = json.loads(FIXTURE_PRIMARY.read_text(encoding="utf-8"))
            payload = json.loads(output_path.read_text(encoding="utf-8"))
            validate_payload(payload, TRANSLATION_BUNDLE_SCHEMA)
            _validate_translation_linkage(source, payload)
        except Exception as exc:  # noqa: BLE001 - malformed output must fail smoke
            return _fail(f"TranslationBundle validation failed: {exc!r}")
        _ok("DocumentBundle translated to a schema-valid TranslationBundle")
        return 0


def main() -> int:
    floor_status = run_floor_smoke()
    if floor_status != 0:
        return floor_status
    ceiling_status = run_ceiling_smoke()
    if ceiling_status != 0:
        return ceiling_status
    _print("")
    _print("SMOKE_PIPELINE PASS (floor + ceiling product tiers)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
