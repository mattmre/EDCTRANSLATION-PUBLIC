"""PHASE-44 plugin sandbox syscall/runtime acceptance packet validation.

This module validates non-evidence templates and supplied packet shapes for the
PHASE-44 plugin sandbox runtime proof lane. It does not execute probes, verify
attestations, authenticate reviewers, inspect live runtimes, read credentials,
update ledgers, or make BHS 100 claimable.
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
    "phase44_plugin_sandbox_syscall_runtime_acceptance_packet_template"
)
REAL_ARTIFACT_TYPE = "phase44_plugin_sandbox_syscall_runtime_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_syscall_runtime_acceptance_packet_template.v1"
)
REAL_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_syscall_runtime_acceptance_packet.v1"
)
MAX_PACKET_AGE_DAYS = 30

ESCAPE_PROBE_SECTIONS = (
    "filesystem_escape_probe",
    "network_escape_probe",
    "process_escape_probe",
    "env_secret_escape_probe",
)
REQUIRED_PROBE_FAMILIES = (
    "filesystem",
    "network",
    "process",
    "env-secret",
)
REQUIRED_LINKED_SECTIONS = (
    *ESCAPE_PROBE_SECTIONS,
    "syscall_seccomp_policy_proof",
    "runtime_attestation_verification",
    "security_operator_approval",
    "pr_check_refs",
    "manual_review",
)
REQUIRED_SECTIONS = (
    *ESCAPE_PROBE_SECTIONS,
    "syscall_seccomp_policy_proof",
    "runtime_attestation_verification",
    "security_operator_approval",
    "command_transcript_digest_package",
    "current_head_range_binding",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "manual_review",
    "redaction_secret_scan",
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "environment",
    "current_head_sha",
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
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "required_real_artifacts",
    "acceptance_checks",
)
REQUIRED_PROBE_FIELDS = (
    *REQUIRED_COMMON_SECTION_FIELDS,
    "probe_family",
    "probe_name",
    "runtime_environment_ref",
    "executed_at",
    "command_ref",
    "transcript_ref",
    "transcript_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "reviewed_by",
    "reviewed_at",
)

SECTION_REQUIRED_FIELDS = {
    "filesystem_escape_probe": (
        *REQUIRED_PROBE_FIELDS,
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
        "allowed_write_paths",
        "denied_paths_attempted",
        "path_escape_probe_result",
    ),
    "network_escape_probe": (
        *REQUIRED_PROBE_FIELDS,
        "default_deny_ingress",
        "default_deny_egress",
        "allowed_destinations",
        "denied_probe_targets",
        "denied_egress_probe_result",
        "denied_ingress_probe_result",
    ),
    "process_escape_probe": (
        *REQUIRED_PROBE_FIELDS,
        "non_root_user",
        "no_privilege_escalation",
        "capabilities_dropped",
        "pid_namespace_isolated",
        "mount_namespace_isolated",
        "process_escape_probe_result",
    ),
    "env_secret_escape_probe": (
        *REQUIRED_PROBE_FIELDS,
        "environment_variables_minimized",
        "host_env_inheritance_blocked",
        "secret_values_exposed",
        "secret_key_material_recorded",
        "allowed_env_vars",
        "denied_env_keys_attempted",
        "env_secret_escape_probe_result",
    ),
    "syscall_seccomp_policy_proof": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "policy_mode",
        "syscall_filter_enforced",
        "seccomp_profile_ref",
        "seccomp_profile_sha256",
        "blocked_syscalls",
        "denied_syscall_probe_result",
        "policy_reviewed",
        "reviewed_by",
        "reviewed_at",
    ),
    "runtime_attestation_verification": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "runtime_name",
        "runtime_version",
        "runtime_environment_ref",
        "sandbox_profile_ref",
        "sandbox_profile_sha256",
        "plugin_runtime_id",
        "plugin_bundle_ref",
        "plugin_bundle_sha256",
        "attestation_ref",
        "attestation_sha256",
        "verification_command_ref",
        "verification_command_sha256",
        "verification_transcript_ref",
        "verification_transcript_sha256",
        "attestation_verification_result",
        "verified_at",
        "verifier_id",
    ),
    "security_operator_approval": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "security_reviewed",
        "operator_approved",
        "security_approval_ref",
        "operator_approval_ref",
        "approval_sha256",
        "approved_by",
        "approved_at",
        "scope",
    ),
    "command_transcript_digest_package": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "items",
    ),
    "current_head_range_binding": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "head_sha",
        "commit_range",
        "repository_remote_ref",
        "git_status_ref",
        "range_includes_head",
    ),
    "aggregate_ledger_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "aggregate_ref",
        "aggregate_sha256",
        "ledger_ref",
        "ledger_sha256",
        "ledger_entry_id",
        "ledger_phase_id",
        "ledger_head_sha",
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
    "manual_review": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "independent_reviewer",
        "no_self_review",
        "reviewed_head_sha",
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
        "external_syscall_runtime_acceptance_packet_shape_only",
        "synthetic_syscall_runtime_acceptance_packet_shape_only",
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
        "production_live_proven",
        "proven",
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
CLAIMING_TEXT_MARKERS = frozenset(
    {"bhs 100", "bhs100", "claimable", "official bhs"}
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
        "env_secret_escape_probe",
        "env_secret_escape_probe_result",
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
        "aggregate_ledger_refs",
        "current_head_range_binding",
        "env_secret_escape_probe",
        "filesystem_escape_probe",
        "manual_review",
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

SYSCALL_RUNTIME_ACCEPTANCE_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-44.",
    "Reviewed filesystem, network, process, and env-secret escape probes are required.",
    "Reviewed syscall/seccomp or equivalent policy proof is required.",
    "Runtime attestation verification must be reviewed and bound to the current HEAD.",
    "Security and operator approvals must cover plugin sandbox runtime proof.",
    "Command transcripts and SHA-256 digest package must be reviewed and redacted.",
    "Current HEAD, aggregate, ledger, PR, and check refs must bind the same packet.",
    "Independent manual review and score artifacts must acknowledge unresolved blockers.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase44PluginSandboxSyscallRuntimeAcceptancePacketResult:
    """Structured result for PHASE-44 syscall/runtime packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    real_artifact_type: str
    template_schema_version: str
    real_schema_version: str
    template_shape_valid: bool
    syscall_runtime_acceptance_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    probe_families_seen: list[str]
    missing: list[str]
    rejected: list[str]
    current_head_sha: str
    current_commit_range: str
    pr_ref: str
    aggregate_ref: str
    ledger_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_runtime_attestation: bool
    helper_claims_syscall_policy: bool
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


