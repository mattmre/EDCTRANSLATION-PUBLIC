"""PHASE-44 plugin sandbox runtime artifact template validation.

This module validates the shape of non-evidence templates and supplied runtime
artifact payloads for PHASE-44. It does not run sandbox probes, verify
attestation signatures, authenticate reviewers, or approve BHS 100.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import BRUTAL_HONESTY_KIT_VERSION
from edc_translation.plugin_sandbox_evidence import BHS_100_BLOCKERS


PHASE_ID = "PHASE-44"
TEMPLATE_ARTIFACT_TYPE = "phase44_plugin_sandbox_runtime_artifacts_template"
RUNTIME_ARTIFACT_TYPE = "phase44_plugin_sandbox_runtime_artifacts"
TEMPLATE_SCHEMA_VERSION = "phase44.plugin_sandbox_runtime_artifacts_template.v1"
RUNTIME_SCHEMA_VERSION = "phase44.plugin_sandbox_runtime_artifacts.v1"

REQUIRED_SECTIONS = (
    "filesystem_sandbox",
    "network_sandbox",
    "process_sandbox",
    "runtime_sandbox",
    "security_operator_approval",
    "manual_review_linkage",
)

REQUIRED_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "review_ref",
    "command_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder",
    "template_required",
}

REAL_REVIEW_STATUSES = {
    "approved",
    "approved-with-conditions",
    "reviewed-approved",
    "reviewed-pass",
}

CLAIMING_STATUSES = {
    "approved",
    "claimable",
    "complete",
    "current",
    "passed",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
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

DENIED_RESULTS = {"blocked", "denied", "pass-denied"}

SECTION_REQUIRED_SIGNAL_FIELDS = {
    "filesystem_sandbox": (
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
        "path_escape_probe_result",
    ),
    "network_sandbox": (
        "default_deny_egress",
        "allowed_destinations",
        "denied_egress_probe_result",
        "denied_ingress_probe_result",
    ),
    "process_sandbox": (
        "non_root_user",
        "no_privilege_escalation",
        "capabilities_dropped",
        "seccomp_profile",
        "pid_namespace_isolated",
        "process_escape_probe_result",
    ),
    "runtime_sandbox": (
        "runtime_name",
        "runtime_version",
        "sandbox_profile_ref",
        "plugin_runtime_id",
        "plugin_bundle_ref",
        "attestation_ref",
        "attestation_sha256",
        "attestation_verification_result",
    ),
    "security_operator_approval": (
        "security_reviewed",
        "operator_approved",
        "approved_by",
        "approved_at",
        "approval_ref",
        "scope",
    ),
    "manual_review_linkage": (
        "reviewer_id",
        "reviewed_commit",
        "reviewed_range",
        "manual_review_ref",
        "score_artifact_ref",
        "disproof_attempt_summary",
    ),
}

RUNTIME_BLOCKERS = (
    "Template is non-evidence and cannot close PHASE-44.",
    *BHS_100_BLOCKERS,
)


def phase44_runtime_artifact_template_contract() -> dict[str, Any]:
    """Return the PHASE-44 runtime artifact template contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "non_evidence_plugin_sandbox_runtime_artifact_template",
        "template_only": True,
        "production_or_live_evidence_claimed": False,
        "security_approval_claimed": False,
        "manual_review_claimed": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": list(REQUIRED_SECTION_FIELDS),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": list(RUNTIME_BLOCKERS),
    }


def load_plugin_sandbox_runtime_artifact_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-44 runtime artifact template JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_plugin_sandbox_runtime_artifact_template(payload)


def validate_plugin_sandbox_runtime_artifact_template(payload: Any) -> dict[str, Any]:
    """Validate the checked-in PHASE-44 non-evidence runtime template."""

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            runtime_artifact_shape_valid=False,
            missing=[],
            rejected=["plugin sandbox runtime artifact template must be a JSON object"],
            validated_sections=[],
            scope="plugin_sandbox_runtime_artifact_template_validation",
        )

    _validate_common_template_top_level(payload, missing=missing, rejected=rejected)

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_template_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )

    guardrails = _mapping(payload.get("claimability_guardrails"))
    _validate_guardrails(guardrails, missing=missing, rejected=rejected)

    if not _string_list(payload.get("required_before_phase44_close")):
        rejected.append("required_before_phase44_close must be a non-empty list")

    _reject_recursive_template_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=valid,
        runtime_artifact_shape_valid=False,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
        scope="plugin_sandbox_runtime_artifact_template_validation",
    )


