"""Contract schema helpers for EDC_TRANSLATION."""

from __future__ import annotations

import hashlib
import json
from importlib.resources import files
from typing import Any

DOCUMENT_BUNDLE_SCHEMA = "document-bundle-v1"
TRANSLATION_BUNDLE_SCHEMA = "translation-bundle-v1"

KNOWN_SCHEMAS = frozenset(
    {
        DOCUMENT_BUNDLE_SCHEMA,
        TRANSLATION_BUNDLE_SCHEMA,
    }
)


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_json_sha256(payload: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def load_schema(schema_name: str) -> dict[str, Any]:
    if schema_name not in KNOWN_SCHEMAS:
        raise ValueError(f"Unknown contract schema: {schema_name!r}")
    schema_resource = files("edc_translation").joinpath(
        "schemas",
        f"{schema_name}.schema.json",
    )
    return json.loads(schema_resource.read_text(encoding="utf-8"))


def validate_payload(payload: dict[str, Any], schema_name: str) -> dict[str, Any]:
    import jsonschema  # type: ignore[import-untyped]

    schema = load_schema(schema_name)
    jsonschema.Draft7Validator.check_schema(schema)
    try:
        jsonschema.validate(payload, schema)
    except jsonschema.ValidationError as exc:
        # Map to ValueError so API/MCP catch paths return 400 / is_error,
        # not uncaught HTTP 500 with schema dumps (c08-a11).
        raise ValueError(f"payload failed schema validation: {schema_name}") from exc
    return payload
