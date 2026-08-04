"""PHASE-30 review readiness matrix validators.

This module validates local readiness-matrix metadata for the strict
production/live BHS gate. It enumerates the required strict bhs-run,
production/live, manual review, aggregate, ledger, and final-package inputs,
but it does not run BHS, inspect live systems, authenticate reviewers, or raise
the official BHS score.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-30"
TEMPLATE_ARTIFACT_TYPE = "phase30_review_readiness_matrix_template"
MATRIX_ARTIFACT_TYPE = "phase30_review_readiness_matrix"
TEMPLATE_SCHEMA_VERSION = "phase30.review_readiness_matrix_template.v1"
MATRIX_SCHEMA_VERSION = "phase30.review_readiness_matrix.v1"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "current_revision",
    "required_inputs",
    "production_live_inputs",
    "claimability_guardrails",
    "required_before_phase30_close",
)

REQUIRED_REVISION_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "generated_at",
    "binding_status",
)

REQUIRED_GATE_INPUTS = (
    "strict_bhs_run",
    "production_live_bundle",
    "manual_review_score_artifact",
    "aggregate_breakdown",
    "bhs_ledger",
    "phase30_final_review_package",
)

GATE_INPUT_SPECS: dict[str, dict[str, str]] = {
    "strict_bhs_run": {
        "input_type": "strict_bhs_run_manifest",
        "evidence_source_kind": "strict_bhs_run",
    },
    "production_live_bundle": {
        "input_type": "typed_production_live_bundle",
        "evidence_source_kind": "production_live",
    },
    "manual_review_score_artifact": {
        "input_type": "independent_manual_review_score_artifact",
        "evidence_source_kind": "manual_review",
    },
    "aggregate_breakdown": {
        "input_type": "bhs_aggregate_breakdown",
        "evidence_source_kind": "aggregate",
    },
    "bhs_ledger": {
        "input_type": "bhs_score_ledger",
        "evidence_source_kind": "ledger",
    },
    "phase30_final_review_package": {
        "input_type": "phase30_final_review_package",
        "evidence_source_kind": "final_review_package",
    },
}

REQUIRED_GATE_INPUT_FIELDS = (
    "input_type",
    "evidence_source_kind",
    "status",
    "artifact_ref",
    "review_ref",
    "command_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

REQUIRED_PRODUCTION_LIVE_INPUT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "status",
    "artifact_ref",
    "review_ref",
    "command_ref",
    "required_controls",
    "required_real_artifacts",
    "acceptance_checks",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}

REAL_SHAPE_STATUSES = {
    "pending_external_validation",
    "real_artifact_ref_supplied",
    "shape_ready_for_external_review",
}

CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "claimable_100",
    "complete",
    "current",
    "passed",
    "production_validated",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "validated",
}

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "authorization",
    "bearer",
    "credential",
    "credentials",
    "password",
    "secret",
    "token",
}

BHS_100_BLOCKERS = (
    "Local PHASE-30 readiness matrix validation is shape-only and cannot raise official BHS.",
    "A real strict bhs-run manifest from the current revision is required.",
    "All production/live evidence classes must point to reviewed real artifacts.",
    "A valid independent manual reviewed score artifact is required.",
    "Aggregate breakdown and BHS ledger refs must be current and externally reviewed.",
    "The PHASE-30 final review package must validate against real current evidence.",
)


@dataclass(frozen=True)
class Phase30ReviewReadinessMatrixResult:
    """Structured result for PHASE-30 readiness matrix validation."""

    phase: str
    scope: str
    template_artifact_type: str
    matrix_artifact_type: str
    template_shape_valid: bool
    matrix_shape_valid: bool
    supplied_shape_complete: bool
    validated_gate_inputs: list[str]
    validated_production_live_inputs: list[str]
    missing: list[str]
    rejected: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_manual_review: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_review_readiness_matrix_contract() -> dict[str, Any]:
    """Return the PHASE-30 review readiness matrix contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "matrix_artifact_type": MATRIX_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "matrix_schema_version": MATRIX_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "strict_production_live_bhs_gate_readiness_matrix",
        "required_gate_inputs": list(REQUIRED_GATE_INPUTS),
        "required_production_live_inputs": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "template_must_be_non_evidence": True,
        "rejects_fake_current_claimability": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_current_evidence": 0,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_shape_statuses": sorted(REAL_SHAPE_STATUSES),
        "claiming_statuses_rejected_in_templates": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase30_review_readiness_matrix_blockers(),
    }


def load_phase30_review_readiness_matrix_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-30 readiness matrix template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_review_readiness_matrix_template(payload)


def validate_phase30_review_readiness_matrix_template(payload: Any) -> dict[str, Any]:
    """Validate the checked-in PHASE-30 readiness template as non-evidence."""

    return _validate(payload, mode="template")


def validate_phase30_review_readiness_matrix(payload: Any) -> dict[str, Any]:
    """Validate a supplied PHASE-30 readiness matrix shape.

    A valid result means the submitted matrix has all expected refs and local
    metadata shape. It is still not official BHS evidence and cannot make
    ``claimable_bhs_100`` true.
    """

    return _validate(payload, mode="matrix")


