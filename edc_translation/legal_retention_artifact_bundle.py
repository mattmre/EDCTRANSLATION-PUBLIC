"""PHASE-42 TSA, legal-hold, and retention artifact-bundle validation.

This module validates either a non-evidence template or the local shape of a
real PHASE-42 artifact bundle. It does not approve a TSA, verify RFC3161
tokens, authenticate legal authority, enforce retention, or make BHS 100
claimable.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import BRUTAL_HONESTY_KIT_VERSION


PHASE_ID = "PHASE-42"
ARTIFACT_TYPE = "phase42_legal_retention_artifact_bundle"
SCHEMA_VERSION = "phase42.legal_retention_artifact_bundle.v1"

REQUIRED_SECTIONS = (
    "tsa_approval",
    "rfc3161_timestamp_roundtrip",
    "legal_hold_status",
    "retention_policy_binding",
    "approval_evidence",
    "manual_review_linkage",
)

REQUIRED_SECTION_FIELDS = {
    "tsa_approval": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "tsa_url",
        "tsa_policy_ref",
        "tsa_certificate_chain_ref",
        "network_destination_ref",
        "review_ref",
    ),
    "rfc3161_timestamp_roundtrip": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "roundtrip_started_at",
        "roundtrip_completed_at",
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
        "verification_result",
        "verification_artifact_ref",
    ),
    "legal_hold_status": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "legal_hold_status",
        "matter_ref",
        "custodian_scope_ref",
        "release_authority_ref",
        "review_ref",
    ),
    "retention_policy_binding": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "policy_ref",
        "retention_policy",
        "retention_period",
        "retention_class",
        "keep_days",
        "storage_backend_ref",
        "cnpg_retention_policy",
        "evidence_retention_table_ref",
        "disposition_process_ref",
        "review_ref",
    ),
    "approval_evidence": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "legal_approval_ref",
        "security_approval_ref",
        "operator_approval_ref",
        "approved_by",
        "approved_at",
        "scope",
    ),
    "manual_review_linkage": (
        "slot_type",
        "status",
        "artifact_ref",
        "required_real_artifacts",
        "acceptance_checks",
        "review_ref",
        "reviewed_commit",
        "reviewed_range",
        "reviewer_id",
        "score_artifact_ref",
        "blockers_acknowledged",
    ),
}

TEMPLATE_STATUSES = {
    "template_required",
    "missing_real_evidence",
    "placeholder",
}

REAL_ARTIFACT_STATUSES = {
    "reviewed-approved",
    "verified",
    "reviewed-none-active",
    "active-reviewed",
    "approved-with-conditions",
    "manual-reviewed",
}

CLAIMING_STATUSES = {
    "approved",
    "claimable",
    "complete",
    "current",
    "enforced",
    "passed",
    "proven",
    "ready_for_claim",
    "satisfied",
    "valid",
    "validated",
}

ALLOWED_LEGAL_HOLD_STATUSES = {
    "active",
    "inactive-reviewed",
    "reviewed-none-active",
}

ALLOWED_RETENTION_CLASSES = {
    "commit",
    "local-only",
    "hash-only",
    "redacted-summary",
    "external-artifact",
}

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "authorization",
    "auth_token",
    "bearer_token",
    "credential",
    "credentials",
    "id_token",
    "password",
    "refresh_token",
    "secret",
    "token",
}

BHS_100_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-42.",
    "Reviewed production TSA URL approval artifact must be attached.",
    "Reviewed RFC3161 request/response roundtrip and verification artifact must be attached.",
    "Reviewed legal-hold status artifact must be attached for the evidence scope.",
    "Approved retention policy binding must attach CNPG/object-store/BHK retention refs.",
    "Legal, security, and operator approval artifacts must be attached.",
    "Independent manual score review tied to the current commit must be attached.",
    "Local validation checks shape only and cannot raise production/live BHS to 100.",
)


def phase42_legal_retention_artifact_bundle_contract() -> dict[str, Any]:
    """Return the local PHASE-42 artifact-bundle contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "tsa_legal_hold_retention_artifact_bundle_template",
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "retention_enforcement_claimed": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in REQUIRED_SECTION_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_ARTIFACT_STATUSES),
        "claiming_statuses_rejected_for_templates": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase42_legal_retention_artifact_bundle(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-42 artifact-bundle JSON document."""

    import json

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase42_legal_retention_artifact_bundle(payload)


def validate_phase42_legal_retention_artifact_bundle(payload: Any) -> dict[str, Any]:
    """Validate a PHASE-42 artifact-bundle template or real artifact shape.

    A valid template result only means the placeholder slots and guardrails are
    present. A valid real-artifact shape only means required fields and basic
    consistency pass local checks; external legal/TSA/retention proof remains
    outside this helper.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            real_artifact_shape_valid=False,
            missing=[],
            rejected=["PHASE-42 artifact bundle must be a JSON object"],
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
        "required_before_phase42_close",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    template_only = payload.get("template_only") is True
    real_artifact_mode = payload.get("template_only") is False
    evidence_status = str(payload.get("evidence_status", "")).strip()
    if template_only:
        if evidence_status != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    elif real_artifact_mode:
        if evidence_status != "external_artifact_shape_only":
            rejected.append("evidence_status must be external_artifact_shape_only")
    else:
        rejected.append("template_only must be true for templates or false for real artifact shape")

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
        _validate_section(
            section_name,
            section,
            template_only=template_only,
            real_artifact_mode=real_artifact_mode,
            missing=missing,
            rejected=rejected,
        )

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    required_before_close = payload.get("required_before_phase42_close")
    if not isinstance(required_before_close, list) or not required_before_close:
        rejected.append("required_before_phase42_close must be a non-empty list")

    _reject_recursive_overclaims(payload, template_only=template_only, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    template_shape_valid = template_only and not missing and not rejected
    real_artifact_shape_valid = real_artifact_mode and not missing and not rejected
    return _result(
        template_shape_valid=template_shape_valid,
        real_artifact_shape_valid=real_artifact_shape_valid,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase42_artifact_bundle_bhs_100_blockers() -> list[str]:
    """Return blockers that remain until real PHASE-42 evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_artifact_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SECTION_FIELDS[section_name]:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if template_only:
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
    elif real_artifact_mode:
        if status not in REAL_ARTIFACT_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(REAL_ARTIFACT_STATUSES)}"
            )
        artifact_ref = str(section.get("artifact_ref", "")).strip()
        if not artifact_ref or _is_placeholder(artifact_ref):
            rejected.append(f"sections.{section_name}.artifact_ref must reference a real artifact")
        _validate_real_section(section_name, section, rejected=rejected)

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts needed before close"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list checks needed before close"
        )


def _validate_real_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section_name == "tsa_approval":
        tsa_url = str(section.get("tsa_url", "")).strip()
        if not _is_https_url(tsa_url):
            rejected.append("sections.tsa_approval.tsa_url must be an HTTPS URL")
        if _is_local_url(tsa_url):
            rejected.append("sections.tsa_approval.tsa_url must not be localhost")
    elif section_name == "rfc3161_timestamp_roundtrip":
        started = _parse_timestamp(str(section.get("roundtrip_started_at", "")))
        completed = _parse_timestamp(str(section.get("roundtrip_completed_at", "")))
        if not started:
            rejected.append(
                "sections.rfc3161_timestamp_roundtrip.roundtrip_started_at must be ISO-8601"
            )
        if not completed:
            rejected.append(
                "sections.rfc3161_timestamp_roundtrip.roundtrip_completed_at must be ISO-8601"
            )
        if started and completed and completed < started:
            rejected.append(
                "sections.rfc3161_timestamp_roundtrip.roundtrip_completed_at must be >= started"
            )
        if section.get("verification_result") != "verified":
            rejected.append(
                "sections.rfc3161_timestamp_roundtrip.verification_result must be verified"
            )
        for field in (
            "request_artifact_sha256",
            "response_artifact_sha256",
            "message_digest_sha256",
            "timestamp_token_sha256",
        ):
            if not _is_sha256_ref(str(section.get(field, ""))):
                rejected.append(f"sections.rfc3161_timestamp_roundtrip.{field} must be SHA-256")
    elif section_name == "legal_hold_status":
        status = str(section.get("legal_hold_status", "")).strip()
        if status not in ALLOWED_LEGAL_HOLD_STATUSES:
            rejected.append("sections.legal_hold_status.legal_hold_status is not approved")
        matter_ref = str(section.get("matter_ref", "")).strip().casefold()
        if status == "active" and matter_ref in {"", "none", "none-active", "n/a"}:
            rejected.append("sections.legal_hold_status.matter_ref is required for active hold")
    elif section_name == "retention_policy_binding":
        retention_class = str(section.get("retention_class", "")).strip()
        if retention_class not in ALLOWED_RETENTION_CLASSES:
            rejected.append(
                "sections.retention_policy_binding.retention_class is not approved"
            )
        keep_days = _int_or_none(section.get("keep_days"))
        if keep_days is None or keep_days < 1:
            rejected.append("sections.retention_policy_binding.keep_days must be positive")
        retention_policy = str(section.get("retention_policy", "")).strip()
        cnpg_policy = str(section.get("cnpg_retention_policy", "")).strip()
        if retention_policy and cnpg_policy and retention_policy != cnpg_policy:
            rejected.append(
                "sections.retention_policy_binding.cnpg_retention_policy must match retention_policy"
            )
    elif section_name == "approval_evidence":
        if not _parse_timestamp(str(section.get("approved_at", ""))):
            rejected.append("sections.approval_evidence.approved_at must be ISO-8601")
    elif section_name == "manual_review_linkage":
        if section.get("blockers_acknowledged") is not True:
            rejected.append(
                "sections.manual_review_linkage.blockers_acknowledged must be true"
            )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "phase42_claimable_100",
        "production_or_live_evidence_claimed_by_template",
        "legal_approval_claimed_by_template",
        "retention_enforcement_claimed_by_template",
        "requires_real_external_artifacts",
        "reject_template_as_evidence",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "phase42_claimable_100",
        "production_or_live_evidence_claimed_by_template",
        "legal_approval_claimed_by_template",
        "retention_enforcement_claimed_by_template",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("requires_real_external_artifacts") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_external_artifacts must be true"
        )
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append("claimability_guardrails.reject_template_as_evidence must be true")


def _reject_recursive_overclaims(
    value: Any,
    *,
    template_only: bool,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {
                "claimable_100",
                "phase42_claimable_100",
                "bhs_100_claimed",
                "final_claimable",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {"official_bhs_score", "phase42_bhs_score"} and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if template_only and lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            if template_only and lowered.endswith("_ref"):
                nested_text = str(nested).strip()
                if nested_text and not _is_placeholder(nested_text):
                    rejected.append(f"{nested_path} must be a placeholder in a template")
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in FORBIDDEN_SECRET_KEYS or any(
                token in lowered
                for token in ("api_key", "authorization", "credential", "password", "secret")
            ):
                rejected.append(f"{nested_path} must not appear in a PHASE-42 bundle")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    real_artifact_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "phase42_legal_retention_artifact_bundle_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "real_artifact_shape_valid": real_artifact_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "helper_claims_retention_enforcement": False,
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


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    host = (urlparse(value).hostname or "").casefold()
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local")


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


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
