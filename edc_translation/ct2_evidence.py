"""Dependency-free CT2/local model directory evidence helpers."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

CT2_REQUIRED_FILES = (
    "model.bin",
    "config.json",
    "source.spm",
    "target.spm",
    "provenance.json",
)
CT2_MODEL_DIR_ENV_VARS = {
    "local_ct2_opus": "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
    "local_ct2_nllb": "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
    "local_ct2_madlad": "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
}
CT2_ENGINE_LICENSES = {
    "local_ct2_opus": "CC-BY-4.0",
    "local_ct2_nllb": "CC-BY-NC-4.0",
    "local_ct2_madlad": "Apache-2.0",
}
CT2_REQUIRED_PROVENANCE_FIELDS = (
    "weights_sha256",
    "license",
    "runtime_version",
    "slsa_provenance_uri",
    "intoto_attestation_sha256",
    "sbom_sha256",
)
CT2_REQUIRED_REGISTRY_BINDING_FIELDS = (
    "model_id",
    "engine_id",
    "engine_family",
    "cache_location",
    "quality_evidence_ref",
)

_SHA256_HEX_LENGTH = 64
_NON_COMMERCIAL_LICENSE_MARKERS = ("-NC", "non-commercial", "noncommercial")
_PLACEHOLDER_VALUES = ("placeholder", "tbd", "todo", "template_required")
_FORBIDDEN_SECRET_KEYS = {
    "access_key",
    "access_token",
    "api_key",
    "apikey",
    "auth_token",
    "authorization",
    "bearer_token",
    "client_secret",
    "cookie",
    "credential",
    "credentials",
    "id_token",
    "password",
    "private_key",
    "raw_secret",
    "refresh_token",
    "secret_key",
    "secret_value",
    "token",
}
_SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "password=",
    "api_key=",
    "client_secret=",
    "token=",
)


@dataclasses.dataclass(frozen=True)
class CT2ModelDirectoryEvidence:
    """Local CT2 model directory evidence summary.

    This is deliberately local/offline evidence only. It does not import
    CTranslate2, load a model, perform translation, or claim production proof.
    """

    schema_version: str
    model_dir: str
    engine_id: str
    env_var: str | None
    valid_local_shape: bool
    production_or_live_evidence_claimed: bool
    required_files: list[str]
    present_files: list[str]
    missing_files: list[str]
    provenance_fields: dict[str, str | None]
    registry_binding_fields: dict[str, str | None]
    license_policy: dict[str, Any]
    fail_closed_errors: list[str]
    local_evidence: list[str]
    bhs_100_blockers: list[str]

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def ct2_model_directory_evidence_requirements() -> dict[str, Any]:
    """Describe required CT2/local model directory evidence.

    The helper is dependency-free and descriptive. It is safe to call in
    environments without CTranslate2, SentencePiece, GPUs, or model downloads.
    """

    return {
        "scope": "local_offline_ct2_model_directory_evidence_contract",
        "production_or_live_evidence_claimed": False,
        "required_files": list(CT2_REQUIRED_FILES),
        "env_vars": dict(CT2_MODEL_DIR_ENV_VARS),
        "provenance": {
            "file": "provenance.json",
            "required_fields": list(CT2_REQUIRED_PROVENANCE_FIELDS),
            "weights_sha256": "lowercase 64-character SHA-256 hex digest",
            "supply_chain_required": True,
        },
        "fail_closed_checks": [
            "model directory path must exist and be a directory",
            "CT2 model.bin and config.json must be present",
            "source.spm and target.spm tokenizer files must be present",
            "provenance.json must parse as a JSON object",
            "placeholder provenance and registry values must be rejected",
            "secret-like provenance and registry fields must be rejected",
            "all required provenance fields must be non-empty",
            "hash fields must be 64-character SHA-256 hex digests",
            "registry binding metadata must identify the model and CT2 engine",
            "non-commercial licenses block production approval",
        ],
        "license_policy": {
            "non_commercial_allowed_for_local_evidence": True,
            "non_commercial_allowed_for_production_approval": False,
            "non_commercial_markers": list(_NON_COMMERCIAL_LICENSE_MARKERS),
            "known_engine_licenses": dict(CT2_ENGINE_LICENSES),
        },
        "model_registry_binding": {
            "required_fields": list(CT2_REQUIRED_REGISTRY_BINDING_FIELDS),
            "engine_family": "ct2_nmt",
            "expectation": (
                "validated directory evidence must bind to the registry "
                "candidate model_id, engine_id, cache location, and quality "
                "evidence reference before it can support a BHS 100 claim"
            ),
        },
        "runtime_load_acceptance_packet": {
            "artifact_type": (
                "phase23_ct2_model_directory_runtime_acceptance_packet"
            ),
            "template_path": (
                "docs/evidence-templates/"
                "ct2-model-directory-runtime-acceptance-packet.template.json"
            ),
            "requires_model_directory_artifact": True,
            "requires_model_digests_and_provenance": True,
            "requires_license_security_review": True,
            "requires_non_mock_ct2_runtime_load": True,
            "requires_translation_smoke": True,
            "requires_registry_activation_swap_refs": True,
            "requires_command_transcripts_and_digests": True,
            "requires_aggregate_ledger_pr_check_refs": True,
            "local_shape_only": True,
            "helper_claims_bhs_100": False,
        },
        "remaining_blockers_for_bhs_100": _bhs_100_blockers(),
    }


def validate_ct2_model_directory_evidence(
    model_dir: str | Path,
    *,
    engine_id: str,
    registry_binding: Mapping[str, Any] | None = None,
) -> CT2ModelDirectoryEvidence:
    """Validate local CT2 directory evidence shape without loading CT2."""

    path = Path(model_dir)
    errors: list[str] = []
    present_files: list[str] = []
    missing_files: list[str] = []
    provenance_fields = _empty_fields(CT2_REQUIRED_PROVENANCE_FIELDS)
    registry_fields = _registry_fields(registry_binding)
    local_evidence: list[str] = []

    if engine_id not in CT2_MODEL_DIR_ENV_VARS:
        errors.append(f"unknown CT2 engine_id: {engine_id}")
    if registry_binding is not None:
        _reject_placeholder_strings(registry_binding, errors, "registry_binding")
        _reject_secret_like_fields_and_values(
            registry_binding,
            errors,
            "registry_binding",
        )

    if not path.is_dir():
        errors.append(f"model directory does not exist: {path}")
        missing_files = list(CT2_REQUIRED_FILES)
    else:
        for filename in CT2_REQUIRED_FILES:
            if (path / filename).is_file():
                present_files.append(filename)
            else:
                missing_files.append(filename)
                errors.append(f"missing required file: {filename}")
        if present_files:
            local_evidence.append("required CT2 directory file presence was checked")

        provenance_path = path / "provenance.json"
        if provenance_path.is_file():
            provenance_fields.update(_load_provenance_fields(provenance_path, errors))
            local_evidence.append("provenance.json was parsed without CT2 runtime")

    errors.extend(_validate_provenance_fields(provenance_fields))
    errors.extend(_validate_registry_binding(registry_fields, engine_id))

    license_value = provenance_fields.get("license")
    license_policy = _license_policy(license_value)
    if license_policy["production_approval_blocked"]:
        errors.append(
            "non-commercial license blocks production approval: "
            f"{license_value}"
        )

    if registry_binding is not None:
        local_evidence.append("registry binding metadata was supplied")

    return CT2ModelDirectoryEvidence(
        schema_version="phase23-ct2-model-directory-evidence-v1",
        model_dir=str(path),
        engine_id=engine_id,
        env_var=CT2_MODEL_DIR_ENV_VARS.get(engine_id),
        valid_local_shape=not errors,
        production_or_live_evidence_claimed=False,
        required_files=list(CT2_REQUIRED_FILES),
        present_files=present_files,
        missing_files=missing_files,
        provenance_fields=provenance_fields,
        registry_binding_fields=registry_fields,
        license_policy=license_policy,
        fail_closed_errors=errors,
        local_evidence=local_evidence,
        bhs_100_blockers=_bhs_100_blockers(),
    )


def _load_provenance_fields(
    provenance_path: Path,
    errors: list[str],
) -> dict[str, str | None]:
    try:
        payload = json.loads(provenance_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"provenance.json is not valid JSON: {exc}")
        return _empty_fields(CT2_REQUIRED_PROVENANCE_FIELDS)

    if not isinstance(payload, dict):
        errors.append("provenance.json must contain a JSON object")
        return _empty_fields(CT2_REQUIRED_PROVENANCE_FIELDS)

    _reject_placeholder_strings(payload, errors, "provenance.json")
    _reject_secret_like_fields_and_values(payload, errors, "provenance.json")

    return {
        field: _optional_str(payload.get(field))
        for field in CT2_REQUIRED_PROVENANCE_FIELDS
    }


def _validate_provenance_fields(fields: Mapping[str, str | None]) -> list[str]:
    errors: list[str] = []
    for field in CT2_REQUIRED_PROVENANCE_FIELDS:
        if not fields.get(field):
            errors.append(f"missing provenance field: {field}")
        elif _is_placeholder(fields[field] or ""):
            errors.append(f"provenance field {field} must not be a placeholder")

    for field in ("weights_sha256", "intoto_attestation_sha256", "sbom_sha256"):
        value = fields.get(field)
        if value and not _is_sha256(value):
            errors.append(f"provenance field {field} must be a SHA-256 digest")
    return errors


def _registry_fields(
    registry_binding: Mapping[str, Any] | None,
) -> dict[str, str | None]:
    if registry_binding is None:
        return _empty_fields(CT2_REQUIRED_REGISTRY_BINDING_FIELDS)
    return {
        field: _optional_str(registry_binding.get(field))
        for field in CT2_REQUIRED_REGISTRY_BINDING_FIELDS
    }


def _validate_registry_binding(
    fields: Mapping[str, str | None],
    engine_id: str,
) -> list[str]:
    errors: list[str] = []
    for field in CT2_REQUIRED_REGISTRY_BINDING_FIELDS:
        if not fields.get(field):
            errors.append(f"missing registry binding field: {field}")
        elif _is_placeholder(fields[field] or ""):
            errors.append(f"registry binding field {field} must not be a placeholder")
    if fields.get("engine_id") and fields["engine_id"] != engine_id:
        errors.append(
            "registry binding engine_id does not match requested engine_id: "
            f"{fields['engine_id']} != {engine_id}"
        )
    if fields.get("engine_family") and fields["engine_family"] != "ct2_nmt":
        errors.append("registry binding engine_family must be ct2_nmt")
    return errors


def _license_policy(license_value: str | None) -> dict[str, Any]:
    normalized = (license_value or "").lower()
    is_non_commercial = any(
        marker.lower() in normalized for marker in _NON_COMMERCIAL_LICENSE_MARKERS
    )
    return {
        "license": license_value,
        "non_commercial": is_non_commercial,
        "local_evidence_allowed": bool(license_value),
        "production_approval_blocked": is_non_commercial,
        "production_approval_reason": (
            "non-commercial model licenses require explicit replacement or "
            "approved legal policy before production use"
            if is_non_commercial
            else None
        ),
    }


def _bhs_100_blockers() -> list[str]:
    return [
        "no approved CT2 model directory artifact validates in this environment",
        "no live CTranslate2 runtime load or translation smoke evidence is claimed",
        "no accepted PHASE-23 CT2 runtime/load acceptance packet is attached",
        "no production deployment evidence is attached",
        "no production model registry activation/swap evidence is attached",
        "no approved license/security review sign-off is attached",
        "non-commercial model licenses cannot support production approval",
    ]


def _empty_fields(fields: tuple[str, ...]) -> dict[str, str | None]:
    return {field: None for field in fields}


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _is_sha256(value: str) -> bool:
    normalized = value.strip().lower()
    if len(normalized) != _SHA256_HEX_LENGTH:
        return False
    try:
        int(normalized, 16)
    except ValueError:
        return False
    return True


def _reject_placeholder_strings(
    payload: Mapping[str, Any],
    errors: list[str],
    prefix: str,
) -> None:
    for path, value in _walk(payload, prefix):
        if isinstance(value, str) and _is_placeholder(value):
            errors.append(f"{path} must not contain placeholder values")


def _reject_secret_like_fields_and_values(
    payload: Mapping[str, Any],
    errors: list[str],
    prefix: str,
) -> None:
    for path, value in _walk(payload, prefix):
        field_name = path.rsplit(".", 1)[-1].casefold()
        if field_name in _FORBIDDEN_SECRET_KEYS:
            errors.append(f"{path} must not contain secret-like keys")
        if isinstance(value, str):
            lowered = value.casefold()
            if any(marker in lowered for marker in _SECRET_VALUE_MARKERS):
                errors.append(f"{path} must not contain secret-like values")


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_walk(child, child_path))
        return items
    if isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{prefix}[{index}]"
            items.extend(_walk(child, child_path))
        return items
    items.append((prefix, value))
    return items


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    return (
        not stripped
        or lowered in _PLACEHOLDER_VALUES
        or (stripped.startswith("<") and stripped.endswith(">"))
    )