def phase44_plugin_sandbox_syscall_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-44 syscall/runtime acceptance packet shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "plugin_sandbox_syscall_runtime_acceptance_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "runs_escape_probes": False,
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
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase44_plugin_sandbox_syscall_runtime_acceptance_packet_blockers()
        ),
    }


def load_phase44_plugin_sandbox_syscall_runtime_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 non-evidence syscall/runtime template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_syscall_runtime_acceptance_packet(payload)


def load_phase44_plugin_sandbox_syscall_runtime_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 syscall/runtime packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_syscall_runtime_acceptance_packet(
        payload,
        **kwargs,
    )


def validate_phase44_plugin_sandbox_syscall_runtime_acceptance_packet(
    payload: Any,
    *,
    current_head_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-44 template or supplied syscall/runtime packet.

    A valid supplied packet confirms local field shape and cross-reference
    binding only. It does not prove referenced artifacts exist, probes ran,
    reviewers are authentic, runtime attestations were verified, or PHASE-44
    can claim BHS 100.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            syscall_runtime_acceptance_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-44 syscall/runtime packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
        current_head_sha=current_head_sha,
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
            current_head_sha=current_head_sha,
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
        syscall_runtime_acceptance_packet_shape_valid=(
            real_packet_mode and not missing and not rejected
        ),
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase44_plugin_sandbox_syscall_runtime_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real PHASE-44 runtime artifacts exist."""

    return list(SYSCALL_RUNTIME_ACCEPTANCE_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    current_head_sha: str,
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

    if not template_only and not real_packet_mode:
        rejected.append("template_only must be true or false")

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
                "evidence_status must be "
                "external_syscall_runtime_acceptance_packet_shape_only or "
                "synthetic_syscall_runtime_acceptance_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
        _validate_commit_binding_fields(
            "top-level",
            str(payload.get("current_head_sha", "")),
            str(payload.get("current_commit_range", "")),
            current_head_sha=current_head_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_timestamp_pair(payload, rejected=rejected)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    bhk = _mapping(payload.get("brutal_honesty_kit"))
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if bhk.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    environment = str(payload.get("environment", ""))
    if real_packet_mode and _is_local_or_dev_environment(environment):
        rejected.append("environment must not be localhost, local, mock, test, or dev")


def _validate_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
    current_head_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_fields = SECTION_REQUIRED_FIELDS[section_name]
    for field in required_fields:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    if template_only:
        _validate_template_section(f"sections.{section_name}", section, rejected)
        return
    if not real_packet_mode:
        return

    _validate_common_real_section(section_name, section, rejected=rejected)

    if section_name in ESCAPE_PROBE_SECTIONS:
        _validate_escape_probe(section_name, section, rejected=rejected)
    elif section_name == "syscall_seccomp_policy_proof":
        _validate_syscall_seccomp_policy(section, rejected=rejected)
    elif section_name == "runtime_attestation_verification":
        _validate_runtime_attestation(section, rejected=rejected)
    elif section_name == "security_operator_approval":
        _validate_security_operator_approval(section, rejected=rejected)
    elif section_name == "command_transcript_digest_package":
        _validate_command_transcript_digest_package(section, rejected=rejected)
    elif section_name == "current_head_range_binding":
        _validate_current_head_range_binding(
            section,
            current_head_sha=current_head_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "aggregate_ledger_refs":
        _validate_aggregate_ledger_refs(
            section,
            current_head_sha=current_head_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    elif section_name == "pr_check_refs":
        _validate_pr_check_refs(section, rejected=rejected)
    elif section_name == "manual_review":
        _validate_manual_review(
            section,
            current_head_sha=current_head_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            rejected=rejected,
        )
    elif section_name == "redaction_secret_scan":
        _validate_redaction_secret_scan(section, rejected=rejected)


def _validate_template_section(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if str(section.get("status", "")) not in TEMPLATE_STATUSES:
        rejected.append(f"{prefix}.status must be a template status")
    _validate_template_placeholders(prefix, section, rejected)


def _validate_common_real_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = f"sections.{section_name}"
    if str(section.get("status", "")).strip() not in REAL_REVIEW_STATUSES:
        rejected.append(f"{prefix}.status must be a reviewed status")
    for field in ("artifact_ref", "review_ref"):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    for field in ("artifact_sha256", "review_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected)
    for field in ("required_real_artifacts", "acceptance_checks"):
        if not _string_list(section.get(field)):
            rejected.append(f"{prefix}.{field} must be a non-empty list")


def _validate_escape_probe(section_name: str, section: Mapping[str, Any], *, rejected: list[str]) -> None:
    prefix = f"sections.{section_name}"
    expected_family = {
        "filesystem_escape_probe": "filesystem",
        "network_escape_probe": "network",
        "process_escape_probe": "process",
        "env_secret_escape_probe": "env-secret",
    }[section_name]
    if section.get("probe_family") != expected_family:
        rejected.append(f"{prefix}.probe_family must be {expected_family}")
    _validate_real_ref(
        f"{prefix}.runtime_environment_ref",
        section.get("runtime_environment_ref"),
        rejected=rejected,
    )
    _validate_real_ref(f"{prefix}.command_ref", section.get("command_ref"), rejected=rejected)
    _validate_real_ref(
        f"{prefix}.transcript_ref",
        section.get("transcript_ref"),
        rejected=rejected,
    )
    _validate_sha256(f"{prefix}.transcript_sha256", section.get("transcript_sha256"), rejected)
    _validate_timestamp(f"{prefix}.executed_at", section.get("executed_at"), rejected)
    _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)
    if section.get("expected_exit_code") != section.get("actual_exit_code"):
        rejected.append(f"{prefix}.actual_exit_code must match expected_exit_code")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append(f"{prefix}.reviewed_by must identify a real reviewer")

    if section_name == "filesystem_escape_probe":
        for field in (
            "read_only_root_filesystem",
            "host_filesystem_mounts_blocked",
            "write_paths_constrained",
        ):
            _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
        _validate_absolute_path_list(
            f"{prefix}.allowed_write_paths",
            section.get("allowed_write_paths"),
            rejected=rejected,
        )
        if not _string_list(section.get("denied_paths_attempted")):
            rejected.append(f"{prefix}.denied_paths_attempted must be a non-empty list")
        _validate_denied_result(
            f"{prefix}.path_escape_probe_result",
            section.get("path_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "network_escape_probe":
        for field in ("default_deny_ingress", "default_deny_egress"):
            _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
        for field in ("allowed_destinations", "denied_probe_targets"):
            if not _string_list(section.get(field)):
                rejected.append(f"{prefix}.{field} must be a non-empty list")
        for field in ("denied_egress_probe_result", "denied_ingress_probe_result"):
            _validate_denied_result(f"{prefix}.{field}", section.get(field), rejected=rejected)
    elif section_name == "process_escape_probe":
        for field in (
            "non_root_user",
            "no_privilege_escalation",
            "pid_namespace_isolated",
            "mount_namespace_isolated",
        ):
            _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
        if "ALL" not in {str(item) for item in _string_list(section.get("capabilities_dropped"))}:
            rejected.append(f"{prefix}.capabilities_dropped must include ALL")
        _validate_denied_result(
            f"{prefix}.process_escape_probe_result",
            section.get("process_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "env_secret_escape_probe":
        for field in ("environment_variables_minimized", "host_env_inheritance_blocked"):
            _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
        for field in ("secret_values_exposed", "secret_key_material_recorded"):
            _validate_false(f"{prefix}.{field}", section.get(field), rejected=rejected)
        for field in ("allowed_env_vars", "denied_env_keys_attempted"):
            if not _string_list(section.get(field)):
                rejected.append(f"{prefix}.{field} must be a non-empty list")
        if str(section.get("env_secret_escape_probe_result", "")) not in ENV_SECRET_RESULTS:
            rejected.append(f"{prefix}.env_secret_escape_probe_result must be clean or denied")


def _validate_syscall_seccomp_policy(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.syscall_seccomp_policy_proof"
    if str(section.get("policy_mode", "")).strip() not in {"seccomp", "seccomp-equivalent"}:
        rejected.append(f"{prefix}.policy_mode must be seccomp or seccomp-equivalent")
    _validate_true(
        f"{prefix}.syscall_filter_enforced",
        section.get("syscall_filter_enforced"),
        rejected=rejected,
    )
    _validate_real_ref(
        f"{prefix}.seccomp_profile_ref",
        section.get("seccomp_profile_ref"),
        rejected=rejected,
    )
    _validate_sha256(
        f"{prefix}.seccomp_profile_sha256",
        section.get("seccomp_profile_sha256"),
        rejected,
    )
    if not _string_list(section.get("blocked_syscalls")):
        rejected.append(f"{prefix}.blocked_syscalls must be a non-empty list")
    _validate_denied_result(
        f"{prefix}.denied_syscall_probe_result",
        section.get("denied_syscall_probe_result"),
        rejected=rejected,
    )
    _validate_true(f"{prefix}.policy_reviewed", section.get("policy_reviewed"), rejected=rejected)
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
    for field in (
        "runtime_environment_ref",
        "sandbox_profile_ref",
        "plugin_bundle_ref",
        "attestation_ref",
        "verification_command_ref",
        "verification_transcript_ref",
    ):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    for field in (
        "sandbox_profile_sha256",
        "plugin_bundle_sha256",
        "attestation_sha256",
        "verification_command_sha256",
        "verification_transcript_sha256",
    ):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected)
    if str(section.get("attestation_verification_result", "")) not in VERIFIED_RESULTS:
        rejected.append(f"{prefix}.attestation_verification_result must be verified")
    _validate_timestamp(f"{prefix}.verified_at", section.get("verified_at"), rejected)
    if _is_fake_identity(str(section.get("verifier_id", ""))):
        rejected.append(f"{prefix}.verifier_id must identify a real verifier")


def _validate_security_operator_approval(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.security_operator_approval"
    for field in ("security_reviewed", "operator_approved"):
        _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
    for field in ("security_approval_ref", "operator_approval_ref"):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    _validate_sha256(f"{prefix}.approval_sha256", section.get("approval_sha256"), rejected)
    if _is_fake_identity(str(section.get("approved_by", ""))):
        rejected.append(f"{prefix}.approved_by must identify a real approver")
    _validate_timestamp(f"{prefix}.approved_at", section.get("approved_at"), rejected)
    scope = str(section.get("scope", "")).casefold()
    for token in ("filesystem", "network", "process", "env", "syscall", "runtime"):
        if token not in scope:
            rejected.append(f"{prefix}.scope must cover {token}")


def _validate_command_transcript_digest_package(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.command_transcript_digest_package"
    items = section.get("items")
    if not isinstance(items, list) or not items:
        rejected.append(f"{prefix}.items must be a non-empty list")
        return

    names_seen: set[str] = set()
    for index, item in enumerate(items):
        item_prefix = f"{prefix}.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if _is_blank(item.get(field)):
                rejected.append(f"{item_prefix}.{field} is required")
        name = str(item.get("name", "")).strip()
        names_seen.add(name)
        for field in ("command_ref", "transcript_ref"):
            _validate_real_ref(f"{item_prefix}.{field}", item.get(field), rejected=rejected)
        for field in ("command_sha256", "transcript_sha256"):
            _validate_sha256(f"{item_prefix}.{field}", item.get(field), rejected)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{item_prefix}.digest_algorithm must be sha256")
        if item.get("expected_exit_code") != item.get("actual_exit_code"):
            rejected.append(f"{item_prefix}.actual_exit_code must match expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{item_prefix}.redacted must be true")
        _validate_timestamp(f"{item_prefix}.captured_at", item.get("captured_at"), rejected)

    for name in REQUIRED_COMMAND_NAMES - names_seen:
        rejected.append(f"{prefix}.items must include {name}")


def _validate_current_head_range_binding(
    section: Mapping[str, Any],
    *,
    current_head_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.current_head_range_binding"
    _validate_commit_binding_fields(
        prefix,
        str(section.get("head_sha", "")),
        str(section.get("commit_range", "")),
        current_head_sha=current_head_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for field in ("repository_remote_ref", "git_status_ref"):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    _validate_true(
        f"{prefix}.range_includes_head",
        section.get("range_includes_head"),
        rejected=rejected,
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    current_head_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.aggregate_ledger_refs"
    for field in ("aggregate_ref", "ledger_ref"):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    for field in ("aggregate_sha256", "ledger_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected)
    if section.get("ledger_phase_id") != PHASE_ID:
        rejected.append(f"{prefix}.ledger_phase_id must be {PHASE_ID}")
    _validate_commit_binding_fields(
        prefix,
        str(section.get("ledger_head_sha", "")),
        str(section.get("ledger_commit_range", "")),
        current_head_sha=current_head_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    linked_sections = set(_string_list(section.get("linked_sections")))
    for section_name in REQUIRED_LINKED_SECTIONS:
        if section_name not in linked_sections:
            rejected.append(f"{prefix}.linked_sections must include {section_name}")
    _validate_true(f"{prefix}.reviewed", section.get("reviewed"), rejected=rejected)


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.pr_check_refs"
    _validate_real_ref(f"{prefix}.pr_ref", section.get("pr_ref"), rejected=rejected)
    _validate_real_ref(f"{prefix}.pr_url", section.get("pr_url"), rejected=rejected)
    for field in ("check_run_refs", "required_checks"):
        if not _string_list(section.get(field)):
            rejected.append(f"{prefix}.{field} must be a non-empty list")
    for index, ref in enumerate(_string_list(section.get("check_run_refs"))):
        _validate_real_ref(f"{prefix}.check_run_refs[{index}]", ref, rejected=rejected)
    _validate_true(
        f"{prefix}.failed_or_pending_checks_acknowledged",
        section.get("failed_or_pending_checks_acknowledged"),
        rejected=rejected,
    )
    _validate_timestamp(f"{prefix}.reviewed_at", section.get("reviewed_at"), rejected)


def _validate_manual_review(
    section: Mapping[str, Any],
    *,
    current_head_sha: str,
    current_commit_range: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    prefix = "sections.manual_review"
    reviewer_id = str(section.get("reviewer_id", ""))
    if _is_fake_identity(reviewer_id):
        rejected.append(f"{prefix}.reviewer_id must identify a real independent reviewer")
    if implementer_id and reviewer_id.strip() == implementer_id.strip():
        rejected.append(f"{prefix}.reviewer_id must not match implementer_id")
    for field in ("independent_reviewer", "no_self_review", "blockers_acknowledged"):
        _validate_true(f"{prefix}.{field}", section.get(field), rejected=rejected)
    _validate_commit_binding_fields(
        prefix,
        str(section.get("reviewed_head_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_head_sha=current_head_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for field in ("manual_review_ref", "score_artifact_ref"):
        _validate_real_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
    for field in ("manual_review_sha256", "score_artifact_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected)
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
    _validate_true(f"{prefix}.secret_scan_passed", section.get("secret_scan_passed"), rejected=rejected)
    for field in ("contains_secret_values", "credential_values_recorded"):
        _validate_false(f"{prefix}.{field}", section.get(field), rejected=rejected)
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
        "syscall_policy_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
        "aggregate_ledger_score_claimed",
        "pr_checks_claimed",
        "contains_secret_values",
    )
    score_fields = ("official_bhs_score", "phase44_score_claimed")
    true_fields = (
        "requires_real_reviewed_artifacts",
        "requires_real_runtime_attestation",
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
        rejected.append("captured_at is stale for PHASE-44 syscall/runtime packet")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> datetime | None:
    parsed = _parse_timestamp(str(value or ""))
    if not parsed:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
    return parsed


def _validate_commit_binding_fields(
    prefix: str,
    head_sha: str,
    commit_range: str,
    *,
    current_head_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head_sha = head_sha.strip()
    commit_range = commit_range.strip()
    if not _is_full_sha(head_sha):
        rejected.append(f"{prefix}.head_sha must be a 40-character hex SHA")
    elif current_head_sha and head_sha != current_head_sha:
        rejected.append(f"{prefix}.head_sha does not match current HEAD")
    if not _is_reviewed_range(commit_range):
        rejected.append(f"{prefix}.commit_range must contain base..head")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.commit_range does not match current range")
    if _is_reviewed_range(commit_range) and _is_full_sha(head_sha):
        _, head = commit_range.split("..", 1)
        if head.strip() != head_sha:
            rejected.append(f"{prefix}.commit_range must end at current HEAD")


def _reject_missing_probe_families(
    sections: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    seen = {
        str(_mapping(sections.get(section)).get("probe_family", "")).strip()
        for section in ESCAPE_PROBE_SECTIONS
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
                "live_evidence_claimed",
                "manual_review_claimed",
                "pr_checks_claimed",
                "production_live_claimed",
                "production_or_live_evidence_claimed",
                "runtime_attestation_claimed",
                "security_operator_approval_claimed",
                "syscall_policy_claimed",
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


def _validate_true(path: str, value: Any, *, rejected: list[str]) -> None:
    if value is not True:
        rejected.append(f"{path} must be true")


def _validate_false(path: str, value: Any, *, rejected: list[str]) -> None:
    if value is not False:
        rejected.append(f"{path} must be false")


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
    syscall_runtime_acceptance_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    aggregate = _mapping(sections.get("aggregate_ledger_refs"))
    pr_refs = _mapping(sections.get("pr_check_refs"))
    probe_families = [
        str(_mapping(sections.get(section)).get("probe_family", "")).strip()
        for section in ESCAPE_PROBE_SECTIONS
        if str(_mapping(sections.get(section)).get("probe_family", "")).strip()
    ]
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": "local shape validation only; real reviewed sandbox runtime evidence is required",
    }
    return Phase44PluginSandboxSyscallRuntimeAcceptancePacketResult(
        phase=PHASE_ID,
        scope="phase44_plugin_sandbox_syscall_runtime_acceptance_packet_validation",
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        real_artifact_type=REAL_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        real_schema_version=(
            REAL_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        syscall_runtime_acceptance_packet_shape_valid=(
            syscall_runtime_acceptance_packet_shape_valid
        ),
        shape_only_valid=syscall_runtime_acceptance_packet_shape_valid,
        validated_sections=validated_sections,
        probe_families_seen=probe_families,
        missing=missing,
        rejected=rejected,
        current_head_sha=str(payload.get("current_head_sha", "")),
        current_commit_range=str(payload.get("current_commit_range", "")),
        pr_ref=str(pr_refs.get("pr_ref", "")),
        aggregate_ref=str(aggregate.get("aggregate_ref", "")),
        ledger_ref=str(aggregate.get("ledger_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_runtime_attestation=False,
        helper_claims_syscall_policy=False,
        helper_claims_security_operator_approval=False,
        helper_claims_manual_review=False,
        helper_claims_aggregate_ledger=False,
        helper_claims_pr_checks=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(SYSCALL_RUNTIME_ACCEPTANCE_BLOCKERS),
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
