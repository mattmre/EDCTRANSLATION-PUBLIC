"""PHASE-39 supply-chain runtime provenance packet validation.

This module validates a non-evidence template and supplied PHASE-39 packet
shapes. It does not verify signatures, run scanners, authenticate registries,
inspect model bytes, query GPUs, mutate scorecards, or make BHS 100 claimable.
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


PHASE_ID = "PHASE-39"
TEMPLATE_ARTIFACT_TYPE = "phase39_supply_chain_runtime_provenance_packet_template"
REAL_ARTIFACT_TYPE = "phase39_supply_chain_runtime_provenance_packet"
TEMPLATE_SCHEMA_VERSION = "phase39.supply_chain_runtime_provenance_packet_template.v1"
REAL_SCHEMA_VERSION = "phase39.supply_chain_runtime_provenance_packet.v1"

REQUIRED_SECTIONS = (
    "reviewed_sbom_refs",
    "image_digest_signature_refs",
    "vulnerability_scan_refs",
    "build_provenance_slsa_refs",
    "base_image_digest_refs",
    "model_provenance_refs",
    "gpu_runtime_provenance_refs",
    "registry_attestation_refs",
    "current_commit_range_refs",
    "pr_check_refs",
    "aggregate_ledger_refs",
    "source_tier_refs",
    "retention_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
    "independent_reviewer_refs",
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
    "image_ref",
    "image_digest",
    "captured_at",
    "freshness_checked_at",
    "sections",
    "claimability_guardrails",
    "required_before_phase39_close",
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
    "reviewed_sbom_refs": (
        "sbom_ref",
        "sbom_sha256",
        "sbom_format",
        "image_digest",
        "generated_by",
        "package_count",
        "sbom_reviewed",
        "reviewer_ref",
        "reviewed_by",
        "reviewed_at",
    ),
    "image_digest_signature_refs": (
        "image_ref",
        "image_digest",
        "signature_ref",
        "signature_sha256",
        "signing_identity_ref",
        "signature_verification_ref",
        "verification_transcript_ref",
        "verified_digest",
        "signature_reviewed",
        "verified_at",
        "verified_by",
    ),
    "vulnerability_scan_refs": (
        "scan_ref",
        "scan_sha256",
        "scanner",
        "scanner_version",
        "scan_environment",
        "scanned_image_ref",
        "scanned_digest",
        "critical_count",
        "high_count",
        "policy_result",
        "scan_review_ref",
        "scan_reviewed",
        "scanned_at",
        "reviewed_by",
    ),
    "build_provenance_slsa_refs": (
        "build_provenance_ref",
        "build_provenance_sha256",
        "slsa_attestation_ref",
        "slsa_attestation_sha256",
        "slsa_level",
        "builder_identity_ref",
        "source_repository_ref",
        "build_subject_digest",
        "build_reviewed",
        "reviewed_at",
    ),
    "base_image_digest_refs": (
        "base_image_ref",
        "base_image_digest",
        "base_sbom_ref",
        "base_signature_ref",
        "base_vulnerability_scan_ref",
        "base_review_ref",
        "base_image_reviewed",
        "reviewed_at",
    ),
    "model_provenance_refs": (
        "model_id",
        "model_artifact_ref",
        "model_provenance_ref",
        "model_provenance_sha256",
        "weights_sha256",
        "model_sbom_ref",
        "model_sbom_sha256",
        "model_license_review_ref",
        "model_quality_ref",
        "source_model_ref",
        "model_card_ref",
        "final_provenance_kind",
        "model_provenance_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "gpu_runtime_provenance_refs": (
        "cluster_context_ref",
        "namespace",
        "worker_pod_ref",
        "gpu_node_ref",
        "gpu_model",
        "gpu_count",
        "driver_version",
        "device_plugin_version",
        "nvidia_smi_ref",
        "runtime_smoke_ref",
        "pod_spec_ref",
        "runtime_provenance_ref",
        "runtime_provenance_sha256",
        "scheduled_with_gpu_limit",
        "non_mock_runtime",
        "gpu_runtime_reviewed",
        "reviewed_at",
        "reviewed_by",
    ),
    "registry_attestation_refs": (
        "registry",
        "registry_attestation_ref",
        "registry_attestation_sha256",
        "registry_policy_ref",
        "immutable_tag_policy_ref",
        "admission_policy_ref",
        "registry_scan_ref",
        "registry_attestation_reviewed",
        "reviewed_at",
    ),
    "current_commit_range_refs": (
        "current_commit_sha",
        "current_commit_range",
        "repository_remote_ref",
        "git_status_ref",
        "range_binding_ref",
        "range_binding_sha256",
        "range_includes_current_commit",
        "reviewed_at",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_review_ref",
        "check_run_ref",
        "required_checks_ref",
        "checks_summary_sha256",
        "checks_passed",
        "checks_reviewed",
        "reviewed_at",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_delta_ref",
        "ledger_review_ref",
        "strict_bhs_run_ref",
        "refs_bind_current_commit",
        "reviewed_at",
    ),
    "source_tier_refs": (
        "source_tier_ref",
        "source_tier_sha256",
        "backing_rule_ref",
        "backing_rule_sha256",
        "reviewed_sources_ref",
        "source_tier_reviewed",
        "reviewed_at",
    ),
    "retention_refs": (
        "retention_policy_ref",
        "retention_manifest_ref",
        "retention_manifest_sha256",
        "artifact_storage_ref",
        "expires_at",
        "retention_review_ref",
        "immutable_retention",
        "retention_reviewed",
        "reviewed_at",
    ),
    "command_transcripts_digests": ("items",),
    "redaction_scan_refs": (
        "redaction_scan_ref",
        "redaction_scan_sha256",
        "scanned_refs",
        "scan_result",
        "no_secret_like_keys_found",
        "scanner_version",
        "scanned_at",
    ),
    "independent_reviewer_refs": (
        "reviewer_id",
        "reviewer_identity_ref",
        "reviewer_independent",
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
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
REAL_REVIEW_STATUSES = frozenset(
    {
        "approved-with-conditions",
        "manual-reviewed",
        "reviewed-approved",
        "scan-reviewed",
        "verified-reviewed",
    }
)
ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "external_runtime_provenance_packet_shape_only",
        "local_runtime_provenance_packet_shape_only",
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
        "signed",
        "valid",
        "validated",
        "verified",
    }
)
CLAIMING_TEXT_MARKERS = frozenset(
    {"bhs 100", "bhs100", "claimable", "score100"}
)
FAKE_OR_PLACEHOLDER_MARKERS = frozenset(
    {"dev-only", "fake", "mock", "placeholder", "sample", "tbd", "todo"}
)
LOCAL_OR_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "local", "localhost", "mock", "test"}
)
ALLOWED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
BLOCKED_IDENTITIES = frozenset(
    {
        "approver",
        "fake",
        "fake-reviewer",
        "independent-reviewer",
        "operator",
        "reviewer",
        "self",
        "security",
        "tbd",
        "todo",
        "unknown",
    }
)
REVIEWED_POLICY_RESULTS = frozenset(
    {"approved-reviewed", "no-critical-reviewed", "passed-reviewed"}
)
REDACTION_SCAN_RESULTS = frozenset({"clean", "no-secrets-found", "reviewed-clean"})
FINAL_MODEL_PROVENANCE_KINDS = frozenset(
    {
        "reviewed_model_registry_provenance",
        "reviewed_supplier_provenance",
        "reviewed_weights_slsa_sbom",
    }
)

REQUIRED_COMMAND_NAMES = frozenset(
    {
        "aggregate_ledger_binding",
        "base_image_digest_review",
        "build_provenance_slsa_review",
        "current_commit_range_binding",
        "gpu_runtime_provenance_review",
        "image_signature_verification",
        "independent_reviewer_review",
        "model_provenance_review",
        "pr_check_review",
        "redaction_scan",
        "registry_attestation_review",
        "retention_review",
        "sbom_generation_review",
        "source_tier_review",
        "vulnerability_scan_review",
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
        "no_secret_like_keys_found",
    }
)

SUPPLY_CHAIN_RUNTIME_PROVENANCE_BLOCKERS = (
    "Template is non-evidence and cannot satisfy PHASE-39.",
    "Reviewed SBOM refs for the exact image digest are required.",
    "Reviewed image digest and signature verification refs are required.",
    "Reviewed vulnerability scan refs with zero critical findings are required.",
    "Reviewed build provenance and SLSA attestation refs are required.",
    "Reviewed base image digest, SBOM, signature, and scan refs are required.",
    "Reviewed model provenance beyond a model card is required.",
    "Reviewed GPU runtime provenance from a non-mock scheduled worker is required.",
    "Reviewed registry attestation and immutable policy refs are required.",
    "Current commit/range, PR/check, aggregate/ledger, and source-tier refs are required.",
    "Retention, redacted command transcript digests, redaction scan, and independent reviewer refs are required.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
)


def phase39_supply_chain_runtime_provenance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-39 runtime provenance packet shape contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "supply_chain_runtime_provenance_packet_shape_validation",
        "shells_out": False,
        "runs_image_builds": False,
        "runs_scanners": False,
        "verifies_signatures": False,
        "queries_registry": False,
        "queries_gpu_runtime": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_sections": list(REQUIRED_SECTIONS),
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
            phase39_supply_chain_runtime_provenance_packet_blockers()
        ),
    }


def phase39_supply_chain_runtime_provenance_packet_blockers() -> list[str]:
    """Return blockers that remain until reviewed PHASE-39 artifacts exist."""

    return list(SUPPLY_CHAIN_RUNTIME_PROVENANCE_BLOCKERS)


def phase39_supply_chain_runtime_provenance_packet_summary() -> dict[str, Any]:
    """Return a nonclaiming summary for this validator slice."""

    return {
        "phase": PHASE_ID,
        "scope": "phase39_supply_chain_runtime_provenance_packet_summary",
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": "typed local shape validation only; reviewed real supply-chain, model, and GPU provenance evidence is still required",
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_runtime_provenance_packet_blockers()
        ),
    }


def load_phase39_supply_chain_runtime_provenance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-39 runtime provenance packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase39_supply_chain_runtime_provenance_packet(
        payload,
        **kwargs,
    )


def validate_phase39_supply_chain_runtime_provenance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-39 template or supplied packet shape.

    A valid supplied packet confirms local field consistency only. It still
    cannot prove that the referenced artifacts are real, reviewed, retained, or
    sufficient for an official BHS score.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            provenance_packet_shape_valid=False,
            payload={},
            missing=[],
            rejected=["PHASE-39 runtime provenance packet must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    real_packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
        expected_bhk_version=expected_bhk_version,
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
    if not _string_list(payload.get("required_before_phase39_close")):
        rejected.append("required_before_phase39_close must be a non-empty list")

    if real_packet_mode:
        _validate_real_section_consistency(
            payload,
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )
        _validate_real_reference_fields(payload, rejected=rejected)
        _reject_invalid_digest_fields(payload, rejected=rejected)

    _reject_recursive_overclaims(
        payload,
        template_only=template_only,
        real_packet_mode=real_packet_mode,
        rejected=rejected,
    )
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        provenance_packet_shape_valid=real_packet_mode and not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    current_commit_sha: str,
    current_commit_range: str,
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
                "evidence_status must be external_runtime_provenance_packet_shape_only "
                "or local_runtime_provenance_packet_shape_only"
            )
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
        if _is_local_or_dev_environment(str(payload.get("environment", ""))):
            rejected.append("environment must not be localhost, local, mock, test, or dev")
        _validate_commit_binding_fields(
            "top-level",
            str(payload.get("current_commit_sha", "")),
            str(payload.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_immutable_image_ref(
            "image_ref",
            payload.get("image_ref"),
            expected_digest=str(payload.get("image_digest", "")),
            rejected=rejected,
        )
        _validate_digest_ref(
            "image_digest",
            payload.get("image_digest"),
            rejected=rejected,
        )
        if not _parse_timestamp(str(payload.get("captured_at", ""))):
            rejected.append("captured_at must be ISO-8601")
        if not _parse_timestamp(str(payload.get("freshness_checked_at", ""))):
            rejected.append("freshness_checked_at must be ISO-8601")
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
    for field in (
        *REQUIRED_COMMON_SECTION_FIELDS,
        *SECTION_REQUIRED_FIELDS[section_name],
    ):
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if template_only:
        if status not in TEMPLATE_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
            )
        _validate_template_placeholders(
            f"sections.{section_name}",
            section,
            rejected=rejected,
        )
    elif real_packet_mode:
        if status not in REAL_REVIEW_STATUSES:
            rejected.append(
                f"sections.{section_name}.status must be one of {sorted(REAL_REVIEW_STATUSES)}"
            )
        if status.casefold() in CLAIMING_STATUSES:
            rejected.append(f"sections.{section_name}.status must not claim evidence")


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
        "supply_chain_claimed",
        "model_gpu_provenance_claimed",
        "independent_review_claimed",
        "aggregate_ledger_score_claimed",
        "contains_secret_values",
    )
    score_fields = ("official_bhs_score", "phase39_score_claimed")
    true_fields = (
        "requires_real_reviewed_supply_chain_artifacts",
        "requires_model_gpu_runtime_provenance",
        "requires_independent_manual_review",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_mutable_image_refs",
        "reject_model_card_only_final_provenance",
        "reject_local_mock_dev_scans",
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


def _validate_real_section_consistency(
    payload: Mapping[str, Any],
    sections: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    expected_image_digest = str(payload.get("image_digest", "")).strip()
    _validate_reviewed_sbom_refs(
        _mapping(sections.get("reviewed_sbom_refs")),
        expected_image_digest=expected_image_digest,
        rejected=rejected,
    )
    _validate_image_digest_signature_refs(
        _mapping(sections.get("image_digest_signature_refs")),
        expected_image_digest=expected_image_digest,
        rejected=rejected,
    )
    _validate_vulnerability_scan_refs(
        _mapping(sections.get("vulnerability_scan_refs")),
        expected_image_digest=expected_image_digest,
        rejected=rejected,
    )
    _validate_build_provenance_slsa_refs(
        _mapping(sections.get("build_provenance_slsa_refs")),
        expected_image_digest=expected_image_digest,
        rejected=rejected,
    )
    _validate_base_image_digest_refs(
        _mapping(sections.get("base_image_digest_refs")),
        rejected=rejected,
    )
    _validate_model_provenance_refs(
        _mapping(sections.get("model_provenance_refs")),
        rejected=rejected,
    )
    _validate_gpu_runtime_provenance_refs(
        _mapping(sections.get("gpu_runtime_provenance_refs")),
        rejected=rejected,
    )
    _validate_reviewed_bool(
        "sections.registry_attestation_refs.registry_attestation_reviewed",
        _mapping(sections.get("registry_attestation_refs")).get(
            "registry_attestation_reviewed"
        ),
        rejected=rejected,
    )
    _validate_current_commit_range_refs(
        _mapping(sections.get("current_commit_range_refs")),
        current_commit_sha=current_commit_sha or str(payload.get("current_commit_sha", "")),
        current_commit_range=current_commit_range
        or str(payload.get("current_commit_range", "")),
        rejected=rejected,
    )
    _validate_pr_check_refs(_mapping(sections.get("pr_check_refs")), rejected=rejected)
    _validate_aggregate_ledger_refs(
        _mapping(sections.get("aggregate_ledger_refs")),
        rejected=rejected,
    )
    _validate_reviewed_bool(
        "sections.source_tier_refs.source_tier_reviewed",
        _mapping(sections.get("source_tier_refs")).get("source_tier_reviewed"),
        rejected=rejected,
    )
    _validate_retention_refs(_mapping(sections.get("retention_refs")), rejected=rejected)
    _validate_command_transcripts_digests(
        _mapping(sections.get("command_transcripts_digests")).get("items"),
        missing=missing,
        rejected=rejected,
    )
    _validate_redaction_scan_refs(
        _mapping(sections.get("redaction_scan_refs")),
        rejected=rejected,
    )
    _validate_independent_reviewer_refs(
        _mapping(sections.get("independent_reviewer_refs")),
        current_commit_sha=current_commit_sha or str(payload.get("current_commit_sha", "")),
        current_commit_range=current_commit_range
        or str(payload.get("current_commit_range", "")),
        rejected=rejected,
    )


def _validate_reviewed_sbom_refs(
    section: Mapping[str, Any],
    *,
    expected_image_digest: str,
    rejected: list[str],
) -> None:
    prefix = "sections.reviewed_sbom_refs"
    _validate_digest_ref(f"{prefix}.image_digest", section.get("image_digest"), rejected=rejected)
    if str(section.get("image_digest", "")).strip() != expected_image_digest:
        rejected.append(f"{prefix}.image_digest must match top-level image_digest")
    _validate_sha256(f"{prefix}.sbom_sha256", section.get("sbom_sha256"), rejected=rejected)
    package_count = _int_value(section.get("package_count"))
    if package_count is None or package_count < 1:
        rejected.append(f"{prefix}.package_count must be a positive integer")
    _validate_reviewed_bool(f"{prefix}.sbom_reviewed", section.get("sbom_reviewed"), rejected=rejected)


def _validate_image_digest_signature_refs(
    section: Mapping[str, Any],
    *,
    expected_image_digest: str,
    rejected: list[str],
) -> None:
    prefix = "sections.image_digest_signature_refs"
    _validate_immutable_image_ref(
        f"{prefix}.image_ref",
        section.get("image_ref"),
        expected_digest=expected_image_digest,
        rejected=rejected,
    )
    for field in ("image_digest", "verified_digest"):
        _validate_digest_ref(f"{prefix}.{field}", section.get(field), rejected=rejected)
        if str(section.get(field, "")).strip() != expected_image_digest:
            rejected.append(f"{prefix}.{field} must match top-level image_digest")
    _validate_sha256(
        f"{prefix}.signature_sha256",
        section.get("signature_sha256"),
        rejected=rejected,
    )
    _validate_reviewed_bool(
        f"{prefix}.signature_reviewed",
        section.get("signature_reviewed"),
        rejected=rejected,
    )


def _validate_vulnerability_scan_refs(
    section: Mapping[str, Any],
    *,
    expected_image_digest: str,
    rejected: list[str],
) -> None:
    prefix = "sections.vulnerability_scan_refs"
    _validate_sha256(f"{prefix}.scan_sha256", section.get("scan_sha256"), rejected=rejected)
    _validate_immutable_image_ref(
        f"{prefix}.scanned_image_ref",
        section.get("scanned_image_ref"),
        expected_digest=expected_image_digest,
        rejected=rejected,
    )
    _validate_digest_ref(
        f"{prefix}.scanned_digest",
        section.get("scanned_digest"),
        rejected=rejected,
    )
    if str(section.get("scanned_digest", "")).strip() != expected_image_digest:
        rejected.append(f"{prefix}.scanned_digest must match top-level image_digest")
    if _is_local_or_dev_environment(str(section.get("scan_environment", ""))):
        rejected.append(f"{prefix}.scan_environment must not be local, mock, test, or dev")
    critical_count = _int_value(section.get("critical_count"))
    high_count = _int_value(section.get("high_count"))
    if critical_count != 0:
        rejected.append(f"{prefix}.critical_count must be 0")
    if high_count is None or high_count < 0:
        rejected.append(f"{prefix}.high_count must be a non-negative integer")
    if str(section.get("policy_result", "")).strip() not in REVIEWED_POLICY_RESULTS:
        rejected.append(f"{prefix}.policy_result must be reviewed, not a bare pass")
    _validate_reviewed_bool(f"{prefix}.scan_reviewed", section.get("scan_reviewed"), rejected=rejected)


def _validate_build_provenance_slsa_refs(
    section: Mapping[str, Any],
    *,
    expected_image_digest: str,
    rejected: list[str],
) -> None:
    prefix = "sections.build_provenance_slsa_refs"
    _validate_sha256(
        f"{prefix}.build_provenance_sha256",
        section.get("build_provenance_sha256"),
        rejected=rejected,
    )
    _validate_sha256(
        f"{prefix}.slsa_attestation_sha256",
        section.get("slsa_attestation_sha256"),
        rejected=rejected,
    )
    _validate_digest_ref(
        f"{prefix}.build_subject_digest",
        section.get("build_subject_digest"),
        rejected=rejected,
    )
    if str(section.get("build_subject_digest", "")).strip() != expected_image_digest:
        rejected.append(f"{prefix}.build_subject_digest must match top-level image_digest")
    _validate_reviewed_bool(f"{prefix}.build_reviewed", section.get("build_reviewed"), rejected=rejected)


def _validate_base_image_digest_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.base_image_digest_refs"
    _validate_immutable_image_ref(
        f"{prefix}.base_image_ref",
        section.get("base_image_ref"),
        expected_digest=str(section.get("base_image_digest", "")),
        rejected=rejected,
    )
    _validate_digest_ref(
        f"{prefix}.base_image_digest",
        section.get("base_image_digest"),
        rejected=rejected,
    )
    _validate_reviewed_bool(
        f"{prefix}.base_image_reviewed",
        section.get("base_image_reviewed"),
        rejected=rejected,
    )


def _validate_model_provenance_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.model_provenance_refs"
    for field in ("model_provenance_sha256", "weights_sha256", "model_sbom_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected=rejected)
    final_kind = str(section.get("final_provenance_kind", "")).strip()
    if final_kind == "model_card_only":
        rejected.append(f"{prefix}.final_provenance_kind must not be model_card_only")
    elif final_kind not in FINAL_MODEL_PROVENANCE_KINDS:
        rejected.append(f"{prefix}.final_provenance_kind is not an approved final provenance kind")
    if str(section.get("model_provenance_ref", "")).strip() == str(
        section.get("model_card_ref", "")
    ).strip():
        rejected.append(f"{prefix}.model_provenance_ref must not be only the model card")
    _validate_reviewed_bool(
        f"{prefix}.model_provenance_reviewed",
        section.get("model_provenance_reviewed"),
        rejected=rejected,
    )


def _validate_gpu_runtime_provenance_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.gpu_runtime_provenance_refs"
    _validate_sha256(
        f"{prefix}.runtime_provenance_sha256",
        section.get("runtime_provenance_sha256"),
        rejected=rejected,
    )
    gpu_count = _int_value(section.get("gpu_count"))
    if gpu_count is None or gpu_count < 1:
        rejected.append(f"{prefix}.gpu_count must be a positive integer")
    if section.get("scheduled_with_gpu_limit") is not True:
        rejected.append(f"{prefix}.scheduled_with_gpu_limit must be true")
    if section.get("non_mock_runtime") is not True:
        rejected.append(f"{prefix}.non_mock_runtime must be true")
    _validate_reviewed_bool(
        f"{prefix}.gpu_runtime_reviewed",
        section.get("gpu_runtime_reviewed"),
        rejected=rejected,
    )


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
    _validate_sha256(
        f"{prefix}.range_binding_sha256",
        section.get("range_binding_sha256"),
        rejected=rejected,
    )
    if section.get("range_includes_current_commit") is not True:
        rejected.append(f"{prefix}.range_includes_current_commit must be true")


def _validate_pr_check_refs(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    prefix = "sections.pr_check_refs"
    _validate_sha256(
        f"{prefix}.checks_summary_sha256",
        section.get("checks_summary_sha256"),
        rejected=rejected,
    )
    if section.get("checks_passed") is not True:
        rejected.append(f"{prefix}.checks_passed must be true")
    if section.get("checks_reviewed") is not True:
        rejected.append(f"{prefix}.checks_reviewed must be true")


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = "sections.aggregate_ledger_refs"
    for field in ("aggregate_breakdown_sha256", "bhs_ledger_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected=rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(f"{prefix}.refs_bind_current_commit must be true")


def _validate_retention_refs(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    prefix = "sections.retention_refs"
    _validate_sha256(
        f"{prefix}.retention_manifest_sha256",
        section.get("retention_manifest_sha256"),
        rejected=rejected,
    )
    if section.get("immutable_retention") is not True:
        rejected.append(f"{prefix}.immutable_retention must be true")
    if section.get("retention_reviewed") is not True:
        rejected.append(f"{prefix}.retention_reviewed must be true")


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
        for field in ("command_sha256", "transcript_sha256"):
            _validate_sha256(f"{prefix}.{field}", item.get(field), rejected=rejected)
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
    _validate_sha256(
        f"{prefix}.redaction_scan_sha256",
        section.get("redaction_scan_sha256"),
        rejected=rejected,
    )
    scanned_refs = section.get("scanned_refs")
    if not isinstance(scanned_refs, list) or not scanned_refs:
        rejected.append(f"{prefix}.scanned_refs must be a non-empty list")
    if str(section.get("scan_result", "")).strip() not in REDACTION_SCAN_RESULTS:
        rejected.append(f"{prefix}.scan_result must be clean")
    if section.get("no_secret_like_keys_found") is not True:
        rejected.append(f"{prefix}.no_secret_like_keys_found must be true")


def _validate_independent_reviewer_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = "sections.independent_reviewer_refs"
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if _is_fake_identity(reviewer_id):
        rejected.append(f"{prefix}.reviewer_id is not independent")
    if section.get("reviewer_independent") is not True:
        rejected.append(f"{prefix}.reviewer_independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append(f"{prefix}.no_self_review must be true")
    if section.get("blockers_acknowledged") is not True:
        rejected.append(f"{prefix}.blockers_acknowledged must be true")
    if str(section.get("reviewer_separation", "")).strip() not in ALLOWED_REVIEWER_SEPARATIONS:
        rejected.append(f"{prefix}.reviewer_separation is not an approved separation")
    _validate_commit_binding_fields(
        prefix,
        str(section.get("reviewed_commit_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
        commit_field="reviewed_commit_sha",
        range_field="reviewed_commit_range",
    )
    for field in ("manual_review_sha256", "score_artifact_sha256"):
        _validate_sha256(f"{prefix}.{field}", section.get(field), rejected=rejected)
    if len(str(section.get("disproof_attempt_summary", "")).strip()) < 30:
        rejected.append(f"{prefix}.disproof_attempt_summary must summarize review attempts")


def _validate_reviewed_bool(path: str, value: Any, *, rejected: list[str]) -> None:
    if value is not True:
        rejected.append(f"{path} must be true")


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
            placeholder_key = (
                lowered in {"artifact_ref", "review_ref"}
                or lowered.endswith("_digest")
                or lowered.endswith("_ref")
                or lowered.endswith("_refs")
                or lowered.endswith("_sha256")
            )
            if placeholder_key:
                _require_placeholder(nested_prefix, nested, rejected=rejected)
            _validate_template_placeholders(nested_prefix, nested, rejected=rejected)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(
                f"{prefix}[{index}]",
                nested,
                rejected=rejected,
            )


def _require_placeholder(path: str, value: Any, *, rejected: list[str]) -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _require_placeholder(f"{path}[{index}]", item, rejected=rejected)
        return
    text = str(value or "").strip()
    if text and not _is_placeholder(text):
        rejected.append(f"{path} must be a placeholder in a template")


def _validate_real_reference_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            reference_key = (
                lowered in {"artifact_ref", "image_ref", "review_ref"}
                or lowered.endswith("_ref")
                or lowered.endswith("_refs")
            )
            if reference_key:
                _validate_real_ref(nested_path, nested, rejected=rejected)
            _validate_real_reference_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_real_reference_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _validate_real_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_real_ref(f"{path}[{index}]", item, rejected=rejected)
        return
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_tbd(text):
        rejected.append(f"{path} must reference a reviewed real artifact, not a placeholder")
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template as evidence")
    _reject_bad_reference_string(path, text, rejected=rejected)


def _validate_immutable_image_ref(
    path: str,
    value: Any,
    *,
    expected_digest: str = "",
    rejected: list[str],
) -> None:
    text = str(value or "").strip()
    if not text:
        return
    lowered = text.casefold()
    if ":latest" in lowered or lowered.endswith("/latest"):
        rejected.append(f"{path} must not use the mutable latest tag")
    if "@sha256:" not in lowered:
        rejected.append(f"{path} must be pinned by immutable sha256 digest")
        return
    digest = "sha256:" + text.rsplit("@sha256:", 1)[1].split("/", 1)[0]
    if not _is_sha256_ref(digest):
        rejected.append(f"{path} image digest must be SHA-256")
    expected = expected_digest.strip()
    if expected and digest != expected:
        rejected.append(f"{path} digest must match expected digest")


def _validate_commit_binding_fields(
    prefix: str,
    commit_sha: str,
    commit_range: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
    commit_field: str = "current_commit_sha",
    range_field: str = "current_commit_range",
) -> None:
    commit_sha = commit_sha.strip()
    commit_range = commit_range.strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.{commit_field} must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.{commit_field} does not match current HEAD")
    if ".." not in commit_range:
        rejected.append(f"{prefix}.{range_field} must contain '..'")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.{range_field} does not match current range")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{prefix}.{range_field} must bind {commit_field}")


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
                "aggregate_ledger_score_claimed",
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "final_claimable",
                "independent_review_claimed",
                "model_gpu_provenance_claimed",
                "production_or_live_evidence_claimed",
                "supply_chain_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered) and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                (lowered.endswith("status") or lowered.endswith("result"))
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use bare claiming language")
            if isinstance(nested, str):
                nested_text = nested.strip()
                nested_lower = nested_text.casefold()
                if real_packet_mode:
                    if any(marker in nested_lower for marker in CLAIMING_TEXT_MARKERS):
                        rejected.append(f"{nested_path} must not claim BHS 100 or claimability")
                    if _is_placeholder_or_tbd(nested_text):
                        rejected.append(f"{nested_path} must not be a placeholder")
                    if _is_template_ref(nested_text):
                        rejected.append(f"{nested_path} must not reference template evidence")
                    if any(marker in nested_lower for marker in FAKE_OR_PLACEHOLDER_MARKERS):
                        rejected.append(
                            f"{nested_path} must not contain fake/mock/dev/template markers"
                        )
                elif template_only and lowered == "status" and nested_lower in CLAIMING_STATUSES:
                    rejected.append(f"{nested_path} must not claim current evidence")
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


def _reject_invalid_digest_fields(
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
            if lowered.endswith("_sha256") or lowered == "sha256":
                _validate_sha256(nested_path, nested, rejected=rejected)
            elif lowered in {
                "base_image_digest",
                "build_subject_digest",
                "image_digest",
                "scanned_digest",
                "verified_digest",
            }:
                _validate_digest_ref(nested_path, nested, rejected=rejected)
            _reject_invalid_digest_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_invalid_digest_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _validate_sha256(path: str, value: Any, *, rejected: list[str]) -> None:
    if not _is_sha256_ref(str(value or "")):
        rejected.append(f"{path} must be SHA-256")


def _validate_digest_ref(path: str, value: Any, *, rejected: list[str]) -> None:
    if not str(value or "").strip().startswith("sha256:"):
        rejected.append(f"{path} must be sha256:<64 hex chars>")
        return
    if not _is_sha256_ref(str(value or "")):
        rejected.append(f"{path} must be sha256:<64 hex chars>")


def _reject_bad_reference_string(
    path: str,
    value: str,
    *,
    rejected: list[str],
) -> None:
    lowered = value.strip().casefold()
    if any(token in lowered for token in ("localhost", "127.0.0.1", "::1", "dev-only")):
        rejected.append(f"{path} must not reference localhost or dev-only targets")
    if lowered.startswith(("dev://", "file://", "local://", "mock://")):
        rejected.append(f"{path} must not reference local, mock, file, or dev targets")
    parsed = urlparse(value)
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _result(
    *,
    template_shape_valid: bool,
    provenance_packet_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    sections = _mapping(payload.get("sections"))
    image_signature = _mapping(sections.get("image_digest_signature_refs"))
    model = _mapping(sections.get("model_provenance_refs"))
    gpu = _mapping(sections.get("gpu_runtime_provenance_refs"))
    reviewer = _mapping(sections.get("independent_reviewer_refs"))
    summary = phase39_supply_chain_runtime_provenance_packet_summary()
    return {
        "phase": PHASE_ID,
        "scope": "phase39_supply_chain_runtime_provenance_packet_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "real_artifact_type": REAL_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "real_schema_version": REAL_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "provenance_packet_shape_valid": provenance_packet_shape_valid,
        "shape_only_valid": provenance_packet_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "image_ref": str(payload.get("image_ref", "")),
        "image_digest": str(payload.get("image_digest", "")),
        "signature_ref": str(image_signature.get("signature_ref", "")),
        "model_provenance_ref": str(model.get("model_provenance_ref", "")),
        "gpu_runtime_provenance_ref": str(gpu.get("runtime_provenance_ref", "")),
        "reviewer_id": str(reviewer.get("reviewer_id", "")),
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_supply_chain": False,
        "helper_claims_model_gpu_provenance": False,
        "helper_claims_independent_review": False,
        "helper_claims_ledger_score": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "summary": summary,
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_runtime_provenance_packet_blockers()
        ),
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
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    return text.startswith("<") and text.endswith(">")


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {
        "",
        "placeholder",
        "tbd",
        "todo",
        "unknown",
    }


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
    if not lowered or _is_placeholder(value):
        return True
    if lowered in BLOCKED_IDENTITIES:
        return True
    return "fake" in lowered or "placeholder" in lowered or lowered.startswith("example")


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase39_bhs_score",
        "phase39_score_claimed",
        "production_live_score",
    } or key.endswith("_score")