def validate_plugin_sandbox_runtime_artifact(payload: Any) -> dict[str, Any]:
    """Validate a supplied real PHASE-44 runtime artifact shape.

    A valid result means the submitted payload has the expected reviewed refs
    and denied/verified signals. This still does not prove the refs are real or
    convert the current repo into BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            runtime_artifact_shape_valid=False,
            missing=[],
            rejected=["plugin sandbox runtime artifact must be a JSON object"],
            validated_sections=[],
            scope="plugin_sandbox_runtime_artifact_shape_validation",
        )

    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "brutal_honesty_kit",
        "environment",
        "repository_revision",
        "captured_at",
        "sections",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != RUNTIME_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {RUNTIME_ARTIFACT_TYPE}")
    if payload.get("schema_version") != RUNTIME_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {RUNTIME_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for a real artifact shape")
    if payload.get("evidence_status") != "reviewed_runtime_artifact":
        rejected.append("evidence_status must be reviewed_runtime_artifact")
    if payload.get("environment") not in {"staging", "production"}:
        rejected.append("environment must be staging or production")
    if not _parse_timestamp(str(payload.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")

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
        _validate_runtime_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )

    _reject_recursive_real_artifact_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=False,
        runtime_artifact_shape_valid=valid,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
        scope="plugin_sandbox_runtime_artifact_shape_validation",
    )


def phase44_runtime_artifact_blockers() -> list[str]:
    """Return blockers that remain until reviewed runtime artifacts exist."""

    return list(RUNTIME_BLOCKERS)


def _validate_common_template_top_level(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "template_notice",
        "brutal_honesty_kit",
        "sections",
        "claimability_guardrails",
        "required_before_phase44_close",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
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


def _validate_template_section(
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

    for ref_field in ("artifact_ref", "review_ref", "command_ref"):
        ref = str(section.get(ref_field, "")).strip()
        if ref and not _is_placeholder(ref):
            rejected.append(
                f"sections.{section_name}.{ref_field} must be a placeholder, not a real evidence ref"
            )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts needed before close"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list checks needed before close"
        )


def _validate_runtime_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")
    for field in SECTION_REQUIRED_SIGNAL_FIELDS[section_name]:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if status not in REAL_REVIEW_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
        )

    for ref_field in ("artifact_ref", "review_ref", "command_ref"):
        ref = str(section.get(ref_field, "")).strip()
        if not ref or _is_placeholder(ref):
            rejected.append(
                f"sections.{section_name}.{ref_field} must reference a reviewed real artifact"
            )

    _validate_section_specific_runtime_signals(section_name, section, rejected)


def _validate_section_specific_runtime_signals(
    section_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section_name == "filesystem_sandbox":
        for field in (
            "read_only_root_filesystem",
            "host_filesystem_mounts_blocked",
            "write_paths_constrained",
        ):
            if section.get(field) is not True:
                rejected.append(f"sections.{section_name}.{field} must be true")
        if str(section.get("path_escape_probe_result", "")).strip() not in DENIED_RESULTS:
            rejected.append(
                "sections.filesystem_sandbox.path_escape_probe_result must be denied"
            )
    elif section_name == "network_sandbox":
        if section.get("default_deny_egress") is not True:
            rejected.append("sections.network_sandbox.default_deny_egress must be true")
        if not isinstance(section.get("allowed_destinations"), list):
            rejected.append(
                "sections.network_sandbox.allowed_destinations must be a list"
            )
        for field in ("denied_egress_probe_result", "denied_ingress_probe_result"):
            if str(section.get(field, "")).strip() not in DENIED_RESULTS:
                rejected.append(f"sections.network_sandbox.{field} must be denied")
    elif section_name == "process_sandbox":
        for field in ("non_root_user", "no_privilege_escalation", "pid_namespace_isolated"):
            if section.get(field) is not True:
                rejected.append(f"sections.process_sandbox.{field} must be true")
        capabilities = section.get("capabilities_dropped")
        if not isinstance(capabilities, list) or "ALL" not in {
            str(item).upper() for item in capabilities
        }:
            rejected.append("sections.process_sandbox.capabilities_dropped must include ALL")
        seccomp_profile = str(section.get("seccomp_profile", "")).strip().casefold()
        if seccomp_profile not in {"localhost", "runtime/default", "runtimedefault"}:
            rejected.append(
                "sections.process_sandbox.seccomp_profile must be RuntimeDefault or localhost"
            )
        if str(section.get("process_escape_probe_result", "")).strip() not in DENIED_RESULTS:
            rejected.append(
                "sections.process_sandbox.process_escape_probe_result must be denied"
            )
    elif section_name == "runtime_sandbox":
        runtime_name = str(section.get("runtime_name", "")).strip().casefold()
        if runtime_name in {"", "in-process", "local-process", "none"}:
            rejected.append("sections.runtime_sandbox.runtime_name must name a sandbox")
        if not _is_sha256_ref(str(section.get("attestation_sha256", ""))):
            rejected.append("sections.runtime_sandbox.attestation_sha256 must be SHA-256")
        if section.get("attestation_verification_result") != "verified":
            rejected.append(
                "sections.runtime_sandbox.attestation_verification_result must be verified"
            )
    elif section_name == "security_operator_approval":
        for field in ("security_reviewed", "operator_approved"):
            if section.get(field) is not True:
                rejected.append(f"sections.security_operator_approval.{field} must be true")
        if not _parse_timestamp(str(section.get("approved_at", ""))):
            rejected.append("sections.security_operator_approval.approved_at must be ISO-8601")
        scope = str(section.get("scope", "")).casefold()
        for required in ("filesystem", "network", "process", "runtime"):
            if required not in scope:
                rejected.append(
                    "sections.security_operator_approval.scope must cover filesystem, network, process, and runtime"
                )
                break
    elif section_name == "manual_review_linkage":
        if len(str(section.get("reviewed_commit", "")).strip()) < 7:
            rejected.append(
                "sections.manual_review_linkage.reviewed_commit must identify the reviewed commit"
            )
        if len(str(section.get("disproof_attempt_summary", "")).strip()) < 20:
            rejected.append(
                "sections.manual_review_linkage.disproof_attempt_summary must summarize review attempts"
            )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "phase44_score_claimed",
        "production_or_live_evidence_claimed",
        "security_approval_claimed",
        "manual_review_claimed",
        "requires_real_reviewed_artifacts",
        "reject_template_as_evidence",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "production_or_live_evidence_claimed",
        "security_approval_claimed",
        "manual_review_claimed",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("phase44_score_claimed") not in (None, 0):
        rejected.append("claimability_guardrails.phase44_score_claimed must be null or 0")
    if guardrails.get("requires_real_reviewed_artifacts") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_reviewed_artifacts must be true"
        )
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append("claimability_guardrails.reject_template_as_evidence must be true")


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
            if lowered in {
                "claimable_100",
                "bhs_100_claimed",
                "production_or_live_evidence_claimed",
                "security_approval_claimed",
                "manual_review_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true in a template")
            if lowered in {"phase44_score_claimed", "official_bhs_score"} and nested == 100:
                rejected.append(f"{nested_path} must not be 100 in a template")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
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


def _reject_recursive_real_artifact_overclaims(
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
            if lowered in {"claimable_100", "bhs_100_claimed"} and nested is True:
                rejected.append(f"{nested_path} must not be true in this local validator")
            if lowered in {"phase44_score_claimed", "official_bhs_score"} and nested == 100:
                rejected.append(f"{nested_path} must not be 100 in this local validator")
            _reject_recursive_real_artifact_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_real_artifact_overclaims(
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
            if lowered in FORBIDDEN_SECRET_KEYS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEYS
            ):
                rejected.append(f"{nested_path} must not appear in artifact metadata")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    runtime_artifact_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
    scope: str,
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": scope,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "runtime_artifact_type": RUNTIME_ARTIFACT_TYPE,
        "template_shape_valid": template_shape_valid,
        "runtime_artifact_shape_valid": runtime_artifact_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_security_approval": False,
        "helper_claims_manual_review": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(RUNTIME_BLOCKERS),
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
