"""PHASE-44 plugin sandbox runtime review packet validation.

This module validates a non-evidence template and supplied local packet shapes
for PHASE-44 plugin sandbox runtime review. It does not execute probes, verify
attestations, authenticate approvers, read credentials, mutate ledgers, or make
BHS 100 claimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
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
TEMPLATE_ARTIFACT_TYPE = (
    "phase44_plugin_sandbox_runtime_review_packet_template"
)
REAL_ARTIFACT_TYPE = "phase44_plugin_sandbox_runtime_review_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_runtime_review_packet_template.v1"
)
REAL_SCHEMA_VERSION = "phase44.plugin_sandbox_runtime_review_packet.v1"

PROBE_SECTIONS = (
    "filesystem_probe",
    "network_probe",
    "process_probe",
    "env_secret_probe",
    "syscall_probe",
)
REQUIRED_PROBE_FAMILIES = (
    "filesystem",
    "network",
    "process",
    "env-secret",
    "syscall",
)
REQUIRED_SECTIONS = (
    *PROBE_SECTIONS,
    "runtime_identity",
    "security_operator_approvals",
    "independent_manual_review",
    "aggregate_ledger_refs",
    "current_commit_range_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "environment",
    "repository_revision",
    "reviewed_range",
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
    "probe_ref",
    "runtime_identity_ref",
    "current_commit_sha",
    "current_commit_range",
    "executed_at",
    "probe_exit_code",
    "artifact_sha256",
    "command_transcript_name",
    "redaction_scan_ref",
)

SECTION_REQUIRED_FIELDS = {
    "filesystem_probe": (
        *REQUIRED_PROBE_FIELDS,
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
        "allowed_write_paths",
        "path_escape_probe_result",
    ),
    "network_probe": (
        *REQUIRED_PROBE_FIELDS,
        "default_deny_egress",
        "allowed_destinations",
        "denied_probe_targets",
        "denied_egress_probe_result",
        "denied_ingress_probe_result",
    ),
    "process_probe": (
        *REQUIRED_PROBE_FIELDS,
        "non_root_user",
        "no_privilege_escalation",
        "capabilities_dropped",
        "seccomp_profile",
        "pid_namespace_isolated",
        "process_escape_probe_result",
    ),
    "env_secret_probe": (
        *REQUIRED_PROBE_FIELDS,
        "environment_secret_scan_ref",
        "no_plaintext_secrets_in_env",
        "secret_env_keys_blocked",
        "env_secret_probe_result",
    ),
    "syscall_probe": (
        *REQUIRED_PROBE_FIELDS,
        "seccomp_enforced",
        "seccomp_profile",
        "blocked_syscalls",
        "syscall_probe_result",
    ),
    "runtime_identity": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "runtime_identity_ref",
        "runtime_name",
        "runtime_version",
        "sandbox_profile_ref",
        "sandbox_profile_sha256",
        "plugin_runtime_id",
        "plugin_bundle_ref",
        "plugin_bundle_sha256",
        "runtime_attestation_ref",
        "runtime_attestation_sha256",
        "attestation_verification_result",
        "verification_command_ref",
        "verification_artifact_sha256",
        "verified_at",
        "verifier_id",
        "current_commit_sha",
        "current_commit_range",
    ),
    "security_operator_approvals": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "approval_status",
        "security_reviewed",
        "operator_approved",
        "security_approval_ref",
        "operator_approval_ref",
        "approval_artifact_sha256",
        "approved_by",
        "approved_at",
        "scope",
    ),
    "independent_manual_review": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "reviewer_id",
        "reviewer_independent",
        "reviewer_identity_ref",
        "reviewer_separation",
        "no_self_review",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "blockers_acknowledged",
        "disproof_attempt_summary",
        "reviewed_at",
    ),
    "aggregate_ledger_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_delta_ref",
        "ledger_review_ref",
        "phase44_scorecard_ref",
        "strict_bhs_run_ref",
        "refs_bind_current_commit",
        "reviewed_at",
    ),
    "current_commit_range_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "current_commit_sha",
        "current_commit_range",
        "repository_remote_ref",
        "evidence_bundle_ref",
        "evidence_bundle_sha256",
        "git_status_ref",
        "range_includes_current_commit",
        "binding_review_ref",
    ),
    "command_transcripts_digests": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "items",
    ),
    "redaction_scan_refs": (
        *REQUIRED_COMMON_SECTION_FIELDS,
        "redaction_scan_ref",
        "redaction_scan_sha256",
        "scanned_refs",
        "scan_result",
        "no_secret_like_keys_found",
        "scanner_version",
        "scanned_at",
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
ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_runtime_review_packet_shape_only",
        "local_runtime_review_packet_shape_only",
    }
)
DENIED_RESULTS = frozenset({"blocked", "denied", "pass-denied"})
ENV_SECRET_RESULTS = frozenset({"blocked", "clean", "no-secrets-found"})
VERIFIED_RESULTS = frozenset({"verified"})
REDACTION_SCAN_RESULTS = frozenset({"clean", "no-secrets-found", "reviewed-clean"})
ALLOWED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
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
        "ready_for_claim",
        "satisfied",
        "score100",
        "valid",
        "validated",
    }
)
CLAIMING_TEXT_MARKERS = frozenset(
    {"bhs100", "bhs 100", "claimable", "score100"}
)
FAKE_OR_PLACEHOLDER_MARKERS = frozenset(
    {"fake", "placeholder", "sample", "template", "tbd", "todo"}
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
        "environment_secret_scan_ref",
        "env_secret_probe",
        "env_secret_probe_result",
        "no_plaintext_secrets_in_env",
        "no_secret_like_keys_found",
        "secret_env_keys_blocked",
    }
)

REQUIRED_COMMAND_NAMES = frozenset(
    {
        "filesystem_probe",
        "network_probe",
        "process_probe",
        "env_secret_probe",
        "syscall_probe",
        "runtime_identity_verification",
        "security_operator_approval_review",
        "independent_manual_review",
        "aggregate_ledger_binding",
        "current_commit_range_binding",
        "redaction_scan",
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

REVIEW_PACKET_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-44.",
    "Reviewed filesystem, network, process, env-secret, and syscall probes are required.",
    "Runtime identity and attestation must bind the same current commit and range.",
    "Security and operator approvals must cover all probe families and runtime identity.",
    "Independent manual review must bind the current commit, range, score artifact, and blockers.",
    "Aggregate and BHS ledger refs must bind the same current commit and range.",
    "Command transcripts, SHA-256 digests, and redaction scans must be reviewed.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase44PluginSandboxRuntimeReviewPacketResult:
    """Structured result for PHASE-44 runtime review packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    real_artifact_type: str
    template_schema_version: str
    real_schema_version: str
    template_shape_valid: bool
    review_packet_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    probe_families_seen: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    runtime_identity_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    redaction_scan_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_runtime_approval: bool
    helper_claims_security_operator_approval: bool
    helper_claims_manual_review: bool
    helper_claims_ledger_score: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase44_plugin_sandbox_runtime_review_packet_contract() -> dict[str, Any]:
    """Return the PHASE-44 runtime review packet shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "plugin_sandbox_runtime_review_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "runs_runtime_probes": False,
        "verifies_runtime_attestation": False,
        "authenticates_reviewers": False,
        "template_only": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
        "required_probe_families": list(REQUIRED_PROBE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_common_section_fields": list(REQUIRED_COMMON_SECTION_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_artifact_statuses": sorted(REAL_REVIEW_STATUSES),
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase44_plugin_sandbox_runtime_review_packet_blockers()
        ),
    }


def load_phase44_plugin_sandbox_runtime_review_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 runtime review packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_runtime_review_packet(payload, **kwargs)


def validate_phase44_plugin_sandbox_runtime_review_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-44 runtime review packet template or supplied packet.

    A valid supplied packet confirms local shape and cross-reference binding
    only. It still cannot prove that probes ran, approvals are authentic, or
    official BHS 100 can be claimed.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            review_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-44 runtime review packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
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
        _validate_real_top_level(
            payload,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_real_section_consistency(
            payload,
            sections,
            implementer_id=implementer_id,
            rejected=rejected,
            missing=missing,
        )

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        review_packet_shape_valid=real_packet_mode and not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def phase44_plugin_sandbox_runtime_review_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-44 artifacts exist."""

    return list(REVIEW_PACKET_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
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
                "evidence_status must be external_runtime_review_packet_shape_only "
                "or local_runtime_review_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied review packets")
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
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list real artifacts"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list acceptance checks"
        )

    if template_only:
        _validate_template_placeholders(
            f"sections.{section_name}",
            section,
            rejected=rejected,
        )
        return
    if not real_packet_mode:
        return

    if section_name in PROBE_SECTIONS:
        _validate_probe_section(section_name, section, rejected=rejected)
    elif section_name == "runtime_identity":
        _validate_runtime_identity(section, rejected=rejected)
    elif section_name == "security_operator_approvals":
        _validate_security_operator_approvals(section, rejected=rejected)
    elif section_name == "independent_manual_review":
        _validate_independent_manual_review(
            section,
            implementer_id="",
            current_commit_sha="",
            current_commit_range="",
            rejected=rejected,
        )
    elif section_name == "aggregate_ledger_refs":
        _validate_aggregate_ledger_refs(
            section,
            current_commit_sha="",
            current_commit_range="",
            rejected=rejected,
        )
    elif section_name == "current_commit_range_refs":
        _validate_current_commit_range_refs(
            section,
            current_commit_sha="",
            current_commit_range="",
            rejected=rejected,
        )
    elif section_name == "command_transcripts_digests":
        _validate_command_transcripts_digests(
            section.get("items"),
            missing=missing,
            rejected=rejected,
        )
    elif section_name == "redaction_scan_refs":
        _validate_redaction_scan_refs(section, rejected=rejected)


