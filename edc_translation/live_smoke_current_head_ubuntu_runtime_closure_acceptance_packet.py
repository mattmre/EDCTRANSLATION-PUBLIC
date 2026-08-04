"""PHASE-25 current-HEAD Ubuntu runtime closure packet validation.

This module adds a disjoint PHASE-25 fail-closed lane for local non-mock
live-smoke closure at the current HEAD. It validates packet shape only: it does
not connect to Ubuntu, run GPU smoke tests, dereference refs, authenticate
reviewers, update ledgers, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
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
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase25.live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase25.live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
CURRENT_PHASE25_SCORE_CONTEXT = 82
LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "live-smoke-current-head-ubuntu-runtime-closure-acceptance-packet.template.json"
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
    "reviewed_runtime_smoke_artifact",
    "ubuntu_live_runtime_proof",
    "runtime_model_identity",
    "command_transcript_digest_refs",
    "strict_bhs_run_linkage",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_authority_refs",
    "freshness_policy",
    "redaction_secret_scan_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "current_commit_ref",
    "reviewed_range_ref",
    "binding_status",
)
REQUIRED_RUNTIME_SMOKE_FIELDS = (
    "status",
    "runtime_kind",
    "provider_id",
    "runtime_artifact_ref",
    "runtime_artifact_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_response_sha256",
    "model_id",
    "exit_code",
    "live_request_executed",
    "non_mock_runtime",
    "mock_runtime",
    "gpu_execution_observed",
    "cpu_only",
    "reviewed_artifact_captured",
    "request_response_artifacts_reviewed",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
)
REQUIRED_UBUNTU_FIELDS = (
    "status",
    "ubuntu_host_ref",
    "ubuntu_host_sha256",
    "os_release_ref",
    "os_release_sha256",
    "os_id",
    "kernel_ref",
    "kernel_sha256",
    "nvidia_smi_ref",
    "nvidia_smi_sha256",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "runtime_probe_ref",
    "runtime_probe_sha256",
    "connectivity_check_ref",
    "connectivity_check_sha256",
    "passwordless_ssh_proof_ref",
    "passwordless_ssh_proof_sha256",
    "live_ubuntu_host",
    "ubuntu_os",
    "passwordless_ssh_available",
    "live_capture_performed",
    "gpu_runtime_visible",
    "cpu_only",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
)
REQUIRED_RUNTIME_MODEL_FIELDS = (
    "status",
    "provider_id",
    "runtime_kind",
    "endpoint_identity_ref",
    "endpoint_identity_sha256",
    "runtime_version_ref",
    "runtime_version_sha256",
    "runtime_config_ref",
    "runtime_config_sha256",
    "model_id",
    "model_identity_ref",
    "model_identity_sha256",
    "model_provenance_ref",
    "model_provenance_sha256",
    "model_digest_ref",
    "model_digest_sha256",
    "model_license_ref",
    "model_license_sha256",
    "approved_runtime",
    "approved_model",
    "gpu_runtime",
    "mock_runtime",
    "fixture_model",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
)
REQUIRED_COMMAND_FIELDS = (
    "status",
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "runtime_probe_command_ref",
    "runtime_probe_command_sha256",
    "runtime_probe_transcript_ref",
    "runtime_probe_transcript_sha256",
    "digest_manifest_ref",
    "digest_manifest_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
    "command_digest_matches_artifacts",
    "transcripts_redacted",
    "non_placeholder_transcripts",
)
REQUIRED_STRICT_BHS_FIELDS = (
    "status",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
    "includes_runtime_smoke_artifact",
    "includes_ubuntu_live_proof",
    "includes_transcript_digest_refs",
    "exit_code",
    "phase25_score",
    "official_bhs_score",
    "claimable_100",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "refs_bind_current_commit",
    "current_head_sha",
    "reviewed_commit_range",
    "reviewed_at",
    "phase25_score_context",
    "aggregate_claims_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "head_sha",
    "reviewed_commit_range",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "focused_pytest_ref",
    "focused_pytest_sha256",
    "ruff_check_ref",
    "ruff_check_sha256",
    "py_compile_ref",
    "py_compile_sha256",
    "json_validation_ref",
    "json_validation_sha256",
    "bhk_gate_check_ref",
    "bhk_gate_check_sha256",
    "checks_bind_current_commit",
    "required_checks_passed",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_scope",
    "authority_current_as_of",
    "reviewed_at",
    "current_head_sha",
    "reviewed_commit_range",
    "implementer_id",
    "review_status",
    "independent",
    "no_self_review",
    "reviewer_accepts_shape_only",
)
REQUIRED_FRESHNESS_FIELDS = (
    "generated_at",
    "max_artifact_age_hours",
    "max_review_age_hours",
    "oldest_runtime_observed_at",
    "newest_runtime_observed_at",
    "current_head_checked_at",
    "stale_after",
    "all_runtime_refs_within_window",
    "all_review_refs_within_window",
    "no_stale_data",
)
REQUIRED_REDACTION_FIELDS = (
    "status",
    "secret_scan_ref",
    "secret_scan_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
    "reviewed_redaction",
    "contains_secret_values",
    "credential_values_recorded",
    "no_secret_like_values",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "phase25_score_context",
    "claimable_100",
    "claimable_bhs_100",
    "phase25_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "helper_claims_live_smoke_success",
    "helper_verifies_artifact_existence",
    "helper_authenticates_reviewers",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_evidence",
    "official_score_authority_attached",
    "real_non_mock_live_smoke_accepted_by_official_bhs",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "reviewed_runtime_smoke_artifact": REQUIRED_RUNTIME_SMOKE_FIELDS,
    "ubuntu_live_runtime_proof": REQUIRED_UBUNTU_FIELDS,
    "runtime_model_identity": REQUIRED_RUNTIME_MODEL_FIELDS,
    "command_transcript_digest_refs": REQUIRED_COMMAND_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_STRICT_BHS_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_authority_refs": REQUIRED_REVIEWER_FIELDS,
    "freshness_policy": REQUIRED_FRESHNESS_FIELDS,
    "redaction_secret_scan_refs": REQUIRED_REDACTION_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

HEAD_RANGE_FIELDS_BY_SECTION = {
    "review_subject": ("current_head_sha", "reviewed_commit_range"),
    "reviewed_runtime_smoke_artifact": ("current_head_sha", "reviewed_commit_range"),
    "ubuntu_live_runtime_proof": ("current_head_sha", "reviewed_commit_range"),
    "runtime_model_identity": ("current_head_sha", "reviewed_commit_range"),
    "command_transcript_digest_refs": ("current_head_sha", "reviewed_commit_range"),
    "strict_bhs_run_linkage": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "reviewer_authority_refs": ("current_head_sha", "reviewed_commit_range"),
    "redaction_secret_scan_refs": ("current_head_sha", "reviewed_commit_range"),
}

TIMESTAMP_FIELDS_BY_SECTION = {
    "review_subject": ("generated_at",),
    "reviewed_runtime_smoke_artifact": ("captured_at",),
    "ubuntu_live_runtime_proof": ("captured_at",),
    "runtime_model_identity": ("captured_at",),
    "command_transcript_digest_refs": ("captured_at",),
    "aggregate_ledger_refs": ("reviewed_at",),
    "reviewer_authority_refs": ("authority_current_as_of", "reviewed_at"),
    "freshness_policy": (
        "generated_at",
        "oldest_runtime_observed_at",
        "newest_runtime_observed_at",
        "current_head_checked_at",
        "stale_after",
    ),
    "redaction_secret_scan_refs": ("captured_at",),
}

TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {
        "external_review_pending",
        "real_ref_supplied",
        "review_refs_supplied_shape_only",
        "shape_only_reviewed_with_blockers",
        "shape_ready_for_external_review",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "complete",
        "healthy",
        "ok",
        "passed",
        "production_validated",
        "ready",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score100",
        "score_100",
        "success",
        "validated",
    }
)
MOCK_TOKENS = frozenset({"fake", "fixture", "mock", "sample", "stub"})
STALE_STATUS_VALUES = frozenset({"expired", "outdated", "stale", "stale_data"})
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
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "credential_values_recorded",
        "no_secret_like_values",
        "passwordless_ssh_available",
        "passwordless_ssh_proof_ref",
        "passwordless_ssh_proof_sha256",
        "redaction_secret_scan_refs",
        "secret_scan_ref",
        "secret_scan_sha256",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "bearer ",
    "client_secret=",
    "ghp_",
    "password=",
    "sk-",
    "token=",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "replace-me", "tbd", "todo")
CLAIM_TEXT_MARKERS = (
    "100/100",
    "bhs 100 achieved",
    "claimable bhs 100",
    "claimable_100=true",
    "official bhs 100",
    "official_bhs_score=100",
    "production complete",
    "production validated",
    "score100",
    "score_100",
)
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")

BHS_100_BLOCKERS = (
    "PHASE-25 current-HEAD Ubuntu runtime closure validation is local "
    "shape-only and cannot raise official BHS.",
    "A reviewed artifact captured from an actual non-mock local GPU/runtime "
    "smoke must be accepted by the official review path.",
    "Ubuntu/live runtime proof, including reachable Ubuntu host, GPU runtime "
    "visibility, and SSH/access proof, must be externally accepted.",
    "Non-placeholder command transcripts, request/response artifacts, and "
    "SHA-256 digests must be reviewed for the same current HEAD/range.",
    "Reviewer identity, authority, independence, separation, and no-self-review "
    "refs must be externally authenticated.",
    "Strict bhs-run manifest/result/command refs, aggregate breakdown, BHS "
    "ledger refs, and PR/check refs must bind to the same current HEAD/range.",
    "Freshness, placeholder rejection, stale data rejection, secret-scan "
    "redaction, and overclaim rejection remain local guardrails only.",
)
REMAINING_BLOCKER_ACKS = (
    ("runtime smoke", "reviewed non-mock local GPU/runtime smoke"),
    ("transcript", "non-placeholder transcripts/digests"),
    ("digest", "non-placeholder transcripts/digests"),
    ("reviewer authority", "reviewer authority"),
    ("strict bhs-run", "strict bhs-run linkage"),
    ("aggregate", "aggregate refs"),
    ("ledger", "ledger refs"),
    ("pr/check", "PR/check refs"),
    ("ubuntu", "Ubuntu/live proof"),
    ("current head", "current HEAD/range binding"),
    ("stale", "stale data rejection"),
    ("placeholder", "placeholder rejection"),
    ("secret", "secret-like value rejection"),
    ("official bhs", "official BHS nonclaiming boundary"),
)

__all__ = [
    "CURRENT_PHASE25_SCORE_CONTEXT",
    "PACKET_ARTIFACT_TYPE",
    "PACKET_EVIDENCE_STATUS",
    "PACKET_SCHEMA_VERSION",
    "PHASE_ID",
    "TEMPLATE_ARTIFACT_TYPE",
    "TEMPLATE_EVIDENCE_STATUS",
    "TEMPLATE_SCHEMA_VERSION",
    "live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract",
    "live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary",
    "live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template",
    "load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet",
    "load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template",
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_blockers",
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract",
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary",
    "phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template",
    "validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet",
    "validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template",
    "validate_phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet",
]


@dataclass(frozen=True)
class LiveSmokeCurrentHeadUbuntuRuntimeClosureAcceptancePacketResult:
    """Structured fail-closed result for PHASE-25 current-HEAD closure."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_ubuntu_runtime_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    runtime_smoke_artifact_ref: str
    ubuntu_live_proof_ref: str
    command_digest_manifest_ref: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    phase25_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    helper_authenticates_reviewers: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-25 current-HEAD Ubuntu runtime closure contract."""

    return {
        "phase": PHASE_ID,
        "scope": "live_smoke_current_head_ubuntu_runtime_closure_shape_validation",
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
        "requires_reviewed_actual_non_mock_runtime_smoke_artifact": True,
        "requires_non_placeholder_transcripts_and_digests": True,
        "requires_reviewer_authority": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_ubuntu_live_runtime_proof": True,
        "requires_current_head_and_range": True,
        "requires_fresh_runtime_and_review_refs": True,
        "rejects_templates_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_stale_data": True,
        "rejects_mock_runtime_or_cpu_fallback": True,
        "rejects_secret_like_values": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "runs_ubuntu_probe": False,
        "runs_runtime_smoke": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "phase25_score_context": CURRENT_PHASE25_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_blockers()
        ),
    }


def live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return (
        phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_contract()
    )


def phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until real reviewed PHASE-25 evidence exists."""

    return list(BHS_100_BLOCKERS)


