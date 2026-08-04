"""PHASE-20 production BHS evidence bundle template validation.

This module validates local bundle metadata only. It enumerates the required
production evidence slots and rejects template/current-claim overstatements,
but it never creates or accepts live production evidence by itself.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-20"
ARTIFACT_TYPE = "phase20_production_bhs_evidence_bundle_template"
SCHEMA_VERSION = "phase20.production_bhs_evidence_bundle.v1"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "current_revision",
    "production_evidence_classes",
    "acceptance_rules",
    "claimability_guardrails",
)

REQUIRED_CLASS_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_ref",
    "artifact_kind",
    "required_controls",
    "required_real_artifacts",
    "acceptance_checks",
    "status",
)

NON_EVIDENCE_STATUSES = {
    "template_non_evidence",
    "placeholder_non_evidence",
    "missing_real_evidence",
}

SUPPLIED_SHAPE_STATUSES = {
    "real_artifact_ref_supplied",
    "pending_external_validation",
}

CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "complete",
    "current",
    "passed",
    "production_validated",
    "ready_for_claim",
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
    "PHASE-20 bundle template is local metadata only, not production evidence.",
    "Every production evidence class must point to a real typed artifact before review.",
    "Every typed production artifact must validate through the strict BHS evidence gate.",
    "Manual reviewed score artifact is still required before claimable BHS 100.",
    "Current repo official production/live BHS remains 0 until real artifacts are supplied.",
)


def phase20_production_bhs_bundle_contract() -> dict[str, Any]:
    """Return the PHASE-20 local production bundle contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_production_bhs_bundle_template",
        "required_production_evidence_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "template_must_be_non_evidence": True,
        "rejects_current_claimability": True,
        "fail_closed": True,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase20_production_bhs_bundle(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-20 production BHS bundle JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_bhs_bundle(payload)


def validate_phase20_production_bhs_bundle(payload: Any) -> dict[str, Any]:
    """Validate local PHASE-20 bundle shape without claiming production proof."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            bundle_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=["PHASE-20 production BHS bundle must be a JSON object"],
            validated_classes=[],
        )

    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    template_only = payload.get("template_only")
    evidence_status = str(payload.get("evidence_status", "")).strip()
    if template_only is not True:
        rejected.append("template_only must be true for the checked-in template")
    if evidence_status != "template_non_evidence":
        rejected.append("evidence_status must be template_non_evidence")

    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    _validate_revision(_mapping(payload.get("current_revision")), missing=missing, rejected=rejected)
    supplied_shape_complete = _validate_classes(
        payload.get("production_evidence_classes"),
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )
    _validate_acceptance_rules(
        _mapping(payload.get("acceptance_rules")),
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        bundle_shape_valid=not missing and not rejected,
        supplied_shape_complete=supplied_shape_complete and not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )


def phase20_bhs_100_blockers() -> list[str]:
    """Return blockers that remain until real production evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_revision(
    revision: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("repository", "branch", "commit_sha", "generated_at"):
        if _is_blank(revision.get(field)):
            missing.append(f"current_revision.{field}")
    binding = str(revision.get("binding_status", "")).strip()
    if binding not in {"template_placeholder", "current_revision_recorded"}:
        rejected.append(
            "current_revision.binding_status must be template_placeholder or current_revision_recorded"
        )
    if (
        binding == "template_placeholder"
        and not _is_placeholder(str(revision.get("commit_sha", "")))
    ):
        rejected.append("template current_revision.commit_sha must remain a placeholder")


def _validate_classes(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_evidence_classes must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_evidence_classes[{index}] must be an object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_evidence_classes[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production evidence class: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_evidence_classes.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")

    supplied_count = 0
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
        validated_classes.append(evidence_class)
        _validate_class(evidence_class, spec, item, missing=missing, rejected=rejected)
        if _class_has_supplied_ref(item):
            supplied_count += 1

    return supplied_count == len(expected)


def _validate_class(
    evidence_class: str,
    spec: Mapping[str, Any],
    item: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_evidence_classes.{evidence_class}"
    for field in REQUIRED_CLASS_FIELDS:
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

    status = str(item.get("status", "")).strip()
    allowed_statuses = NON_EVIDENCE_STATUSES | SUPPLIED_SHAPE_STATUSES
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim current production evidence")

    artifact_ref = str(item.get("artifact_ref", "")).strip()
    if status in NON_EVIDENCE_STATUSES and artifact_ref and not _is_placeholder(artifact_ref):
        rejected.append(f"{prefix}.artifact_ref must be a placeholder while status is {status}")
    if status in SUPPLIED_SHAPE_STATUSES and _is_placeholder(artifact_ref):
        rejected.append(f"{prefix}.artifact_ref must point to a real artifact ref when supplied")

    if not _string_list(item.get("required_real_artifacts")):
        rejected.append(f"{prefix}.required_real_artifacts must be a non-empty string list")
    if not _string_list(item.get("acceptance_checks")):
        rejected.append(f"{prefix}.acceptance_checks must be a non-empty string list")


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_all_production_classes",
        "require_current_revision_binding",
        "require_bhk_371_binding",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "require_manual_review_artifact",
        "no_credentials_or_secret_values",
    )
    for field in required_true:
        if field not in rules:
            missing.append(f"acceptance_rules.{field}")
        elif rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")
    if rules.get("accepted_environments") != ["production", "approved_staging"]:
        rejected.append(
            "acceptance_rules.accepted_environments must be ['production', 'approved_staging']"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "current_repo_claimable",
        "official_bhs_score",
        "production_live_score",
        "requires_real_production_artifacts",
        "reject_fake_current_claimability",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in ("claimable_100", "current_repo_claimable"):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "production_live_score"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in (
        "requires_real_production_artifacts",
        "reject_fake_current_claimability",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _class_has_supplied_ref(item: Mapping[str, Any]) -> bool:
    status = str(item.get("status", "")).strip()
    artifact_ref = str(item.get("artifact_ref", "")).strip()
    return status in SUPPLIED_SHAPE_STATUSES and bool(artifact_ref) and not _is_placeholder(artifact_ref)


def _reject_recursive_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {
                "claimable_100",
                "bhs_100_claimed",
                "current_repo_claimable",
                "final_claimable",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true in PHASE-20 local evidence")
            if lowered in {"official_bhs_score", "official_score", "production_live_score"} and nested == 100:
                rejected.append(f"{nested_path} must not be 100 in PHASE-20 local evidence")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in FORBIDDEN_SECRET_KEYS:
                rejected.append(f"{nested_path} must not appear in the bundle")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    bundle_shape_valid: bool,
    supplied_shape_complete: bool,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "production_bhs_evidence_bundle_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "bundle_shape_valid": bundle_shape_valid,
        "supplied_shape_complete": supplied_shape_complete,
        "validated_classes": validated_classes,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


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
