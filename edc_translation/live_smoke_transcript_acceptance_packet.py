"""PHASE-25 live-smoke transcript acceptance packet validation.

This module validates the local JSON shape for a PHASE-25 live-smoke
transcript acceptance packet. It is intentionally fail-closed: a valid result
means the packet is structurally ready for review, not that the live smoke ran
or that official BHS can move.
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
TEMPLATE_ARTIFACT_TYPE = "phase25_live_smoke_transcript_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase25_live_smoke_transcript_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase25.live_smoke_transcript_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase25.live_smoke_transcript_acceptance_packet.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_transcript_shape_only"
LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
ACCEPTED_ENVIRONMENT_KINDS = frozenset(
    {"approved_local_gpu_runtime", "approved_ubuntu_live_smoke", "ubuntu_gpu_runtime"}
)
ACCEPTED_REVIEW_STATUSES = frozenset(
    {"external_review_pending", "reviewed_local_transcript_shape_only", "reviewed_with_blockers"}
)
MOCK_PROVIDER_IDS = frozenset({"mock", "mock_openai", "fake", "fixture"})
MOCK_MODEL_IDS = frozenset({"edc-local-smoke", "fixture-model", "mock-model"})

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "runtime_model_identity_refs",
    "live_environment_proof_refs",
    "live_smoke_transcript_refs",
    "command_transcript_digest_refs",
    "redaction_secret_scan_refs",
    "aggregate_ledger_refs",
    "strict_bhs_run_linkage",
    "reviewer_authority_refs",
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
REQUIRED_RUNTIME_MODEL_FIELDS = (
    "provider_id",
    "runtime_kind",
    "endpoint_ref",
    "endpoint_sha256",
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
REQUIRED_LIVE_ENVIRONMENT_FIELDS = (
    "environment_kind",
    "host_identity_ref",
    "host_identity_sha256",
    "os_release_ref",
    "os_release_sha256",
    "gpu_inventory_ref",
    "gpu_inventory_sha256",
    "runtime_probe_ref",
    "runtime_probe_sha256",
    "gpu_count",
    "approved_host",
    "cpu_only",
)
REQUIRED_TRANSCRIPT_FIELDS = (
    "transcript_artifact_ref",
    "transcript_artifact_sha256",
    "transcript_text_ref",
    "transcript_text_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_transcript_sha256",
    "started_at",
    "completed_at",
    "exit_code",
    "live_request_executed",
    "non_mock_runtime",
)
REQUIRED_COMMAND_DIGEST_FIELDS = (
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_digest_ref",
    "smoke_transcript_digest_sha256",
    "runtime_probe_command_ref",
    "runtime_probe_command_sha256",
    "runtime_probe_digest_ref",
    "runtime_probe_digest_sha256",
    "command_transcript_binding_ref",
    "command_transcript_binding_sha256",
    "command_digest_matches_transcript",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "redaction_review_ref",
    "redaction_review_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "contains_secret_values",
    "credential_values_recorded",
    "scan_passed",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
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
    "runtime_model_identity_refs": REQUIRED_RUNTIME_MODEL_FIELDS,
    "live_environment_proof_refs": REQUIRED_LIVE_ENVIRONMENT_FIELDS,
    "live_smoke_transcript_refs": REQUIRED_TRANSCRIPT_FIELDS,
    "command_transcript_digest_refs": REQUIRED_COMMAND_DIGEST_FIELDS,
    "redaction_secret_scan_refs": REQUIRED_REDACTION_SCAN_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "reviewer_authority_refs": REQUIRED_REVIEWER_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

BHS_100_BLOCKERS = (
    "local transcript packet validation is shape-only and cannot authenticate refs",
    "real non-mock GPU/runtime smoke transcript must be captured from an approved host",
    "command transcript digests, redaction, secret scan, aggregate, ledger, and strict bhs-run refs must be independently reviewed",
    "reviewer authority, separation, live environment proof, and official score authority must be attached before BHS 100 can be considered",
)
SECRET_SAFE_KEYS = {
    "contains_secret_values",
    "credential_values_recorded",
    "redaction_secret_scan_refs",
    "secret_scan_ref",
    "secret_scan_sha256",
}
SECRET_KEY_TOKENS = ("api_key", "apikey", "password", "secret", "token", "credential")
SECRET_VALUE_MARKERS = ("sk-", "AKIA", "BEGIN PRIVATE KEY", "password:")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class LiveSmokeTranscriptAcceptanceResult:
    """Structured result for PHASE-25 transcript acceptance packet validation."""

    phase: str
    scope: str
    template_shape_valid: bool
    packet_shape_valid: bool
    transcript_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    transcript_artifact_ref: str
    command_transcript_binding_ref: str
    reviewer_id: str
    model_id: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]


def live_smoke_transcript_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-25 transcript packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "accepted_packet_evidence_status": PACKET_EVIDENCE_STATUS,
        "accepted_environment_kinds": sorted(ACCEPTED_ENVIRONMENT_KINDS),
        "requires_real_non_mock_gpu_runtime_transcript": True,
        "requires_command_transcript_digest_binding": True,
        "requires_non_placeholder_artifact_refs": True,
        "requires_redaction_and_secret_scan_refs": True,
        "requires_current_commit_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_reviewer_authority_refs": True,
        "requires_live_environment_proof": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_local_mock_dev_refs_as_final_proof": True,
        "rejects_mock_runtime": True,
        "rejects_live_success_overclaims": True,
        "rejects_score_100_overclaims": True,
        "rejects_stale_commit_or_range": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase25_live_smoke_transcript_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local transcript shape validation."""

    return list(BHS_100_BLOCKERS)