def live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return the checked-in non-evidence PHASE-25 closure template."""

    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Alias for phase-prefixed callers."""

    return live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template()


def load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template(
        payload
    )


def validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-25 non-evidence template shape."""

    return _validate(payload, mode="template")


def load_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-25 current-HEAD closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-25 current-HEAD Ubuntu runtime packet."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Compatibility alias for phase-prefixed callers."""

    return validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a supplied packet."""

    result = validate_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "current_head_ubuntu_runtime_closure_refs_complete": result[
            "current_head_ubuntu_runtime_closure_refs_complete"
        ],
        "current_head_sha": result["current_head_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "runtime_smoke_artifact_ref": result["runtime_smoke_artifact_ref"],
        "ubuntu_live_proof_ref": result["ubuntu_live_proof_ref"],
        "strict_bhs_run_manifest_ref": result["strict_bhs_run_manifest_ref"],
        "aggregate_breakdown_ref": result["aggregate_breakdown_ref"],
        "bhs_ledger_ref": result["bhs_ledger_ref"],
        "pr_ref": result["pr_ref"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "phase25_score_context": CURRENT_PHASE25_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Alias for non-phase-prefixed callers."""

    return phase25_live_smoke_current_head_ubuntu_runtime_closure_acceptance_packet_summary(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase25_live_smoke_current_head_ubuntu_runtime_closure_{mode}",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-25 current-HEAD Ubuntu runtime closure packet must be an object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)
        _validate_status(section, section_name, mode=mode, rejected=rejected)

    if mode == "packet":
        _validate_current_head_bindings(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_refs_and_digests(payload, rejected=rejected)
        _validate_artifact_digest_distinctness(payload, rejected=rejected)
        _validate_timestamps(sections, rejected=rejected)
        _validate_runtime_smoke(
            sections.get("reviewed_runtime_smoke_artifact", {}),
            rejected=rejected,
        )
        _validate_ubuntu_live_proof(
            sections.get("ubuntu_live_runtime_proof", {}),
            rejected=rejected,
        )
        _validate_runtime_model(
            sections.get("runtime_model_identity", {}),
            rejected=rejected,
        )
        _validate_command_transcripts(
            sections.get("command_transcript_digest_refs", {}),
            rejected=rejected,
        )
        _validate_strict_bhs_run(
            sections.get("strict_bhs_run_linkage", {}),
            runtime_smoke_ref=_text(
                _mapping(sections.get("reviewed_runtime_smoke_artifact")).get(
                    "runtime_artifact_ref"
                )
            ),
            ubuntu_live_ref=_text(
                _mapping(sections.get("ubuntu_live_runtime_proof")).get(
                    "runtime_probe_ref"
                )
            ),
            transcript_digest_ref=_text(
                _mapping(sections.get("command_transcript_digest_refs")).get(
                    "digest_manifest_ref"
                )
            ),
            rejected=rejected,
        )
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            rejected=rejected,
        )
        _validate_pr_check_refs(
            sections.get("pr_check_refs", {}),
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
        _validate_reviewer(
            sections.get("reviewer_authority_refs", {}),
            implementer_id=implementer_id,
            rejected=rejected,
        )
        _validate_freshness_policy(sections, rejected=rejected)
        _validate_redaction_scan(
            sections.get("redaction_secret_scan_refs", {}),
            rejected=rejected,
        )
        _validate_claimability_guardrails(
            sections.get("claimability_guardrails", {}),
            rejected=rejected,
        )
        _reject_placeholders(payload, rejected=rejected)
        _reject_stale_status_values(payload, rejected=rejected)

    _validate_remaining_blockers(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_metadata(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase25_live_smoke_current_head_ubuntu_runtime_closure_{mode}",
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        refs_complete=mode == "packet" and valid,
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
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "packet", missing=missing)
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "packet":
        if payload.get("template_only") is True:
            rejected.append(
                "PHASE-25 current-HEAD Ubuntu runtime closure template must not be used as evidence"
            )
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("template_only") is not False:
            rejected.append("template_only must be false for supplied packets")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    else:
        rejected.append("validation mode must be template or packet")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") not in (True, False):
        rejected.append("template_only must be a boolean")

    blockers = payload.get("remaining_blockers")
    if not _string_list(blockers):
        rejected.append("remaining_blockers must list blockers before PHASE-25 closure")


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


def _validate_status(
    section: Mapping[str, Any],
    section_name: str,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if "status" not in section:
        return
    status = _text(section.get("status")).strip()
    if mode == "template":
        if status not in TEMPLATE_STATUSES:
            rejected.append(f"{section_name}.status must be a template status")
        return
    if mode == "packet" and status not in PACKET_STATUSES:
        rejected.append(f"{section_name}.status must be a nonclaiming packet status")


def _validate_current_head_bindings(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    for section_name, (head_field, range_field) in HEAD_RANGE_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        head = _text(section.get(head_field)).strip()
        reviewed_range = _text(section.get(range_field)).strip()
        if not _is_git_sha(head):
            rejected.append(f"{section_name}.{head_field} must be a 40-char SHA")
        if current_commit_sha and head != current_commit_sha:
            rejected.append(f"{section_name}.{head_field} does not match current HEAD")
        if ".." not in reviewed_range:
            rejected.append(f"{section_name}.{range_field} must be a commit range")
        elif _range_head(reviewed_range) != head:
            rejected.append(f"{section_name}.{range_field} must end at current HEAD")
        if current_commit_range and reviewed_range != current_commit_range:
            rejected.append(
                f"{section_name}.{range_field} does not match reviewed range"
            )


def _validate_refs_and_digests(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        field = path.rsplit(".", maxsplit=1)[-1]
        if field.endswith("_sha256") or field == "normalized_response_sha256":
            if not _is_sha256(value):
                rejected.append(f"{path} must be SHA-256")
        if field.endswith("_ref"):
            if not isinstance(value, str) or not value.strip():
                rejected.append(f"{path} must be a non-empty ref")
                continue
            reason = _disallowed_ref_reason(value)
            if reason:
                rejected.append(f"{path} {reason}")
            elif not _has_ref_scheme(value):
                rejected.append(f"{path} must use an accepted evidence ref scheme")


def _validate_artifact_digest_distinctness(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    """Cross-check that distinct artifact refs carry distinct content digests.

    Each ``<artifact>_ref`` is paired with its sibling ``<artifact>_sha256`` in
    the same section. Two distinct artifact refs cannot share the same content
    hash, and a single artifact ref cannot carry two conflicting hashes. This is
    a purely structural local cross-check on the supplied packet; it does not
    dereference, fetch, or recompute any digest, so it adds no external-evidence
    authority.
    """

    refs_by_digest: dict[str, set[str]] = {}
    digests_by_ref: dict[str, set[str]] = {}
    for section in payload.values():
        if not isinstance(section, Mapping):
            continue
        for field, value in section.items():
            if not isinstance(field, str) or not field.endswith("_ref"):
                continue
            if not isinstance(value, str) or not value.strip():
                continue
            digest = section.get(f"{field[:-len('_ref')]}_sha256")
            if not _is_sha256(digest):
                continue
            ref = value.strip()
            normalized_digest = str(digest).strip().casefold()
            refs_by_digest.setdefault(normalized_digest, set()).add(ref)
            digests_by_ref.setdefault(ref, set()).add(normalized_digest)

    for digest, refs in sorted(refs_by_digest.items()):
        if len(refs) > 1:
            joined = ", ".join(sorted(refs))
            rejected.append(
                "distinct artifact refs must not share a content digest: "
                f"{joined} reuse the same sha256"
            )
    for ref, digests in sorted(digests_by_ref.items()):
        if len(digests) > 1:
            rejected.append(
                f"artifact ref {ref} must not carry conflicting content digests"
            )


def _validate_timestamps(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, fields in TIMESTAMP_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        for field in fields:
            value = _text(section.get(field)).strip()
            if not value:
                rejected.append(f"{section_name}.{field} must be populated")
                continue
            if _parse_iso(value) is None:
                rejected.append(f"{section_name}.{field} must be ISO-8601")


def _validate_runtime_smoke(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(
            f"reviewed_runtime_smoke_artifact.runtime_kind must be {LOCAL_RUNTIME_KIND}"
        )
    if section.get("provider_id") != LOCAL_PROVIDER_ID:
        rejected.append(
            f"reviewed_runtime_smoke_artifact.provider_id must be {LOCAL_PROVIDER_ID}"
        )
    if _contains_mock_token(_text(section.get("provider_id"))):
        rejected.append(
            "reviewed_runtime_smoke_artifact.provider_id must not be mock/fake"
        )
    if _contains_mock_token(_text(section.get("model_id"))):
        rejected.append(
            "reviewed_runtime_smoke_artifact.model_id must not be mock/fake/fixture"
        )
    if section.get("exit_code") != 0:
        rejected.append("reviewed_runtime_smoke_artifact.exit_code must be 0")
    _require_true(
        section,
        "live_request_executed",
        "reviewed_runtime_smoke_artifact",
        rejected,
    )
    _require_true(section, "non_mock_runtime", "reviewed_runtime_smoke_artifact", rejected)
    _require_false(section, "mock_runtime", "reviewed_runtime_smoke_artifact", rejected)
    _require_true(
        section,
        "gpu_execution_observed",
        "reviewed_runtime_smoke_artifact",
        rejected,
    )
    _require_false(section, "cpu_only", "reviewed_runtime_smoke_artifact", rejected)
    _require_true(
        section,
        "reviewed_artifact_captured",
        "reviewed_runtime_smoke_artifact",
        rejected,
    )
    _require_true(
        section,
        "request_response_artifacts_reviewed",
        "reviewed_runtime_smoke_artifact",
        rejected,
    )


def _validate_ubuntu_live_proof(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if _text(section.get("os_id")).casefold() != "ubuntu":
        rejected.append("ubuntu_live_runtime_proof.os_id must be ubuntu")
    _require_true(section, "live_ubuntu_host", "ubuntu_live_runtime_proof", rejected)
    _require_true(section, "ubuntu_os", "ubuntu_live_runtime_proof", rejected)
    _require_true(
        section,
        "passwordless_ssh_available",
        "ubuntu_live_runtime_proof",
        rejected,
    )
    _require_true(
        section,
        "live_capture_performed",
        "ubuntu_live_runtime_proof",
        rejected,
    )
    _require_true(section, "gpu_runtime_visible", "ubuntu_live_runtime_proof", rejected)
    _require_false(section, "cpu_only", "ubuntu_live_runtime_proof", rejected)


def _validate_runtime_model(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("provider_id") != LOCAL_PROVIDER_ID:
        rejected.append(f"runtime_model_identity.provider_id must be {LOCAL_PROVIDER_ID}")
    if section.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(
            f"runtime_model_identity.runtime_kind must be {LOCAL_RUNTIME_KIND}"
        )
    model_id = _text(section.get("model_id")).strip()
    if not model_id:
        rejected.append("runtime_model_identity.model_id must identify a model")
    if _contains_mock_token(model_id):
        rejected.append("runtime_model_identity.model_id must not be mock/fake/fixture")
    _require_true(section, "approved_runtime", "runtime_model_identity", rejected)
    _require_true(section, "approved_model", "runtime_model_identity", rejected)
    _require_true(section, "gpu_runtime", "runtime_model_identity", rejected)
    _require_false(section, "mock_runtime", "runtime_model_identity", rejected)
    _require_false(section, "fixture_model", "runtime_model_identity", rejected)


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "command_digest_matches_artifacts",
        "command_transcript_digest_refs",
        rejected,
    )
    _require_true(section, "transcripts_redacted", "command_transcript_digest_refs", rejected)
    _require_true(
        section,
        "non_placeholder_transcripts",
        "command_transcript_digest_refs",
        rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    runtime_smoke_ref: str,
    ubuntu_live_ref: str,
    transcript_digest_ref: str,
    rejected: list[str],
) -> None:
    _require_true(section, "strict_mode", "strict_bhs_run_linkage", rejected)
    _require_true(
        section,
        "includes_runtime_smoke_artifact",
        "strict_bhs_run_linkage",
        rejected,
    )
    _require_true(
        section,
        "includes_ubuntu_live_proof",
        "strict_bhs_run_linkage",
        rejected,
    )
    _require_true(
        section,
        "includes_transcript_digest_refs",
        "strict_bhs_run_linkage",
        rejected,
    )
    if section.get("exit_code") != 1:
        rejected.append("strict_bhs_run_linkage.exit_code must remain blocked at 1")
    if section.get("phase25_score") != CURRENT_PHASE25_SCORE_CONTEXT:
        rejected.append(
            "strict_bhs_run_linkage.phase25_score must match current PHASE-25 score context"
        )
    if section.get("official_bhs_score") != 0:
        rejected.append("strict_bhs_run_linkage.official_bhs_score must be 0")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
        return
    if not all(isinstance(item, str) and item.strip() for item in refs):
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must contain refs")
        return
    if runtime_smoke_ref and runtime_smoke_ref not in refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include the runtime smoke artifact ref"
        )
    if ubuntu_live_ref and ubuntu_live_ref not in refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include the Ubuntu live runtime proof ref"
        )
    if transcript_digest_ref and transcript_digest_ref not in refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include the transcript digest manifest ref"
        )


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)
    _require_false(
        section,
        "aggregate_claims_claimable_100",
        "aggregate_ledger_refs",
        rejected,
    )
    if section.get("phase25_score_context") != CURRENT_PHASE25_SCORE_CONTEXT:
        rejected.append(
            "aggregate_ledger_refs.phase25_score_context must match current PHASE-25 score context"
        )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    pr_ref = _text(section.get("pr_ref")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")
    if current_commit_sha and section.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha does not match current HEAD")
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)
    _require_true(section, "required_checks_passed", "pr_check_refs", rejected)


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    if section.get("review_status") not in PACKET_STATUSES:
        rejected.append(
            "reviewer_authority_refs.review_status must be a nonclaiming packet status"
        )
    _require_true(section, "independent", "reviewer_authority_refs", rejected)
    _require_true(section, "no_self_review", "reviewer_authority_refs", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "reviewer_authority_refs",
        rejected,
    )
    reviewer_id = _text(section.get("reviewer_id")).strip()
    packet_implementer_id = _text(section.get("implementer_id")).strip()
    if reviewer_id and packet_implementer_id and reviewer_id == packet_implementer_id:
        rejected.append("reviewer_authority_refs.reviewer_id must differ from implementer_id")
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_authority_refs.reviewer_id must not match current worker")
    if "PHASE-25" not in _text(section.get("authority_scope")):
        rejected.append("reviewer_authority_refs.authority_scope must mention PHASE-25")


def _validate_freshness_policy(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    subject = sections.get("review_subject", {})
    policy = sections.get("freshness_policy", {})
    anchor = _parse_iso(_text(subject.get("generated_at"))) or _parse_iso(
        _text(policy.get("generated_at"))
    )
    if anchor is None:
        return

    artifact_hours = policy.get("max_artifact_age_hours")
    review_hours = policy.get("max_review_age_hours")
    if not isinstance(artifact_hours, int) or isinstance(artifact_hours, bool):
        rejected.append("freshness_policy.max_artifact_age_hours must be an integer")
        artifact_hours = 0
    elif not 1 <= artifact_hours <= 24:
        rejected.append("freshness_policy.max_artifact_age_hours must be between 1 and 24")
    if not isinstance(review_hours, int) or isinstance(review_hours, bool):
        rejected.append("freshness_policy.max_review_age_hours must be an integer")
        review_hours = 0
    elif not 1 <= review_hours <= 168:
        rejected.append("freshness_policy.max_review_age_hours must be between 1 and 168")
    _require_true(
        policy,
        "all_runtime_refs_within_window",
        "freshness_policy",
        rejected,
    )
    _require_true(policy, "all_review_refs_within_window", "freshness_policy", rejected)
    _require_true(policy, "no_stale_data", "freshness_policy", rejected)

    stale_after = _parse_iso(_text(policy.get("stale_after")))
    if stale_after is not None and stale_after <= anchor:
        rejected.append("freshness_policy.stale_after must be after generated_at")

    oldest = _parse_iso(_text(policy.get("oldest_runtime_observed_at")))
    newest = _parse_iso(_text(policy.get("newest_runtime_observed_at")))
    if oldest is not None and newest is not None and newest < oldest:
        rejected.append(
            "freshness_policy.newest_runtime_observed_at must be >= oldest_runtime_observed_at"
        )
    if artifact_hours:
        _reject_if_older_than(
            oldest,
            anchor,
            hours=artifact_hours,
            path="freshness_policy.oldest_runtime_observed_at",
            rejected=rejected,
        )

    runtime_paths = (
        ("reviewed_runtime_smoke_artifact", "captured_at"),
        ("ubuntu_live_runtime_proof", "captured_at"),
        ("runtime_model_identity", "captured_at"),
        ("command_transcript_digest_refs", "captured_at"),
        ("redaction_secret_scan_refs", "captured_at"),
    )
    review_paths = (
        ("aggregate_ledger_refs", "reviewed_at"),
        ("reviewer_authority_refs", "authority_current_as_of"),
        ("reviewer_authority_refs", "reviewed_at"),
        ("freshness_policy", "current_head_checked_at"),
    )
    if artifact_hours:
        for section_name, field in runtime_paths:
            observed = _parse_iso(_text(sections.get(section_name, {}).get(field)))
            _reject_if_older_than(
                observed,
                anchor,
                hours=artifact_hours,
                path=f"{section_name}.{field}",
                rejected=rejected,
            )
    if review_hours:
        for section_name, field in review_paths:
            observed = _parse_iso(_text(sections.get(section_name, {}).get(field)))
            _reject_if_older_than(
                observed,
                anchor,
                hours=review_hours,
                path=f"{section_name}.{field}",
                rejected=rejected,
            )


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "reviewed_redaction", "redaction_secret_scan_refs", rejected)
    _require_false(
        section,
        "contains_secret_values",
        "redaction_secret_scan_refs",
        rejected,
    )
    _require_false(
        section,
        "credential_values_recorded",
        "redaction_secret_scan_refs",
        rejected,
    )
    _require_true(section, "no_secret_like_values", "redaction_secret_scan_refs", rejected)


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    if section.get("phase25_score_context") != CURRENT_PHASE25_SCORE_CONTEXT:
        rejected.append(
            "claimability_guardrails.phase25_score_context must match current PHASE-25 score context"
        )
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "phase25_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "helper_authenticates_reviewers",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "official_score_authority_attached",
        "real_non_mock_live_smoke_accepted_by_official_bhs",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_remaining_blockers(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    text = " ".join(_string_list(payload.get("remaining_blockers"))).casefold()
    for token, label in REMAINING_BLOCKER_ACKS:
        if token not in text:
            rejected.append(f"remaining_blockers must acknowledge {label}")


def _reject_placeholders(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if path.startswith("remaining_blockers["):
            continue
        if isinstance(value, str) and _is_placeholder(value):
            rejected.append(f"{path} must not be a placeholder in supplied packet")


def _reject_stale_status_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_stale_status_values(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_stale_status_values(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif _text(value).strip().casefold() in STALE_STATUS_VALUES:
        rejected.append(f"{path} must not mark data stale or expired")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and child is True:
                rejected.append(f"{child_path} must not be true")
            if lowered in _score_claim_keys() and child == 100:
                rejected.append(f"{child_path} must not be 100")
            if _is_status_key(lowered) and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim passed/approved status")
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            rejected.append(f"{path} contains fake BHS 100 or claimable wording")


def _reject_secret_like_metadata(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or any(token in lowered for token in FORBIDDEN_SECRET_KEYS)
            ):
                rejected.append(f"{child_path} must not contain secret-like keys")
            _reject_secret_like_metadata(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_metadata(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _require_true(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{section_name}.{field} must be true")


def _require_false(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not False:
        rejected.append(f"{section_name}.{field} must be false")


def _reject_if_older_than(
    observed: datetime | None,
    anchor: datetime,
    *,
    hours: int,
    path: str,
    rejected: list[str],
) -> None:
    if observed is None:
        return
    if observed > anchor + timedelta(minutes=5):
        rejected.append(f"{path} must not be after generated_at")
    if anchor - observed > timedelta(hours=hours):
        rejected.append(f"{path} is stale for the configured freshness window")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    if name not in payload:
        missing.append(name)
        return None
    section = payload[name]
    if not isinstance(section, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return section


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


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme in {
        "aggregate",
        "artifact",
        "branch",
        "checks",
        "evidence",
        "gh",
        "https",
        "ledger",
        "pr",
        "review",
    }:
        return True
    return value.startswith("docs/") or value.startswith("out/")


def _disallowed_ref_reason(value: str) -> str:
    lowered = value.strip().casefold()
    if not lowered:
        return ""
    if _is_placeholder(value):
        return "must not contain placeholders"
    if ".template." in lowered or "evidence-templates" in lowered:
        return "must not reference a template"
    if lowered.startswith("file://"):
        return "must not use local file refs"
    if any(marker in lowered for marker in ("localhost", "127.0.0.1", "::1")):
        return "must not use localhost-only refs"
    if _contains_mock_token(value):
        return "must not reference mock, fixture, sample, stub, or fake proof"
    return ""


def _contains_mock_token(value: str) -> bool:
    normalized = value.strip().casefold()
    normalized = normalized.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & MOCK_TOKENS)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _parse_iso(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _is_git_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA40_RE.fullmatch(value))




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewers",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "official_score_authority_attached",
        "phase25_bhs_100_claimed",
        "production_live_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "real_non_mock_live_smoke_accepted_by_official_bhs",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_bhs_score_claimed",
        "official_score",
        "phase25_score",
        "production_live_score",
    }


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_walk(child, child_path))
        return items
    if isinstance(value, list):
        for index, child in enumerate(value):
            items.extend(_walk(child, f"{prefix}[{index}]"))
        return items
    items.append((prefix, value))
    return items


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    subject = _mapping(payload.get("review_subject"))
    smoke = _mapping(payload.get("reviewed_runtime_smoke_artifact"))
    ubuntu = _mapping(payload.get("ubuntu_live_runtime_proof"))
    commands = _mapping(payload.get("command_transcript_digest_refs"))
    strict = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("reviewer_authority_refs"))
    return LiveSmokeCurrentHeadUbuntuRuntimeClosureAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_ubuntu_runtime_closure_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        runtime_smoke_artifact_ref=_text(smoke.get("runtime_artifact_ref")),
        ubuntu_live_proof_ref=_text(ubuntu.get("runtime_probe_ref")),
        command_digest_manifest_ref=_text(commands.get("digest_manifest_ref")),
        strict_bhs_run_manifest_ref=_text(strict.get("manifest_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(review.get("reviewer_id")),
        official_bhs_score=0,
        phase25_score_context=(CURRENT_PHASE25_SCORE_CONTEXT),
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        helper_authenticates_reviewers=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()
