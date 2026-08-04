"""PHASE-25 non-mock live-smoke acceptance packet validation.

This module validates the local JSON shape for a PHASE-25 non-mock
live-smoke acceptance packet. It is fail-closed and evidence-rigorous, but it
does not dereference artifacts, authenticate reviewers, run smoke tests, or
raise official BHS.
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


PHASE_ID = "PHASE-25"
TEMPLATE_ARTIFACT_TYPE = (
    "phase25_non_mock_live_smoke_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase25_non_mock_live_smoke_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase25.non_mock_live_smoke_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase25.non_mock_live_smoke_acceptance_packet.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_acceptance_shape_only"
LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
ACCEPTED_HOST_ENVIRONMENTS = frozenset(
    {
        "approved_local_gpu_runtime",
        "approved_ubuntu_live_smoke",
        "ubuntu_gpu_runtime",
    }
)
MOCK_PROVIDER_IDS = frozenset({"mock_openai", "mock_provider"})
MOCK_MODEL_IDS = frozenset({"edc-local-smoke", "fixture-model", "mock-model"})
ACCEPTED_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_acceptance_shape_only",
        "reviewed_with_blockers",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "ready_for_claim",
        "score100",
        "score_100",
        "validated",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "host_identity_refs",
    "runtime_endpoint_model_identity_refs",
    "local_gpu_runtime_smoke_refs",
    "request_response_artifact_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
    "reviewer_identity_authority_refs",
    "aggregate_ledger_refs",
    "strict_bhs_run_linkage",
    "pr_check_refs",
    "source_tier_retention_refs",
    "blocker_closure_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_commit_sha",
    "reviewed_commit_range",
    "generated_at",
    "acceptance_scope",
)
REQUIRED_HOST_IDENTITY_FIELDS = (
    "host_label",
    "host_identity_ref",
    "host_identity_sha256",
    "host_environment",
    "os_release_ref",
    "os_release_sha256",
    "host_fingerprint_ref",
    "host_fingerprint_sha256",
    "ubuntu_or_approved_host",
)
REQUIRED_RUNTIME_MODEL_FIELDS = (
    "provider_id",
    "runtime_kind",
    "endpoint_ref",
    "endpoint_identity_sha256",
    "runtime_version_ref",
    "runtime_version_sha256",
    "model_id",
    "model_identity_ref",
    "model_identity_sha256",
    "model_provenance_ref",
    "model_provenance_sha256",
    "approved_runtime",
    "mock_runtime",
    "cpu_only",
)
REQUIRED_SMOKE_FIELDS = (
    "smoke_artifact_ref",
    "smoke_artifact_sha256",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "gpu_probe_ref",
    "gpu_probe_sha256",
    "driver_runtime_ref",
    "driver_runtime_sha256",
    "gpu_count",
    "gpu_names_ref",
    "gpu_names_sha256",
    "non_mock_runtime",
    "no_mock_provider",
    "no_fixture_model_id",
    "live_request_executed",
)
REQUIRED_REQUEST_RESPONSE_FIELDS = (
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_response_sha256",
    "request_response_binding_ref",
    "request_response_binding_sha256",
)
REQUIRED_COMMAND_FIELDS = (
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "runtime_probe_command_ref",
    "runtime_probe_command_sha256",
    "runtime_probe_transcript_ref",
    "runtime_probe_transcript_sha256",
    "captured_at",
    "exit_code",
)
REQUIRED_REDACTION_FIELDS = (
    "redaction_review_ref",
    "redaction_review_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "contains_secret_values",
    "credential_values_recorded",
    "scan_passed",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_scope",
    "reviewed_at",
    "review_status",
    "independent",
    "no_self_review",
    "implementer_id",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "refs_bind_current_commit",
    "current_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "command_sha256",
    "exit_code",
    "claimable_100",
    "current_commit_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_review_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "branch_policy_ref",
    "branch_policy_sha256",
    "bhk_gate_check_ref",
    "bhk_gate_check_sha256",
)
REQUIRED_SOURCE_TIER_RETENTION_FIELDS = (
    "source_tier_ref",
    "source_tier_sha256",
    "retention_policy_ref",
    "retention_policy_sha256",
    "retention_mapping_ref",
    "retention_mapping_sha256",
    "retention_period_ref",
    "retention_period_sha256",
)
REQUIRED_BLOCKER_CLOSURE_FIELDS = (
    "blocker_matrix_ref",
    "blocker_matrix_sha256",
    "closure_review_ref",
    "closure_review_sha256",
    "unresolved_blockers",
    "closure_statement",
    "all_phase25_smoke_blockers_closed",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase25_bhs_100_claimed",
    "helper_claims_live_smoke_success",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "real_non_mock_live_smoke_reviewed",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "host_identity_refs": REQUIRED_HOST_IDENTITY_FIELDS,
    "runtime_endpoint_model_identity_refs": REQUIRED_RUNTIME_MODEL_FIELDS,
    "local_gpu_runtime_smoke_refs": REQUIRED_SMOKE_FIELDS,
    "request_response_artifact_refs": REQUIRED_REQUEST_RESPONSE_FIELDS,
    "command_transcripts_digests": REQUIRED_COMMAND_FIELDS,
    "redaction_scan_refs": REQUIRED_REDACTION_FIELDS,
    "reviewer_identity_authority_refs": REQUIRED_REVIEWER_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "source_tier_retention_refs": REQUIRED_SOURCE_TIER_RETENTION_FIELDS,
    "blocker_closure_refs": REQUIRED_BLOCKER_CLOSURE_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

REF_FIELDS_BY_SECTION = {
    "host_identity_refs": (
        "host_identity_ref",
        "os_release_ref",
        "host_fingerprint_ref",
    ),
    "runtime_endpoint_model_identity_refs": (
        "endpoint_ref",
        "runtime_version_ref",
        "model_identity_ref",
        "model_provenance_ref",
    ),
    "local_gpu_runtime_smoke_refs": (
        "smoke_artifact_ref",
        "gpu_inventory_ref",
        "gpu_probe_ref",
        "driver_runtime_ref",
        "gpu_names_ref",
    ),
    "request_response_artifact_refs": (
        "request_artifact_ref",
        "response_artifact_ref",
        "request_response_binding_ref",
    ),
    "command_transcripts_digests": (
        "smoke_command_ref",
        "smoke_transcript_ref",
        "runtime_probe_command_ref",
        "runtime_probe_transcript_ref",
    ),
    "redaction_scan_refs": ("redaction_review_ref", "secret_scan_ref"),
    "reviewer_identity_authority_refs": (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_separation_ref",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
    ),
    "strict_bhs_run_linkage": ("manifest_ref", "command_ref"),
    "pr_check_refs": (
        "pr_ref",
        "pr_review_ref",
        "hosted_ci_check_ref",
        "branch_policy_ref",
        "bhk_gate_check_ref",
    ),
    "source_tier_retention_refs": (
        "source_tier_ref",
        "retention_policy_ref",
        "retention_mapping_ref",
        "retention_period_ref",
    ),
    "blocker_closure_refs": ("blocker_matrix_ref", "closure_review_ref"),
}

FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer",
        "bearer_token",
        "client_secret",
        "cookie",
        "credential",
        "credentials",
        "id_token",
        "password",
        "passwd",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_KEY_TOKENS = (
    "access_key",
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer_token",
    "client_secret",
    "id_token",
    "password",
    "private_key",
    "raw_secret",
    "refresh_token",
    "secret_key",
    "secret_value",
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "credential_values_recorded",
        "redaction_scan_refs",
        "redaction_review_ref",
        "redaction_review_sha256",
        "secret_scan_ref",
        "secret_scan_sha256",
    }
)
SECRET_VALUE_MARKERS = (
    "-----BEGIN " "PRIVATE KEY-----",
    "AKIA",
    "ghp_",
    "sk-",
    "xoxb-",
)

BHS_100_BLOCKERS = (
    "Shape validation does not authenticate referenced artifacts or reviewer authority.",
    "Official BHS remains 0 until real non-mock live-smoke evidence is reviewed.",
    "Strict bhs-run, aggregate, ledger, PR, source-tier, retention, and blocker closure refs must be accepted by the official review path.",
)


@dataclass(frozen=True)
class NonMockLiveSmokeAcceptancePacketResult:
    """Structured result for PHASE-25 non-mock live-smoke acceptance packets."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    acceptance_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    reviewer_id: str
    model_id: str
    runtime_endpoint_ref: str
    local_gpu_smoke_ref: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_claims_live_smoke_success: bool
    helper_verifies_artifact_existence: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def non_mock_live_smoke_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-25 acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "accepted_packet_evidence_status": PACKET_EVIDENCE_STATUS,
        "accepted_host_environments": sorted(ACCEPTED_HOST_ENVIRONMENTS),
        "requires_non_mock_local_gpu_runtime_smoke_refs": True,
        "requires_runtime_endpoint_model_identity_refs": True,
        "requires_ubuntu_or_approved_host_identity_refs": True,
        "requires_request_response_artifact_refs": True,
        "requires_command_transcripts_and_digests": True,
        "requires_redaction_scan_refs": True,
        "requires_reviewer_identity_authority_separation_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_pr_check_refs": True,
        "requires_source_tier_retention_refs": True,
        "requires_blocker_closure_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_passed_approved_score100_claimable_language": True,
        "rejects_mock_dev_localhost_only_refs_as_final_live_proof": True,
        "rejects_cpu_only_proof": True,
        "rejects_missing_runtime_model_host_identity": True,
        "rejects_invalid_digests": True,
        "rejects_stale_commit_or_range": True,
        "rejects_secret_like_keys": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase25_non_mock_live_smoke_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def load_non_mock_live_smoke_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_non_mock_live_smoke_acceptance_packet_template(payload)


