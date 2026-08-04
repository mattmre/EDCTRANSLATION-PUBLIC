"""PHASE-44 escape-probe current-head closure packet validation.

This module validates a local-only, fail-closed acceptance packet lane for
PHASE-44 plugin sandbox escape-probe closure at the current repository HEAD.
It composes the escape-test attestation validator with stricter current-head,
PR/check, command digest, closure decision, placeholder, mock/non-runtime, and
overclaim guardrails.

The validator does not run probes, inspect a sandbox, verify attestations,
authenticate reviewers, update ledgers, update scorecards, or make BHS 100
claimable.
"""

from __future__ import annotations

import json
import re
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
from edc_translation.plugin_sandbox_escape_test_attestation import (
    REAL_ARTIFACT_TYPE as ESCAPE_ATTESTATION_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION as ESCAPE_ATTESTATION_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES as ESCAPE_REQUIRED_COMMAND_NAMES,
    REQUIRED_DIGEST_NAMES as ESCAPE_REQUIRED_DIGEST_NAMES,
    REQUIRED_SECTIONS as ESCAPE_REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE as ESCAPE_TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION as ESCAPE_TEMPLATE_SCHEMA_VERSION,
    phase44_escape_test_attestation_blockers,
    validate_plugin_sandbox_escape_test_attestation,
    validate_plugin_sandbox_escape_test_attestation_template,
)
from edc_translation.plugin_sandbox_evidence import BHS_100_BLOCKERS


