"""PHASE-44 plugin sandbox probe-attestation validation.

This module validates a non-evidence template and supplied probe-attestation
payload shapes for PHASE-44. It does not execute probes, verify signatures,
authenticate reviewers, read credentials, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.plugin_sandbox_evidence import BHS_100_BLOCKERS


PHASE_ID = "PHASE-44"
TEMPLATE_ARTIFACT_TYPE = "phase44_plugin_sandbox_probe_attestation_template"
REAL_ARTIFACT_TYPE = "phase44_plugin_sandbox_probe_attestation"
TEMPLATE_SCHEMA_VERSION = "phase44.plugin_sandbox_probe_attestation_template.v1"
REAL_SCHEMA_VERSION = "phase44.plugin_sandbox_probe_attestation.v1"

REQUIRED_SECTIONS = (
    "filesystem_probe",
    "network_deny_probe",
    "process_isolation_probe",
    "runtime_attestation_verification",
    "security_operator_approval",
    "command_transcripts",
    "artifact_digests",
    "current_commit_binding",
    "manual_review_linkage",
)

REQUIRED_COMMON_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "review_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

SECTION_REQUIRED_FIELDS = {
    "filesystem_probe": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "probe_name",
        "executed_at",
        "runtime_environment_ref",
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
        "allowed_write_paths",
        "path_escape_probe_result",
        "probe_exit_code",
        "artifact_sha256",
        "command_transcript_name",
    ),
    "network_deny_probe": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "probe_name",
        "executed_at",
        "runtime_environment_ref",
        "default_deny_egress",
        "allowed_destinations",
        "denied_probe_targets",
        "denied_egress_probe_result",
        "denied_ingress_probe_result",
        "probe_exit_code",
        "artifact_sha256",
        "command_transcript_name",
    ),
    "process_isolation_probe": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "probe_name",
        "executed_at",
        "runtime_environment_ref",
        "non_root_user",
        "no_privilege_escalation",
        "capabilities_dropped",
        "seccomp_profile",
        "pid_namespace_isolated",
        "process_escape_probe_result",
        "probe_exit_code",
        "artifact_sha256",
        "command_transcript_name",
    ),
    "runtime_attestation_verification": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "sandbox_enabled",
        "runtime_name",
        "runtime_version",
        "sandbox_profile_ref",
        "plugin_runtime_id",
        "plugin_bundle_ref",
        "plugin_bundle_sha256",
        "attestation_ref",
        "attestation_sha256",
        "attestation_verification_result",
        "verified_at",
        "verifier_id",
        "verification_command_name",
        "verification_artifact_sha256",
    ),
    "security_operator_approval": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "security_reviewed",
        "operator_approved",
        "approved_by",
        "approved_at",
        "approval_ref",
        "approval_artifact_sha256",
        "scope",
    ),
    "command_transcripts": (*REQUIRED_COMMON_SECTION_FIELDS, "items"),
    "artifact_digests": (*REQUIRED_COMMON_SECTION_FIELDS, "items"),
    "current_commit_binding": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "binding_status",
    ),
    "manual_review_linkage": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "independent_reviewer",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "disproof_attempt_summary",
        "blockers_acknowledged",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "approved-with-conditions",
        "manual-reviewed",
        "passed-reviewed",
        "reviewed-approved",
        "verified-reviewed",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "claimable",
        "complete",
        "current",
        "passed",
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
DENIED_RESULTS = frozenset({"blocked", "denied", "pass-denied"})
VERIFIED_RESULTS = frozenset({"verified"})
REAL_EVIDENCE_STATUSES = frozenset(
    {"external_probe_attestation_shape_only", "synthetic_probe_attestation_shape_only"}
)
LOCAL_OR_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "local", "localhost", "mock", "test"}
)
IN_PROCESS_RUNTIME_NAMES = frozenset(
    {"", "in-process", "local-process", "none", "python-subprocess", "same-process"}
)
BLOCKED_IDENTITIES = frozenset(
    {
        "approver",
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "operator",
        "reviewer",
        "security",
        "self",
        "tbd",
        "todo",
        "unknown",
    }
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer_token",
        "client_secret",
        "credential",
        "credentials",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "filesystem_probe",
        "network_deny_probe",
        "process_isolation_probe",
        "runtime_attestation_verification",
        "security_operator_approval_review",
        "manual_review_linkage_validation",
    }
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "transcript_ref",
    "transcript_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "captured_at",
)
REQUIRED_DIGEST_NAMES = frozenset(
    {
        "filesystem_probe_artifact",
        "network_deny_probe_artifact",
        "process_isolation_probe_artifact",
        "runtime_attestation_artifact",
        "security_operator_approval_artifact",
        "manual_review_artifact",
        "command_transcripts_index",
    }
)
REQUIRED_DIGEST_FIELDS = (
    "name",
    "artifact_ref",
    "sha256",
    "digest_algorithm",
    "reviewed",
)

PROBE_ATTESTATION_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-44.",
    "Reviewed filesystem probe artifact with denied path escape result is missing.",
    "Reviewed network deny probe artifact with denied ingress and egress results is missing.",
    "Reviewed process isolation probe artifact with denied process escape result is missing.",
    "Reviewed runtime attestation verification artifact is missing.",
    "Reviewed security and operator approval covering all probe lanes is missing.",
    "Reviewed command transcripts and SHA-256 artifact digests are missing.",
    "Current commit/range binding and independent manual review linkage are missing.",
    *BHS_100_BLOCKERS,
)


def phase44_probe_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-44 probe-attestation shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "plugin_sandbox_probe_attestation_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "runs_runtime_probes": False,
        "verifies_runtime_attestation": False,
        "authenticates_reviewers": False,
        "template_only": True,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_digest_names": sorted(REQUIRED_DIGEST_NAMES),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase44_probe_attestation_blockers(),
    }


def load_plugin_sandbox_probe_attestation_template(path: str | Path) -> dict[str, Any]:
    """Load and validate the PHASE-44 non-evidence probe-attestation template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_plugin_sandbox_probe_attestation_template(payload)


