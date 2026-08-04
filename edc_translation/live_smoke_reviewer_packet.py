"""PHASE-25 live-smoke reviewer packet validation.

This helper validates a fail-closed reviewer-packet template and supplied
packet shape for local non-mock live-smoke review readiness. It does not run a
smoke test, dereference artifacts, authenticate reviewers, prove Ubuntu
availability, or raise official BHS.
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
TEMPLATE_ARTIFACT_TYPE = "phase25_live_smoke_reviewer_packet_template"
PACKET_ARTIFACT_TYPE = "phase25_live_smoke_reviewer_packet"
TEMPLATE_SCHEMA_VERSION = "phase25.live_smoke_reviewer_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase25.live_smoke_reviewer_packet.v1"

LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
LOCAL_EVIDENCE_KIND = "local_non_mock_live_smoke_reviewer_packet"
ACCEPTED_ENVIRONMENTS = frozenset({"local_gpu_runtime"})
MOCK_MODEL_IDS = frozenset({"edc-local-smoke"})

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUSES = frozenset(
    {"external_review_packet_shape_only", "synthetic_review_packet_shape_only"}
)
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_REF_STATUSES = frozenset(
    {"external_review_pending", "real_ref_supplied", "shape_only_linked"}
)
PACKET_REVIEW_STATUSES = frozenset(
    {"external_review_pending", "reviewed_shape_only", "reviewed_with_blockers"}
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "passed",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score-100",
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
    "host_identity",
    "runtime_model_identity",
    "gpu_runtime_refs",
    "non_mock_assertions",
    "request_response_transcripts",
    "command_transcripts",
    "repository_binding",
    "reviewer_authority",
    "redaction_secret_scan",
    "bhs_run_linkage",
    "aggregate_ledger_refs",
    "ubuntu_unavailable_boundary",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "packet_generated_at",
    "review_scope",
    "evidence_kind",
)
REQUIRED_HOST_FIELDS = (
    "host_label",
    "host_identity_ref",
    "environment",
    "os_ref",
    "host_fingerprint_ref",
)
REQUIRED_RUNTIME_MODEL_FIELDS = (
    "provider_id",
    "runtime_kind",
    "runtime_ref",
    "runtime_version_ref",
    "model_id",
    "model_identity_ref",
    "model_provenance_ref",
    "approved_runtime",
    "mock_runtime",
)
REQUIRED_GPU_RUNTIME_FIELDS = (
    "gpu_inventory_ref",
    "gpu_probe_ref",
    "driver_runtime_ref",
    "gpu_count",
    "gpu_names_ref",
)
REQUIRED_NON_MOCK_FIELDS = (
    "non_mock_runtime",
    "no_mock_provider",
    "no_fixture_model_id",
    "live_request_executed",
    "model_loaded_from_provenance_ref",
    "request_response_artifacts_reviewed",
    "assertion_ref",
)
REQUIRED_REQUEST_RESPONSE_FIELDS = (
    "request_transcript_ref",
    "request_transcript_sha256",
    "response_transcript_ref",
    "response_transcript_sha256",
    "normalized_response_sha256",
    "request_response_binding_ref",
    "request_response_binding_sha256",
)
REQUIRED_COMMAND_FIELDS = (
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "runtime_probe_transcript_ref",
    "runtime_probe_transcript_sha256",
    "captured_at",
    "exit_code",
)
REQUIRED_REPOSITORY_FIELDS = (
    "commit_sha",
    "commit_range",
    "generated_at",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_authority_ref",
    "authority_scope",
    "reviewed_at",
    "review_status",
    "independent",
    "no_self_review",
)
REQUIRED_REDACTION_SECRET_SCAN_FIELDS = (
    "redaction_review_ref",
    "redaction_review_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "contains_secret_values",
    "credential_values_recorded",
    "scan_passed",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_mode",
    "strict_bhs_run_manifest_ref",
    "strict_bhs_run_manifest_sha256",
    "strict_bhs_run_command_ref",
    "strict_bhs_run_command_sha256",
    "strict_bhs_run_exit_code",
    "claimable_100",
    "phase_id",
    "current_commit_sha",
    "reviewed_commit_range",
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
    "current_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_UBUNTU_BOUNDARY_FIELDS = (
    "ubuntu_noninteractive_ssh_available",
    "ubuntu_live_proof_claimed",
    "ubuntu_evidence_refs",
    "unavailable_reason_ref",
    "unavailable_reason_sha256",
    "boundary_statement",
    "local_readiness_only",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase25_bhs_100_claimed",
    "helper_claims_live_smoke_success",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "synthetic_shape_only",
    "local_shape_validation_can_raise_official_bhs",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "host_identity": REQUIRED_HOST_FIELDS,
    "runtime_model_identity": REQUIRED_RUNTIME_MODEL_FIELDS,
    "gpu_runtime_refs": REQUIRED_GPU_RUNTIME_FIELDS,
    "non_mock_assertions": REQUIRED_NON_MOCK_FIELDS,
    "request_response_transcripts": REQUIRED_REQUEST_RESPONSE_FIELDS,
    "command_transcripts": REQUIRED_COMMAND_FIELDS,
    "repository_binding": REQUIRED_REPOSITORY_FIELDS,
    "reviewer_authority": REQUIRED_REVIEWER_FIELDS,
    "redaction_secret_scan": REQUIRED_REDACTION_SECRET_SCAN_FIELDS,
    "bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "ubuntu_unavailable_boundary": REQUIRED_UBUNTU_BOUNDARY_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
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
        "secret_material",
        "secret_value",
        "secret_values",
        "session_key",
        "token",
    }
)
SECRET_KEY_TOKENS = frozenset(
    {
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
    }
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "credential_values_recorded",
        "redaction_secret_scan",
        "secret_scan_ref",
        "secret_scan_sha256",
        "scan_passed",
    }
)
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "apikey=",
    "client_secret=",
    "secret=",
    "token=",
    "-----begin private key-----",
)
BLOCKED_REVIEWER_IDS = frozenset(
    {"fake", "fake-reviewer", "reviewer", "self", "tbd", "todo", "unknown"}
)

BHS_100_BLOCKERS = (
    "PHASE-25 reviewer-packet validation is local shape-only readiness.",
    "Ubuntu noninteractive SSH is unavailable here, so no Ubuntu live proof is "
    "claimed.",
    "A real reviewed non-mock local GPU/runtime live-smoke packet must attach "
    "current refs and digests before PHASE-25 can move.",
    "Request/response transcripts, command transcripts, redaction scans, "
    "reviewer authority, strict bhs-run, aggregate, and ledger refs must be "
    "externally reviewable.",
    "Templates, placeholders, stale commit/range, local/dev/localhost-only "
    "refs, mock model IDs, fake approval/score100/claimable language, and "
    "secret-like metadata remain fail-closed.",
    "The helper never raises official BHS and always reports "
    "claimable_bhs_100=false.",
)


@dataclass(frozen=True)
class LiveSmokeReviewerPacketResult:
    """Structured result for PHASE-25 reviewer-packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_shape_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    reviewer_id: str
    model_id: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    ubuntu_noninteractive_ssh_available: bool
    ubuntu_live_proof_claimed: bool
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_live_smoke_success: bool
    helper_verifies_artifact_existence: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def live_smoke_reviewer_packet_contract() -> dict[str, Any]:
    """Return the PHASE-25 live-smoke reviewer-packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase25_live_smoke_reviewer_packet_shape_validation",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "accepted_packet_evidence_statuses": sorted(PACKET_EVIDENCE_STATUSES),
        "mock_model_ids_rejected": sorted(MOCK_MODEL_IDS),
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_in_supplied_packets": True,
        "rejects_stale_commit_or_range": True,
        "rejects_local_dev_localhost_refs_as_final_evidence": True,
        "rejects_fake_passed_approved_score100_claimable_language": True,
        "rejects_secret_like_keys": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_aggregate_ledger_refs": True,
        "ubuntu_boundary": {
            "ubuntu_noninteractive_ssh_available": False,
            "ubuntu_live_proof_claimed": False,
            "local_readiness_only": True,
        },
        "synthetic_complete_packets_validate_shape_only": True,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase25_live_smoke_reviewer_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-25 proof exists."""

    return list(BHS_100_BLOCKERS)


def load_live_smoke_reviewer_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in reviewer-packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_reviewer_packet_template(payload)


def load_live_smoke_reviewer_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-25 reviewer packet shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_reviewer_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_live_smoke_reviewer_packet_template(payload: Any) -> dict[str, Any]:
    """Validate the non-evidence PHASE-25 reviewer-packet template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
    )


def validate_live_smoke_reviewer_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-25 reviewer-packet shape.

    A valid supplied packet is shape-only. It does not prove the referenced
    smoke happened, authenticate the reviewer, verify artifact existence, or
    make official BHS claimable.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_shape_complete=False,
            payload={},
            missing=[],
            rejected=["PHASE-25 live-smoke reviewer packet must be a JSON object"],
            scope=f"phase25_live_smoke_reviewer_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_host_identity(
        sections.get("host_identity", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_runtime_model_identity(
        sections.get("runtime_model_identity", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_gpu_runtime_refs(
        sections.get("gpu_runtime_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_non_mock_assertions(
        sections.get("non_mock_assertions", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_request_response_transcripts(
        sections.get("request_response_transcripts", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_command_transcripts(
        sections.get("command_transcripts", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_repository_binding(
        sections.get("repository_binding", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_reviewer_authority(
        sections.get("reviewer_authority", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_redaction_secret_scan(
        sections.get("redaction_secret_scan", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_bhs_run_linkage(
        sections.get("bhs_run_linkage", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        sections.get("aggregate_ledger_refs", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_ubuntu_boundary(
        sections.get("ubuntu_unavailable_boundary", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        sections.get("claimability_guardrails", {}),
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_shape_complete=mode == "packet" and valid,
        payload=payload,
        missing=missing,
        rejected=rejected,
        scope=f"phase25_live_smoke_reviewer_packet_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == TEMPLATE_EVIDENCE_STATUS
    ):
        rejected.append("live-smoke reviewer packet template must not be used as evidence")
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if mode == "template":
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif payload.get("evidence_status") not in PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be external_review_packet_shape_only or "
            "synthetic_review_packet_shape_only"
        )


def _validate_bhk(
    kit: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(kit.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    subject: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if subject.get("evidence_kind") != LOCAL_EVIDENCE_KIND:
        rejected.append(f"review_subject.evidence_kind must be {LOCAL_EVIDENCE_KIND}")
    scope = str(subject.get("review_scope", ""))
    if PHASE_ID not in scope:
        rejected.append("review_subject.review_scope must include PHASE-25")
    if mode == "packet":
        for field in ("repository", "branch", "packet_generated_at"):
            _require_not_placeholder(f"review_subject.{field}", subject.get(field), rejected)
        _validate_timestamp(
            "review_subject.packet_generated_at",
            subject.get("packet_generated_at"),
            rejected=rejected,
        )
    else:
        _validate_template_refs(
            "review_subject",
            subject,
            ("repository", "branch", "packet_generated_at"),
            rejected=rejected,
        )


def _validate_host_identity(
    host: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    environment = str(host.get("environment", "")).strip()
    if environment not in ACCEPTED_ENVIRONMENTS:
        rejected.append("host_identity.environment must be local_gpu_runtime")
    if mode == "packet":
        for field in ("host_identity_ref", "os_ref", "host_fingerprint_ref"):
            _validate_ref("host_identity", field, host.get(field), mode=mode, rejected=rejected)
    else:
        _validate_template_refs(
            "host_identity",
            host,
            ("host_identity_ref", "os_ref", "host_fingerprint_ref"),
            rejected=rejected,
        )


def _validate_runtime_model_identity(
    runtime: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if runtime.get("provider_id") != LOCAL_PROVIDER_ID:
        rejected.append(f"runtime_model_identity.provider_id must be {LOCAL_PROVIDER_ID}")
    if runtime.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(
            f"runtime_model_identity.runtime_kind must be {LOCAL_RUNTIME_KIND}"
        )
    if runtime.get("approved_runtime") is not True:
        rejected.append("runtime_model_identity.approved_runtime must be true")
    if runtime.get("mock_runtime") is not False:
        rejected.append("runtime_model_identity.mock_runtime must be false")

    model_id = str(runtime.get("model_id", "")).strip()
    if not model_id:
        rejected.append("runtime_model_identity.model_id must be non-empty")
    if model_id.casefold() in MOCK_MODEL_IDS:
        rejected.append("runtime_model_identity.model_id must not be edc-local-smoke")

    ref_fields = (
        "runtime_ref",
        "runtime_version_ref",
        "model_identity_ref",
        "model_provenance_ref",
    )
    for field in ref_fields:
        _validate_ref(
            "runtime_model_identity",
            field,
            runtime.get(field),
            mode=mode,
            rejected=rejected,
        )
    provenance_ref = str(runtime.get("model_provenance_ref", "")).strip()
    if mode == "packet" and model_id and provenance_ref and model_id not in provenance_ref:
        rejected.append("runtime_model_identity.model_provenance_ref must bind model_id")


def _validate_gpu_runtime_refs(
    gpu: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in (
        "gpu_inventory_ref",
        "gpu_probe_ref",
        "driver_runtime_ref",
        "gpu_names_ref",
    ):
        _validate_ref("gpu_runtime_refs", field, gpu.get(field), mode=mode, rejected=rejected)
    gpu_count = gpu.get("gpu_count")
    if not isinstance(gpu_count, int) or gpu_count < 1:
        rejected.append("gpu_runtime_refs.gpu_count must be an integer >= 1")


def _validate_non_mock_assertions(
    assertions: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in (
        "non_mock_runtime",
        "no_mock_provider",
        "no_fixture_model_id",
        "live_request_executed",
        "model_loaded_from_provenance_ref",
        "request_response_artifacts_reviewed",
    ):
        if assertions.get(field) is not True:
            rejected.append(f"non_mock_assertions.{field} must be true")
    _validate_ref(
        "non_mock_assertions",
        "assertion_ref",
        assertions.get("assertion_ref"),
        mode=mode,
        rejected=rejected,
    )


def _validate_request_response_transcripts(
    transcripts: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in (
        "request_transcript_ref",
        "response_transcript_ref",
        "request_response_binding_ref",
    ):
        _validate_ref(
            "request_response_transcripts",
            field,
            transcripts.get(field),
            mode=mode,
            rejected=rejected,
        )
    for field in (
        "request_transcript_sha256",
        "response_transcript_sha256",
        "normalized_response_sha256",
        "request_response_binding_sha256",
    ):
        _validate_digest(
            "request_response_transcripts",
            field,
            transcripts.get(field),
            mode=mode,
            rejected=rejected,
        )


def _validate_command_transcripts(
    command: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in (
        "smoke_command_ref",
        "smoke_transcript_ref",
        "runtime_probe_transcript_ref",
    ):
        _validate_ref("command_transcripts", field, command.get(field), mode=mode, rejected=rejected)
    for field in (
        "smoke_command_sha256",
        "smoke_transcript_sha256",
        "runtime_probe_transcript_sha256",
    ):
        _validate_digest(
            "command_transcripts",
            field,
            command.get(field),
            mode=mode,
            rejected=rejected,
        )
    exit_code = command.get("exit_code")
    if not isinstance(exit_code, int):
        rejected.append("command_transcripts.exit_code must be an integer")
    elif mode == "packet" and exit_code != 0:
        rejected.append("command_transcripts.exit_code must be 0 for supplied shape")
    if mode == "packet":
        _validate_timestamp(
            "command_transcripts.captured_at",
            command.get("captured_at"),
            rejected=rejected,
        )


def _validate_repository_binding(
    repo: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        _validate_template_refs(
            "repository_binding",
            repo,
            ("commit_sha", "commit_range", "generated_at"),
            rejected=rejected,
        )
        return
    _validate_commit_range(
        "repository_binding",
        repo.get("commit_sha"),
        repo.get("commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_timestamp(
        "repository_binding.generated_at",
        repo.get("generated_at"),
        rejected=rejected,
    )


def _validate_reviewer_authority(
    reviewer: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    review_status = str(reviewer.get("review_status", "")).strip()
    if mode == "template":
        if review_status not in {"pending_operator_review", "pending_review"}:
            rejected.append(
                "reviewer_authority.review_status must be pending_review or "
                "pending_operator_review"
            )
        _validate_template_refs(
            "reviewer_authority",
            reviewer,
            ("reviewer_id", "reviewer_identity_ref", "reviewer_authority_ref", "reviewed_at"),
            rejected=rejected,
        )
        return

    reviewer_id = str(reviewer.get("reviewer_id", "")).strip()
    if _is_placeholder_or_fake_reviewer_id(reviewer_id):
        rejected.append("reviewer_authority.reviewer_id must be a real reviewer")
    if review_status not in PACKET_REVIEW_STATUSES:
        rejected.append(
            "reviewer_authority.review_status must be external_review_pending, "
            "reviewed_shape_only, or reviewed_with_blockers"
        )
    if reviewer.get("independent") is not True:
        rejected.append("reviewer_authority.independent must be true")
    if reviewer.get("no_self_review") is not True:
        rejected.append("reviewer_authority.no_self_review must be true")
    if PHASE_ID not in str(reviewer.get("authority_scope", "")):
        rejected.append("reviewer_authority.authority_scope must include PHASE-25")
    for field in ("reviewer_identity_ref", "reviewer_authority_ref"):
        _validate_ref(
            "reviewer_authority",
            field,
            reviewer.get(field),
            mode=mode,
            rejected=rejected,
        )
    _validate_timestamp(
        "reviewer_authority.reviewed_at",
        reviewer.get("reviewed_at"),
        rejected=rejected,
    )


def _validate_redaction_secret_scan(
    scan: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    for field in ("redaction_review_ref", "secret_scan_ref"):
        _validate_ref("redaction_secret_scan", field, scan.get(field), mode=mode, rejected=rejected)
    for field in ("redaction_review_sha256", "secret_scan_sha256"):
        _validate_digest(
            "redaction_secret_scan",
            field,
            scan.get(field),
            mode=mode,
            rejected=rejected,
        )
    if scan.get("contains_secret_values") is not False:
        rejected.append("redaction_secret_scan.contains_secret_values must be false")
    if scan.get("credential_values_recorded") is not False:
        rejected.append("redaction_secret_scan.credential_values_recorded must be false")
    if scan.get("scan_passed") is not True:
        rejected.append("redaction_secret_scan.scan_passed must be true")


def _validate_bhs_run_linkage(
    bhs_run: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    for field in ("strict_bhs_run_manifest_ref", "strict_bhs_run_command_ref"):
        _validate_ref("bhs_run_linkage", field, bhs_run.get(field), mode=mode, rejected=rejected)
    for field in ("strict_bhs_run_manifest_sha256", "strict_bhs_run_command_sha256"):
        _validate_digest(
            "bhs_run_linkage",
            field,
            bhs_run.get(field),
            mode=mode,
            rejected=rejected,
        )
    if bhs_run.get("strict_mode") is not True:
        rejected.append("bhs_run_linkage.strict_mode must be true")
    if bhs_run.get("claimable_100") is not False:
        rejected.append("bhs_run_linkage.claimable_100 must be false")
    if bhs_run.get("phase_id") != PHASE_ID:
        rejected.append(f"bhs_run_linkage.phase_id must be {PHASE_ID}")
    exit_code = bhs_run.get("strict_bhs_run_exit_code")
    if not isinstance(exit_code, int):
        rejected.append("bhs_run_linkage.strict_bhs_run_exit_code must be an integer")
    elif mode == "packet" and exit_code != 1:
        rejected.append("bhs_run_linkage.strict_bhs_run_exit_code must be 1 while nonclaimable")
    if mode == "template":
        _validate_template_refs(
            "bhs_run_linkage",
            bhs_run,
            ("current_commit_sha", "reviewed_commit_range"),
            rejected=rejected,
        )
    else:
        _validate_commit_range(
            "bhs_run_linkage",
            bhs_run.get("current_commit_sha"),
            bhs_run.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
            commit_field="current_commit_sha",
            range_field="reviewed_commit_range",
        )


def _validate_aggregate_ledger_refs(
    refs: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    status = str(refs.get("status", "")).strip()
    if mode == "template":
        if status not in TEMPLATE_STATUSES:
            rejected.append(
                f"aggregate_ledger_refs.status must be one of {sorted(TEMPLATE_STATUSES)}"
            )
    elif status not in PACKET_REF_STATUSES:
        rejected.append(
            f"aggregate_ledger_refs.status must be one of {sorted(PACKET_REF_STATUSES)}"
        )
    for field in (
        "aggregate_breakdown_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
    ):
        _validate_ref("aggregate_ledger_refs", field, refs.get(field), mode=mode, rejected=rejected)
    for field in (
        "aggregate_breakdown_sha256",
        "aggregate_review_sha256",
        "bhs_ledger_sha256",
        "ledger_delta_sha256",
    ):
        _validate_digest("aggregate_ledger_refs", field, refs.get(field), mode=mode, rejected=rejected)
    if refs.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    if mode == "template":
        _validate_template_refs(
            "aggregate_ledger_refs",
            refs,
            ("current_commit_sha", "reviewed_commit_range"),
            rejected=rejected,
        )
    else:
        _validate_commit_range(
            "aggregate_ledger_refs",
            refs.get("current_commit_sha"),
            refs.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
            commit_field="current_commit_sha",
            range_field="reviewed_commit_range",
        )


def _validate_ubuntu_boundary(
    boundary: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    if boundary.get("ubuntu_noninteractive_ssh_available") is not False:
        rejected.append(
            "ubuntu_unavailable_boundary.ubuntu_noninteractive_ssh_available must be false"
        )
    if boundary.get("ubuntu_live_proof_claimed") is not False:
        rejected.append("ubuntu_unavailable_boundary.ubuntu_live_proof_claimed must be false")
    if boundary.get("local_readiness_only") is not True:
        rejected.append("ubuntu_unavailable_boundary.local_readiness_only must be true")
    if boundary.get("ubuntu_evidence_refs") != []:
        rejected.append("ubuntu_unavailable_boundary.ubuntu_evidence_refs must be empty")
    _validate_ref(
        "ubuntu_unavailable_boundary",
        "unavailable_reason_ref",
        boundary.get("unavailable_reason_ref"),
        mode=mode,
        rejected=rejected,
    )
    _validate_digest(
        "ubuntu_unavailable_boundary",
        "unavailable_reason_sha256",
        boundary.get("unavailable_reason_sha256"),
        mode=mode,
        rejected=rejected,
    )
    statement = str(boundary.get("boundary_statement", "")).casefold()
    if "ubuntu" not in statement or "unavailable" not in statement:
        rejected.append(
            "ubuntu_unavailable_boundary.boundary_statement must record Ubuntu unavailable"
        )


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase25_bhs_100_claimed",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("synthetic_shape_only") is not True:
        rejected.append("claimability_guardrails.synthetic_shape_only must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_commit_range(
    prefix: str,
    commit_sha_value: Any,
    commit_range_value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
    commit_field: str = "commit_sha",
    range_field: str = "commit_range",
) -> None:
    commit_sha = str(commit_sha_value or "").strip()
    commit_range = str(commit_range_value or "").strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.{commit_field} must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.{commit_field} does not match current HEAD")
    if not commit_range or ".." not in commit_range:
        rejected.append(f"{prefix}.{range_field} must identify the reviewed range")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.{range_field} does not match reviewed range")
    elif _range_head(commit_range) != commit_sha:
        rejected.append(f"{prefix}.{range_field} must end at {commit_field}")


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    text = str(value or "").strip()
    if mode == "template":
        if text and not _is_placeholder(text):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_dev_ref(text):
        rejected.append(f"{path} must not reference local/dev/localhost-only final evidence")
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    text = str(value or "").strip()
    if mode == "template":
        if text and not _is_placeholder(text):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must be a real SHA-256 digest")
        return False
    if not _is_sha256_ref(text):
        rejected.append(f"{path} must be SHA-256")
        return False
    return True


def _validate_template_refs(
    prefix: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    *,
    rejected: list[str],
) -> None:
    for field in fields:
        text = str(section.get(field, "")).strip()
        if text and not _is_placeholder(text):
            rejected.append(f"{prefix}.{field} must be a placeholder in the template")


def _require_not_placeholder(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must be real supplied packet metadata")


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
            _reject_recursive_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(
            marker in lowered
            for marker in (
                "100/100",
                "bhs100",
                "score100",
                "claimable_100: true",
                "claimable_100=true",
                "claimable_bhs_100: true",
                "claimable_bhs_100=true",
                "official_bhs_score: 100",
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
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_shape_complete: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    scope: str,
) -> dict[str, Any]:
    repo = _mapping(payload.get("repository_binding"))
    reviewer = _mapping(payload.get("reviewer_authority"))
    runtime = _mapping(payload.get("runtime_model_identity"))
    bhs_run = _mapping(payload.get("bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    ubuntu = _mapping(payload.get("ubuntu_unavailable_boundary"))
    return LiveSmokeReviewerPacketResult(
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
        supplied_shape_complete=supplied_shape_complete,
        reviewed_commit_sha=str(repo.get("commit_sha", "")),
        reviewed_commit_range=str(repo.get("commit_range", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        model_id=str(runtime.get("model_id", "")),
        strict_bhs_run_manifest_ref=str(bhs_run.get("strict_bhs_run_manifest_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        ubuntu_noninteractive_ssh_available=(
            ubuntu.get("ubuntu_noninteractive_ssh_available") is True
        ),
        ubuntu_live_proof_claimed=ubuntu.get("ubuntu_live_proof_claimed") is True,
        missing=missing,
        rejected=rejected,
        blockers=[*missing, *rejected],
        helper_claims_live_smoke_success=False,
        helper_verifies_artifact_existence=False,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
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


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(marker in lowered for marker in ("placeholder", "path-to-", "todo", "tbd"))


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    return (
        "docs/evidence-templates/" in lowered
        or ".template." in lowered
        or "/templates/" in lowered
        or lowered.startswith("template://")
        or lowered == "template_non_evidence"
    )


def _is_local_dev_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    if lowered.startswith(("file://", "./", "../", "~/", "out/", "tmp/", "tests/")):
        return True
    if len(lowered) > 2 and lowered[1:3] == ":/":
        return True
    parsed = urlparse(lowered)
    if _is_local_host(parsed.hostname or ""):
        return True
    if parsed.scheme in {"http", "https"} and not parsed.netloc:
        return True
    segments = [segment for segment in lowered.split("/") if segment]
    return any(
        segment
        in {
            ".local-stack",
            "dev",
            "fixtures",
            "local",
            "localhost",
            "mock",
            "mocks",
            "temp",
            "tmp",
        }
        for segment in segments
    )


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    if stripped == "0" * 64:
        return False
    return len(stripped) == 64 and all(char in "0123456789abcdefABCDEF" for char in stripped)


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(char in "0123456789abcdefABCDEF" for char in stripped)


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _is_placeholder_or_fake_reviewer_id(value: str) -> bool:
    lowered = value.strip().casefold()
    if not lowered or _is_placeholder(value):
        return True
    if lowered in BLOCKED_REVIEWER_IDS:
        return True
    return lowered.startswith("fake-") or "placeholder" in lowered or "example" in lowered


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs100",
        "bhs_100",
        "bhs_100_claimed",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "final_claimable",
        "helper_claims_live_smoke_success",
        "helper_verifies_artifact_existence",
        "official_bhs_100_claimed",
        "phase25_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "score100",
        "score_100",
        "score_100_claimed",
        "template_is_evidence",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase25_score",
        "production_live_score",
        "score100",
        "score_100",
    }


def _status_claim_keys() -> set[str]:
    return {"binding_status", "evidence_status", "review_status", "status"}
