from __future__ import annotations

import json
from pathlib import Path

import pytest

from edc_translation.contracts import (
    canonical_json_bytes,
    canonical_json_sha256,
    load_schema,
    validate_payload,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "edc_contracts"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_document_bundle_fixture_validates():
    payload = _load("document-bundle-v1.valid.json")
    validate_payload(payload, "document-bundle-v1")


def test_translation_bundle_fixture_validates():
    payload = _load("translation-bundle-v1.valid.json")
    validate_payload(payload, "translation-bundle-v1")


def test_schema_rejects_missing_source_bundle_sha():
    payload = _load("translation-bundle-v1.valid.json")
    payload.pop("source_bundle_sha256")
    # Product maps jsonschema.ValidationError → ValueError so API/MCP return
    # 400 / is_error instead of uncaught 500 (c08-a11 residual hygiene).
    with pytest.raises(ValueError, match="payload failed schema validation"):
        validate_payload(payload, "translation-bundle-v1")


def test_schema_titles_are_stable():
    assert load_schema("document-bundle-v1")["title"] == "EDC DocumentBundle v1"
    assert load_schema("translation-bundle-v1")["title"] == "EDC TranslationBundle v1"


@pytest.mark.parametrize(
    "schema_name",
    ["document-bundle-v1", "translation-bundle-v1"],
)
def test_checkout_schema_copy_matches_packaged_resource(schema_name: str):
    checkout_copy = json.loads(
        (ROOT / "schemas" / f"{schema_name}.schema.json").read_text(encoding="utf-8")
    )
    assert checkout_copy == load_schema(schema_name)


@pytest.mark.parametrize("loader", [load_schema, validate_payload])
def test_unknown_schema_name_raises_value_error(loader):
    # contracts.py:38-39 -- load_schema() rejects unknown schema names with
    # ValueError; validate_payload() funnels through load_schema(), so an
    # unknown name must surface the same ValueError before any validation.
    with pytest.raises(ValueError):
        if loader is validate_payload:
            loader({}, "not-a-real-schema-v1")
        else:
            loader("not-a-real-schema-v1")


def test_document_bundle_rejects_missing_required_field():
    # Mirror of test_schema_rejects_missing_source_bundle_sha but for the
    # document-bundle-v1 schema, proving negative/rejection behavior locally.
    payload = _load("document-bundle-v1.valid.json")
    payload.pop("source_file_sha256")
    with pytest.raises(ValueError, match="payload failed schema validation"):
        validate_payload(payload, "document-bundle-v1")


def test_document_bundle_rejects_additional_property():
    # The document-bundle-v1 schema declares additionalProperties: false at the
    # top level; an unexpected key must be rejected.
    payload = _load("document-bundle-v1.valid.json")
    payload["unexpected_field"] = "nope"
    with pytest.raises(ValueError, match="payload failed schema validation"):
        validate_payload(payload, "document-bundle-v1")


def test_canonical_json_bytes_is_key_order_independent():
    # canonical_json_bytes() must produce identical bytes regardless of the
    # input dict's insertion order, including for nested objects.
    a = {"b": 1, "a": 2, "nested": {"y": 1, "x": 2}}
    b = {"a": 2, "b": 1, "nested": {"x": 2, "y": 1}}
    assert canonical_json_bytes(a) == canonical_json_bytes(b)
    assert canonical_json_sha256(a) == canonical_json_sha256(b)


def test_canonical_json_bytes_format_is_compact_and_sorted():
    # Locks the canonical serialization contract: sorted keys, no whitespace,
    # UTF-8 bytes (no ASCII escaping).
    payload = {"b": 1, "a": 2, "nested": {"y": [3, 2, 1], "x": "z"}}
    assert (
        canonical_json_bytes(payload)
        == b'{"a":2,"b":1,"nested":{"x":"z","y":[3,2,1]}}'
    )


def test_canonical_json_bytes_preserves_non_ascii():
    # ensure_ascii=False means non-ASCII characters are encoded as UTF-8 bytes,
    # not \\u escapes -- this keeps content-addressing stable across locales.
    payload = {"text": "café—ünïçödé"}
    assert canonical_json_bytes(payload) == json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    assert b"\\u" not in canonical_json_bytes(payload)


def test_canonical_json_sha256_known_vector():
    # Pin a known-answer SHA256 over the canonical bytes so any change to the
    # canonicalization (used by 17+ custody/service/worker call sites for
    # content addressing) is caught locally.
    payload = {"b": 1, "a": 2, "nested": {"y": [3, 2, 1], "x": "z"}}
    assert (
        canonical_json_sha256(payload)
        == "558a4734e78340b6ffd18f17b87a48bbd5daa319769fc2573601e7639ace481c"
    )