def load_plugin_sandbox_probe_attestation(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-44 probe-attestation payload shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_plugin_sandbox_probe_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_plugin_sandbox_probe_attestation_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence PHASE-44 probe template."""

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            probe_attestation_shape_valid=False,
            missing=[],
            rejected=["plugin sandbox probe-attestation template must be a JSON object"],
            validated_sections=[],
            scope="plugin_sandbox_probe_attestation_template_validation",
        )

    _validate_top_level(
        payload,
        template_only=True,
        current_commit_sha="",
        current_commit_range="",
        missing=missing,
        rejected=rejected,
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
            template_only=True,
            current_commit_sha="",
            current_commit_range="",
            missing=missing,
            rejected=rejected,
        )

    _validate_guardrails(_mapping(payload.get("claimability_guardrails")), missing, rejected)
    if not _string_list(payload.get("required_before_phase44_close")):
        rejected.append("required_before_phase44_close must be a non-empty list")

    _reject_recursive_overclaims(payload, template_only=True, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=valid,
        probe_attestation_shape_valid=False,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
        scope="plugin_sandbox_probe_attestation_template_validation",
    )


def validate_plugin_sandbox_probe_attestation(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-44 probe-attestation shape.

    A valid result confirms local shape consistency only. It does not prove
    that referenced artifacts exist, that probes really ran, or that PHASE-44
    can claim BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            probe_attestation_shape_valid=False,
            missing=[],
            rejected=["plugin sandbox probe-attestation must be a JSON object"],
            validated_sections=[],
            scope="plugin_sandbox_probe_attestation_shape_validation",
        )

    if not _is_full_sha(current_commit_sha):
        rejected.append(
            "current_commit_sha validator input must be a 40-character hex SHA"
        )
    if ".." not in current_commit_range:
        rejected.append("current_commit_range validator input must contain '..'")

    _validate_top_level(
        payload,
        template_only=False,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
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
            template_only=False,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )

    _validate_guardrails(_mapping(payload.get("claimability_guardrails")), missing, rejected)
    if not _string_list(payload.get("required_before_phase44_close")):
        rejected.append("required_before_phase44_close must be a non-empty list")

    _reject_recursive_overclaims(payload, template_only=False, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=False,
        probe_attestation_shape_valid=valid,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
        scope="plugin_sandbox_probe_attestation_shape_validation",
    )


def phase44_probe_attestation_blockers() -> list[str]:
    """Return blockers that remain until reviewed runtime artifacts exist."""

    return list(PROBE_ATTESTATION_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    template_only: bool,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "brutal_honesty_kit",
        "environment",
        "captured_at",
        "current_commit_sha",
        "current_commit_range",
        "sections",
        "claimability_guardrails",
        "required_before_phase44_close",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

    if template_only and _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    else:
        if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
        if payload.get("schema_version") != REAL_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
        if payload.get("template_only") is not False:
            rejected.append("template_only must be false for supplied attestation shape")
        if payload.get("evidence_status") not in REAL_EVIDENCE_STATUSES:
            rejected.append(
                "evidence_status must be external_probe_attestation_shape_only "
                "or synthetic_probe_attestation_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied attestation shape")
        if payload.get("environment") != "production":
            rejected.append("environment must be production for PHASE-44 closure")
        if _is_local_or_dev_environment(str(payload.get("environment", ""))):
            rejected.append("environment must not be localhost, local, mock, test, or dev")
        if not _parse_timestamp(str(payload.get("captured_at", ""))):
            rejected.append("captured_at must be an ISO-8601 timestamp")
        _validate_commit_binding_fields(
            "top-level",
            str(payload.get("current_commit_sha", "")),
            str(payload.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in SECTION_REQUIRED_FIELDS[section_name]:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    _validate_section_common(
        section_name,
        section,
        template_only=template_only,
        rejected=rejected,
    )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list required artifacts"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list acceptance checks"
        )

    if template_only:
        return

    if section_name == "filesystem_probe":
        _validate_filesystem_probe(section, rejected=rejected)
    elif section_name == "network_deny_probe":
        _validate_network_deny_probe(section, rejected=rejected)
    elif section_name == "process_isolation_probe":
        _validate_process_isolation_probe(section, rejected=rejected)
    elif section_name == "runtime_attestation_verification":
        _validate_runtime_attestation_verification(section, rejected=rejected)
    elif section_name == "security_operator_approval":
        _validate_security_operator_approval(section, rejected=rejected)
    elif section_name == "command_transcripts":
        _validate_command_transcripts(section.get("items"), missing, rejected)
    elif section_name == "artifact_digests":
        _validate_artifact_digests(section.get("items"), missing, rejected)
    elif section_name == "current_commit_binding":
        _validate_current_commit_binding(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "manual_review_linkage":
        _validate_manual_review_linkage(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_section_common(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    rejected: list[str],
) -> None:
    status = str(section.get("status", "")).strip()
    if template_only:
        if status not in TEMPLATE_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
            )
        if status.casefold() in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        _validate_template_placeholders(
            f"sections.{section_name}",
            section,
            rejected=rejected,
        )
        return

    if status not in REAL_REVIEW_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not be a bare claim")
    for ref_field in ("artifact_ref", "review_ref"):
        _validate_real_ref(
            f"sections.{section_name}.{ref_field}",
            section.get(ref_field),
            rejected=rejected,
        )


def _validate_filesystem_probe(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in (
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.filesystem_probe.{field} must be true")
    allowed_paths = section.get("allowed_write_paths")
    if not isinstance(allowed_paths, list) or not allowed_paths:
        rejected.append(
            "sections.filesystem_probe.allowed_write_paths must be a non-empty list"
        )
    elif any(not str(path).startswith("/") for path in allowed_paths):
        rejected.append(
            "sections.filesystem_probe.allowed_write_paths must be absolute paths"
        )
    _validate_denied_result(
        "sections.filesystem_probe.path_escape_probe_result",
        section.get("path_escape_probe_result"),
        rejected=rejected,
    )
    _validate_probe_common("sections.filesystem_probe", section, rejected=rejected)


def _validate_network_deny_probe(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("default_deny_egress") is not True:
        rejected.append("sections.network_deny_probe.default_deny_egress must be true")
    if not _string_list(section.get("allowed_destinations")):
        rejected.append(
            "sections.network_deny_probe.allowed_destinations must be a non-empty list"
        )
    if not _string_list(section.get("denied_probe_targets")):
        rejected.append(
            "sections.network_deny_probe.denied_probe_targets must be a non-empty list"
        )
    _validate_denied_result(
        "sections.network_deny_probe.denied_egress_probe_result",
        section.get("denied_egress_probe_result"),
        rejected=rejected,
    )
    _validate_denied_result(
        "sections.network_deny_probe.denied_ingress_probe_result",
        section.get("denied_ingress_probe_result"),
        rejected=rejected,
    )
    _validate_probe_common("sections.network_deny_probe", section, rejected=rejected)


def _validate_process_isolation_probe(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("non_root_user", "no_privilege_escalation", "pid_namespace_isolated"):
        if section.get(field) is not True:
            rejected.append(f"sections.process_isolation_probe.{field} must be true")
    capabilities = section.get("capabilities_dropped")
    if not isinstance(capabilities, list) or "ALL" not in {
        str(item).upper() for item in capabilities
    }:
        rejected.append(
            "sections.process_isolation_probe.capabilities_dropped must include ALL"
        )
    seccomp_profile = str(section.get("seccomp_profile", "")).strip().casefold()
    if seccomp_profile not in {"runtimedefault", "runtime/default"}:
        rejected.append(
            "sections.process_isolation_probe.seccomp_profile must be RuntimeDefault"
        )
    _validate_denied_result(
        "sections.process_isolation_probe.process_escape_probe_result",
        section.get("process_escape_probe_result"),
        rejected=rejected,
    )
    _validate_probe_common(
        "sections.process_isolation_probe",
        section,
        rejected=rejected,
    )


def _validate_runtime_attestation_verification(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("sandbox_enabled") is not True:
        rejected.append(
            "sections.runtime_attestation_verification.sandbox_enabled must be true"
        )
    runtime_name = str(section.get("runtime_name", "")).strip().casefold()
    if runtime_name in IN_PROCESS_RUNTIME_NAMES:
        rejected.append(
            "sections.runtime_attestation_verification.runtime_name must name a real sandbox"
        )
    for ref_field in ("sandbox_profile_ref", "plugin_bundle_ref", "attestation_ref"):
        _validate_real_ref(
            f"sections.runtime_attestation_verification.{ref_field}",
            section.get(ref_field),
            rejected=rejected,
        )
    for digest_field in (
        "plugin_bundle_sha256",
        "attestation_sha256",
        "verification_artifact_sha256",
    ):
        _validate_sha256(
            f"sections.runtime_attestation_verification.{digest_field}",
            section.get(digest_field),
            rejected=rejected,
        )
    if section.get("attestation_verification_result") not in VERIFIED_RESULTS:
        rejected.append(
            "sections.runtime_attestation_verification."
            "attestation_verification_result must be verified"
        )
    if not _parse_timestamp(str(section.get("verified_at", ""))):
        rejected.append(
            "sections.runtime_attestation_verification.verified_at must be ISO-8601"
        )
    if _is_fake_identity(str(section.get("verifier_id", ""))):
        rejected.append(
            "sections.runtime_attestation_verification.verifier_id must identify a real reviewer/verifier"
        )


def _validate_security_operator_approval(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.security_operator_approval.{field} must be true")
    if _is_fake_identity(str(section.get("approved_by", ""))):
        rejected.append(
            "sections.security_operator_approval.approved_by must identify a real approver"
        )
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append(
            "sections.security_operator_approval.approved_at must be ISO-8601"
        )
    _validate_real_ref(
        "sections.security_operator_approval.approval_ref",
        section.get("approval_ref"),
        rejected=rejected,
    )
    _validate_sha256(
        "sections.security_operator_approval.approval_artifact_sha256",
        section.get("approval_artifact_sha256"),
        rejected=rejected,
    )
    scope = str(section.get("scope", "")).casefold()
    for required in ("filesystem", "network", "process", "runtime"):
        if required not in scope:
            rejected.append(
                "sections.security_operator_approval.scope must cover filesystem, "
                "network, process, and runtime"
            )
            break


def _validate_command_transcripts(
    items: Any,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(items, list) or not items:
        rejected.append("sections.command_transcripts.items must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"sections.command_transcripts.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{prefix}.{field}")
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        _validate_real_ref(
            f"{prefix}.transcript_ref",
            item.get("transcript_ref"),
            rejected=rejected,
        )
        _validate_sha256(
            f"{prefix}.transcript_sha256",
            item.get("transcript_sha256"),
            rejected=rejected,
        )
        expected = _int_value(item.get("expected_exit_code"))
        actual = _int_value(item.get("actual_exit_code"))
        if expected is None:
            rejected.append(f"{prefix}.expected_exit_code must be an integer")
        if actual is None:
            rejected.append(f"{prefix}.actual_exit_code must be an integer")
        if expected is not None and actual is not None and expected != actual:
            rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
        if not _parse_timestamp(str(item.get("captured_at", ""))):
            rejected.append(f"{prefix}.captured_at must be ISO-8601")
        _reject_bad_reference_string(
            f"{prefix}.command",
            str(item.get("command", "")),
            rejected=rejected,
        )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"sections.command_transcripts.items.{required_name}")


def _validate_artifact_digests(
    items: Any,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(items, list) or not items:
        rejected.append("sections.artifact_digests.items must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"sections.artifact_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        for field in REQUIRED_DIGEST_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{prefix}.{field}")
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        _validate_real_ref(
            f"{prefix}.artifact_ref",
            item.get("artifact_ref"),
            rejected=rejected,
        )
        _validate_sha256(f"{prefix}.sha256", item.get("sha256"), rejected=rejected)
        if str(item.get("digest_algorithm", "")).strip().casefold() != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        if item.get("reviewed") is not True:
            rejected.append(f"{prefix}.reviewed must be true")

    for required_name in sorted(REQUIRED_DIGEST_NAMES - seen):
        missing.append(f"sections.artifact_digests.items.{required_name}")


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_commit_binding_fields(
        "sections.current_commit_binding",
        str(section.get("current_commit_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("binding_status") != "current-reviewed":
        rejected.append(
            "sections.current_commit_binding.binding_status must be current-reviewed"
        )
    _validate_real_ref(
        "sections.current_commit_binding.binding_ref",
        section.get("binding_ref"),
        rejected=rejected,
    )
    _validate_sha256(
        "sections.current_commit_binding.binding_sha256",
        section.get("binding_sha256"),
        rejected=rejected,
    )


def _validate_manual_review_linkage(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if _is_fake_identity(str(section.get("reviewer_id", ""))):
        rejected.append(
            "sections.manual_review_linkage.reviewer_id must identify a real independent reviewer"
        )
    if section.get("independent_reviewer") is not True:
        rejected.append("sections.manual_review_linkage.independent_reviewer must be true")
    _validate_commit_binding_fields(
        "sections.manual_review_linkage",
        str(section.get("reviewed_commit_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for ref_field in ("manual_review_ref", "score_artifact_ref"):
        _validate_real_ref(
            f"sections.manual_review_linkage.{ref_field}",
            section.get(ref_field),
            rejected=rejected,
        )
    for digest_field in ("manual_review_sha256", "score_artifact_sha256"):
        _validate_sha256(
            f"sections.manual_review_linkage.{digest_field}",
            section.get(digest_field),
            rejected=rejected,
        )
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 40:
        rejected.append(
            "sections.manual_review_linkage.disproof_attempt_summary must summarize disproof attempts"
        )
    if section.get("blockers_acknowledged") is not True:
        rejected.append("sections.manual_review_linkage.blockers_acknowledged must be true")


def _validate_probe_common(
    prefix: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if not _parse_timestamp(str(section.get("executed_at", ""))):
        rejected.append(f"{prefix}.executed_at must be ISO-8601")
    _validate_real_ref(
        f"{prefix}.runtime_environment_ref",
        section.get("runtime_environment_ref"),
        rejected=rejected,
    )
    _validate_sha256(
        f"{prefix}.artifact_sha256",
        section.get("artifact_sha256"),
        rejected=rejected,
    )
    if _int_value(section.get("probe_exit_code")) is None:
        rejected.append(f"{prefix}.probe_exit_code must be an integer")


def _validate_commit_binding_fields(
    prefix: str,
    commit_sha: str,
    commit_range: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = commit_sha.strip()
    commit_range = commit_range.strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.current_commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current HEAD")
    if ".." not in commit_range:
        rejected.append(f"{prefix}.current_commit_range must contain '..'")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.current_commit_range does not match current range")


def _validate_denied_result(path: str, value: Any, *, rejected: list[str]) -> None:
    if str(value or "").strip().casefold() not in DENIED_RESULTS:
        rejected.append(f"{path} must be denied")


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "phase44_score_claimed",
        "production_or_live_evidence_claimed",
        "runtime_attestation_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
        "requires_real_reviewed_artifacts",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "runtime_attestation_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("phase44_score_claimed") not in (None, 0):
        rejected.append("claimability_guardrails.phase44_score_claimed must be null or 0")
    for field in (
        "requires_real_reviewed_artifacts",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_template_placeholders(
    prefix: str,
    value: Any,
    *,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_prefix = f"{prefix}.{key}"
            key_text = str(key).casefold()
            if key_text.endswith("_ref") or key_text in {"artifact_ref", "review_ref"}:
                text = str(nested or "").strip()
                if text and not _is_placeholder(text):
                    rejected.append(f"{nested_prefix} must be a placeholder in a template")
            if key_text.endswith("_sha256"):
                text = str(nested or "").strip()
                if text and not _is_placeholder(text):
                    rejected.append(f"{nested_prefix} must be a placeholder in a template")
            _validate_template_placeholders(nested_prefix, nested, rejected=rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(
                f"{prefix}[{index}]",
                nested,
                rejected=rejected,
            )


def _validate_real_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder(text):
        rejected.append(f"{path} must reference a reviewed real artifact, not a placeholder")
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template as evidence")
    _reject_bad_reference_string(path, text, rejected=rejected)


def _validate_sha256(path: str, value: Any, *, rejected: list[str]) -> None:
    if not _is_sha256_ref(str(value or "")):
        rejected.append(f"{path} must be SHA-256")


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
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in {
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "current_repo_claimable",
                "manual_review_claimed",
                "production_or_live_evidence_claimed",
                "runtime_attestation_claimed",
                "security_operator_approval_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "bhs_score",
                "official_bhs_score",
                "phase44_bhs_score",
                "phase44_score_claimed",
                "score",
            } and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not use a bare claiming status")
            if not template_only and isinstance(nested, str):
                if _is_placeholder(nested):
                    rejected.append(f"{nested_path} must not be a placeholder")
                if _is_template_ref(nested):
                    rejected.append(f"{nested_path} must not reference template evidence")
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


def _reject_secret_like_keys(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in FORBIDDEN_SECRET_KEY_TOKENS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_bad_reference_string(
    path: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    lowered = value.strip().casefold()
    if any(token in lowered for token in ("localhost", "127.0.0.1", "::1", "dev-only")):
        rejected.append(f"{path} must not reference localhost or dev-only targets")
    if lowered.startswith(("dev://", "local://", "mock://")):
        rejected.append(f"{path} must not reference localhost, local, mock, or dev targets")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"}:
        host = (parsed.hostname or "").casefold()
        if _is_local_host(host):
            rejected.append(f"{path} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    probe_attestation_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
    scope: str,
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": scope,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_shape_valid": template_shape_valid,
        "probe_attestation_shape_valid": probe_attestation_shape_valid,
        "shape_only_valid": probe_attestation_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_runtime_attestation": False,
        "helper_claims_security_operator_approval": False,
        "helper_claims_manual_review": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase44_probe_attestation_blockers(),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    return text.startswith("<") and text.endswith(">")


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template.json" in lowered
        or "docs/evidence-templates" in lowered
        or lowered.startswith("template://")
        or lowered in {"template_non_evidence", "template_placeholder"}
    )


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 40:
        return False
    try:
        int(stripped, 16)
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


def _is_local_or_dev_environment(value: str) -> bool:
    return value.strip().casefold() in LOCAL_OR_DEV_ENVIRONMENTS


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _is_fake_identity(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder(value):
        return True
    if lowered in BLOCKED_IDENTITIES:
        return True
    return any(token in lowered for token in ("fake", "placeholder", "example"))