def validate_non_mock_live_smoke_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-25 acceptance packet template."""

    return _validate(payload, mode="template")


def validate_non_mock_live_smoke_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-25 acceptance packet shape.

    A valid result means the local packet is structurally complete. It does not
    prove the smoke happened, authenticate references, or make BHS claimable.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def non_mock_live_smoke_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming acceptance-packet summary."""

    result = validate_non_mock_live_smoke_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_local_acceptance_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "acceptance_refs_complete": result["acceptance_refs_complete"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "reviewer_id": result["reviewer_id"],
        "model_id": result["model_id"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase25_non_mock_live_smoke_acceptance_packet_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=[],
            rejected=["PHASE-25 non-mock live-smoke acceptance packet must be a JSON object"],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(
            payload,
            section_name,
            missing=missing,
            rejected=rejected,
        )
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(
            section,
            required_fields,
            section_name,
            missing=missing,
        )

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_host_identity(
        sections.get("host_identity_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_runtime_model_identity(
        sections.get("runtime_endpoint_model_identity_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_local_gpu_runtime_smoke(
        sections.get("local_gpu_runtime_smoke_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_request_response_artifacts(
        sections.get("request_response_artifact_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_command_transcripts(
        sections.get("command_transcripts_digests", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_redaction_scan(
        sections.get("redaction_scan_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_reviewer(
        sections.get("reviewer_identity_authority_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_aggregate_ledger(
        sections.get("aggregate_ledger_refs", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_strict_bhs_run(
        sections.get("strict_bhs_run_linkage", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        sections.get("pr_check_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_source_tier_retention_refs(
        sections.get("source_tier_retention_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_blocker_closure(
        sections.get("blocker_closure_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        sections.get("claimability_guardrails", {}),
        rejected=rejected,
    )

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
        _reject_mock_dev_localhost_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    acceptance_refs_complete = packet_shape_valid
    return _result(
        payload=payload,
        scope=f"phase25_non_mock_live_smoke_acceptance_packet_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=acceptance_refs_complete,
        missing=missing,
        rejected=rejected,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact", missing=missing)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        return

    if payload.get("template_only") is True or payload.get(
        "artifact_type"
    ) == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "non-mock live-smoke acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")


def _validate_bhk(
    bhk: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not bhk:
        missing.append("brutal_honesty_kit")
        return
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    _require_nonblank("review_subject.repository", section.get("repository"), rejected)
    _require_nonblank("review_subject.branch", section.get("branch"), rejected)
    _validate_timestamp(
        "review_subject.generated_at",
        section.get("generated_at"),
        rejected=rejected,
    )
    commit_sha = str(section.get("current_commit_sha", "")).strip()
    commit_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(commit_sha):
        rejected.append("review_subject.current_commit_sha must be a full commit SHA")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.current_commit_sha does not match current HEAD")
    if not _is_commit_range(commit_range):
        rejected.append(
            "review_subject.reviewed_commit_range must be <base_sha>..<head_sha>"
        )
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if commit_sha and _range_head(commit_range) and _range_head(commit_range) != commit_sha:
        rejected.append("review_subject.reviewed_commit_range head must match current_commit_sha")


def _validate_host_identity(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    if section.get("host_environment") not in ACCEPTED_HOST_ENVIRONMENTS:
        rejected.append(
            "host_identity_refs.host_environment must be ubuntu or approved host"
        )
    if section.get("ubuntu_or_approved_host") is not True:
        rejected.append("host_identity_refs.ubuntu_or_approved_host must be true")
    for field in REF_FIELDS_BY_SECTION["host_identity_refs"]:
        _require_real_ref(f"host_identity_refs.{field}", section.get(field), rejected)
    _validate_section_digests("host_identity_refs", section, rejected=rejected)


def _validate_runtime_model_identity(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    provider_id = str(section.get("provider_id", "")).strip()
    runtime_kind = str(section.get("runtime_kind", "")).strip()
    model_id = str(section.get("model_id", "")).strip()

    if provider_id != LOCAL_PROVIDER_ID:
        rejected.append(
            f"runtime_endpoint_model_identity_refs.provider_id must be {LOCAL_PROVIDER_ID}"
        )
    if provider_id.casefold() in MOCK_PROVIDER_IDS:
        rejected.append("runtime_endpoint_model_identity_refs.provider_id must not be mock")
    if runtime_kind != LOCAL_RUNTIME_KIND:
        rejected.append(
            f"runtime_endpoint_model_identity_refs.runtime_kind must be {LOCAL_RUNTIME_KIND}"
        )
    if "cpu" in runtime_kind.casefold() and "gpu" not in runtime_kind.casefold():
        rejected.append("runtime_endpoint_model_identity_refs.runtime_kind must not be CPU-only")
    if not model_id or _is_placeholder(model_id):
        rejected.append("runtime_endpoint_model_identity_refs.model_id must identify a real model")
    if model_id.casefold() in MOCK_MODEL_IDS:
        rejected.append(
            "runtime_endpoint_model_identity_refs.model_id must not be a mock or fixture model"
        )
    if section.get("approved_runtime") is not True:
        rejected.append("runtime_endpoint_model_identity_refs.approved_runtime must be true")
    if section.get("mock_runtime") is not False:
        rejected.append("runtime_endpoint_model_identity_refs.mock_runtime must be false")
    if section.get("cpu_only") is not False:
        rejected.append("runtime_endpoint_model_identity_refs.cpu_only must be false")

    for field in REF_FIELDS_BY_SECTION["runtime_endpoint_model_identity_refs"]:
        _require_real_ref(
            f"runtime_endpoint_model_identity_refs.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "runtime_endpoint_model_identity_refs",
        section,
        rejected=rejected,
    )


def _validate_local_gpu_runtime_smoke(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["local_gpu_runtime_smoke_refs"]:
        _require_real_ref(
            f"local_gpu_runtime_smoke_refs.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "local_gpu_runtime_smoke_refs",
        section,
        rejected=rejected,
    )
    gpu_count = section.get("gpu_count")
    if not isinstance(gpu_count, int) or isinstance(gpu_count, bool) or gpu_count < 1:
        rejected.append("local_gpu_runtime_smoke_refs.gpu_count must be at least 1")
    for field in (
        "non_mock_runtime",
        "no_mock_provider",
        "no_fixture_model_id",
        "live_request_executed",
    ):
        if section.get(field) is not True:
            rejected.append(f"local_gpu_runtime_smoke_refs.{field} must be true")


def _validate_request_response_artifacts(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["request_response_artifact_refs"]:
        _require_real_ref(
            f"request_response_artifact_refs.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "request_response_artifact_refs",
        section,
        rejected=rejected,
    )


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["command_transcripts_digests"]:
        _require_real_ref(
            f"command_transcripts_digests.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "command_transcripts_digests",
        section,
        rejected=rejected,
    )
    _validate_timestamp(
        "command_transcripts_digests.captured_at",
        section.get("captured_at"),
        rejected=rejected,
    )
    if section.get("exit_code") != 0:
        rejected.append("command_transcripts_digests.exit_code must be 0")


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["redaction_scan_refs"]:
        _require_real_ref(f"redaction_scan_refs.{field}", section.get(field), rejected)
    _validate_section_digests("redaction_scan_refs", section, rejected=rejected)
    if section.get("contains_secret_values") is not False:
        rejected.append("redaction_scan_refs.contains_secret_values must be false")
    if section.get("credential_values_recorded") is not False:
        rejected.append("redaction_scan_refs.credential_values_recorded must be false")
    if section.get("scan_passed") is not True:
        rejected.append("redaction_scan_refs.scan_passed must be true")


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    reviewer_id = str(section.get("reviewer_id", "")).strip()
    implementer_id = str(section.get("implementer_id", "")).strip()
    if not reviewer_id or _is_placeholder(reviewer_id):
        rejected.append("reviewer_identity_authority_refs.reviewer_id must be real")
    if reviewer_id.casefold() in {"self", "self-review", "same-agent", "implementer"}:
        rejected.append("reviewer_identity_authority_refs.reviewer_id must not be self-review")
    if implementer_id and reviewer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_identity_authority_refs.reviewer_id must differ from implementer_id")
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append(
            "reviewer_identity_authority_refs.review_status must be an accepted nonclaiming review status"
        )
    if section.get("independent") is not True:
        rejected.append("reviewer_identity_authority_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("reviewer_identity_authority_refs.no_self_review must be true")
    _validate_timestamp(
        "reviewer_identity_authority_refs.reviewed_at",
        section.get("reviewed_at"),
        rejected=rejected,
    )
    for field in REF_FIELDS_BY_SECTION["reviewer_identity_authority_refs"]:
        _require_real_ref(
            f"reviewer_identity_authority_refs.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "reviewer_identity_authority_refs",
        section,
        rejected=rejected,
    )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["aggregate_ledger_refs"]:
        _require_real_ref(f"aggregate_ledger_refs.{field}", section.get(field), rejected)
    _validate_section_digests("aggregate_ledger_refs", section, rejected=rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    _validate_commit_binding(
        "aggregate_ledger_refs",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["strict_bhs_run_linkage"]:
        _require_real_ref(f"strict_bhs_run_linkage.{field}", section.get(field), rejected)
    _validate_section_digests("strict_bhs_run_linkage", section, rejected=rejected)
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_linkage.strict_mode must be true")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    if section.get("exit_code") != 1:
        rejected.append(
            "strict_bhs_run_linkage.exit_code must be 1 while claimable_100 is false"
        )
    evidence_refs = section.get("evidence_artifact_refs")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
    elif any(not str(ref).strip() for ref in evidence_refs):
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must not contain blanks"
        )
    _validate_commit_binding(
        "strict_bhs_run_linkage",
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["pr_check_refs"]:
        _require_real_ref(f"pr_check_refs.{field}", section.get(field), rejected)
    _validate_section_digests("pr_check_refs", section, rejected=rejected)


def _validate_source_tier_retention_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["source_tier_retention_refs"]:
        _require_real_ref(
            f"source_tier_retention_refs.{field}",
            section.get(field),
            rejected,
        )
    _validate_section_digests(
        "source_tier_retention_refs",
        section,
        rejected=rejected,
    )


def _validate_blocker_closure(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        return

    for field in REF_FIELDS_BY_SECTION["blocker_closure_refs"]:
        _require_real_ref(f"blocker_closure_refs.{field}", section.get(field), rejected)
    _validate_section_digests("blocker_closure_refs", section, rejected=rejected)
    unresolved = section.get("unresolved_blockers")
    if not isinstance(unresolved, list):
        rejected.append("blocker_closure_refs.unresolved_blockers must be a list")
    elif unresolved:
        rejected.append("blocker_closure_refs.unresolved_blockers must be empty")
    if section.get("all_phase25_smoke_blockers_closed") is not True:
        rejected.append(
            "blocker_closure_refs.all_phase25_smoke_blockers_closed must be true"
        )


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    if section.get("claimable_100") is not False:
        rejected.append("claimability_guardrails.claimable_100 must be false")
    if section.get("claimable_bhs_100") is not False:
        rejected.append("claimability_guardrails.claimable_bhs_100 must be false")
    for field in (
        "production_or_live_bhs_claimed",
        "phase25_bhs_100_claimed",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "real_non_mock_live_smoke_reviewed",
        "official_score_authority_attached",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_commit_binding(
    prefix: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = str(section.get("current_commit_sha", "")).strip()
    commit_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.current_commit_sha must be a full commit SHA")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current HEAD")
    if not _is_commit_range(commit_range):
        rejected.append(f"{prefix}.reviewed_commit_range must be <base_sha>..<head_sha>")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if commit_sha and _range_head(commit_range) and _range_head(commit_range) != commit_sha:
        rejected.append(f"{prefix}.reviewed_commit_range head must match current_commit_sha")


def _validate_section_digests(
    prefix: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256") or field == "normalized_response_sha256":
            if not _is_sha256_ref(str(value)):
                rejected.append(f"{prefix}.{field} must be SHA-256")


def _section(
    payload: Mapping[str, Any],
    section_name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    value = payload.get(section_name)
    if value is None:
        missing.append(section_name)
        return None
    if not isinstance(value, Mapping):
        rejected.append(f"{section_name} must be a JSON object")
        return None
    return value


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}")


def _require_nonblank(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must be non-empty")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must reference a real current artifact")
        return
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template")
    if _is_mock_dev_localhost_ref(text):
        rejected.append(f"{path} must not reference mock/dev/localhost-only proof")
    if _looks_cpu_only(text):
        rejected.append(f"{path} must not reference CPU-only proof")


def _validate_timestamp(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        datetime.fromisoformat(normalized)
    except ValueError:
        rejected.append(f"{path} must be an ISO-8601 timestamp")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packets")


def _reject_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_template_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_template_ref(value):
        rejected.append(f"{path} must not reference template evidence")


def _reject_mock_dev_localhost_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if key_text.endswith("_ref") or key_text.endswith("_refs"):
                _reject_mock_dev_localhost_refs(
                    nested,
                    rejected=rejected,
                    path=nested_path,
                )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_mock_dev_localhost_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_mock_dev_localhost_ref(value):
        rejected.append(f"{path} must not reference mock/dev/localhost-only proof")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = key_text.casefold().replace("-", "_")
            if normalized in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if normalized in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if normalized in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim passed, approved, score100, or claimable"
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(
            marker in lowered
            for marker in (
                "100/100",
                "approved score100",
                "bhs100",
                "claimable bhs 100",
                "claimable_100: true",
                "claimable_100=true",
                "claimable_bhs_100: true",
                "claimable_bhs_100=true",
                "official_bhs_score: 100",
                "score100",
            )
        ):
            rejected.append(f"{path} must not contain fake score100 or claimable wording")


def _reject_secret_like_fields_and_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = key_text.casefold().replace("-", "_")
            if normalized not in SECRET_SAFE_KEYS and (
                normalized in FORBIDDEN_SECRET_KEYS
                or any(token in normalized for token in SECRET_KEY_TOKENS)
            ):
                rejected.append(f"{nested_path} must not contain secret-like keys")
            _reject_secret_like_fields_and_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_fields_and_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        if any(marker in value for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    acceptance_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    reviewer = _mapping(payload.get("reviewer_identity_authority_refs"))
    runtime = _mapping(payload.get("runtime_endpoint_model_identity_refs"))
    smoke = _mapping(payload.get("local_gpu_runtime_smoke_refs"))
    bhs_run = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    return NonMockLiveSmokeAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=(
            TEMPLATE_ARTIFACT_TYPE
        ),
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        packet_schema_version=(
            PACKET_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=acceptance_refs_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        model_id=str(runtime.get("model_id", "")),
        runtime_endpoint_ref=str(runtime.get("endpoint_ref", "")),
        local_gpu_smoke_ref=str(smoke.get("smoke_artifact_ref", "")),
        strict_bhs_run_manifest_ref=str(bhs_run.get("manifest_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_claims_live_smoke_success=False,
        helper_verifies_artifact_existence=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        blockers=[*missing, *rejected],
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "replace-me", "tbd", "todo")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    return (
        "docs/evidence-templates/" in lowered
        or ".template." in lowered
        or "/evidence-templates/" in lowered
        or "/templates/" in lowered
        or lowered.startswith("template://")
        or lowered == TEMPLATE_EVIDENCE_STATUS
    )


def _is_mock_dev_localhost_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    parsed = urlparse(lowered)
    if _is_local_host(parsed.hostname or ""):
        return True
    if lowered.startswith(("file://", "./", "../", "~/", "out/", "tmp/", "tests/")):
        return True
    if len(lowered) > 2 and lowered[1:3] == ":/":
        return True
    segments = [segment for segment in lowered.split("/") if segment]
    if any(
        segment in {"dev", "fixture", "fixtures", "localhost", "mock", "mocks", "tmp"}
        for segment in segments
    ):
        return True
    return any(
        segment.startswith(("mock-", "mock_", "fixture-", "fixture_"))
        for segment in segments
    )


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _looks_cpu_only(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/")
    segments = [segment for segment in lowered.split("/") if segment]
    return any(segment in {"cpu", "cpu-only", "cpu_only"} for segment in segments)


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    if stripped == "0" * 64:
        return False
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_commit_range(value: str) -> bool:
    text = value.strip()
    if ".." not in text:
        return False
    base, head = text.split("..", maxsplit=1)
    return _is_full_sha(base) and _is_full_sha(head)


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "official_bhs_100_claimed",
        "official_score_authority_attached",
        "phase25_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "real_non_mock_live_smoke_reviewed",
        "score100",
        "score_100",
        "template_is_evidence",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase25_score",
        "score100",
        "score_100",
    }


def _status_claim_keys() -> set[str]:
    return {"binding_status", "claim_status", "evidence_status", "review_status", "status"}