PHASE_ID = "PHASE-44"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 82
TEMPLATE_ARTIFACT_TYPE = (
    "phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase44.plugin_sandbox_escape_probe_current_head_closure_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_escape_probe_current_head_closure_acceptance_packet_shape_only",
        "local_escape_probe_current_head_closure_acceptance_packet_shape_only",
        "synthetic_escape_probe_current_head_closure_acceptance_packet_shape_only",
    }
)
MAX_PACKET_AGE_DAYS = 7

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
    "closure_decision",
    "claimability_guardrails",
    "required_before_phase44_close",
)
REQUIRED_CLOSURE_DECISION_FIELDS = (
    "status",
    "closure_claim",
    "current_head_sha",
    "current_commit_range",
    "escape_test_attestation_ref",
    "escape_test_attestation_sha256",
    "runtime_closure_packet_ref",
    "runtime_closure_packet_sha256",
    "blocker_matrix_ref",
    "blocker_matrix_sha256",
    "filesystem_probe_ref",
    "filesystem_probe_sha256",
    "network_probe_ref",
    "network_probe_sha256",
    "process_probe_ref",
    "process_probe_sha256",
    "env_secret_probe_ref",
    "env_secret_probe_sha256",
    "syscall_seccomp_policy_ref",
    "syscall_seccomp_policy_sha256",
    "runtime_attestation_ref",
    "runtime_attestation_sha256",
    "runtime_attestation_verification_ref",
    "runtime_attestation_verification_sha256",
    "security_operator_approval_ref",
    "security_operator_approval_sha256",
    "command_transcript_digest_ref",
    "command_transcript_digest_sha256",
    "aggregate_ref",
    "aggregate_sha256",
    "ledger_ref",
    "ledger_sha256",
    "pr_ref",
    "check_refs",
    "scorecard_blockers_targeted",
    "unresolved_blockers",
    "accepted_unresolved_blockers",
    "manual_review_ref",
    "manual_review_sha256",
    "reviewer_id",
    "independent_reviewer",
    "no_self_review",
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "stale_data_rejected",
    "placeholder_refs_rejected",
    "mock_non_runtime_evidence_rejected",
    "secret_like_values_rejected",
    "overclaim_rejected",
    "decision_ref",
    "decision_sha256",
    "decided_at",
)
SCORECARD_BLOCKER_TARGETS = (
    "filesystem_escape_probe",
    "network_escape_probe",
    "process_escape_probe",
    "env_secret_escape_probe",
    "syscall_seccomp_policy_proof",
    "runtime_attestation_verification",
    "security_operator_approval",
    "command_transcript_digest_package",
    "current_commit_range_binding",
    "aggregate_ledger_binding",
    "pr_check_refs",
    "manual_review",
    "stale_data_rejection",
    "placeholder_rejection",
    "mock_non_runtime_rejection",
    "secret_like_value_rejection",
    "overclaim_rejection",
)
EXTRA_GUARDRAIL_FALSE_FIELDS = (
    "escape_probe_current_head_closure_claimed",
    "local_shape_validation_can_raise_official_bhs",
    "production_runtime_claimed",
    "scorecard_updated",
    "aggregate_updated",
    "ledger_updated",
)
EXTRA_GUARDRAIL_TRUE_FIELDS = (
    "local_shape_validation_only",
    "fail_closed_on_missing_escape_probe_artifacts",
    "fail_closed_on_stale_data",
    "fail_closed_on_placeholder_refs",
    "fail_closed_on_mock_non_runtime_evidence",
    "fail_closed_on_secret_like_values",
    "fail_closed_on_overclaim",
    "requires_current_head_escape_probe_review",
    "requires_pr_check_refs",
    "no_scorecard_update",
    "no_aggregate_update",
    "no_ledger_update",
)
ESCAPE_GUARDRAIL_FIELDS = frozenset(
    {
        "claimable_100",
        "claimable_bhs_100",
        "official_bhs_score",
        "phase44_score_claimed",
        "production_or_live_evidence_claimed",
        "runtime_attestation_claimed",
        "escape_test_passed_claimed",
        "security_operator_approval_claimed",
        "manual_review_claimed",
        "aggregate_ledger_claimed",
        "requires_real_reviewed_artifacts",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "shape_only_validation",
    }
)
ACCEPTED_CLOSURE_STATUSES = frozenset(
    {
        "blocked-reviewed",
        "external-review-ready-shape-only",
        "not-claimable-reviewed",
    }
)
LOCAL_OR_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "local", "localhost", "mock", "test"}
)
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "closed",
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
    {
        "bhs 100",
        "bhs100",
        "claimable 100",
        "claimable_bhs_100",
        "official bhs score 100",
    }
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
        "allowed_env_vars",
        "contains_secret_values",
        "credential_values_recorded",
        "denied_env_keys_attempted",
        "env_secret_escape_probe",
        "env_secret_escape_probe_result",
        "env_secret_exposure_probes",
        "env_secret_probe_ref",
        "env_secret_probe_sha256",
        "fail_closed_on_secret_like_values",
        "redaction_secret_scan",
        "secret_key_material_recorded",
        "secret_keys_discovered",
        "secret_like_values_rejected",
        "secret_scan_passed",
        "secret_scan_ref",
        "secret_scan_sha256",
        "secret_value_leak_probe_result",
        "secret_values_exposed",
        "secrets_exposed",
    }
)
SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bgh[pousr]_[0-9A-Za-z_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b"),
    re.compile(r"\bbearer\s+[A-Za-z0-9._~+/=-]{20,}\b", re.IGNORECASE),
    re.compile(r"\bpassword\s*=\s*\S+", re.IGNORECASE),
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
ESCAPE_PROBE_CURRENT_HEAD_CLOSURE_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-44.",
    "Escape-probe current-head closure packet is local shape validation only.",
    "Reviewed filesystem, network, process, and env-secret escape probes remain required.",
    "Reviewed syscall/seccomp policy proof and runtime attestation verification remain required.",
    "Security/operator approval, command digests, current HEAD, aggregate/ledger, PR/check, and manual review refs remain required.",
    "Local closure validation cannot update the scorecard, aggregate, ledger, PR state, or official BHS score.",
    *phase44_escape_test_attestation_blockers(),
    *BHS_100_BLOCKERS,
)