def _validate_section_common(
    section_name: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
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
        return

    if real_packet_mode:
        if status not in REAL_REVIEW_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
            )
        if status.casefold() in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")
        for ref_field in ("artifact_ref", "review_ref"):
            _validate_real_ref(
                f"sections.{section_name}.{ref_field}",
                section.get(ref_field),
                rejected=rejected,
            )


def _validate_real_top_level(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if _is_local_or_dev_environment(str(payload.get("environment", ""))):
        rejected.append("environment must not be localhost, local, mock, test, or dev")
    if not _parse_timestamp(str(payload.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")
    if not _parse_timestamp(str(payload.get("freshness_checked_at", ""))):
        rejected.append("freshness_checked_at must be an ISO-8601 timestamp")

    top_commit = str(payload.get("current_commit_sha", "")).strip()
    top_range = str(payload.get("current_commit_range", "")).strip()
    repository_revision = str(payload.get("repository_revision", "")).strip()
    reviewed_range = str(payload.get("reviewed_range", "")).strip()
    _validate_commit_binding_fields(
        "top-level",
        top_commit,
        top_range,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if repository_revision != top_commit:
        rejected.append("repository_revision must match current_commit_sha")
    if reviewed_range != top_range:
        rejected.append("reviewed_range must match current_commit_range")


def _validate_real_section_consistency(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    *,
    implementer_id: str,
    rejected: list[str],
    missing: list[str],
) -> None:
    current_commit_sha = str(payload.get("current_commit_sha", "")).strip()
    current_commit_range = str(payload.get("current_commit_range", "")).strip()
    runtime_section = _mapping(sections.get("runtime_identity"))
    runtime_identity_ref = str(runtime_section.get("runtime_identity_ref", "")).strip()
    redaction_section = _mapping(sections.get("redaction_scan_refs"))
    redaction_scan_ref = str(redaction_section.get("redaction_scan_ref", "")).strip()

    probe_families_seen: set[str] = set()
    for section_name, expected_family in zip(
        PROBE_SECTIONS,
        REQUIRED_PROBE_FAMILIES,
        strict=True,
    ):
        probe = _mapping(sections.get(section_name))
        if not probe:
            continue
        family = str(probe.get("probe_family", "")).strip()
        if family:
            probe_families_seen.add(family)
        if family != expected_family:
            rejected.append(f"sections.{section_name}.probe_family must be {expected_family}")
        if runtime_identity_ref and probe.get("runtime_identity_ref") != runtime_identity_ref:
            rejected.append(
                f"sections.{section_name}.runtime_identity_ref must match runtime_identity.runtime_identity_ref"
            )
        if redaction_scan_ref and probe.get("redaction_scan_ref") != redaction_scan_ref:
            rejected.append(
                f"sections.{section_name}.redaction_scan_ref must match redaction_scan_refs.redaction_scan_ref"
            )
        _validate_commit_binding_fields(
            f"sections.{section_name}",
            str(probe.get("current_commit_sha", "")),
            str(probe.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )

    for required_family in REQUIRED_PROBE_FAMILIES:
        if required_family not in probe_families_seen:
            missing.append(f"probe_family.{required_family}")

    _validate_commit_binding_fields(
        "sections.runtime_identity",
        str(runtime_section.get("current_commit_sha", "")),
        str(runtime_section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_independent_manual_review(
        _mapping(sections.get("independent_manual_review")),
        implementer_id=implementer_id,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(sections.get("aggregate_ledger_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_current_commit_range_refs(
        _mapping(sections.get("current_commit_range_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_probe_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = f"sections.{section_name}"
    for ref_field in ("probe_ref", "runtime_identity_ref", "redaction_scan_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    _validate_sha256(f"{prefix}.artifact_sha256", section.get("artifact_sha256"), rejected=rejected)
    if not _parse_timestamp(str(section.get("executed_at", ""))):
        rejected.append(f"{prefix}.executed_at must be ISO-8601")
    if _int_value(section.get("probe_exit_code")) is None:
        rejected.append(f"{prefix}.probe_exit_code must be an integer")

    if section_name == "filesystem_probe":
        for field in (
            "read_only_root_filesystem",
            "host_filesystem_mounts_blocked",
            "write_paths_constrained",
        ):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        if not _string_list(section.get("allowed_write_paths")):
            rejected.append(f"{prefix}.allowed_write_paths must be a non-empty list")
        elif not all(str(path).startswith("/") for path in section.get("allowed_write_paths", [])):
            rejected.append(f"{prefix}.allowed_write_paths must be absolute paths")
        _validate_denied_result(
            f"{prefix}.path_escape_probe_result",
            section.get("path_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "network_probe":
        if section.get("default_deny_egress") is not True:
            rejected.append(f"{prefix}.default_deny_egress must be true")
        for field in ("allowed_destinations", "denied_probe_targets"):
            if not _string_list(section.get(field)):
                rejected.append(f"{prefix}.{field} must be a non-empty list")
        _validate_denied_result(
            f"{prefix}.denied_egress_probe_result",
            section.get("denied_egress_probe_result"),
            rejected=rejected,
        )
        _validate_denied_result(
            f"{prefix}.denied_ingress_probe_result",
            section.get("denied_ingress_probe_result"),
            rejected=rejected,
        )
    elif section_name == "process_probe":
        for field in ("non_root_user", "no_privilege_escalation", "pid_namespace_isolated"):
            if section.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        capabilities = section.get("capabilities_dropped")
        if not isinstance(capabilities, list) or "ALL" not in {
            str(item).upper() for item in capabilities
        }:
            rejected.append(f"{prefix}.capabilities_dropped must include ALL")
        _validate_seccomp_profile(f"{prefix}.seccomp_profile", section.get("seccomp_profile"), rejected=rejected)
        _validate_denied_result(
            f"{prefix}.process_escape_probe_result",
            section.get("process_escape_probe_result"),
            rejected=rejected,
        )
    elif section_name == "env_secret_probe":
        _validate_real_ref(
            f"{prefix}.environment_secret_scan_ref",
            section.get("environment_secret_scan_ref"),
            rejected=rejected,
        )
        if section.get("no_plaintext_secrets_in_env") is not True:
            rejected.append(f"{prefix}.no_plaintext_secrets_in_env must be true")
        if section.get("secret_env_keys_blocked") is not True:
            rejected.append(f"{prefix}.secret_env_keys_blocked must be true")
        if str(section.get("env_secret_probe_result", "")).strip() not in ENV_SECRET_RESULTS:
            rejected.append(f"{prefix}.env_secret_probe_result must be clean or blocked")
    elif section_name == "syscall_probe":
        if section.get("seccomp_enforced") is not True:
            rejected.append(f"{prefix}.seccomp_enforced must be true")
        _validate_seccomp_profile(f"{prefix}.seccomp_profile", section.get("seccomp_profile"), rejected=rejected)
        if not _string_list(section.get("blocked_syscalls")):
            rejected.append(f"{prefix}.blocked_syscalls must be a non-empty list")
        _validate_denied_result(
            f"{prefix}.syscall_probe_result",
            section.get("syscall_probe_result"),
            rejected=rejected,
        )


def _validate_runtime_identity(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.runtime_identity"
    for ref_field in (
        "runtime_identity_ref",
        "sandbox_profile_ref",
        "plugin_bundle_ref",
        "runtime_attestation_ref",
        "verification_command_ref",
    ):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in (
        "sandbox_profile_sha256",
        "plugin_bundle_sha256",
        "runtime_attestation_sha256",
        "verification_artifact_sha256",
    ):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected=rejected)
    runtime_name = str(section.get("runtime_name", "")).strip().casefold()
    if runtime_name in IN_PROCESS_RUNTIME_NAMES:
        rejected.append(f"{prefix}.runtime_name must name a real sandbox runtime")
    if str(section.get("attestation_verification_result", "")).strip() not in VERIFIED_RESULTS:
        rejected.append(f"{prefix}.attestation_verification_result must be verified")
    if not _parse_timestamp(str(section.get("verified_at", ""))):
        rejected.append(f"{prefix}.verified_at must be ISO-8601")
    if _is_fake_identity(str(section.get("verifier_id", ""))):
        rejected.append(f"{prefix}.verifier_id must identify a real verifier")


def _validate_security_operator_approvals(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.security_operator_approvals"
    approval_status = str(section.get("approval_status", "")).strip()
    if approval_status not in {"approved-with-conditions", "reviewed-approved"}:
        rejected.append(f"{prefix}.approval_status must be reviewed-approved or approved-with-conditions")
    for field in ("security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")
    for ref_field in ("security_approval_ref", "operator_approval_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    _validate_sha256(
        f"{prefix}.approval_artifact_sha256",
        section.get("approval_artifact_sha256"),
        rejected=rejected,
    )
    if _is_fake_identity(str(section.get("approved_by", ""))):
        rejected.append(f"{prefix}.approved_by must identify a real approver")
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append(f"{prefix}.approved_at must be ISO-8601")
    scope = str(section.get("scope", "")).casefold()
    for required in (
        "filesystem",
        "network",
        "process",
        "env-secret",
        "syscall",
        "runtime",
    ):
        if required not in scope:
            rejected.append(
                f"{prefix}.scope must cover filesystem, network, process, env-secret, syscall, and runtime"
            )
            break


def _validate_independent_manual_review(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.independent_manual_review"
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if _is_fake_identity(reviewer_id):
        rejected.append(f"{prefix}.reviewer_id must identify a real independent reviewer")
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append(f"{prefix}.reviewer_id must differ from implementer_id")
    if section.get("reviewer_independent") is not True:
        rejected.append(f"{prefix}.reviewer_independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append(f"{prefix}.no_self_review must be true")
    separation = str(section.get("reviewer_separation", "")).strip()
    if separation not in ALLOWED_REVIEWER_SEPARATIONS:
        rejected.append(
            f"{prefix}.reviewer_separation must be different-model, different-platform, or human-independent-reviewer"
        )
    for ref_field in ("reviewer_identity_ref", "manual_review_ref", "score_artifact_ref"):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in ("manual_review_sha256", "score_artifact_sha256"):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected=rejected)
    _validate_commit_binding_fields(
        prefix,
        str(section.get("reviewed_commit_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("blockers_acknowledged") is not True:
        rejected.append(f"{prefix}.blockers_acknowledged must be true")
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 50:
        rejected.append(f"{prefix}.disproof_attempt_summary must summarize disproof attempts")
    if not _parse_timestamp(str(section.get("reviewed_at", ""))):
        rejected.append(f"{prefix}.reviewed_at must be ISO-8601")


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.aggregate_ledger_refs"
    _validate_commit_binding_fields(
        prefix,
        str(section.get("current_commit_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for ref_field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
        "ledger_review_ref",
        "phase44_scorecard_ref",
        "strict_bhs_run_ref",
    ):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    for digest_field in ("aggregate_breakdown_sha256", "bhs_ledger_sha256"):
        _validate_sha256(f"{prefix}.{digest_field}", section.get(digest_field), rejected=rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(f"{prefix}.refs_bind_current_commit must be true")
    if not _parse_timestamp(str(section.get("reviewed_at", ""))):
        rejected.append(f"{prefix}.reviewed_at must be ISO-8601")


def _validate_current_commit_range_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.current_commit_range_refs"
    _validate_commit_binding_fields(
        prefix,
        str(section.get("current_commit_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for ref_field in (
        "repository_remote_ref",
        "evidence_bundle_ref",
        "git_status_ref",
        "binding_review_ref",
    ):
        _validate_real_ref(f"{prefix}.{ref_field}", section.get(ref_field), rejected=rejected)
    _validate_sha256(
        f"{prefix}.evidence_bundle_sha256",
        section.get("evidence_bundle_sha256"),
        rejected=rejected,
    )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(f"{prefix}.range_includes_current_commit must be true")


def _validate_command_transcripts_digests(
    items: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(items, list) or not items:
        rejected.append("sections.command_transcripts_digests.items must be a non-empty list")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"sections.command_transcripts_digests.items[{index}]"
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
            _validate_sha256(f"{prefix}.{digest_field}", item.get(digest_field), rejected=rejected)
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
        if not _parse_timestamp(str(item.get("captured_at", ""))):
            rejected.append(f"{prefix}.captured_at must be ISO-8601")

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"sections.command_transcripts_digests.items.{required_name}")


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.redaction_scan_refs"
    _validate_real_ref(f"{prefix}.redaction_scan_ref", section.get("redaction_scan_ref"), rejected=rejected)
    _validate_sha256(f"{prefix}.redaction_scan_sha256", section.get("redaction_scan_sha256"), rejected=rejected)
    scanned_refs = section.get("scanned_refs")
    if not isinstance(scanned_refs, list) or not scanned_refs:
        rejected.append(f"{prefix}.scanned_refs must be a non-empty list")
    else:
        for index, item in enumerate(scanned_refs):
            _validate_real_ref(f"{prefix}.scanned_refs[{index}]", item, rejected=rejected)
    if str(section.get("scan_result", "")).strip() not in REDACTION_SCAN_RESULTS:
        rejected.append(f"{prefix}.scan_result must be clean")
    if section.get("no_secret_like_keys_found") is not True:
        rejected.append(f"{prefix}.no_secret_like_keys_found must be true")
    if not _parse_timestamp(str(section.get("scanned_at", ""))):
        rejected.append(f"{prefix}.scanned_at must be ISO-8601")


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
        "runtime_approval_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
        "aggregate_ledger_score_claimed",
        "contains_secret_values",
    )
    score_fields = ("official_bhs_score", "phase44_score_claimed")
    true_fields = (
        "requires_real_sandbox_runtime_approvals",
        "requires_independent_manual_review",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_only_probe_refs",
        "redaction_scan_required",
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
    *,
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
            _validate_template_placeholders(nested_prefix, nested, rejected=rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(
                f"{prefix}[{index}]",
                nested,
                rejected=rejected,
            )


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
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{prefix}.current_commit_range must bind current_commit_sha")


def _validate_denied_result(path: str, value: Any, *, rejected: list[str]) -> None:
    if str(value or "").strip() not in DENIED_RESULTS:
        rejected.append(f"{path} must be denied")


def _validate_seccomp_profile(path: str, value: Any, *, rejected: list[str]) -> None:
    profile = str(value or "").strip().casefold()
    if profile not in {"runtime/default", "runtimedefault"}:
        rejected.append(f"{path} must be RuntimeDefault")


def _validate_real_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_tbd(text):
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
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "final_claimable",
                "manual_review_claimed",
                "production_or_live_evidence_claimed",
                "runtime_approval_claimed",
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
                    if _has_fake_or_placeholder_marker(nested_text):
                        rejected.append(
                            f"{nested_path} must not contain fake/sample/template markers"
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


def _reject_bad_reference_string(
    path: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    lowered = value.strip().casefold()
    if any(token in lowered for token in ("localhost", "127.0.0.1", "::1", "dev-only")):
        rejected.append(f"{path} must not reference localhost or dev-only targets")
    if lowered.startswith(("dev://", "local://", "mock://", "file://")):
        rejected.append(f"{path} must not reference localhost, local, mock, or dev targets")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    review_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    runtime_identity = _mapping(sections.get("runtime_identity"))
    aggregate_refs = _mapping(sections.get("aggregate_ledger_refs"))
    redaction_refs = _mapping(sections.get("redaction_scan_refs"))
    probe_families = [
        str(_mapping(sections.get(section)).get("probe_family", "")).strip()
        for section in PROBE_SECTIONS
        if str(_mapping(sections.get(section)).get("probe_family", "")).strip()
    ]
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": "local shape validation only; real sandbox runtime approvals are still required",
    }
    return Phase44PluginSandboxRuntimeReviewPacketResult(
        phase=PHASE_ID,
        scope="phase44_plugin_sandbox_runtime_review_packet_validation",
        template_artifact_type=(
            TEMPLATE_ARTIFACT_TYPE
        ),
        real_artifact_type=REAL_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        real_schema_version=(
            REAL_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        review_packet_shape_valid=review_packet_shape_valid,
        shape_only_valid=review_packet_shape_valid,
        validated_sections=validated_sections,
        probe_families_seen=probe_families,
        missing=missing,
        rejected=rejected,
        current_commit_sha=str(payload.get("current_commit_sha", "")),
        current_commit_range=str(payload.get("current_commit_range", "")),
        runtime_identity_ref=str(runtime_identity.get("runtime_identity_ref", "")),
        aggregate_breakdown_ref=str(aggregate_refs.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate_refs.get("bhs_ledger_ref", "")),
        redaction_scan_ref=str(redaction_refs.get("redaction_scan_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_runtime_approval=False,
        helper_claims_security_operator_approval=False,
        helper_claims_manual_review=False,
        helper_claims_ledger_score=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(REVIEW_PACKET_BLOCKERS),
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
    return _is_placeholder(value) or lowered in {"", "tbd", "todo", "unknown", "placeholder"}


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template.json" in lowered
        or "docs/evidence-templates" in lowered
        or lowered.startswith("template://")
        or lowered in {"template_non_evidence", "template_placeholder"}
    )


def _has_fake_or_placeholder_marker(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in FAKE_OR_PLACEHOLDER_MARKERS)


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