def phase30_review_readiness_matrix_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def _validate(payload: Any, *, mode: str) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_gate_inputs: list[str] = []
    validated_production_live_inputs: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            matrix_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=["PHASE-30 review readiness matrix must be a JSON object"],
            validated_gate_inputs=[],
            validated_production_live_inputs=[],
            scope=f"phase30_review_readiness_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    _validate_current_revision(
        _mapping(payload.get("current_revision")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    gate_inputs_complete = _validate_gate_inputs(
        payload.get("required_inputs"),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_gate_inputs=validated_gate_inputs,
    )
    production_inputs_complete = _validate_production_live_inputs(
        payload.get("production_live_inputs"),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_production_live_inputs=validated_production_live_inputs,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(payload.get("required_before_phase30_close")):
        rejected.append("required_before_phase30_close must be a non-empty list")

    if mode == "template":
        _reject_recursive_template_overclaims(payload, rejected=rejected)
    else:
        _reject_recursive_local_shape_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_shape_complete = (
        mode == "matrix" and gate_inputs_complete and production_inputs_complete and valid
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        matrix_shape_valid=mode == "matrix" and valid,
        supplied_shape_complete=supplied_shape_complete,
        missing=missing,
        rejected=rejected,
        validated_gate_inputs=validated_gate_inputs,
        validated_production_live_inputs=validated_production_live_inputs,
        scope=f"phase30_review_readiness_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact = TEMPLATE_ARTIFACT_TYPE if mode == "template" else MATRIX_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if mode == "template" else MATRIX_SCHEMA_VERSION
    expected_template_only = mode == "template"
    expected_status = "template_non_evidence" if mode == "template" else "shape_only_not_official"

    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_bhk(
    kit: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(kit.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_current_revision(
    revision: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVISION_FIELDS:
        if _is_blank(revision.get(field)):
            missing.append(f"current_revision.{field}")

    binding_status = str(revision.get("binding_status", "")).strip()
    expected_binding = (
        "template_placeholder" if mode == "template" else "current_revision_recorded"
    )
    if binding_status != expected_binding:
        rejected.append(f"current_revision.binding_status must be {expected_binding}")

    commit_sha = str(revision.get("commit_sha", "")).strip()
    commit_range = str(revision.get("commit_range", "")).strip()
    if mode == "template":
        for field in ("branch", "commit_sha", "commit_range", "generated_at"):
            value = str(revision.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template current_revision.{field} must remain a placeholder")
        return

    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("current_revision.commit_sha must be a 40-character hex SHA")
    if commit_range and ".." not in commit_range:
        rejected.append("current_revision.commit_range must contain '..'")
    generated_at = str(revision.get("generated_at", "")).strip()
    if generated_at and not _parse_timestamp(generated_at):
        rejected.append("current_revision.generated_at must be an ISO-8601 timestamp")


def _validate_gate_inputs(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_gate_inputs: list[str],
) -> bool:
    if not isinstance(value, Mapping):
        rejected.append("required_inputs must be a JSON object")
        return False

    expected = set(REQUIRED_GATE_INPUTS)
    observed = set(str(key) for key in value)
    for input_name in sorted(expected - observed):
        missing.append(f"required_inputs.{input_name}")
    for input_name in sorted(observed - expected):
        rejected.append(f"unknown required input: {input_name}")

    supplied_count = 0
    for input_name in REQUIRED_GATE_INPUTS:
        item = value.get(input_name)
        if not isinstance(item, Mapping):
            continue
        validated_gate_inputs.append(input_name)
        _validate_gate_input(
            input_name,
            item,
            mode=mode,
            missing=missing,
            rejected=rejected,
        )
        if mode == "matrix" and _has_real_refs(item):
            supplied_count += 1

    return supplied_count == len(REQUIRED_GATE_INPUTS)


def _validate_gate_input(
    input_name: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"required_inputs.{input_name}"
    spec = GATE_INPUT_SPECS[input_name]
    for field in REQUIRED_GATE_INPUT_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    if item.get("input_type") != spec["input_type"]:
        rejected.append(f"{prefix}.input_type must be {spec['input_type']}")
    if item.get("evidence_source_kind") != spec["evidence_source_kind"]:
        rejected.append(
            f"{prefix}.evidence_source_kind must be {spec['evidence_source_kind']}"
        )

    _validate_status_and_refs(
        prefix,
        item,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(item.get("required_real_artifacts")):
        rejected.append(f"{prefix}.required_real_artifacts must be a non-empty list")
    if not _string_list(item.get("acceptance_checks")):
        rejected.append(f"{prefix}.acceptance_checks must be a non-empty list")


def _validate_production_live_inputs(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_inputs: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_live_inputs must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_live_inputs[{index}] must be an object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_live_inputs[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production/live input: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_live_inputs.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production/live input: {evidence_class}")

    supplied_count = 0
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
        validated_production_live_inputs.append(evidence_class)
        _validate_production_live_input(
            evidence_class,
            spec,
            item,
            mode=mode,
            missing=missing,
            rejected=rejected,
        )
        if mode == "matrix" and _has_real_refs(item):
            supplied_count += 1

    return supplied_count == len(expected)


def _validate_production_live_input(
    evidence_class: str,
    spec: Mapping[str, Any],
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_live_inputs.{evidence_class}"
    for field in REQUIRED_PRODUCTION_LIVE_INPUT_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    if item.get("env_var") != spec["env"]:
        rejected.append(f"{prefix}.env_var must be {spec['env']}")
    if item.get("artifact_kind") != spec["kind"]:
        rejected.append(f"{prefix}.artifact_kind must be {spec['kind']}")

    expected_controls = {str(control) for control in spec.get("controls", [])}
    observed_controls = set(_string_list(item.get("required_controls")))
    missing_controls = sorted(expected_controls - observed_controls)
    if missing_controls:
        rejected.append(f"{prefix}.required_controls missing: {', '.join(missing_controls)}")

    _validate_status_and_refs(
        prefix,
        item,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(item.get("required_real_artifacts")):
        rejected.append(f"{prefix}.required_real_artifacts must be a non-empty list")
    if not _string_list(item.get("acceptance_checks")):
        rejected.append(f"{prefix}.acceptance_checks must be a non-empty list")


def _validate_status_and_refs(
    prefix: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    status = str(item.get("status", "")).strip()
    allowed_statuses = TEMPLATE_STATUSES if mode == "template" else REAL_SHAPE_STATUSES
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if mode == "template" and status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim current evidence")

    for field in ("artifact_ref", "review_ref", "command_ref"):
        ref = str(item.get(field, "")).strip()
        if _is_blank(ref):
            missing.append(f"{prefix}.{field}")
            continue
        if mode == "template" and not _is_placeholder(ref):
            rejected.append(f"{prefix}.{field} must be a placeholder in the template")
        if mode == "matrix" and _is_placeholder(ref):
            rejected.append(f"{prefix}.{field} must reference a real artifact")


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_fields = (
        "claimable_100",
        "current_repo_claimable",
        "official_bhs_score",
        "local_score_claimed",
        "product_e2e_score_claimed",
        "production_live_score_claimed",
        "strict_bhs_run_claimed",
        "production_or_live_evidence_claimed",
        "manual_review_claimed",
        "requires_real_current_evidence",
        "reject_templates_as_evidence",
        "reject_fake_current_claimability",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "current_repo_claimable",
        "strict_bhs_run_claimed",
        "production_or_live_evidence_claimed",
        "manual_review_claimed",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")

    for field in (
        "official_bhs_score",
        "local_score_claimed",
        "product_e2e_score_claimed",
        "production_live_score_claimed",
    ):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")

    for field in (
        "requires_real_current_evidence",
        "reject_templates_as_evidence",
        "reject_fake_current_claimability",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _reject_recursive_template_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true in a PHASE-30 template")
            if lowered in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100 in a PHASE-30 template")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim current evidence in a PHASE-30 template"
                )
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_local_shape_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(
                    f"{nested_path} cannot be true because local shape validation "
                    "cannot raise official BHS"
                )
            if lowered in _score_claim_keys() and nested == 100:
                rejected.append(
                    f"{nested_path} cannot be 100 because local shape validation "
                    "cannot raise official BHS"
                )
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim approval in local shape validation"
                )
            _reject_recursive_local_shape_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_local_shape_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(f"{nested_path} must not appear in readiness metadata")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    matrix_shape_valid: bool,
    supplied_shape_complete: bool,
    missing: list[str],
    rejected: list[str],
    validated_gate_inputs: list[str],
    validated_production_live_inputs: list[str],
    scope: str,
) -> dict[str, Any]:
    return Phase30ReviewReadinessMatrixResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        matrix_artifact_type=MATRIX_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        matrix_shape_valid=matrix_shape_valid,
        supplied_shape_complete=supplied_shape_complete,
        validated_gate_inputs=validated_gate_inputs,
        validated_production_live_inputs=validated_production_live_inputs,
        missing=missing,
        rejected=rejected,
        helper_claims_strict_bhs_run=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_manual_review=False,
        official_bhs_score=0,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _has_real_refs(item: Mapping[str, Any]) -> bool:
    return all(
        str(item.get(field, "")).strip()
        and not _is_placeholder(str(item.get(field, "")).strip())
        for field in ("artifact_ref", "review_ref", "command_ref")
    )


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return not value
    if isinstance(value, list | tuple | set):
        return not value
    return False


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "current_repo_claimable",
        "final_claimable",
        "manual_review_claimed",
        "production_or_live_evidence_claimed",
        "strict_bhs_run_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "local_score",
        "local_score_claimed",
        "product_e2e_score",
        "product_e2e_score_claimed",
        "production_live_score",
        "production_live_score_claimed",
    }


def _status_claim_keys() -> set[str]:
    return {"binding_status", "evidence_status", "review_status", "status"}


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES
