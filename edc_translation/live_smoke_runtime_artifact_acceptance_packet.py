"""PHASE-25 live-smoke runtime artifact acceptance packet validation.

This module validates a local JSON shape for a non-mock PHASE-25 runtime
artifact packet. It is deliberately fail-closed: a valid packet only means the
refs are structurally ready for review. It does not dereference artifacts, run
GPU smoke tests, authenticate reviewers, or raise official BHS.
"""

from __future__ import annotations

import json
import re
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
    "phase25_live_smoke_runtime_artifact_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase25_live_smoke_runtime_artifact_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase25.live_smoke_runtime_artifact_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase25.live_smoke_runtime_artifact_acceptance_packet.v1"
)

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_runtime_artifact_shape_only"
LOCAL_PROVIDER_ID = "local_openai_compat"
ACCEPTED_RUNTIME_KINDS = frozenset(
    {"local_openai_compatible_gpu", "approved_ubuntu_gpu_runtime"}
)
ACCEPTED_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_runtime_artifact_shape_only",
        "reviewed_with_blockers",
    }
)
ACCEPTED_UBUNTU_PLACEHOLDER_STATUSES = frozenset(
    {
        "ubuntu_live_capture_pending",
        "placeholder_pending_live_capture",
        "reviewed_live_proof_pending",
    }
)
MOCK_PROVIDER_IDS = frozenset({"mock", "mock_openai", "mock_provider", "fake"})
MOCK_MODEL_IDS = frozenset(
    {"edc-local-smoke", "fixture-model", "mock-model", "demo-model"}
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
    "runtime_identity_refs",
    "live_smoke_runtime_artifact_refs",
    "command_transcript_digest_refs",
    "dataset_license_refs",
    "reviewer_authority_refs",
    "strict_bhs_run_linkage",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "ubuntu_live_proof_placeholders",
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
REQUIRED_RUNTIME_IDENTITY_FIELDS = (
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
    "approved_runtime",
    "mock_runtime",
    "gpu_runtime",
    "cpu_only",
)
REQUIRED_RUNTIME_ARTIFACT_FIELDS = (
    "runtime_artifact_ref",
    "runtime_artifact_sha256",
    "runtime_artifact_type",
    "artifact_captured_at",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "gpu_probe_ref",
    "gpu_probe_sha256",
    "driver_runtime_ref",
    "driver_runtime_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "request_response_binding_ref",
    "request_response_binding_sha256",
    "result_exit_code",
    "live_request_executed",
    "non_mock_runtime",
    "mock_provider",
    "demo_only",
    "placeholder_smoke",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "runtime_probe_command_ref",
    "runtime_probe_command_sha256",
    "runtime_probe_transcript_ref",
    "runtime_probe_transcript_sha256",
    "transcript_bundle_ref",
    "transcript_bundle_sha256",
    "captured_at",
    "exit_code",
    "command_digest_matches_artifact",
)
REQUIRED_DATASET_LICENSE_FIELDS = (
    "dataset_ref",
    "dataset_sha256",
    "dataset_card_ref",
    "dataset_card_sha256",
    "dataset_tier",
    "license_ref",
    "license_sha256",
    "license_review_ref",
    "license_review_sha256",
    "allowed_for_runtime_smoke",
    "contains_pii",
    "synthetic_or_public_fixture",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_current_as_of",
    "authority_scope",
    "reviewed_at",
    "review_status",
    "independent",
    "no_self_review",
    "implementer_id",
    "reviewer_accepts_shape_only",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "exit_code",
    "claimable_100",
    "current_commit_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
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
    "aggregate_claims_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "branch_ref",
    "pr_review_ref",
    "pr_review_sha256",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "bhk_gate_check_ref",
    "bhk_gate_check_sha256",
    "branch_policy_ref",
    "branch_policy_sha256",
    "checks_bind_current_commit",
    "current_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_UBUNTU_PLACEHOLDER_FIELDS = (
    "ubuntu_target_host",
    "connectivity_check_ref",
    "connectivity_check_sha256",
    "gpu_runtime_capture_ref",
    "gpu_runtime_capture_sha256",
    "live_capture_status",
    "live_capture_required_before_claimable_100",
    "accepted_as_live_proof",
    "placeholder_only",
    "no_credentials_recorded",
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
    "runtime_identity_refs": REQUIRED_RUNTIME_IDENTITY_FIELDS,
    "live_smoke_runtime_artifact_refs": REQUIRED_RUNTIME_ARTIFACT_FIELDS,
    "command_transcript_digest_refs": REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
    "dataset_license_refs": REQUIRED_DATASET_LICENSE_FIELDS,
    "reviewer_authority_refs": REQUIRED_REVIEWER_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "ubuntu_live_proof_placeholders": REQUIRED_UBUNTU_PLACEHOLDER_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

REF_FIELDS_BY_SECTION = {
    "runtime_identity_refs": (
        "endpoint_identity_ref",
        "runtime_version_ref",
        "runtime_config_ref",
        "model_identity_ref",
        "model_provenance_ref",
    ),
    "live_smoke_runtime_artifact_refs": (
        "runtime_artifact_ref",
        "gpu_inventory_ref",
        "gpu_probe_ref",
        "driver_runtime_ref",
        "request_artifact_ref",
        "response_artifact_ref",
        "request_response_binding_ref",
    ),
    "command_transcript_digest_refs": (
        "smoke_command_ref",
        "smoke_transcript_ref",
        "runtime_probe_command_ref",
        "runtime_probe_transcript_ref",
        "transcript_bundle_ref",
    ),
    "dataset_license_refs": (
        "dataset_ref",
        "dataset_card_ref",
        "license_ref",
        "license_review_ref",
    ),
    "reviewer_authority_refs": (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_separation_ref",
    ),
    "strict_bhs_run_linkage": ("manifest_ref", "result_ref", "command_ref"),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
    ),
    "pr_check_refs": (
        "pr_ref",
        "branch_ref",
        "pr_review_ref",
        "hosted_ci_check_ref",
        "bhk_gate_check_ref",
        "branch_policy_ref",
    ),
}

BHS_100_BLOCKERS = (
    "Shape validation does not authenticate runtime artifacts, transcripts, digests, or reviewer authority.",
    "Official BHS remains 0 until real non-mock local GPU/runtime smoke artifacts are independently reviewed.",
    "Ubuntu/live proof remains a nonclaiming placeholder until captured, redacted, reviewed, and bound to strict bhs-run.",
    "Aggregate, ledger, PR/check, dataset/license, and official score authority refs must be accepted by the official review path.",
)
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
        "no_credentials_recorded",
    }
)
SECRET_VALUE_MARKERS = (
    "-----BEGIN " "PRIVATE KEY-----",
    "AKIA",
    "ghp_",
    "sk-",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "tbd", "todo")
MOCK_DEMO_MARKERS = ("mock", "fixture", "demo", "sample-only")
CLAIM_TEXT_MARKERS = (
    "score100",
    "score_100",
    "bhs 100",
    "claimable_100=true",
    "claimable bhs 100",
    "official bhs 100",
    "accepted as live proof",
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class LiveSmokeRuntimeArtifactAcceptanceResult:
    """Structured result for PHASE-25 runtime artifact packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    runtime_artifact_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    runtime_artifact_ref: str
    dataset_ref: str
    license_ref: str
    reviewer_id: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    ubuntu_live_capture_status: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def live_smoke_runtime_artifact_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-25 runtime artifact packet contract."""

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
        "requires_actual_non_mock_local_gpu_runtime_artifact": True,
        "requires_non_placeholder_transcripts_and_digests": True,
        "requires_dataset_and_license_refs": True,
        "requires_runtime_identity_refs": True,
        "requires_current_reviewer_authority": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_ubuntu_live_proof_placeholders": True,
        "rejects_template_as_evidence": True,
        "rejects_mock_demo_placeholder_smoke_as_live_evidence": True,
        "rejects_official_bhs_or_claimable_100_overclaims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase25_live_smoke_runtime_artifact_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def load_live_smoke_runtime_artifact_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_runtime_artifact_acceptance_packet_template(payload)


def validate_live_smoke_runtime_artifact_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-25 runtime artifact template."""

    return _validate(payload, mode="template")


def validate_live_smoke_runtime_artifact_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-25 runtime artifact packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def live_smoke_runtime_artifact_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming runtime artifact packet summary."""

    result = validate_live_smoke_runtime_artifact_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_local_runtime_artifact_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "runtime_artifact_refs_complete": result["runtime_artifact_refs_complete"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "runtime_artifact_ref": result["runtime_artifact_ref"],
        "dataset_ref": result["dataset_ref"],
        "license_ref": result["license_ref"],
        "reviewer_id": result["reviewer_id"],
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
            scope=f"phase25_live_smoke_runtime_artifact_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            runtime_artifact_refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-25 live-smoke runtime artifact packet must be a JSON object"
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
        section = _section(
            payload,
            section_name,
            missing=missing,
            rejected=rejected,
        )
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)

    if mode == "packet":
        _validate_no_secret_keys(payload, rejected=rejected)
        _reject_overclaim_text(payload, rejected=rejected)
        _validate_review_subject(
            sections.get("review_subject", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_runtime_identity(
            sections.get("runtime_identity_refs", {}),
            rejected=rejected,
        )
        _validate_runtime_artifact(
            sections.get("live_smoke_runtime_artifact_refs", {}),
            rejected=rejected,
        )
        _validate_command_transcripts(
            sections.get("command_transcript_digest_refs", {}),
            rejected=rejected,
        )
        _validate_dataset_license(
            sections.get("dataset_license_refs", {}),
            rejected=rejected,
        )
        _validate_reviewer(
            sections.get("reviewer_authority_refs", {}),
            rejected=rejected,
        )
        _validate_strict_bhs_run(
            sections.get("strict_bhs_run_linkage", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_pr_checks(
            sections.get("pr_check_refs", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_ubuntu_placeholders(
            sections.get("ubuntu_live_proof_placeholders", {}),
            rejected=rejected,
        )
        _validate_guardrails(
            sections.get("claimability_guardrails", {}),
            rejected=rejected,
        )
        _validate_ref_fields(sections, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase25_live_smoke_runtime_artifact_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        runtime_artifact_refs_complete=packet_shape_valid,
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
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing=missing)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-25")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("template artifact_type is incorrect")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("template schema_version is incorrect")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for template")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append("template evidence_status must be template_non_evidence")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "live-smoke runtime artifact acceptance packet template must not be used as evidence"
        )
    if payload.get("template_only") is True:
        rejected.append(
            "live-smoke runtime artifact acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("packet artifact_type is incorrect")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("packet schema_version is incorrect")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packet")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(
            f"evidence_status must be {PACKET_EVIDENCE_STATUS}"
        )
    if _text(payload.get("evidence_status")).lower() in CLAIMING_STATUSES:
        rejected.append("evidence_status must not be claiming")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, ("name", "version"), "brutal_honesty_kit", missing=missing)
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match installed BHK")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must match installed BHK")


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if section.get("current_commit_sha") != current_commit_sha:
        rejected.append("review_subject.current_commit_sha does not match current HEAD")
    if section.get("reviewed_commit_range") != current_commit_range:
        rejected.append(
            "review_subject.reviewed_commit_range does not match reviewed range"
        )
    _validate_timestamp(section, "generated_at", "review_subject", rejected=rejected)


def _validate_runtime_identity(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("provider_id") != LOCAL_PROVIDER_ID:
        rejected.append("runtime_identity_refs.provider_id must be local_openai_compat")
    if _text(section.get("provider_id")).lower() in MOCK_PROVIDER_IDS:
        rejected.append("runtime_identity_refs.provider_id must not be mock")
    if section.get("runtime_kind") not in ACCEPTED_RUNTIME_KINDS:
        rejected.append(
            "runtime_identity_refs.runtime_kind must be an accepted GPU runtime kind"
        )
    _require_true(section, "approved_runtime", "runtime_identity_refs", rejected)
    _require_false(section, "mock_runtime", "runtime_identity_refs", rejected)
    _require_true(section, "gpu_runtime", "runtime_identity_refs", rejected)
    _require_false(section, "cpu_only", "runtime_identity_refs", rejected)
    if _text(section.get("model_id")).lower() in MOCK_MODEL_IDS:
        rejected.append(
            "runtime_identity_refs.model_id must not be a mock, fixture, or demo model"
        )
    _validate_digest_fields(section, "runtime_identity_refs", rejected=rejected)


def _validate_runtime_artifact(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("runtime_artifact_type") != "non_mock_local_gpu_runtime_smoke":
        rejected.append(
            "live_smoke_runtime_artifact_refs.runtime_artifact_type must be non_mock_local_gpu_runtime_smoke"
        )
    if section.get("result_exit_code") != 0:
        rejected.append("live_smoke_runtime_artifact_refs.result_exit_code must be 0")
    _require_true(
        section,
        "live_request_executed",
        "live_smoke_runtime_artifact_refs",
        rejected,
    )
    _require_true(
        section,
        "non_mock_runtime",
        "live_smoke_runtime_artifact_refs",
        rejected,
    )
    _require_false(
        section,
        "mock_provider",
        "live_smoke_runtime_artifact_refs",
        rejected,
    )
    _require_false(section, "demo_only", "live_smoke_runtime_artifact_refs", rejected)
    _require_false(
        section,
        "placeholder_smoke",
        "live_smoke_runtime_artifact_refs",
        rejected,
    )
    _validate_timestamp(
        section,
        "artifact_captured_at",
        "live_smoke_runtime_artifact_refs",
        rejected=rejected,
    )
    _validate_digest_fields(
        section,
        "live_smoke_runtime_artifact_refs",
        rejected=rejected,
    )


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("exit_code") != 0:
        rejected.append("command_transcript_digest_refs.exit_code must be 0")
    _require_true(
        section,
        "command_digest_matches_artifact",
        "command_transcript_digest_refs",
        rejected,
    )
    _validate_timestamp(
        section,
        "captured_at",
        "command_transcript_digest_refs",
        rejected=rejected,
    )
    _validate_digest_fields(
        section,
        "command_transcript_digest_refs",
        rejected=rejected,
    )


def _validate_dataset_license(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("dataset_tier") not in {
        "approved_public",
        "approved_internal_non_sensitive",
    }:
        rejected.append(
            "dataset_license_refs.dataset_tier must be an approved non-sensitive tier"
        )
    _require_true(section, "allowed_for_runtime_smoke", "dataset_license_refs", rejected)
    _require_false(section, "contains_pii", "dataset_license_refs", rejected)
    _require_false(
        section,
        "synthetic_or_public_fixture",
        "dataset_license_refs",
        rejected,
    )
    _validate_digest_fields(section, "dataset_license_refs", rejected=rejected)


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append(
            "reviewer_authority_refs.review_status must be an accepted nonclaiming review status"
        )
    if _text(section.get("review_status")).lower() in CLAIMING_STATUSES:
        rejected.append("reviewer_authority_refs.review_status must not be claiming")
    _require_true(section, "independent", "reviewer_authority_refs", rejected)
    _require_true(section, "no_self_review", "reviewer_authority_refs", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "reviewer_authority_refs",
        rejected,
    )
    if section.get("reviewer_id") == section.get("implementer_id"):
        rejected.append("reviewer_authority_refs.reviewer_id must differ from implementer_id")
    if "PHASE-25" not in _text(section.get("authority_scope")):
        rejected.append("reviewer_authority_refs.authority_scope must mention PHASE-25")
    _validate_timestamp(
        section,
        "authority_current_as_of",
        "reviewer_authority_refs",
        rejected=rejected,
    )
    _validate_timestamp(
        section,
        "reviewed_at",
        "reviewer_authority_refs",
        rejected=rejected,
    )
    _validate_digest_fields(section, "reviewer_authority_refs", rejected=rejected)


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true(section, "strict_mode", "strict_bhs_run_linkage", rejected)
    _require_false(section, "claimable_100", "strict_bhs_run_linkage", rejected)
    if section.get("exit_code") != 1:
        rejected.append("strict_bhs_run_linkage.exit_code must remain blocked at 1")
    _validate_head_range(
        section,
        section_name="strict_bhs_run_linkage",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
    elif any(_is_placeholder_or_mock_ref(item) for item in refs):
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must not contain placeholders, mock, fixture, or demo refs"
        )
    _validate_digest_fields(section, "strict_bhs_run_linkage", rejected=rejected)


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)
    _require_false(
        section,
        "aggregate_claims_claimable_100",
        "aggregate_ledger_refs",
        rejected,
    )
    _validate_head_range(
        section,
        section_name="aggregate_ledger_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_digest_fields(section, "aggregate_ledger_refs", rejected=rejected)


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)
    _validate_head_range(
        section,
        section_name="pr_check_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_digest_fields(section, "pr_check_refs", rejected=rejected)


def _validate_ubuntu_placeholders(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("live_capture_status") not in ACCEPTED_UBUNTU_PLACEHOLDER_STATUSES:
        rejected.append(
            "ubuntu_live_proof_placeholders.live_capture_status must remain pending"
        )
    _require_true(
        section,
        "live_capture_required_before_claimable_100",
        "ubuntu_live_proof_placeholders",
        rejected,
    )
    _require_false(
        section,
        "accepted_as_live_proof",
        "ubuntu_live_proof_placeholders",
        rejected,
    )
    _require_true(section, "placeholder_only", "ubuntu_live_proof_placeholders", rejected)
    _require_true(
        section,
        "no_credentials_recorded",
        "ubuntu_live_proof_placeholders",
        rejected,
    )
    _validate_digest_fields(
        section,
        "ubuntu_live_proof_placeholders",
        rejected=rejected,
    )


def _validate_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    expected_false = (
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
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in expected_false:
        _require_false(section, field, "claimability_guardrails", rejected)


def _validate_ref_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, fields in REF_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        for field in fields:
            value = _text(section.get(field))
            field_path = f"{section_name}.{field}"
            if not value:
                continue
            if _is_placeholder_or_mock_ref(value):
                rejected.append(
                    f"{field_path} must not contain placeholders, templates, mock, fixture, or demo refs"
                )
            if not _has_ref_scheme(value):
                rejected.append(f"{field_path} must be a structured evidence ref or URL")


def _validate_digest_fields(
    section: Mapping[str, Any],
    section_name: str,
    *,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"{section_name}.{field} must be SHA-256")


def _validate_head_range(
    section: Mapping[str, Any],
    *,
    section_name: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if section.get("current_commit_sha") != current_commit_sha:
        rejected.append(f"{section_name}.current_commit_sha does not match current HEAD")
    if section.get("reviewed_commit_range") != current_commit_range:
        rejected.append(f"{section_name}.reviewed_commit_range does not match reviewed range")


def _validate_timestamp(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    *,
    rejected: list[str],
) -> None:
    value = _text(section.get(field))
    if not value:
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        rejected.append(f"{section_name}.{field} must be ISO-8601")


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


def _validate_no_secret_keys(payload: Any, *, rejected: list[str]) -> None:
    for key_path, value in _walk(payload):
        key = key_path.rsplit(".", 1)[-1].lower()
        if key in SECRET_SAFE_KEYS:
            continue
        if key in FORBIDDEN_SECRET_KEYS or any(token in key for token in FORBIDDEN_SECRET_KEYS):
            rejected.append(f"{key_path} must not contain secret-like keys")
        if isinstance(value, str) and any(marker in value for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{key_path} must not contain secret-like values")


def _reject_overclaim_text(payload: Any, *, rejected: list[str]) -> None:
    for key_path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        lowered = value.lower()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            rejected.append(f"{key_path} contains fake score100 or claimable wording")


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}" if prefix else field)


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




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme in {"evidence", "https", "artifact", "review", "pending"}:
        return True
    return value.startswith("out/") or value.startswith("docs/")


def _is_placeholder_or_mock_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    lowered = value.lower()
    if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
        return True
    normalized = lowered.replace("non-mock", "nonruntime").replace(
        "non_mock", "nonruntime"
    )
    return any(marker in normalized for marker in MOCK_DEMO_MARKERS)


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    items: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_walk(child, child_path))
        return items
    if isinstance(value, list):
        for index, child in enumerate(value):
            child_path = f"{prefix}[{index}]"
            items.extend(_walk(child, child_path))
        return items
    return [(prefix, value)]


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    runtime_artifact_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    runtime_artifact = _mapping(payload.get("live_smoke_runtime_artifact_refs"))
    dataset_license = _mapping(payload.get("dataset_license_refs"))
    reviewer = _mapping(payload.get("reviewer_authority_refs"))
    bhs_run = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    ubuntu = _mapping(payload.get("ubuntu_live_proof_placeholders"))
    review_subject = _mapping(payload.get("review_subject"))

    return LiveSmokeRuntimeArtifactAcceptanceResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        packet_schema_version=(
            PACKET_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        runtime_artifact_refs_complete=runtime_artifact_refs_complete,
        reviewed_commit_sha=_text(review_subject.get("current_commit_sha")),
        reviewed_commit_range=_text(review_subject.get("reviewed_commit_range")),
        runtime_artifact_ref=_text(runtime_artifact.get("runtime_artifact_ref")),
        dataset_ref=_text(dataset_license.get("dataset_ref")),
        license_ref=_text(dataset_license.get("license_ref")),
        reviewer_id=_text(reviewer.get("reviewer_id")),
        strict_bhs_run_manifest_ref=_text(bhs_run.get("manifest_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        ubuntu_live_capture_status=_text(ubuntu.get("live_capture_status")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()