@dataclass(frozen=True)
class Phase44PluginSandboxEscapeProbeCurrentHeadClosureAcceptancePacketResult:
    """Structured result for PHASE-44 escape-probe closure validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    escape_attestation_artifact_type: str
    template_shape_valid: bool
    escape_probe_current_head_closure_acceptance_packet_shape_valid: bool
    escape_test_attestation_shape_valid: bool
    shape_only_valid: bool
    validated_sections: list[str]
    scorecard_blocker_targets: list[str]
    escape_attestation_sections_required: list[str]
    command_names_required: list[str]
    digest_names_required: list[str]
    missing: list[str]
    rejected: list[str]
    current_head_sha: str
    current_commit_range: str
    aggregate_ref: str
    ledger_ref: str
    pr_ref: str
    helper_claims_production_or_live_evidence: bool
    helper_claims_runtime_attestation: bool
    helper_claims_escape_probe_current_head_closure: bool
    helper_claims_security_operator_approval: bool
    helper_claims_manual_review: bool
    helper_updates_scorecard: bool
    helper_updates_aggregate_or_ledger: bool
    official_bhs_score: int
    current_local_bhs_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-44 escape-probe current-head closure contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "runs_escape_probes": False,
        "verifies_runtime_attestation": False,
        "authenticates_reviewers": False,
        "updates_scorecard": False,
        "updates_aggregate_or_ledger": False,
        "template_only": True,
        "official_bhs_score": 0,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "max_packet_age_days": MAX_PACKET_AGE_DAYS,
        "required_escape_sections": list(ESCAPE_REQUIRED_SECTIONS),
        "required_command_names": sorted(ESCAPE_REQUIRED_COMMAND_NAMES),
        "required_digest_names": sorted(ESCAPE_REQUIRED_DIGEST_NAMES),
        "required_closure_decision_fields": list(REQUIRED_CLOSURE_DECISION_FIELDS),
        "scorecard_blocker_targets": list(SCORECARD_BLOCKER_TARGETS),
        "accepted_packet_evidence_statuses": sorted(PACKET_EVIDENCE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_blockers()
        ),
    }


def load_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 escape-probe current-head template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
        payload
    )


def load_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-44 escape-probe current-head packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
        payload,
        **kwargs,
    )


def validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
    payload: Any,
    *,
    current_head_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-44 escape-probe current-head closure packet.

    A valid supplied packet confirms local shape and cross-reference binding
    only. It does not prove referenced artifacts exist, probes ran, reviewers
    are authentic, runtime attestations were verified, or BHS 100 is claimable.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            escape_test_attestation_shape_valid=False,
            payload={},
            missing=[],
            rejected=[
                "PHASE-44 escape-probe current-head closure packet must be a JSON object"
            ],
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

    escape_payload = _escape_attestation_validation_payload(
        payload,
        template_only=template_only,
    )
    if template_only:
        escape_result = validate_plugin_sandbox_escape_test_attestation_template(
            escape_payload
        )
        escape_shape_valid = bool(escape_result["template_shape_valid"])
    else:
        escape_result = validate_plugin_sandbox_escape_test_attestation(
            escape_payload,
            current_commit_sha=current_head_sha,
            current_commit_range=current_commit_range,
        )
        escape_shape_valid = bool(
            escape_result["escape_test_attestation_shape_valid"]
        )
    if not escape_shape_valid:
        missing.extend(f"escape_attestation.{item}" for item in escape_result["missing"])
        rejected.extend(f"escape_attestation.{item}" for item in escape_result["rejected"])

    _validate_closure_decision(
        _mapping(payload.get("closure_decision")),
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        current_head_sha=current_head_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_extra_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase44_close")):
        rejected.append("required_before_phase44_close must be a non-empty list")

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )
    _reject_secret_like_keys_and_values(
        payload,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )

    template_shape_valid = template_only and escape_shape_valid and not missing and not rejected
    packet_shape_valid = (
        real_packet_mode and escape_shape_valid and not missing and not rejected
    )

    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        escape_test_attestation_shape_valid=escape_shape_valid,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=_validated_sections(payload),
    )


def phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until real PHASE-44 escape-probe closure exists."""

    return list(dict.fromkeys(ESCAPE_PROBE_CURRENT_HEAD_CLOSURE_BLOCKERS))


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

    if template_only:
        if _is_blank(payload.get("template_notice")):
            missing.append("template_notice")
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif real_packet_mode:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") not in PACKET_EVIDENCE_STATUSES:
            rejected.append("evidence_status must be an escape-probe closure shape-only status")
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
        if payload.get("environment") != "production":
            rejected.append("environment must be production for PHASE-44 closure")
        if _is_local_or_dev_environment(str(payload.get("environment", ""))):
            rejected.append("environment must not be localhost, local, mock, test, or dev")
        if not _is_full_sha(current_head_sha):
            rejected.append(
                "current_head_sha validator input must be a 40-character hex SHA"
            )
        if not _is_reviewed_range(current_commit_range):
            rejected.append("current_commit_range validator input must contain base..head")
        _validate_timestamp_pair(payload, rejected=rejected)
        _validate_commit_binding_fields(
            "top-level",
            str(payload.get("current_head_sha", "")),
            str(payload.get("current_commit_range", "")),
            current_head_sha=current_head_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    bhk = _mapping(payload.get("brutal_honesty_kit"))
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if bhk.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")
    if not isinstance(payload.get("sections"), Mapping):
        rejected.append("sections must be an object")


def _escape_attestation_validation_payload(
    payload: Mapping[str, Any],
    *,
    template_only: bool,
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    escape_payload: dict[str, Any] = {
        "artifact_type": (
            ESCAPE_TEMPLATE_ARTIFACT_TYPE
            if template_only
            else ESCAPE_ATTESTATION_ARTIFACT_TYPE
        ),
        "schema_version": (
            ESCAPE_TEMPLATE_SCHEMA_VERSION
            if template_only
            else ESCAPE_ATTESTATION_SCHEMA_VERSION
        ),
        "phase_id": payload.get("phase_id"),
        "template_only": payload.get("template_only"),
        "evidence_status": (
            TEMPLATE_EVIDENCE_STATUS
            if template_only
            else "synthetic_escape_test_attestation_shape_only"
        ),
        "brutal_honesty_kit": payload.get("brutal_honesty_kit"),
        "environment": payload.get("environment"),
        "captured_at": payload.get("captured_at"),
        "freshness_checked_at": payload.get("freshness_checked_at"),
        "current_commit_sha": payload.get("current_head_sha"),
        "current_commit_range": payload.get("current_commit_range"),
        "sections": {
            name: sections.get(name)
            for name in ESCAPE_REQUIRED_SECTIONS
            if name in sections
        },
        "claimability_guardrails": _escape_guardrails(
            _mapping(payload.get("claimability_guardrails"))
        ),
        "required_before_phase44_close": payload.get("required_before_phase44_close"),
    }
    if template_only:
        escape_payload["template_notice"] = payload.get("template_notice")
    return escape_payload


def _escape_guardrails(guardrails: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: value for key, value in guardrails.items() if str(key) in ESCAPE_GUARDRAIL_FIELDS
    }


def _validate_closure_decision(
    closure: Mapping[str, Any],
    *,
    template_only: bool,
    real_packet_mode: bool,
    current_head_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not closure:
        missing.append("closure_decision")
        return
    for field in REQUIRED_CLOSURE_DECISION_FIELDS:
        if _is_blank(closure.get(field)):
            missing.append(f"closure_decision.{field}")

    if template_only:
        _validate_template_placeholders("closure_decision", closure, rejected)
        return
    if not real_packet_mode:
        return

    status = str(closure.get("status", "")).strip().casefold()
    if status not in ACCEPTED_CLOSURE_STATUSES:
        rejected.append("closure_decision.status must be a nonclaiming reviewed status")
    if str(closure.get("closure_claim", "")).strip() != "not_claimable":
        rejected.append("closure_decision.closure_claim must be not_claimable")
    _validate_commit_binding_fields(
        "closure_decision",
        str(closure.get("current_head_sha", "")),
        str(closure.get("current_commit_range", "")),
        current_head_sha=current_head_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )

    for field in (
        "escape_test_attestation_ref",
        "runtime_closure_packet_ref",
        "blocker_matrix_ref",
        "filesystem_probe_ref",
        "network_probe_ref",
        "process_probe_ref",
        "env_secret_probe_ref",
        "syscall_seccomp_policy_ref",
        "runtime_attestation_ref",
        "runtime_attestation_verification_ref",
        "security_operator_approval_ref",
        "command_transcript_digest_ref",
        "aggregate_ref",
        "ledger_ref",
        "pr_ref",
        "manual_review_ref",
        "decision_ref",
    ):
        _validate_real_ref(f"closure_decision.{field}", closure.get(field), rejected=rejected)
    for field in (
        "escape_test_attestation_sha256",
        "runtime_closure_packet_sha256",
        "blocker_matrix_sha256",
        "filesystem_probe_sha256",
        "network_probe_sha256",
        "process_probe_sha256",
        "env_secret_probe_sha256",
        "syscall_seccomp_policy_sha256",
        "runtime_attestation_sha256",
        "runtime_attestation_verification_sha256",
        "security_operator_approval_sha256",
        "command_transcript_digest_sha256",
        "aggregate_sha256",
        "ledger_sha256",
        "manual_review_sha256",
        "decision_sha256",
    ):
        _validate_sha256(f"closure_decision.{field}", closure.get(field), rejected)

    _validate_real_ref_list(
        "closure_decision.check_refs",
        closure.get("check_refs"),
        rejected=rejected,
    )
    _validate_required_targets(
        closure.get("scorecard_blockers_targeted"),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(closure.get("unresolved_blockers")):
        rejected.append("closure_decision.unresolved_blockers must be a non-empty list")
    for field in (
        "accepted_unresolved_blockers",
        "independent_reviewer",
        "no_self_review",
        "stale_data_rejected",
        "placeholder_refs_rejected",
        "mock_non_runtime_evidence_rejected",
        "secret_like_values_rejected",
        "overclaim_rejected",
    ):
        _validate_true(f"closure_decision.{field}", closure.get(field), rejected=rejected)
    for field in ("claimable_100", "claimable_bhs_100"):
        _validate_false(f"closure_decision.{field}", closure.get(field), rejected=rejected)
    if closure.get("official_bhs_score") != 0:
        rejected.append("closure_decision.official_bhs_score must be 0")
    reviewer_id = str(closure.get("reviewer_id", ""))
    if _is_fake_identity(reviewer_id):
        rejected.append("closure_decision.reviewer_id must identify a real reviewer")
    if implementer_id and reviewer_id.strip().casefold() == implementer_id.casefold():
        rejected.append("closure_decision.reviewer_id must not match implementer_id")
    _validate_timestamp("closure_decision.decided_at", closure.get("decided_at"), rejected)


def _validate_extra_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (*EXTRA_GUARDRAIL_FALSE_FIELDS, *EXTRA_GUARDRAIL_TRUE_FIELDS):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    for field in EXTRA_GUARDRAIL_FALSE_FIELDS:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in EXTRA_GUARDRAIL_TRUE_FIELDS:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_required_targets(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    targets = set(_string_list(value))
    if not targets:
        rejected.append("closure_decision.scorecard_blockers_targeted must be non-empty")
        return
    for target in SCORECARD_BLOCKER_TARGETS:
        if target not in targets:
            missing.append(f"closure_decision.scorecard_blockers_targeted.{target}")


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
        rejected.append(
            "captured_at is stale for PHASE-44 escape-probe current-head closure"
        )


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
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    elif current_head_sha and head_sha != current_head_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if not _is_reviewed_range(commit_range):
        rejected.append(f"{prefix}.current_commit_range must contain base..head")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.current_commit_range does not match current range")
    if _is_reviewed_range(commit_range) and _is_full_sha(head_sha):
        _, head = commit_range.split("..", 1)
        if head.strip() != head_sha:
            rejected.append(f"{prefix}.current_commit_range must end at current HEAD")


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
            if lowered.endswith(("_ref", "_sha256")):
                text = str(nested or "").strip()
                if text and not _is_placeholder(text):
                    rejected.append(f"{nested_prefix} must be a placeholder in a template")
            _validate_template_placeholders(nested_prefix, nested, rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(f"{prefix}[{index}]", nested, rejected)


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
                "aggregate_ledger_score_claimed",
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "current_repo_claimable",
                "escape_probe_current_head_closure_claimed",
                "escape_test_passed_claimed",
                "final_claimable",
                "live_evidence_claimed",
                "manual_review_claimed",
                "pr_checks_claimed",
                "production_live_claimed",
                "production_or_live_evidence_claimed",
                "production_runtime_claimed",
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
            if real_packet_mode and isinstance(nested, str):
                nested_text = nested.strip()
                if any(marker in nested_text.casefold() for marker in CLAIMING_TEXT_MARKERS):
                    rejected.append(f"{nested_path} must not claim BHS 100 or claimability")
                if _is_placeholder_or_tbd(nested_text):
                    rejected.append(f"{nested_path} must not be a placeholder")
                if _is_template_ref(nested_text):
                    rejected.append(f"{nested_path} must not reference template evidence")
                if _has_mock_non_runtime_or_dev_marker(nested_text):
                    rejected.append(
                        f"{nested_path} must not reference mock, non-runtime, localhost, local, or dev targets"
                    )
            elif template_only and isinstance(nested, str) and lowered.endswith("_ref"):
                if nested.strip() and not _is_placeholder(nested):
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


def _reject_secret_like_keys_and_values(
    value: Any,
    *,
    real_packet_mode: bool,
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
            _reject_secret_like_keys_and_values(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys_and_values(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif real_packet_mode and isinstance(value, str) and _has_secret_like_value(value):
        rejected.append(f"{path} must not contain secret-like values")


def _validate_real_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_tbd(text):
        rejected.append(f"{path} must reference a reviewed real artifact, not a placeholder")
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference template evidence")
    _reject_bad_reference_string(path, text, rejected=rejected)


def _validate_real_ref_list(path: str, value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not value:
        rejected.append(f"{path} must be a non-empty list")
        return
    for index, item in enumerate(value):
        _validate_real_ref(f"{path}[{index}]", item, rejected=rejected)


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    if not _is_sha256_ref(str(value or "")):
        rejected.append(f"{path} must be SHA-256")


def _validate_true(path: str, value: Any, *, rejected: list[str]) -> None:
    if value is not True:
        rejected.append(f"{path} must be true")


def _validate_false(path: str, value: Any, *, rejected: list[str]) -> None:
    if value is not False:
        rejected.append(f"{path} must be false")


def _reject_bad_reference_string(
    path: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    if _has_mock_non_runtime_or_dev_marker(value):
        rejected.append(
            f"{path} must not reference mock, non-runtime, localhost, local, or dev targets"
        )
    if value.strip().casefold().startswith(("dev://", "file://", "local://", "mock://")):
        rejected.append(f"{path} must not reference localhost, local, mock, or dev targets")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    escape_test_attestation_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    closure = _mapping(payload.get("closure_decision"))
    summary = {
        "official_bhs_score": 0,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": "local escape-probe current-head closure shape validation only; real reviewed PHASE-44 sandbox runtime proof remains required",
    }
    return Phase44PluginSandboxEscapeProbeCurrentHeadClosureAcceptancePacketResult(
        phase=PHASE_ID,
        scope="phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_validation",
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        escape_attestation_artifact_type=ESCAPE_ATTESTATION_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        escape_probe_current_head_closure_acceptance_packet_shape_valid=packet_shape_valid,
        escape_test_attestation_shape_valid=escape_test_attestation_shape_valid,
        shape_only_valid=packet_shape_valid,
        validated_sections=validated_sections,
        scorecard_blocker_targets=list(SCORECARD_BLOCKER_TARGETS),
        escape_attestation_sections_required=list(ESCAPE_REQUIRED_SECTIONS),
        command_names_required=sorted(ESCAPE_REQUIRED_COMMAND_NAMES),
        digest_names_required=sorted(ESCAPE_REQUIRED_DIGEST_NAMES),
        missing=missing,
        rejected=rejected,
        current_head_sha=str(payload.get("current_head_sha", "")),
        current_commit_range=str(payload.get("current_commit_range", "")),
        aggregate_ref=str(closure.get("aggregate_ref", "")),
        ledger_ref=str(closure.get("ledger_ref", "")),
        pr_ref=str(closure.get("pr_ref", "")),
        helper_claims_production_or_live_evidence=False,
        helper_claims_runtime_attestation=False,
        helper_claims_escape_probe_current_head_closure=False,
        helper_claims_security_operator_approval=False,
        helper_claims_manual_review=False,
        helper_updates_scorecard=False,
        helper_updates_aggregate_or_ledger=False,
        official_bhs_score=0,
        current_local_bhs_score_context=(CURRENT_LOCAL_BHS_SCORE_CONTEXT),
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=(
            phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_blockers()
        ),
    ).to_dict()


def _validated_sections(payload: Mapping[str, Any]) -> list[str]:
    sections = _mapping(payload.get("sections"))
    validated = [name for name in ESCAPE_REQUIRED_SECTIONS if name in sections]
    if isinstance(payload.get("closure_decision"), Mapping):
        validated.append("closure_decision")
    return validated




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


def _has_mock_non_runtime_or_dev_marker(value: str) -> bool:
    lowered = value.strip().casefold()
    return any(
        token in lowered
        for token in (
            "://localhost",
            "127.0.0.1",
            "::1",
            "dev-only",
            "localhost",
            "local-only",
            "mock",
            "non-runtime",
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


def _has_secret_like_value(value: str) -> bool:
    return any(pattern.search(value) for pattern in SECRET_VALUE_PATTERNS)


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase44_bhs_score",
        "phase44_score_claimed",
        "production_live_score",
    } or key.endswith("_score")
