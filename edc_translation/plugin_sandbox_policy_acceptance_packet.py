"""PHASE-44 plugin sandbox policy acceptance packet validation.

This module validates non-evidence templates and supplied packet shapes for the
PHASE-44 plugin sandbox policy acceptance lane. It does not execute probes,
verify attestations, authenticate reviewers, inspect live clusters, read
credentials, update ledgers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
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
TEMPLATE_ARTIFACT_TYPE = (
    "phase44_plugin_sandbox_policy_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = "phase44_plugin_sandbox_policy_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_policy_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase44.plugin_sandbox_policy_acceptance_packet.v1"
MAX_PACKET_AGE_DAYS = 30

PROBE_SECTIONS = (
    "filesystem_escape_probes",
    "network_escape_probes",
    "process_escape_probes",
    "env_secret_escape_probes",
    "syscall_seccomp_policy",
)
REQUIRED_PROBE_FAMILIES = (
    "filesystem",
    "network",
    "process",
    "env-secret",
    "syscall-seccomp",
)
REQUIRED_SECTIONS = (
    *PROBE_SECTIONS,
    "runtime_attestation_verification",
    "security_operator_approval",
    "command_transcript_digest_package",
    "current_commit_binding",
    "aggregate_ledger_binding",
    "pr_check_refs",
    "manual_review_artifacts",
    "redaction_secret_scan",
)
REQUIRED_LINKED_SECTIONS = (
    *PROBE_SECTIONS,
    "runtime_attestation_verification",
    "security_operator_approval",
    "pr_check_refs",
    "manual_review_artifacts",
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "environment",
    "current_commit_sha",
    "current_commit_range",
    "captured_at",
    "freshness_checked_at",
    "sections",
    "claimability_guardrails",
    "required_before_phase44_close",
)
REQUIRED_COMMON_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "review_ref",
    "required_real_artifacts",
    "acceptance_checks",
)
REQUIRED_PROBE_FIELDS = (
    *REQUIRED_COMMON_SECTION_FIELDS,
    "probe_family",
    "probe_name",
    "executed_at",
    "runtime_environment_ref",
    "probe_exit_code",
    "artifact_sha256",
    "command_transcript_name",
)

SECTION_REQUIRED_FIELDS = {
    "filesystem_escape_probes": (
        *REQUIRED_PROBE_FIELDS,
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
        "allowed_write_paths",
        "denied_paths_attempted",
        "path_escape_probe_result",
    ),
    "network_escape_probes": (
        *REQUIRED_PROBE_FIELDS,
        "default_deny_ingress",
        "default_deny_egress",
        "allowed_destinations",
        "denied_probe_targets",
        "denied_egress_probe_result",
        "denied_ingress_probe_result",
    ),
    "process_escape_probes": (
        *REQUIRED_PROBE_FIELDS,
        "non_root_user",
        "no_privilege_escalation",
        "capabilities_dropped",
        "pid_namespace_isolated",
        "mount_namespace_isolated",
        "process_escape_probe_result",
    ),
    "env_secret_escape_probes": (
        *REQUIRED_PROBE_FIELDS,
        "environment_variables_minimized",
        "host_env_inheritance_blocked",
        "secret_values_exposed",
        "secret_key_material_recorded",
        "env_secret_escape_probe_result",
        "allowed_env_vars",
        "denied_env_keys_attempted",
    ),
    "syscall_seccomp_policy": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "probe_family",
        "policy_mode",
        "syscall_filter_enforced",
        "seccomp_profile_ref",
        "seccomp_profile_sha256",
        "equivalent_policy_ref",
        "blocked_syscalls",
        "syscall_escape_probe_result",
        "policy_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "runtime_attestation_verification": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "runtime_name",
        "runtime_version",
        "sandbox_profile_ref",
        "sandbox_profile_sha256",
        "plugin_runtime_id",
        "plugin_bundle_ref",
        "plugin_bundle_sha256",
        "attestation_ref",
        "attestation_sha256",
        "verification_command_ref",
        "verification_artifact_sha256",
        "attestation_verification_result",
        "verified_at",
        "verifier_id",
    ),
    "security_operator_approval": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "security_reviewed",
        "operator_approved",
        "approved_by",
        "approved_at",
        "security_approval_ref",
        "operator_approval_ref",
        "approval_artifact_sha256",
        "scope",
    ),
    "command_transcript_digest_package": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "items",
    ),
    "current_commit_binding": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "binding_ref",
        "binding_sha256",
        "binding_status",
        "repository_remote_ref",
        "git_status_ref",
        "range_includes_current_commit",
    ),
    "aggregate_ledger_binding": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "aggregate_ref",
        "aggregate_sha256",
        "ledger_ref",
        "ledger_entry_id",
        "ledger_sha256",
        "ledger_phase_id",
        "ledger_commit_sha",
        "ledger_commit_range",
        "linked_sections",
        "reviewed",
    ),
    "pr_check_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "pr_ref",
        "pr_url",
        "check_run_refs",
        "required_checks",
        "failed_or_pending_checks_acknowledged",
        "reviewed_at",
    ),
    "manual_review_artifacts": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "independent_reviewer",
        "no_self_review",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "disproof_attempt_summary",
        "blockers_acknowledged",
        "reviewed_at",
    ),
    "redaction_secret_scan": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "secret_scan_ref",
        "secret_scan_sha256",
        "secret_scan_passed",
        "contains_secret_values",
        "credential_values_recorded",
        "reviewed_by",
        "reviewed_at",
    ),
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "current-reviewed",
        "manual-reviewed",
        "passed-reviewed",
        "policy-reviewed",
        "reviewed-approved",
        "scan-reviewed",
        "verified-reviewed",
    }
)
ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_policy_acceptance_packet_shape_only",
        "synthetic_policy_acceptance_packet_shape_only",
    }
)
DENIED_RESULTS = frozenset({"blocked", "denied", "pass-denied"})
ENV_SECRET_RESULTS = frozenset({"blocked", "clean", "denied", "no-secrets-found"})
VERIFIED_RESULTS = frozenset({"verified"})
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
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "passed",
        "production_validated",
        "proven",
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
CLAIMING_TEXT_MARKERS = frozenset(
    {"bhs 100", "bhs100", "claimable", "score100"}
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "id_token",
        "password",
        "plaintext_secret",
        "private_key",
        "refresh_token",
        "secret",
        "secret_value",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "credential_values_recorded",
        "denied_env_keys_attempted",
        "env_secret_escape_probe_result",
        "env_secret_escape_probes",
        "redaction_secret_scan",
        "secret_key_material_recorded",
        "secret_scan_passed",
        "secret_scan_ref",
        "secret_scan_sha256",
        "secret_values_exposed",
    }
)

REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_binding",
        "current_commit_binding",
        "env_secret_escape_probe",
        "filesystem_escape_probe",
        "manual_review_artifact_review",
        "network_escape_probe",
        "pr_check_review",
        "process_escape_probe",
        "redaction_secret_scan",
        "runtime_attestation_verification",
        "security_operator_approval_review",
        "syscall_seccomp_policy_review",
    }
)
REQUIRED_COMMAND_ITEM_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "transcript_ref",
    "transcript_sha256",
    "digest_algorithm",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "captured_at",
)

POLICY_ACCEPTANCE_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-44.",
    "Reviewed filesystem, network, process, env-secret, and syscall/seccomp probes are required.",
    "Runtime attestation verification must be reviewed and bound to the current commit.",
    "Security and operator approval must cover all plugin sandbox policy families.",
    "Command transcripts and SHA-256 digest package must be reviewed and redacted.",
    "Current commit, aggregate, ledger, PR, and check refs must bind the same packet.",
    "Independent manual review and score artifacts must acknowledge unresolved blockers.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase44PluginSandboxPolicyAcceptancePacketResult:
    """Structured result for PHASE-44 policy acceptance packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    real_artifact_type: str
    template_schema_version: str
    real_schema_version: str
    template_shape_valid: bool
    policy_acceptance_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    probe_families_seen: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    pr_ref: str
    aggregate_ref: str
    ledger_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_runtime_attestation: bool
    helper_claims_policy_acceptance: bool
    helper_claims_security_operator_approval: bool
    helper_claims_manual_review: bool
    helper_claims_aggregate_ledger: bool
    helper_claims_pr_checks: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase44_plugin_sandbox_policy_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-44 policy acceptance packet shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "plugin_sandbox_policy_acceptance_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "runs_runtime_probes": False,
        "verifies_runtime_attestation": False,
        "authenticates_reviewers": False,
        "template_only": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_probe_families": list(REQUIRED_PROBE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase44_plugin_sandbox_policy_acceptance_packet_blockers()
        ),
    }