def load_live_smoke_transcript_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_transcript_acceptance_packet_template(payload)


def validate_live_smoke_transcript_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-25 transcript template."""

    return _validate(payload, mode="template")


def validate_live_smoke_transcript_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-25 transcript packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def live_smoke_transcript_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming transcript packet summary."""

    result = validate_live_smoke_transcript_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_transcript_acceptance_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "transcript_refs_complete": result["transcript_refs_complete"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "transcript_artifact_ref": result["transcript_artifact_ref"],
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
            scope=f"phase25_live_smoke_transcript_acceptance_packet_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            transcript_refs_complete=False,
            missing=[],
            rejected=["PHASE-25 live-smoke transcript acceptance packet must be a JSON object"],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing, rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing)

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_runtime_model(sections.get("runtime_model_identity_refs", {}), mode, rejected)
    _validate_live_environment(
        sections.get("live_environment_proof_refs", {}),
        mode,
        rejected,
    )
    _validate_transcript(
        sections.get("live_smoke_transcript_refs", {}),
        mode,
        rejected,
    )
    _validate_command_digest(
        sections.get("command_transcript_digest_refs", {}),
        mode,
        rejected,
    )
    _validate_redaction_scan(
        sections.get("redaction_secret_scan_refs", {}),
        mode,
        rejected,
    )
    _validate_commit_bound_section(
        "aggregate_ledger_refs",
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
    _validate_reviewer(sections.get("reviewer_authority_refs", {}), mode, rejected)
    _validate_guardrails(sections.get("claimability_guardrails", {}), rejected)

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_disallowed_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase25_live_smoke_transcript_acceptance_packet_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        transcript_refs_complete=packet_shape_valid,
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
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-25")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("artifact_type must be the transcript template artifact type")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("schema_version must be the transcript template schema version")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append("evidence_status must be template_non_evidence")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("live-smoke transcript acceptance template must not be used as evidence")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the transcript packet artifact type")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("schema_version must be the transcript packet schema version")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append("evidence_status must be local_transcript_shape_only")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    if not section:
        missing.append("brutal_honesty_kit")
        return
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("review_subject", section, mode, rejected)
    _validate_timestamp("review_subject.generated_at", section.get("generated_at"), rejected)
    if mode == "packet":
        _validate_commit_binding(
            "review_subject",
            section.get("current_commit_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_runtime_model(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("runtime_model_identity_refs", section, mode, rejected)
    _validate_section_digests("runtime_model_identity_refs", section, rejected)
    provider_id = str(section.get("provider_id", "")).strip()
    model_id = str(section.get("model_id", "")).strip()
    if mode == "packet":
        if provider_id != LOCAL_PROVIDER_ID:
            rejected.append("runtime_model_identity_refs.provider_id must be local_openai_compat")
        if _looks_mock(provider_id):
            rejected.append("runtime_model_identity_refs.provider_id must not be mock or fake")
        if section.get("runtime_kind") != LOCAL_RUNTIME_KIND:
            rejected.append("runtime_model_identity_refs.runtime_kind must be local_openai_compatible_gpu")
        if _looks_mock(model_id) or model_id in MOCK_MODEL_IDS:
            rejected.append("runtime_model_identity_refs.model_id must not be mock or fixture")
    if section.get("approved_runtime") is not True:
        rejected.append("runtime_model_identity_refs.approved_runtime must be true")
    if section.get("mock_runtime") is not False:
        rejected.append("runtime_model_identity_refs.mock_runtime must be false")
    if section.get("cpu_only") is not False:
        rejected.append("runtime_model_identity_refs.cpu_only must be false")


def _validate_live_environment(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("live_environment_proof_refs", section, mode, rejected)
    _validate_section_digests("live_environment_proof_refs", section, rejected)
    if mode == "packet" and section.get("environment_kind") not in ACCEPTED_ENVIRONMENT_KINDS:
        rejected.append("live_environment_proof_refs.environment_kind must be approved local GPU or Ubuntu live smoke")
    if not isinstance(section.get("gpu_count"), int) or section.get("gpu_count", 0) < 1:
        rejected.append("live_environment_proof_refs.gpu_count must be at least 1")
    if section.get("approved_host") is not True:
        rejected.append("live_environment_proof_refs.approved_host must be true")
    if section.get("cpu_only") is not False:
        rejected.append("live_environment_proof_refs.cpu_only must be false")


def _validate_transcript(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("live_smoke_transcript_refs", section, mode, rejected)
    _validate_section_digests("live_smoke_transcript_refs", section, rejected)
    _validate_timestamp("live_smoke_transcript_refs.started_at", section.get("started_at"), rejected)
    _validate_timestamp("live_smoke_transcript_refs.completed_at", section.get("completed_at"), rejected)
    if section.get("exit_code") != 0:
        rejected.append("live_smoke_transcript_refs.exit_code must be 0")
    if section.get("live_request_executed") is not True:
        rejected.append("live_smoke_transcript_refs.live_request_executed must be true")
    if section.get("non_mock_runtime") is not True:
        rejected.append("live_smoke_transcript_refs.non_mock_runtime must be true")


def _validate_command_digest(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("command_transcript_digest_refs", section, mode, rejected)
    _validate_section_digests("command_transcript_digest_refs", section, rejected)
    if section.get("command_digest_matches_transcript") is not True:
        rejected.append("command_transcript_digest_refs.command_digest_matches_transcript must be true")


def _validate_redaction_scan(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("redaction_secret_scan_refs", section, mode, rejected)
    _validate_section_digests("redaction_secret_scan_refs", section, rejected)
    if section.get("contains_secret_values") is not False:
        rejected.append("redaction_secret_scan_refs.contains_secret_values must be false")
    if section.get("credential_values_recorded") is not False:
        rejected.append("redaction_secret_scan_refs.credential_values_recorded must be false")
    if section.get("scan_passed") is not True:
        rejected.append("redaction_secret_scan_refs.scan_passed must be true")


def _validate_commit_bound_section(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields(prefix, section, mode, rejected)
    _validate_section_digests(prefix, section, rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(f"{prefix}.refs_bind_current_commit must be true")
    if mode == "packet":
        _validate_commit_binding(
            prefix,
            section.get("current_commit_sha"),
            section.get("reviewed_commit_range"),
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
    _validate_ref_fields("strict_bhs_run_linkage", section, mode, rejected)
    _validate_section_digests("strict_bhs_run_linkage", section, rejected)
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_linkage.strict_mode must be true")
    if section.get("exit_code") != 1:
        rejected.append("strict_bhs_run_linkage.exit_code must be 1 while claimable_100 is false")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be a non-empty list")
    elif mode == "packet":
        for index, value in enumerate(refs):
            _require_real_ref(f"strict_bhs_run_linkage.evidence_artifact_refs[{index}]", value, rejected)
    if mode == "packet":
        _validate_commit_binding(
            "strict_bhs_run_linkage",
            section.get("current_commit_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_reviewer(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("reviewer_authority_refs", section, mode, rejected)
    _validate_section_digests("reviewer_authority_refs", section, rejected)
    _validate_timestamp("reviewer_authority_refs.reviewed_at", section.get("reviewed_at"), rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    implementer_id = str(section.get("implementer_id", "")).strip()
    if mode == "packet" and (not reviewer_id or _is_placeholder(reviewer_id) or _looks_mock(reviewer_id)):
        rejected.append("reviewer_authority_refs.reviewer_id must be a real independent reviewer id")
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_authority_refs.reviewer_id must differ from implementer_id")
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append("reviewer_authority_refs.review_status must be a nonclaiming review status")
    if section.get("independent") is not True:
        rejected.append("reviewer_authority_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("reviewer_authority_refs.no_self_review must be true")


def _validate_guardrails(section: Mapping[str, Any], rejected: list[str]) -> None:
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
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_ref_fields(
    prefix: str,
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_ref"):
            path = f"{prefix}.{field}"
            if mode == "template":
                _require_template_placeholder(path, value, rejected)
            else:
                _require_real_ref(path, value, rejected)


def _validate_section_digests(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256") or field in {
            "normalized_transcript_sha256",
            "smoke_transcript_digest_sha256",
            "runtime_probe_digest_sha256",
        }:
            if _is_placeholder(str(value or "")):
                continue
            if not _is_sha256(str(value)):
                rejected.append(f"{prefix}.{field} must be SHA-256")


def _validate_commit_binding(
    prefix: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_text = str(commit_sha or "").strip()
    range_text = str(commit_range or "").strip()
    if commit_text != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current HEAD")
    if range_text != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if _range_head(range_text) and _range_head(range_text) != commit_text:
        rejected.append(f"{prefix}.reviewed_commit_range head must match current_commit_sha")


def _section(
    payload: Mapping[str, Any],
    section_name: str,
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
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}" if prefix else field)


def _require_template_placeholder(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or not _is_placeholder(text):
        rejected.append(f"{path} must be a placeholder in the template")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must reference a real current artifact")
        return
    if _is_disallowed_ref(text):
        rejected.append(f"{path} must not reference placeholder/local/mock/dev proof")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if _is_placeholder(text):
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
            _reject_supplied_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packets")


def _reject_disallowed_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            if str(key).endswith("_ref") or str(key).endswith("_refs"):
                _reject_disallowed_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_disallowed_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_disallowed_ref(value):
        rejected.append(f"{path} must not reference placeholder/local/mock/dev proof")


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
            if normalized in {"review_status", "evidence_status", "status"} and _is_claiming_status(nested):
                rejected.append(f"{nested_path} must not claim passed, approved, score100, or claimable")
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
                "approved score100",
                "bhs100",
                "claimable bhs 100",
                "claimable_100: true",
                "claimable_100=true",
                "claimable_bhs_100: true",
                "claimable_bhs_100=true",
                "official_bhs_score: 100",
                "score100",
                "live smoke succeeded",
                "live smoke complete",
            )
        ):
            rejected.append(f"{path} must not contain live-success, score100, or claimable wording")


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
            if normalized not in SECRET_SAFE_KEYS and any(
                token in normalized for token in SECRET_KEY_TOKENS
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
    elif isinstance(value, str) and any(marker in value for marker in SECRET_VALUE_MARKERS):
        rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    transcript_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    transcript_refs = _mapping(payload.get("live_smoke_transcript_refs"))
    command_refs = _mapping(payload.get("command_transcript_digest_refs"))
    reviewer = _mapping(payload.get("reviewer_authority_refs"))
    runtime = _mapping(payload.get("runtime_model_identity_refs"))
    return asdict(
        LiveSmokeTranscriptAcceptanceResult(
            phase=PHASE_ID,
            scope=scope,
            template_shape_valid=template_shape_valid,
            packet_shape_valid=packet_shape_valid,
            transcript_refs_complete=transcript_refs_complete,
            reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
            reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
            transcript_artifact_ref=str(transcript_refs.get("transcript_artifact_ref", "")),
            command_transcript_binding_ref=str(
                command_refs.get("command_transcript_binding_ref", "")
            ),
            reviewer_id=str(reviewer.get("reviewer_id", "")),
            model_id=str(runtime.get("model_id", "")),
            official_bhs_score=0,
            claimable_100=False,
            claimable_bhs_100=False,
            local_shape_validation_can_raise_official_bhs=False,
            missing=list(missing),
            rejected=list(dict.fromkeys(rejected)),
            remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
        )
    )




def _is_sha256(value: str) -> bool:
    lowered = value.strip().lower()
    return bool(SHA256_RE.fullmatch(lowered)) and len(set(lowered)) > 1


def _range_head(value: str) -> str:
    if ".." not in value:
        return ""
    return value.rsplit("..", 1)[1].strip()


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        not lowered
        or lowered.startswith("<")
        or lowered.endswith(">")
        or any(marker in lowered for marker in ("placeholder", "path-to-", "replace-me", "tbd", "todo"))
    )


def _is_disallowed_ref(value: str) -> bool:
    lowered = value.casefold()
    if _is_placeholder(lowered):
        return True
    parsed = urlparse(lowered)
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return True
    segments = [segment for segment in re.split(r"[\\/]+", parsed.path or lowered) if segment]
    disallowed_exact = {"dev", "fixture", "fixtures", "localhost", "mock", "mocks", "tmp"}
    return any(
        segment in disallowed_exact
        or segment.startswith(("dev-", "dev_", "mock-", "mock_", "fixture-", "fixture_"))
        or segment.endswith(("-dev", "_dev"))
        for segment in segments
    )


def _looks_mock(value: str) -> bool:
    lowered = value.strip().casefold()
    if lowered in MOCK_PROVIDER_IDS or lowered in MOCK_MODEL_IDS:
        return True
    tokens = {token for token in re.split(r"[\W_]+", lowered) if token}
    return bool(tokens & {"mock", "fake", "fixture", "example"})


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in {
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


def _boolean_claim_keys() -> set[str]:
    return {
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
    }


def _score_claim_keys() -> set[str]:
    return {"official_bhs_score", "bhs_score", "phase_score", "score"}
