"""PHASE-49 final BHS claim package template validation.

This module validates the shape of a non-evidence template for a final BHS
claim package. It deliberately rejects templates that try to act as current
production proof, manual review proof, or claimable BHS 100 evidence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import BRUTAL_HONESTY_KIT_VERSION


PHASE_ID = "PHASE-49"
ARTIFACT_TYPE = "phase49_final_bhs_claim_package_template"
SCHEMA_VERSION = "phase49.final_bhs_claim_package_template.v1"

REQUIRED_SECTIONS = (
    "local_scorecard_aggregate",
    "live_smoke",
    "production_artifacts",
    "manual_review",
    "bhs_run_claimability",
)

REQUIRED_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

TEMPLATE_STATUSES = {
    "template_required",
    "missing_real_evidence",
    "placeholder",
}

CLAIMING_STATUSES = {
    "approved",
    "claimable",
    "complete",
    "current",
    "passed",
    "ready_for_claim",
    "satisfied",
    "validated",
}

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "authorization",
    "credential",
    "credentials",
    "password",
    "secret",
    "token",
}

BHS_100_BLOCKERS = (
    "Final package is a template only, not evidence.",
    "Current local scorecard and aggregate refs must be attached from real generated artifacts.",
    "Reviewed non-mock live smoke evidence must be attached.",
    "Typed production/live evidence artifacts must be attached for every production requirement.",
    "Independent manual review tied to current HEAD and reviewed range must be attached.",
    "Strict bhs-run claimability output must be attached and must show claimable_100 only after real evidence is present.",
)


def phase49_final_artifact_template_contract() -> dict[str, Any]:
    """Return the local PHASE-49 final-package template contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_final_claim_package_template",
        "production_or_live_evidence_claimed": False,
        "manual_review_claimed": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": list(REQUIRED_SECTION_FIELDS),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_final_bhs_claim_package_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a final BHS claim package template JSON file."""

    import json

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_final_bhs_claim_package_template(payload)


def validate_final_bhs_claim_package_template(payload: Any) -> dict[str, Any]:
    """Validate a PHASE-49 non-evidence final claim package template.

    A valid result means the template has the required slots and guardrails.
    It does not mean PHASE-49 is closed or BHS 100 is claimable.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            missing=[],
            rejected=["final BHS claim package template must be a JSON object"],
            validated_sections=[],
        )

    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "brutal_honesty_kit",
        "sections",
        "claimability_guardrails",
        "required_before_phase49_close",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true")
    if payload.get("evidence_status") != "template_non_evidence":
        rejected.append("evidence_status must be template_non_evidence")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_section(section_name, section, missing=missing, rejected=rejected)

    guardrails = _mapping(payload.get("claimability_guardrails"))
    _validate_guardrails(guardrails, missing=missing, rejected=rejected)

    required_before_close = payload.get("required_before_phase49_close")
    if not isinstance(required_before_close, list) or not required_before_close:
        rejected.append("required_before_phase49_close must be a non-empty list")

    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    return _result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase49_bhs_100_blockers() -> list[str]:
    """Return blockers that remain until real final BHS evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if status not in TEMPLATE_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, not a real evidence ref"
        )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts needed before close"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list checks needed before close"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "official_bhs_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
        "requires_real_evidence",
        "reject_template_as_evidence",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    if guardrails.get("claimable_100") is not False:
        rejected.append("claimability_guardrails.claimable_100 must be false")
    for field in (
        "official_bhs_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    if guardrails.get("requires_real_evidence") is not True:
        rejected.append("claimability_guardrails.requires_real_evidence must be true")
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append("claimability_guardrails.reject_template_as_evidence must be true")


def _reject_recursive_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {"claimable_100", "bhs_100_claimed", "final_claimable"}:
                if nested is True:
                    rejected.append(f"{nested_path} must not be true in a template")
            if lowered in {"official_bhs_score", "official_score"} and nested == 100:
                rejected.append(f"{nested_path} must not be 100 in a template")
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
            if lowered in FORBIDDEN_SECRET_KEYS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEYS
            ):
                rejected.append(f"{nested_path} must not appear in a template")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_claim_package_template_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_manual_review": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _is_placeholder(value: str) -> bool:
    return value.startswith("<") and value.endswith(">")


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