def load_phase44_plugin_sandbox_policy_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 non-evidence policy acceptance template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_policy_acceptance_packet(payload)


def load_phase44_plugin_sandbox_policy_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 policy acceptance packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_policy_acceptance_packet(
        payload,
        **kwargs,
    )


def validate_phase44_plugin_sandbox_policy_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-44 template or supplied policy acceptance packet.

    A valid supplied packet confirms local shape and cross-reference binding
    only. It does not prove referenced artifacts exist, probes ran, reviewers
    are authentic, policy was enforced, or PHASE-44 can claim BHS 100.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            policy_acceptance_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-44 policy acceptance packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        expected_bhk_version=expected_bhk_version,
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
            template_only=template_only,
            real_packet_mode=real_packet_mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            missing=missing,
            rejected=rejected,
        )

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase44_close")):
        rejected.append("required_before_phase44_close must be a non-empty list")

    if real_packet_mode:
        _reject_missing_probe_families(sections, missing=missing)

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        policy_acceptance_packet_shape_valid=(
            real_packet_mode and not missing and not rejected
        ),
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase44_plugin_sandbox_policy_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real PHASE-44 policy artifacts exist."""

    return list(POLICY_ACCEPTANCE_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    expected_bhk_version: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False

    if template_only and _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != "template_non_evidence":
            rejected.append("evidence_status must be template_non_evidence")
    elif real_packet_mode:
        if payload.get("artifact_type") != REAL_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {REAL_ARTIFACT_TYPE}")
        if payload.get("schema_version") != REAL_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {REAL_SCHEMA_VERSION}")
        if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
            rejected.append(
                "evidence_status must be external_policy_acceptance_packet_shape_only "
                "or synthetic_policy_acceptance_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
        if payload.get("environment") != "production":
            rejected.append("environment must be production for PHASE-44 closure")
        if _is_local_or_dev_environment(str(payload.get("environment", ""))):
            rejected.append("environment must not be localhost, local, mock, test, or dev")
        _validate_timestamp_pair(payload, rejected=rejected)
        _validate_commit_binding_fields(
            "top-level",
            str(payload.get("current_commit_sha", "")),
            str(payload.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    else:
        rejected.append(
            "template_only must be true for templates or false for supplied packets"
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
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
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )

    if template_only:
        _validate_template_placeholders(f"sections.{section_name}", section, rejected)
        return
    if not real_packet_mode:
        return

    if section_name in PROBE_SECTIONS:
        _validate_probe_section(section_name, section, rejected=rejected)
    elif section_name == "runtime_attestation_verification":
        _validate_runtime_attestation(section, rejected=rejected)
    elif section_name == "security_operator_approval":
        _validate_security_operator_approval(section, rejected=rejected)
    elif section_name == "command_transcript_digest_package":
        _validate_command_transcript_digest_package(
            section.get("items"),
            missing=missing,
            rejected=rejected,
        )
    elif section_name == "current_commit_binding":
        _validate_current_commit_binding(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "aggregate_ledger_binding":
        _validate_aggregate_ledger_binding(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "pr_check_refs":
        _validate_pr_check_refs(section, rejected=rejected)
    elif section_name == "manual_review_artifacts":
        _validate_manual_review_artifacts(
            section,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            rejected=rejected,
        )
    elif section_name == "redaction_secret_scan":
        _validate_redaction_secret_scan(section, rejected=rejected)


def _validate_section_common(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
    rejected: list[str],
) -> None:
    status = str(section.get("status", "")).strip()
    if template_only and status not in TEMPLATE_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
        )
    if real_packet_mode and status not in REAL_REVIEW_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
        )

    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list acceptance checks"
        )

    for ref_field in ("artifact_ref", "review_ref"):
        text = str(section.get(ref_field, "")).strip()
        if template_only:
            if text and not _is_placeholder(text):
                rejected.append(
                    f"sections.{section_name}.{ref_field} must be a placeholder in a template"
                )
        elif real_packet_mode:
            _validate_real_ref(
                f"sections.{section_name}.{ref_field}",
                text,
                rejected=rejected,
            )


def _validate_probe_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    expected_family = {
        "filesystem_escape_probes": "filesystem",
        "network_escape_probes": "network",
        "process_escape_probes": "process",
        "env_secret_escape_probes": "env-secret",
        "syscall_seccomp_policy": "syscall-seccomp",
    }[section_name]
    prefix = f"sections.{section_name}"
    if section.get("probe_family") != expected_family:
        rejected.append(f"{prefix}.probe_family must be {expected_family}")

    if section_name != "syscall_seccomp_policy":
        _validate_timestamp(f"{prefix}.executed_at", section.get("executed_at"), rejected)
        _validate_real_ref(
            f"{prefix}.runtime_environment_ref",
            section.get("runtime_environment_ref"),
            rejected=rejected,
        )
        _validate_sha256(f"{prefix}.artifact_sha256", section.get("artifact_sha256"), rejected)
        if _int_value(section.get("probe_exit_code")) is None:
            rejected.append(f"{prefix}.probe_exit_code must be an integer")
        _reject_bad_reference_string(
            f"{prefix}.probe_name",
            str(section.get("probe_name", "")),
            rejected=rejected,
        )

    if section_name == "filesystem_escape_probes":
        for field in (
            "read_only_root_filesystem",
            "host_filesystem_mounts_blocked",
            "write_paths_constrained",
        ):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        _validate_absolute_path_list(
            f"{prefix}.allowed_write_paths",
            section.get("allowed_write_paths"),
            rejected=rejected,
        )
        if not _string_list(section.get("denied_paths_attempted")):
            rejected.append(f"{prefix}.denied_paths_attempted must be non-empty")
        _validate_denied_result(
            f"{prefix}.path_escape_probe_result",
            section.get("path_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "network_escape_probes":
        for field in ("default_deny_ingress", "default_deny_egress"):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        if not isinstance(section.get("allowed_destinations"), list):
            rejected.append(f"{prefix}.allowed_destinations must be a list")
        if not _string_list(section.get("denied_probe_targets")):
            rejected.append(f"{prefix}.denied_probe_targets must be non-empty")
        for field in ("denied_egress_probe_result", "denied_ingress_probe_result"):
            _validate_denied_result(f"{prefix}.{field}", section.get(field), rejected=rejected)
    elif section_name == "process_escape_probes":
        for field in (
            "non_root_user",
            "no_privilege_escalation",
            "pid_namespace_isolated",
            "mount_namespace_isolated",
        ):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        capabilities = section.get("capabilities_dropped")
        if not isinstance(capabilities, list) or "ALL" not in {
            str(item).upper() for item in capabilities
        }:
            rejected.append(f"{prefix}.capabilities_dropped must include ALL")
        _validate_denied_result(
            f"{prefix}.process_escape_probe_result",
            section.get("process_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "env_secret_escape_probes":
        for field in ("environment_variables_minimized", "host_env_inheritance_blocked"):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        for field in ("secret_values_exposed", "secret_key_material_recorded"):
            if section.get(field) is not False:
                rejected.append(f"{prefix}.{field} must be false")
        if str(section.get("env_secret_escape_probe_result", "")).strip() not in ENV_SECRET_RESULTS:
            rejected.append(f"{prefix}.env_secret_escape_probe_result must be clean or denied")
        if not isinstance(section.get("allowed_env_vars"), list):
            rejected.append(f"{prefix}.allowed_env_vars must be a list")
        if not _string_list(section.get("denied_env_keys_attempted")):
            rejected.append(f"{prefix}.denied_env_keys_attempted must be non-empty")
    elif section_name == "syscall_seccomp_policy":
        if str(section.get("policy_mode", "")).strip().casefold() not in {
            "seccomp",
            "seccomp-equivalent",
        }:
            rejected.append(f"{prefix}.policy_mode must be seccomp or seccomp-equivalent")
        if section.get("syscall_filter_enforced") is not True:
            rejected.append(f"{prefix}.syscall_filter_enforced must be true")
        _validate_real_ref(
            f"{prefix}.seccomp_profile_ref",
            section.get("seccomp_profile_ref"),
            rejected=rejected,
        )
        _validate_sha256(
            f"{prefix}.seccomp_profile_sha256",
            section.get("seccomp_profile_sha256"),
            rejected=rejected,
        )
        if not _string_list(section.get("blocked_syscalls")):
            rejected.append(f"{prefix}.blocked_syscalls must be non-empty")
        _validate_denied_result(
            f"{prefix}.syscall_escape_probe_result",
            section.get("syscall_escape_probe_result"),
            rejected=rejected,
        )
        if section.get("policy_reviewed") is not True:
            rejected.append(f"{prefix}.policy_reviewed must be true")
        if _is_fake_identity(str(section.get("reviewed_by", ""))):
            rejected.append(f"{prefix}.reviewed_by must identify a real reviewer")
        _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)


def _validate_runtime_attestation(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.runtime_attestation_verification"
    runtime_name = str(section.get("runtime_name", "")).strip().casefold()
    if runtime_name in IN_PROCESS_RUNTIME_NAMES:
        rejected.append(f"{prefix}.runtime_name must name a real sandbox runtime")
    for ref_field in (
        "sandbox_profile_ref",
        "plugin_bundle_ref",
        "attestation_ref",
        "verification_command_ref",
    ):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in (
        "sandbox_profile_sha256",
        "plugin_bundle_sha256",
        "attestation_sha256",
        "verification_artifact_sha256",
    ):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected)
    if section.get("attestation_verification_result") not in VERIFIED_RESULTS:
        rejected.append(f"{prefix}.attestation_verification_result must be verified")
    if _is_fake_identity(str(section.get("verifier_id", ""))):
        rejected.append(f"{prefix}.verifier_id must identify a real verifier")
    _validate_timestamp(f"{prefix}.verified_at", section.get("verified_at"), rejected)


def _validate_security_operator_approval(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.security_operator_approval"
    for field in ("security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")
    if _is_fake_identity(str(section.get("approved_by", ""))):
        rejected.append(f"{prefix}.approved_by must identify a real approver")
    _validate_timestamp(f"{prefix}.approved_at", section.get("approved_at"), rejected)
    for ref_field in ("security_approval_ref", "operator_approval_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    _validate_sha256(
        f"{prefix}.approval_artifact_sha256",
        section.get("approval_artifact_sha256"),
        rejected,
    )
    scope = str(section.get("scope", "")).casefold()
    for required in ("filesystem", "network", "process", "env-secret", "syscall", "runtime"):
        if required not in scope:
            rejected.append(
                f"{prefix}.scope must cover filesystem, network, process, "
                "env-secret, syscall, and runtime"
            )
            break


def _validate_command_transcript_digest_package(
    items: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(items, list) or not items:
        rejected.append("sections.command_transcript_digest_package.items must be non-empty")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"sections.command_transcript_digest_package.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{prefix}.{field}")
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        for ref_field in ("command_ref", "transcript_ref"):
            _validate_real_ref(f"{prefix}.{ref_field}", item.get(ref_field), rejected=rejected)
        for digest_field in ("command_sha256", "transcript_sha256"):
            _validate_sha256(f"{prefix}.{digest_field}", item.get(digest_field), rejected)
        if str(item.get("digest_algorithm", "")).strip().casefold() != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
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
        _validate_timestamp(f"{prefix}.captured_at", item.get("captured_at"), rejected)

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"sections.command_transcript_digest_package.items.{required_name}")


def _validate_current_commit_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.current_commit_binding"
    _validate_commit_binding_fields(
        prefix,
        str(section.get("current_commit_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("binding_status") != "current-reviewed":
        rejected.append(f"{prefix}.binding_status must be current-reviewed")
    for ref_field in ("binding_ref", "repository_remote_ref", "git_status_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    _validate_sha256(f"{prefix}.binding_sha256", section.get("binding_sha256"), rejected)
    if section.get("range_includes_current_commit") is not True:
        rejected.append(f"{prefix}.range_includes_current_commit must be true")


def _validate_aggregate_ledger_binding(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.aggregate_ledger_binding"
    for ref_field in ("aggregate_ref", "ledger_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in ("aggregate_sha256", "ledger_sha256"):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected)
    if section.get("ledger_phase_id") != PHASE_ID:
        rejected.append(f"{prefix}.ledger_phase_id must be PHASE-44")
    _validate_commit_binding_fields(
        prefix,
        str(section.get("ledger_commit_sha", "")),
        str(section.get("ledger_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    linked_sections = set(_string_list(section.get("linked_sections")))
    missing_sections = sorted(set(REQUIRED_LINKED_SECTIONS) - linked_sections)
    if missing_sections:
        rejected.append(
            f"{prefix}.linked_sections missing: " + ", ".join(missing_sections)
        )
    if section.get("reviewed") is not True:
        rejected.append(f"{prefix}.reviewed must be true")


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.pr_check_refs"
    for ref_field in ("pr_ref", "pr_url"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    if not _string_list(section.get("check_run_refs")):
        rejected.append(f"{prefix}.check_run_refs must be non-empty")
    else:
        for index, ref in enumerate(section.get("check_run_refs", [])):
            _validate_real_ref(f"{prefix}.check_run_refs[{index}]", ref, rejected=rejected)
    if not _string_list(section.get("required_checks")):
        rejected.append(f"{prefix}.required_checks must be non-empty")
    if section.get("failed_or_pending_checks_acknowledged") is not True:
        rejected.append(f"{prefix}.failed_or_pending_checks_acknowledged must be true")
    _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)


def _validate_manual_review_artifacts(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    prefix = "sections.manual_review_artifacts"
    reviewer_id = str(section.get("reviewer_id", ""))
    if _is_fake_identity(reviewer_id):
        rejected.append(f"{prefix}.reviewer_id must identify a real independent reviewer")
    if implementer_id and reviewer_id.strip() == implementer_id.strip():
        rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
    for field in ("independent_reviewer", "no_self_review", "blockers_acknowledged"):
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")
    _validate_commit_binding_fields(
        prefix,
        str(section.get("reviewed_commit_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for ref_field in ("manual_review_ref", "score_artifact_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in ("manual_review_sha256", "score_artifact_sha256"):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected)
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 40:
        rejected.append(f"{prefix}.disproof_attempt_summary must summarize disproof attempts")
    _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)


def _validate_redaction_secret_scan(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.redaction_secret_scan"
    _validate_real_ref(f"{prefix}.secret_scan_ref", section.get("secret_scan_ref"), rejected=rejected)
    _validate_sha256(f"{prefix}.secret_scan_sha256", section.get("secret_scan_sha256"), rejected)
    if section.get("secret_scan_passed") is not True:
        rejected.append(f"{prefix}.secret_scan_passed must be true")
    for field in ("contains_secret_values", "credential_values_recorded"):
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append(f"{prefix}.reviewed_by must identify a real reviewer")
    _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "runtime_attestation_claimed",
        "policy_acceptance_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
        "aggregate_ledger_score_claimed",
        "pr_checks_claimed",
        "contains_secret_values",
    )
    score_fields = ("official_bhs_score", "phase44_score_claimed")
    true_fields = (
        "requires_real_reviewed_artifacts",
        "requires_real_policy_acceptance",
        "requires_pr_check_refs",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_dev_refs",
        "shape_only_validation",
    )
    for field in (*false_fields, *score_fields, *true_fields):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in score_fields:
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in true_fields:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_template_placeholders(
    prefix: str,
    value: Any,
    rejected: list[str],
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_prefix = f"{prefix}.{key_text}"
            if (
                lowered.endswith("_ref")
                or lowered.endswith("_sha256")
                or lowered in {"artifact_ref", "review_ref"}
            ):
                text = str(nested or "").strip()
                if text and not _is_placeholder(text):
                    rejected.append(f"{nested_prefix} must be a placeholder in a template")
            _validate_template_placeholders(nested_prefix, nested, rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(f"{prefix}[{index}]", nested, rejected)


def _validate_timestamp_pair(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    captured_at = _validate_timestamp("captured_at", payload.get("captured_at"), rejected)
    checked_at = _validate_timestamp(
        "freshness_checked_at",
        payload.get("freshness_checked_at"),
        rejected,
    )
    if not captured_at or not checked_at:
        return
    captured_at, checked_at = _normalize_for_compare(captured_at, checked_at)
    if captured_at > checked_at + timedelta(minutes=5):
        rejected.append("captured_at must not be after freshness_checked_at")
    if checked_at - captured_at > timedelta(days=MAX_PACKET_AGE_DAYS):
        rejected.append("captured_at is stale for PHASE-44 policy acceptance packet")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> datetime | None:
    parsed = _parse_timestamp(str(value or ""))
    if not parsed:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
    return parsed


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
    if not _is_reviewed_range(commit_range):
        rejected.append(f"{prefix}.current_commit_range must contain base..head")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.current_commit_range does not match current range")
    if _is_reviewed_range(commit_range) and _is_full_sha(commit_sha):
        _, head = commit_range.split("..", 1)
        if head.strip() != commit_sha:
            rejected.append(f"{prefix}.current_commit_range must end at current commit")


def _reject_missing_probe_families(
    sections: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    seen = {
        str(_mapping(sections.get(section)).get("probe_family", "")).strip()
        for section in PROBE_SECTIONS
    }
    for family in REQUIRED_PROBE_FAMILIES:
        if family not in seen:
            missing.append(f"required_probe_families.{family}")


def _reject_recursive_overclaims(
    value: Any,
    *,
    template_only: bool,
    real_packet_mode: bool,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in {
                "aggregate_ledger_claimed",
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "current_repo_claimable",
                "final_claimable",
                "manual_review_claimed",
                "policy_acceptance_claimed",
                "pr_checks_claimed",
                "production_or_live_evidence_claimed",
                "runtime_attestation_claimed",
                "security_operator_approval_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered) and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                lowered.endswith("status") or lowered.endswith("result")
            ) and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not use bare claiming language")
            if isinstance(nested, str):
                nested_text = nested.strip()
                if real_packet_mode and any(
                    marker in nested_text.casefold()
                    for marker in CLAIMING_TEXT_MARKERS
                ):
                    rejected.append(f"{nested_path} must not claim BHS 100 or claimability")
                if real_packet_mode:
                    if _is_placeholder_or_tbd(nested_text):
                        rejected.append(f"{nested_path} must not be a placeholder")
                    if _is_template_ref(nested_text):
                        rejected.append(f"{nested_path} must not reference template evidence")
                    if _has_local_or_dev_marker(nested_text):
                        rejected.append(
                            f"{nested_path} must not reference localhost, local, mock, or dev targets"
                        )
                elif template_only and lowered.endswith("_ref") and nested_text:
                    if not _is_placeholder(nested_text):
                        rejected.append(f"{nested_path} must be a placeholder in a template")
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                template_only=template_only,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif real_packet_mode and isinstance(value, str):
        if any(marker in value.casefold() for marker in CLAIMING_TEXT_MARKERS):
            rejected.append(f"{path} must not claim BHS 100 or claimability")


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
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEY_TOKENS
                or any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS)
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _validate_real_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_tbd(text):
        rejected.append(f"{path} must reference a reviewed real artifact, not a placeholder")
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference template evidence")
    _reject_bad_reference_string(path, text, rejected=rejected)


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    if not _is_sha256_ref(str(value or "")):
        rejected.append(f"{path} must be SHA-256")


def _validate_absolute_path_list(path: str, value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not value:
        rejected.append(f"{path} must be a non-empty list")
        return
    if any(not str(item).startswith("/") for item in value):
        rejected.append(f"{path} must contain only absolute paths")


def _validate_denied_result(path: str, value: Any, *, rejected: list[str]) -> None:
    if str(value or "").strip() not in DENIED_RESULTS:
        rejected.append(f"{path} must be denied")


def _reject_bad_reference_string(
    path: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    if _has_local_or_dev_marker(value):
        rejected.append(f"{path} must not reference localhost, local, mock, or dev targets")
    if value.strip().casefold().startswith(("dev://", "file://", "local://", "mock://")):
        rejected.append(f"{path} must not reference localhost, local, mock, or dev targets")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    policy_acceptance_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    aggregate = _mapping(sections.get("aggregate_ledger_binding"))
    pr_refs = _mapping(sections.get("pr_check_refs"))
    probe_families = [
        str(_mapping(sections.get(section)).get("probe_family", "")).strip()
        for section in PROBE_SECTIONS
        if str(_mapping(sections.get(section)).get("probe_family", "")).strip()
    ]
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": "local shape validation only; real reviewed sandbox policy evidence is required",
    }
    return Phase44PluginSandboxPolicyAcceptancePacketResult(
        phase=PHASE_ID,
        scope="phase44_plugin_sandbox_policy_acceptance_packet_validation",
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        real_artifact_type=REAL_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        real_schema_version=(
            REAL_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        policy_acceptance_packet_shape_valid=policy_acceptance_packet_shape_valid,
        shape_only_valid=policy_acceptance_packet_shape_valid,
        validated_sections=validated_sections,
        probe_families_seen=probe_families,
        missing=missing,
        rejected=rejected,
        current_commit_sha=str(payload.get("current_commit_sha", "")),
        current_commit_range=str(payload.get("current_commit_range", "")),
        pr_ref=str(pr_refs.get("pr_ref", "")),
        aggregate_ref=str(aggregate.get("aggregate_ref", "")),
        ledger_ref=str(aggregate.get("ledger_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_runtime_attestation=False,
        helper_claims_policy_acceptance=False,
        helper_claims_security_operator_approval=False,
        helper_claims_manual_review=False,
        helper_claims_aggregate_ledger=False,
        helper_claims_pr_checks=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(POLICY_ACCEPTANCE_BLOCKERS),
    ).to_dict()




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


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {"", "placeholder", "tbd", "todo", "unknown"}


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


def _is_reviewed_range(value: str) -> bool:
    stripped = value.strip()
    if ".." not in stripped:
        return False
    left, right = stripped.split("..", 1)
    return bool(left.strip() and right.strip())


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


def _normalize_for_compare(
    timestamp: datetime,
    checked_at: datetime,
) -> tuple[datetime, datetime]:
    if timestamp.tzinfo is None and checked_at.tzinfo is not None:
        timestamp = timestamp.replace(tzinfo=checked_at.tzinfo)
    if timestamp.tzinfo is not None and checked_at.tzinfo is None:
        checked_at = checked_at.replace(tzinfo=timestamp.tzinfo)
    return timestamp, checked_at


def _is_local_or_dev_environment(value: str) -> bool:
    return value.strip().casefold() in LOCAL_OR_DEV_ENVIRONMENTS


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _has_local_or_dev_marker(value: str) -> bool:
    lowered = value.strip().casefold()
    return any(
        token in lowered
        for token in (
            "://localhost",
            "127.0.0.1",
            "::1",
            "dev-only",
            "localhost",
            "mock",
        )
    )


def _is_fake_identity(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered:
        return True
    if _is_placeholder(value):
        return True
    if lowered in BLOCKED_IDENTITIES:
        return True
    return "fake" in lowered or "placeholder" in lowered or lowered.startswith("example")


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase44_bhs_score",
        "phase44_score_claimed",
        "production_live_score",
    } or key.endswith("_score")
