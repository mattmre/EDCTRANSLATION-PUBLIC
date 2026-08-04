"""PHASE-39 current-HEAD release provenance closure packet validation.

This module validates a local JSON shape for PHASE-39 image supply-chain,
model, GPU, registry, command, ledger, PR/check, and independent-review
provenance. It is deliberately fail-closed and nonclaiming: it does not
dereference artifacts, verify signatures, run scanners, query registries or GPU
runtimes, authenticate reviewers, update score artifacts, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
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


PHASE_ID = "PHASE-39"
TEMPLATE_ARTIFACT_TYPE = (
    "phase39_supply_chain_current_head_release_provenance_closure_"
    "acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase39_supply_chain_current_head_release_provenance_closure_"
    "acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase39.supply_chain_current_head_release_provenance_closure_"
    "acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase39.supply_chain_current_head_release_provenance_closure_"
    "acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
CURRENT_PHASE39_SCORE_CONTEXT = 82

COMMON_CURRENT_HEAD_FIELDS = (
    "status",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
)
REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "release_subject",
    "reviewed_sbom_refs",
    "image_digest_signature_refs",
    "vulnerability_scan_refs",
    "slsa_build_provenance_refs",
    "model_provenance_refs",
    "gpu_runtime_provenance_refs",
    "registry_attestation_refs",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_refs",
    "freshness_policy",
    "claimability_guardrails",
    "remaining_blockers",
)
SECTION_REQUIRED_FIELDS = {
    "release_subject": (
        "repository",
        "branch",
        "current_head_sha",
        "reviewed_commit_range",
        "generated_at",
        "release_ref",
        "release_manifest_ref",
        "release_manifest_sha256",
        "image_ref",
        "image_digest",
        "binding_status",
    ),
    "reviewed_sbom_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "sbom_ref",
        "sbom_sha256",
        "sbom_format",
        "image_ref",
        "image_digest",
        "package_count",
        "reviewer_ref",
        "review_ref",
        "review_sha256",
        "reviewed",
    ),
    "image_digest_signature_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "image_ref",
        "image_digest",
        "signature_ref",
        "signature_sha256",
        "signing_identity_ref",
        "verification_transcript_ref",
        "verified_digest",
        "immutable_digest",
        "signature_verified",
        "reviewed",
    ),
    "vulnerability_scan_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "scanner",
        "scanner_version",
        "scan_ref",
        "scan_sha256",
        "scanned_image_ref",
        "scanned_digest",
        "critical_count",
        "high_count",
        "policy_result",
        "scan_environment",
        "review_ref",
        "review_sha256",
        "reviewed",
    ),
    "slsa_build_provenance_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "build_provenance_ref",
        "build_provenance_sha256",
        "slsa_attestation_ref",
        "slsa_attestation_sha256",
        "slsa_level",
        "builder_identity_ref",
        "source_repository_ref",
        "build_subject_digest",
        "reviewed",
    ),
    "model_provenance_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "model_id",
        "model_artifact_ref",
        "model_artifact_sha256",
        "model_provenance_ref",
        "model_provenance_sha256",
        "weights_sha256",
        "model_sbom_ref",
        "model_sbom_sha256",
        "model_license_review_ref",
        "model_quality_ref",
        "model_card_ref",
        "final_provenance_kind",
        "reviewed",
    ),
    "gpu_runtime_provenance_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "cluster_context_ref",
        "namespace",
        "worker_pod_ref",
        "gpu_node_ref",
        "gpu_model",
        "gpu_count",
        "driver_version",
        "device_plugin_version",
        "nvidia_smi_ref",
        "nvidia_smi_sha256",
        "runtime_smoke_ref",
        "runtime_smoke_sha256",
        "pod_spec_ref",
        "runtime_provenance_ref",
        "runtime_provenance_sha256",
        "scheduled_with_gpu_limit",
        "non_mock_runtime",
        "gpu_runtime_reviewed",
    ),
    "registry_attestation_refs": COMMON_CURRENT_HEAD_FIELDS
    + (
        "registry_ref",
        "registry_attestation_ref",
        "registry_attestation_sha256",
        "registry_policy_ref",
        "immutable_tag_policy_ref",
        "admission_policy_ref",
        "registry_scan_ref",
        "registry_review_ref",
        "reviewed",
    ),
    "command_transcripts_digests": COMMON_CURRENT_HEAD_FIELDS + ("items",),
    "aggregate_ledger_refs": (
        "status",
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_delta_ref",
        "ledger_delta_sha256",
        "strict_bhs_run_ref",
        "strict_bhs_run_sha256",
        "current_head_sha",
        "reviewed_commit_range",
        "refs_bind_current_commit",
        "captured_at",
    ),
    "pr_check_refs": (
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
        "checks_bind_current_commit",
        "required_checks_passed",
        "checks_reviewed",
        "captured_at",
    ),
    "independent_review_refs": (
        "status",
        "reviewer_id",
        "reviewer_identity_ref",
        "reviewer_identity_sha256",
        "reviewer_authority_ref",
        "reviewer_authority_sha256",
        "reviewer_independence_ref",
        "reviewer_independence_sha256",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "current_head_sha",
        "reviewed_commit_range",
        "implementer_id",
        "independent",
        "no_self_review",
        "blockers_acknowledged",
        "reviewer_accepts_shape_only",
        "reviewed_at",
    ),
    "freshness_policy": (
        "generated_at",
        "current_head_checked_at",
        "oldest_artifact_captured_at",
        "newest_reviewed_at",
        "stale_after",
        "max_artifact_age_hours",
        "max_review_age_hours",
        "all_artifact_refs_within_window",
        "all_review_refs_within_window",
        "current_head_verified",
    ),
    "claimability_guardrails": (
        "official_bhs_score",
        "phase39_score_context",
        "claimable_100",
        "claimable_bhs_100",
        "phase39_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "helper_verifies_signatures",
        "helper_runs_scanners",
        "helper_queries_registry",
        "helper_queries_gpu_runtime",
        "helper_authenticates_reviewers",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "real_release_evidence_accepted_by_official_bhs",
        "requires_real_reviewed_release_provenance",
    ),
}
HEAD_RANGE_FIELDS_BY_SECTION = {
    "release_subject": ("current_head_sha", "reviewed_commit_range"),
    "reviewed_sbom_refs": ("current_head_sha", "reviewed_commit_range"),
    "image_digest_signature_refs": ("current_head_sha", "reviewed_commit_range"),
    "vulnerability_scan_refs": ("current_head_sha", "reviewed_commit_range"),
    "slsa_build_provenance_refs": ("current_head_sha", "reviewed_commit_range"),
    "model_provenance_refs": ("current_head_sha", "reviewed_commit_range"),
    "gpu_runtime_provenance_refs": ("current_head_sha", "reviewed_commit_range"),
    "registry_attestation_refs": ("current_head_sha", "reviewed_commit_range"),
    "command_transcripts_digests": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "independent_review_refs": ("current_head_sha", "reviewed_commit_range"),
}
TIMESTAMP_FIELDS_BY_SECTION = {
    "release_subject": ("generated_at",),
    "reviewed_sbom_refs": ("captured_at",),
    "image_digest_signature_refs": ("captured_at",),
    "vulnerability_scan_refs": ("captured_at",),
    "slsa_build_provenance_refs": ("captured_at",),
    "model_provenance_refs": ("captured_at",),
    "gpu_runtime_provenance_refs": ("captured_at",),
    "registry_attestation_refs": ("captured_at",),
    "command_transcripts_digests": ("captured_at",),
    "aggregate_ledger_refs": ("captured_at",),
    "pr_check_refs": ("captured_at",),
    "independent_review_refs": ("reviewed_at",),
    "freshness_policy": (
        "generated_at",
        "current_head_checked_at",
        "oldest_artifact_captured_at",
        "newest_reviewed_at",
        "stale_after",
    ),
}
REQUIRED_COMMAND_NAMES = (
    "reviewed_sbom",
    "image_signature_verification",
    "vulnerability_scan",
    "slsa_build_provenance",
    "model_provenance",
    "gpu_runtime_provenance",
    "registry_attestation",
    "aggregate_ledger_binding",
    "pr_check_review",
    "independent_review",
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
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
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
REVIEWED_POLICY_RESULTS = frozenset(
    {
        "approved-reviewed",
        "no-critical-reviewed",
        "passed-reviewed",
        "reviewed-policy-accepted",
    }
)
APPROVED_SCAN_ENVIRONMENTS = frozenset(
    {"approved_staging", "approved_staging_cluster", "production", "production_cluster"}
)
APPROVED_SLSA_LEVELS = frozenset({"SLSA-L2", "SLSA-L3", "SLSA-L4"})
APPROVED_MODEL_PROVENANCE_KINDS = frozenset(
    {
        "reviewed_model_registry_provenance",
        "reviewed_supplier_provenance",
        "reviewed_weights_slsa_sbom",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "healthy",
        "ok",
        "passed",
        "production_validated",
        "ready",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "satisfied",
        "score-100",
        "score100",
        "score_100",
        "signed",
        "valid",
        "validated",
        "verified",
    }
)
STALE_STATUS_VALUES = frozenset({"expired", "outdated", "stale", "stale_data"})
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "replace-me", "sample", "tbd", "todo")
MOCK_MARKERS = frozenset({"fake", "fixture", "mock", "stub"})
LOCAL_MARKERS = (
    "127.0.0.1",
    "::1",
    "dev-only",
    "example.com",
    "localhost",
    "template://",
)
FORBIDDEN_REF_SCHEMES = frozenset({"dev", "file", "local", "mock"})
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
SECRET_SAFE_KEYS = frozenset({"contains_secret_values"})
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
REMAINING_BLOCKER_ACKS = (
    ("sbom", "reviewed SBOM"),
    ("signature", "image digest/signature"),
    ("vulnerability", "vulnerability scan"),
    ("slsa", "SLSA/build provenance"),
    ("model", "model provenance"),
    ("gpu", "GPU runtime provenance"),
    ("registry", "registry attestation"),
    ("command", "command transcripts/digests"),
    ("aggregate", "aggregate refs"),
    ("ledger", "ledger refs"),
    ("pr", "PR/check refs"),
    ("independent", "independent review"),
    ("official bhs", "official BHS nonclaiming boundary"),
)
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-fA-F]{64}$")
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")

PHASE39_RELEASE_PROVENANCE_BLOCKERS = (
    "PHASE-39 current-HEAD release provenance validation is local shape-only.",
    "Real reviewed SBOM for the exact immutable image digest is required.",
    "Real immutable image digest and signature verification artifacts are required.",
    "Real reviewed vulnerability scan with zero critical findings is required.",
    "Real SLSA/build provenance and builder identity attestations are required.",
    "Real reviewed model provenance, model SBOM, and model digest artifacts are required.",
    "Real reviewed GPU runtime provenance from a non-mock scheduled worker is required.",
    "Real registry attestation, immutable policy, and admission policy refs are required.",
    "Redacted command transcripts, aggregate/ledger refs, and PR/check refs are required.",
    "Independent review artifacts must be externally authenticated.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
)


@dataclass(frozen=True)
class SupplyChainCurrentHeadReleaseProvenanceClosureAcceptanceResult:
    """Structured result for PHASE-39 current-HEAD release provenance checks."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    release_provenance_closure_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    image_ref: str
    image_digest: str
    sbom_ref: str
    signature_ref: str
    vulnerability_scan_ref: str
    slsa_attestation_ref: str
    model_provenance_ref: str
    gpu_runtime_provenance_ref: str
    registry_attestation_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    phase39_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-39 current-HEAD release provenance contract."""

    return {
        "phase": PHASE_ID,
        "scope": "supply_chain_current_head_release_provenance_closure_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "required_command_names": list(REQUIRED_COMMAND_NAMES),
        "requires_current_head_and_range": True,
        "requires_reviewed_sbom": True,
        "requires_immutable_image_digest_signature": True,
        "requires_vulnerability_scan": True,
        "requires_slsa_build_provenance": True,
        "requires_model_provenance": True,
        "requires_gpu_runtime_provenance": True,
        "requires_registry_attestation": True,
        "requires_command_transcripts_and_digests": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_review": True,
        "requires_fresh_release_refs": True,
        "rejects_stale_data": True,
        "rejects_placeholders": True,
        "rejects_mutable_tags": True,
        "rejects_mock_scans": True,
        "rejects_overclaims": True,
        "rejects_secret_like_values": True,
        "runs_image_builds": False,
        "runs_scanners": False,
        "verifies_signatures": False,
        "queries_registry": False,
        "queries_gpu_runtime": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "phase39_score_context": CURRENT_PHASE39_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_blockers()
        ),
    }


def supply_chain_current_head_release_provenance_closure_acceptance_packet_contract() -> dict[str, Any]:
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return (
        phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_contract()
    )


def phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real PHASE-39 provenance exists."""

    return list(PHASE39_RELEASE_PROVENANCE_BLOCKERS)


def supply_chain_current_head_release_provenance_closure_acceptance_packet_template() -> dict[str, Any]:
    """Return a non-evidence PHASE-39 current-HEAD release provenance template."""

    return deepcopy(_TEMPLATE_PACKET)


def phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_template() -> dict[str, Any]:
    """Alias for phase-prefixed callers."""

    return (
        supply_chain_current_head_release_provenance_closure_acceptance_packet_template()
    )


def load_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
            payload
        )
    )


def load_phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Phase-prefixed alias for loading the checked-in template."""

    return load_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
        path
    )


def load_supply_chain_current_head_release_provenance_closure_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-39 release provenance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_supply_chain_current_head_release_provenance_closure_acceptance_packet(
        payload,
        **kwargs,
    )


def load_phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Phase-prefixed alias for loading supplied packets."""

    return load_supply_chain_current_head_release_provenance_closure_acceptance_packet(
        path,
        **kwargs,
    )


def validate_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a PHASE-39 non-evidence template shape."""

    return _validate(payload, mode="template")


def validate_phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Phase-prefixed alias for template validation."""

    return (
        validate_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
            payload
        )
    )


def validate_supply_chain_current_head_release_provenance_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-39 current-HEAD release provenance shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Phase-prefixed alias for supplied packet validation."""

    return validate_supply_chain_current_head_release_provenance_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a nonclaiming summary for this PHASE-39 closure lane."""

    result = (
        validate_supply_chain_current_head_release_provenance_closure_acceptance_packet(
            payload,
            **kwargs,
        )
        if payload is not None
        else None
    )
    return {
        "phase": PHASE_ID,
        "scope": "phase39_supply_chain_current_head_release_provenance_closure_summary",
        "status": (
            "shape_ready_for_external_review"
            if result and result["packet_shape_valid"]
            else "blocked"
        ),
        "official_bhs_score": 0,
        "phase39_score_context": CURRENT_PHASE39_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_blockers()
        ),
    }


def supply_chain_current_head_release_provenance_closure_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Alias for callers that prefer non-phase-prefixed helper names."""

    return (
        phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_summary(
            payload,
            **kwargs,
        )
    )


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str | None = None,
) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase39_current_head_release_provenance_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=["PHASE-39 release provenance packet must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)

    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        _require_fields(section, required_fields, section_name, missing=missing)
        if mode == "packet":
            _validate_section_packet_basics(
                section_name,
                section,
                current_commit_sha=current_commit_sha,
                current_commit_range=current_commit_range,
                rejected=rejected,
            )

    if mode == "packet":
        expected_digest = str(_mapping(payload.get("release_subject")).get("image_digest", ""))
        _validate_release_subject(
            _mapping(payload.get("release_subject")),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_reviewed_sbom(
            _mapping(payload.get("reviewed_sbom_refs")),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_image_signature(
            _mapping(payload.get("image_digest_signature_refs")),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_vulnerability_scan(
            _mapping(payload.get("vulnerability_scan_refs")),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_slsa_provenance(
            _mapping(payload.get("slsa_build_provenance_refs")),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_model_provenance(
            _mapping(payload.get("model_provenance_refs")),
            rejected=rejected,
        )
        _validate_gpu_runtime(
            _mapping(payload.get("gpu_runtime_provenance_refs")),
            rejected=rejected,
        )
        _validate_registry_attestation(
            _mapping(payload.get("registry_attestation_refs")),
            rejected=rejected,
        )
        _validate_command_transcripts(
            _mapping(payload.get("command_transcripts_digests")),
            missing=missing,
            rejected=rejected,
        )
        _validate_aggregate_ledger(
            _mapping(payload.get("aggregate_ledger_refs")),
            rejected=rejected,
        )
        _validate_pr_checks(
            _mapping(payload.get("pr_check_refs")),
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
        _validate_independent_review(
            _mapping(payload.get("independent_review_refs")),
            implementer_id=implementer_id,
            rejected=rejected,
        )
        _validate_freshness_policy(
            _mapping(payload.get("freshness_policy")),
            payload=payload,
            rejected=rejected,
        )
        _validate_claimability_guardrails(
            _mapping(payload.get("claimability_guardrails")),
            rejected=rejected,
        )
        _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)
        _validate_digest_fields(payload, rejected=rejected)
        _validate_supplied_refs(payload, rejected=rejected)
        _reject_supplied_placeholders_or_local_mock(payload, rejected=rejected)

    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_valid = mode == "template" and not missing and not rejected
    packet_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase39_current_head_release_provenance_{mode}_validation",
        template_shape_valid=template_valid,
        packet_shape_valid=packet_valid,
        refs_complete=packet_valid,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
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

    if payload.get("template_only") is True or payload.get("artifact_type") == (
        TEMPLATE_ARTIFACT_TYPE
    ):
        rejected.append(
            "PHASE-39 current-HEAD release provenance template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim passed/approved status")


def _validate_bhk(bhk: Mapping[str, Any], *, rejected: list[str]) -> None:
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_section_packet_basics(
    section_name: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    status = section.get("status")
    if status is not None:
        if status not in PACKET_STATUSES:
            rejected.append(f"{section_name}.status must be a nonclaiming packet status")
        if _is_claiming_status(status):
            rejected.append(f"{section_name}.status must not claim passed/approved status")
        if str(status).strip().casefold() in STALE_STATUS_VALUES:
            rejected.append(f"{section_name}.status must not mark data stale or expired")

    fields = HEAD_RANGE_FIELDS_BY_SECTION.get(section_name)
    if fields:
        _validate_commit_binding(
            section,
            section_name=section_name,
            head_field=fields[0],
            range_field=fields[1],
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    for field in TIMESTAMP_FIELDS_BY_SECTION.get(section_name, ()):
        if not _parse_iso(str(section.get(field, ""))):
            rejected.append(f"{section_name}.{field} must be ISO-8601")


def _validate_release_subject(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    if section.get("binding_status") != "current_head_range_bound_shape_only":
        rejected.append(
            "release_subject.binding_status must be current_head_range_bound_shape_only"
        )
    _validate_image_ref(
        "release_subject.image_ref",
        section.get("image_ref"),
        expected_digest=expected_digest,
        rejected=rejected,
    )
    _validate_digest_ref("release_subject.image_digest", section.get("image_digest"), rejected)


def _validate_reviewed_sbom(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_image_ref(
        "reviewed_sbom_refs.image_ref",
        section.get("image_ref"),
        expected_digest=expected_digest,
        rejected=rejected,
    )
    _validate_digest_match(
        "reviewed_sbom_refs.image_digest",
        section.get("image_digest"),
        expected_digest,
        rejected,
    )
    package_count = _int_or_none(section.get("package_count"))
    if package_count is None or package_count < 1:
        rejected.append("reviewed_sbom_refs.package_count must be a positive integer")
    if str(section.get("sbom_format", "")).upper() not in {"SPDX-2.3", "CYCLONEDX-1.5"}:
        rejected.append("reviewed_sbom_refs.sbom_format must be SPDX-2.3 or CycloneDX-1.5")
    _require_true(section, "reviewed", "reviewed_sbom_refs", rejected)


def _validate_image_signature(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_image_ref(
        "image_digest_signature_refs.image_ref",
        section.get("image_ref"),
        expected_digest=expected_digest,
        rejected=rejected,
    )
    for field in ("image_digest", "verified_digest"):
        _validate_digest_match(
            f"image_digest_signature_refs.{field}",
            section.get(field),
            expected_digest,
            rejected,
        )
    _require_true(section, "immutable_digest", "image_digest_signature_refs", rejected)
    _require_true(section, "signature_verified", "image_digest_signature_refs", rejected)
    _require_true(section, "reviewed", "image_digest_signature_refs", rejected)


def _validate_vulnerability_scan(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_image_ref(
        "vulnerability_scan_refs.scanned_image_ref",
        section.get("scanned_image_ref"),
        expected_digest=expected_digest,
        rejected=rejected,
    )
    _validate_digest_match(
        "vulnerability_scan_refs.scanned_digest",
        section.get("scanned_digest"),
        expected_digest,
        rejected,
    )
    if _contains_mock_token(str(section.get("scanner", ""))):
        rejected.append("vulnerability_scan_refs.scanner must not be mock/fake")
    if str(section.get("scan_environment", "")) not in APPROVED_SCAN_ENVIRONMENTS:
        rejected.append(
            "vulnerability_scan_refs.scan_environment must be production or approved staging"
        )
    if _int_or_none(section.get("critical_count")) != 0:
        rejected.append("vulnerability_scan_refs.critical_count must be 0")
    high_count = _int_or_none(section.get("high_count"))
    if high_count is None or high_count < 0:
        rejected.append("vulnerability_scan_refs.high_count must be a non-negative integer")
    if section.get("policy_result") not in REVIEWED_POLICY_RESULTS:
        rejected.append(
            "vulnerability_scan_refs.policy_result must be a reviewed nonclaiming result"
        )
    _require_true(section, "reviewed", "vulnerability_scan_refs", rejected)


def _validate_slsa_provenance(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_digest_match(
        "slsa_build_provenance_refs.build_subject_digest",
        section.get("build_subject_digest"),
        expected_digest,
        rejected,
    )
    if section.get("slsa_level") not in APPROVED_SLSA_LEVELS:
        rejected.append("slsa_build_provenance_refs.slsa_level must be SLSA-L2 or higher")
    _require_true(section, "reviewed", "slsa_build_provenance_refs", rejected)


def _validate_model_provenance(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    model_id = str(section.get("model_id", "")).strip()
    if not model_id:
        rejected.append("model_provenance_refs.model_id must be populated")
    if _contains_mock_token(model_id):
        rejected.append("model_provenance_refs.model_id must not be mock/fake")
    if section.get("final_provenance_kind") not in APPROVED_MODEL_PROVENANCE_KINDS:
        rejected.append(
            "model_provenance_refs.final_provenance_kind must be reviewed provenance beyond a model card"
        )
    if section.get("model_provenance_ref") == section.get("model_card_ref"):
        rejected.append("model_provenance_refs.model_provenance_ref must not only be the model card")
    _require_true(section, "reviewed", "model_provenance_refs", rejected)


def _validate_gpu_runtime(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    gpu_count = _int_or_none(section.get("gpu_count"))
    if gpu_count is None or gpu_count < 1:
        rejected.append("gpu_runtime_provenance_refs.gpu_count must be at least 1")
    for field in (
        "scheduled_with_gpu_limit",
        "non_mock_runtime",
        "gpu_runtime_reviewed",
    ):
        _require_true(section, field, "gpu_runtime_provenance_refs", rejected)
    if _contains_mock_token(str(section.get("gpu_model", ""))):
        rejected.append("gpu_runtime_provenance_refs.gpu_model must not be mock/fake")


def _validate_registry_attestation(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "reviewed", "registry_attestation_refs", rejected)


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("command_transcripts_digests.items")
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            continue
        _require_fields(item, REQUIRED_COMMAND_ITEM_FIELDS, prefix, missing=missing)
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        for field in ("command_sha256", "transcript_sha256"):
            _validate_sha256(f"{prefix}.{field}", item.get(field), rejected)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        expected = _int_or_none(item.get("expected_exit_code"))
        actual = _int_or_none(item.get("actual_exit_code"))
        if expected is None or actual is None or expected != actual:
            rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
        if not _parse_iso(str(item.get("captured_at", ""))):
            rejected.append(f"{prefix}.captured_at must be ISO-8601")

    for command_name in REQUIRED_COMMAND_NAMES:
        if command_name not in seen:
            missing.append(f"command_transcripts_digests.items.{command_name}")


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    pr_ref = str(section.get("pr_ref", "")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha does not match current HEAD")
    if not _is_git_sha(section.get("head_sha")):
        rejected.append("pr_check_refs.head_sha must be a 40-char SHA")
    for field in ("checks_bind_current_commit", "required_checks_passed", "checks_reviewed"):
        _require_true(section, field, "pr_check_refs", rejected)


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    for field in (
        "independent",
        "no_self_review",
        "blockers_acknowledged",
        "reviewer_accepts_shape_only",
    ):
        _require_true(section, field, "independent_review_refs", rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    if _is_fake_identity(reviewer_id):
        rejected.append("independent_review_refs.reviewer_id must identify a real reviewer")
    effective_implementer = implementer_id or str(section.get("implementer_id", "")).strip()
    if effective_implementer and reviewer_id == effective_implementer:
        rejected.append("independent_review_refs.reviewer_id must not match current worker")


def _validate_freshness_policy(
    section: Mapping[str, Any],
    *,
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    generated_at = _parse_iso(str(section.get("generated_at", "")))
    head_checked_at = _parse_iso(str(section.get("current_head_checked_at", "")))
    oldest_artifact_at = _parse_iso(str(section.get("oldest_artifact_captured_at", "")))
    newest_reviewed_at = _parse_iso(str(section.get("newest_reviewed_at", "")))
    stale_after = _parse_iso(str(section.get("stale_after", "")))

    max_artifact_age = _int_or_none(section.get("max_artifact_age_hours"))
    max_review_age = _int_or_none(section.get("max_review_age_hours"))
    if max_artifact_age is None or max_artifact_age < 1:
        rejected.append("freshness_policy.max_artifact_age_hours must be a positive integer")
    if max_review_age is None or max_review_age < 1:
        rejected.append("freshness_policy.max_review_age_hours must be a positive integer")
    for field in (
        "all_artifact_refs_within_window",
        "all_review_refs_within_window",
        "current_head_verified",
    ):
        _require_true(section, field, "freshness_policy", rejected)
    if generated_at and head_checked_at and stale_after:
        if stale_after <= generated_at:
            rejected.append("freshness_policy.stale_after must be after generated_at")
        if stale_after <= head_checked_at:
            rejected.append("freshness_policy.stale_after must be after current_head_checked_at")
    if generated_at and oldest_artifact_at and max_artifact_age is not None:
        if generated_at - oldest_artifact_at > timedelta(hours=max_artifact_age):
            rejected.append(
                "freshness_policy.oldest_artifact_captured_at is stale for the configured freshness window"
            )
    if generated_at and newest_reviewed_at and max_review_age is not None:
        if generated_at - newest_reviewed_at > timedelta(hours=max_review_age):
            rejected.append(
                "freshness_policy.newest_reviewed_at is stale for the configured review window"
            )
    for section_name, fields in TIMESTAMP_FIELDS_BY_SECTION.items():
        packet_section = _mapping(payload.get(section_name))
        for field in fields:
            observed_at = _parse_iso(str(packet_section.get(field, "")))
            if (
                generated_at
                and observed_at
                and max_artifact_age is not None
                and field != "stale_after"
                and generated_at - observed_at > timedelta(hours=max_artifact_age)
            ):
                rejected.append(
                    f"{section_name}.{field} is stale for the configured freshness window"
                )


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    if section.get("phase39_score_context") != CURRENT_PHASE39_SCORE_CONTEXT:
        rejected.append(
            "claimability_guardrails.phase39_score_context must match current PHASE-39 score context"
        )
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase39_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "helper_verifies_signatures",
        "helper_runs_scanners",
        "helper_queries_registry",
        "helper_queries_gpu_runtime",
        "helper_authenticates_reviewers",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "real_release_evidence_accepted_by_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    _require_true(
        section,
        "requires_real_reviewed_release_provenance",
        "claimability_guardrails",
        rejected,
    )


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    blockers = _string_list(value)
    if not blockers:
        rejected.append("remaining_blockers must be a non-empty list")
        return
    text = " ".join(blockers).casefold()
    for token, label in REMAINING_BLOCKER_ACKS:
        if token not in text:
            rejected.append(f"remaining_blockers must acknowledge {label}")


def _validate_commit_binding(
    section: Mapping[str, Any],
    *,
    section_name: str,
    head_field: str,
    range_field: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(section.get(head_field, "")).strip()
    reviewed_range = str(section.get(range_field, "")).strip()
    if not _is_git_sha(head):
        rejected.append(f"{section_name}.{head_field} must be a 40-char SHA")
    elif current_commit_sha and head != current_commit_sha:
        rejected.append(f"{section_name}.{head_field} does not match current HEAD")
    if ".." not in reviewed_range:
        rejected.append(f"{section_name}.{range_field} must be a commit range")
    elif current_commit_range and reviewed_range != current_commit_range:
        rejected.append(f"{section_name}.{range_field} does not match reviewed range")
    if head and reviewed_range and head not in reviewed_range:
        rejected.append(f"{section_name}.{range_field} must include {head_field}")


def _validate_image_ref(
    path: str,
    value: Any,
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    text = str(value or "").strip()
    lowered = text.casefold()
    if ":latest" in lowered or lowered.endswith("/latest"):
        rejected.append(f"{path} must not use a mutable latest tag")
    if "@sha256:" not in lowered:
        rejected.append(f"{path} must be pinned by immutable sha256 digest")
        return
    digest = "sha256:" + text.rsplit("@sha256:", 1)[1].split("/", 1)[0]
    _validate_digest_ref(f"{path}.digest", digest, rejected)
    if expected_digest and digest != expected_digest:
        rejected.append(f"{path} digest must match release_subject.image_digest")


def _validate_digest_match(
    path: str,
    value: Any,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_digest_ref(path, value, rejected)
    if expected_digest and str(value or "").strip() != expected_digest:
        rejected.append(f"{path} must match release_subject.image_digest")


def _validate_digest_fields(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        field_name = path.rsplit(".", 1)[-1]
        if field_name.endswith("_sha256"):
            _validate_sha256(path, value, rejected)
        elif field_name in {
            "build_subject_digest",
            "image_digest",
            "scanned_digest",
            "verified_digest",
        }:
            _validate_digest_ref(path, value, rejected)


def _validate_supplied_refs(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        field_name = path.rsplit(".", 1)[-1].casefold()
        if not (
            field_name.endswith("_ref")
            or field_name.endswith("_refs")
            or field_name in {"release_ref", "pr_ref"}
        ):
            continue
        if isinstance(value, list):
            for index, item in enumerate(value):
                _validate_ref_value(f"{path}[{index}]", item, rejected=rejected)
        else:
            _validate_ref_value(path, value, rejected=rejected)


def _validate_ref_value(path: str, value: Any, *, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        return
    parsed = urlparse(text)
    if parsed.scheme in FORBIDDEN_REF_SCHEMES:
        rejected.append(f"{path} must not use local/mock/dev/file refs")
    if parsed.scheme in {"http", "https"} and _is_local_host(parsed.hostname or ""):
        rejected.append(f"{path} must not reference localhost")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    if not _is_sha256(value):
        rejected.append(f"{path} must be SHA-256")


def _validate_digest_ref(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not DIGEST_RE.fullmatch(value.strip()):
        rejected.append(f"{path} must be sha256:<64 hex chars>")


def _require_true(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{section_name}.{field} must be true")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    value = payload.get(name)
    if value is None:
        missing.append(name)
        return None
    if not isinstance(value, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return value


def _require_fields(
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    section_name: str,
    *,
    missing: list[str],
) -> None:
    for field in required_fields:
        if _is_blank(section.get(field)):
            missing.append(f"{section_name}.{field}" if section_name else field)


def _reject_supplied_placeholders_or_local_mock(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        text = value.strip()
        lowered = text.casefold()
        if _is_placeholder(text):
            rejected.append(f"{path} must not contain template placeholders")
        if any(marker in lowered for marker in LOCAL_MARKERS):
            rejected.append(f"{path} must not contain local or template proof")
        if _contains_mock_token(text):
            rejected.append(f"{path} must not contain mock/fake/fixture proof")


def _reject_recursive_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered_key = key_text.casefold()
            if (
                lowered_key in _boolean_claim_keys()
                or lowered_key.endswith("claimable_100")
                or lowered_key.endswith("claimable_bhs_100")
            ) and child is True:
                rejected.append(f"{child_path} must be false")
            if _is_score_key(lowered_key) and _int_or_none(child) == 100:
                rejected.append(f"{child_path} must not be 100")
            if _is_status_key(lowered_key) and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim passed/approved status")
            if isinstance(child, str):
                lowered_value = child.strip().casefold()
                is_blocker_text = "remaining_blockers" in child_path
                is_negative_boundary = "cannot" in lowered_value or "not " in lowered_value
                if (
                    not (is_blocker_text and is_negative_boundary)
                    and any(marker in lowered_value for marker in CLAIM_TEXT_MARKERS)
                ):
                    rejected.append(f"{child_path} must not contain claimable wording")
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(child, rejected=rejected, path=f"{path}[{index}]")


def _reject_secret_like_fields_and_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered_key = key_text.casefold()
            if lowered_key not in SECRET_SAFE_KEYS and any(
                token in lowered_key for token in FORBIDDEN_SECRET_KEYS
            ):
                rejected.append(f"{child_path} must not contain secret-like keys")
            _reject_secret_like_fields_and_values(
                child,
                rejected=rejected,
                path=child_path,
            )
        return
    if isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_fields_and_values(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str) and any(
        marker in value.casefold() for marker in SECRET_VALUE_MARKERS
    ):
        rejected.append(f"{path} must not contain secret-like values")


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
    subject = _mapping(payload.get("release_subject"))
    sbom = _mapping(payload.get("reviewed_sbom_refs"))
    signature = _mapping(payload.get("image_digest_signature_refs"))
    scan = _mapping(payload.get("vulnerability_scan_refs"))
    slsa = _mapping(payload.get("slsa_build_provenance_refs"))
    model = _mapping(payload.get("model_provenance_refs"))
    gpu = _mapping(payload.get("gpu_runtime_provenance_refs"))
    registry = _mapping(payload.get("registry_attestation_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    return SupplyChainCurrentHeadReleaseProvenanceClosureAcceptanceResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(TEMPLATE_SCHEMA_VERSION),
        packet_schema_version=(PACKET_SCHEMA_VERSION),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        release_provenance_closure_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        image_ref=_text(subject.get("image_ref")),
        image_digest=_text(subject.get("image_digest")),
        sbom_ref=_text(sbom.get("sbom_ref")),
        signature_ref=_text(signature.get("signature_ref")),
        vulnerability_scan_ref=_text(scan.get("scan_ref")),
        slsa_attestation_ref=_text(slsa.get("slsa_attestation_ref")),
        model_provenance_ref=_text(model.get("model_provenance_ref")),
        gpu_runtime_provenance_ref=_text(gpu.get("runtime_provenance_ref")),
        registry_attestation_ref=_text(registry.get("registry_attestation_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(review.get("reviewer_id")),
        official_bhs_score=0,
        phase39_score_context=(CURRENT_PHASE39_SCORE_CONTEXT),
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(PHASE39_RELEASE_PROVENANCE_BLOCKERS),
    ).to_dict()




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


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


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _parse_iso(value: str) -> datetime | None:
    if not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value.strip()))


def _is_git_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA40_RE.fullmatch(value.strip()))


def _is_local_host(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {"localhost", "127.0.0.1", "::1"} or lowered.endswith(".local")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return lowered in {"placeholder", "replace-me", "sample", "tbd", "todo"} or any(
        marker in lowered for marker in PLACEHOLDER_MARKERS[2:]
    )


def _contains_mock_token(value: str) -> bool:
    normalized = value.strip().casefold()
    normalized = normalized.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & MOCK_MARKERS)


def _is_fake_identity(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in {
        "",
        "approver",
        "author",
        "independent-reviewer",
        "reviewer",
        "self",
        "tbd",
        "todo",
        "unknown",
    } or _contains_mock_token(value)


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _boolean_claim_keys() -> set[str]:
    return {
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewers",
        "helper_queries_gpu_runtime",
        "helper_queries_registry",
        "helper_runs_scanners",
        "helper_verifies_artifact_existence",
        "helper_verifies_signatures",
        "local_shape_validation_can_raise_official_bhs",
        "phase39_bhs_100_claimed",
        "production_live_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "real_release_evidence_accepted_by_official_bhs",
        "score_100_claimed",
        "template_is_evidence",
    }


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_bhs_score_claimed",
        "official_score",
        "phase39_score",
        "phase39_score_claimed",
    } or key.endswith("_score")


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


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-39 current-HEAD release provenance closure packet is a "
        "template only. It is not SBOM proof, signature proof, vulnerability "
        "scan proof, SLSA proof, model provenance proof, GPU runtime proof, "
        "registry proof, independent review, official score proof, or BHS 100 proof."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "release_subject": {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "<current-branch>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "generated_at": "<iso-8601-timestamp>",
        "release_ref": "<current-head-release-ref>",
        "release_manifest_ref": "<release-manifest-ref>",
        "release_manifest_sha256": "<sha256-of-release-manifest>",
        "image_ref": "<image-ref-pinned-by-sha256>",
        "image_digest": "<sha256:image-digest>",
        "binding_status": "template_required",
    },
    "reviewed_sbom_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "sbom_ref": "<reviewed-sbom-ref>",
        "sbom_sha256": "<sha256-of-sbom>",
        "sbom_format": "<SPDX-2.3-or-CycloneDX-1.5>",
        "image_ref": "<image-ref-pinned-by-sha256>",
        "image_digest": "<sha256:image-digest>",
        "package_count": "<positive-package-count>",
        "reviewer_ref": "<sbom-reviewer-ref>",
        "review_ref": "<sbom-review-ref>",
        "review_sha256": "<sha256-of-sbom-review>",
        "reviewed": "<true-after-real-review>",
    },
    "image_digest_signature_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "image_ref": "<image-ref-pinned-by-sha256>",
        "image_digest": "<sha256:image-digest>",
        "signature_ref": "<signature-bundle-ref>",
        "signature_sha256": "<sha256-of-signature-bundle>",
        "signing_identity_ref": "<signing-identity-ref>",
        "verification_transcript_ref": "<redacted-verification-transcript-ref>",
        "verified_digest": "<sha256:image-digest>",
        "immutable_digest": "<true-after-real-review>",
        "signature_verified": "<true-after-real-review>",
        "reviewed": "<true-after-real-review>",
    },
    "vulnerability_scan_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "scanner": "<scanner-name>",
        "scanner_version": "<scanner-version>",
        "scan_ref": "<vulnerability-scan-ref>",
        "scan_sha256": "<sha256-of-scan>",
        "scanned_image_ref": "<image-ref-pinned-by-sha256>",
        "scanned_digest": "<sha256:image-digest>",
        "critical_count": "<zero-after-real-review>",
        "high_count": "<non-negative-high-count>",
        "policy_result": "<reviewed-policy-result>",
        "scan_environment": "<production-or-approved-staging>",
        "review_ref": "<scan-review-ref>",
        "review_sha256": "<sha256-of-scan-review>",
        "reviewed": "<true-after-real-review>",
    },
    "slsa_build_provenance_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "build_provenance_ref": "<build-provenance-ref>",
        "build_provenance_sha256": "<sha256-of-build-provenance>",
        "slsa_attestation_ref": "<slsa-attestation-ref>",
        "slsa_attestation_sha256": "<sha256-of-slsa-attestation>",
        "slsa_level": "<SLSA-L2-or-higher>",
        "builder_identity_ref": "<builder-identity-ref>",
        "source_repository_ref": "<source-repository-ref>",
        "build_subject_digest": "<sha256:image-digest>",
        "reviewed": "<true-after-real-review>",
    },
    "model_provenance_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "model_id": "<approved-model-id>",
        "model_artifact_ref": "<model-artifact-ref>",
        "model_artifact_sha256": "<sha256-of-model-artifact>",
        "model_provenance_ref": "<model-provenance-ref>",
        "model_provenance_sha256": "<sha256-of-model-provenance>",
        "weights_sha256": "<sha256-of-model-weights>",
        "model_sbom_ref": "<model-sbom-ref>",
        "model_sbom_sha256": "<sha256-of-model-sbom>",
        "model_license_review_ref": "<model-license-review-ref>",
        "model_quality_ref": "<model-quality-review-ref>",
        "model_card_ref": "<supplementary-model-card-ref>",
        "final_provenance_kind": "<reviewed-provenance-kind>",
        "reviewed": "<true-after-real-review>",
    },
    "gpu_runtime_provenance_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "cluster_context_ref": "<approved-cluster-context-ref>",
        "namespace": "<namespace>",
        "worker_pod_ref": "<gpu-worker-pod-ref>",
        "gpu_node_ref": "<gpu-node-ref>",
        "gpu_model": "<gpu-model>",
        "gpu_count": "<positive-gpu-count>",
        "driver_version": "<gpu-driver-version>",
        "device_plugin_version": "<device-plugin-version>",
        "nvidia_smi_ref": "<nvidia-smi-ref>",
        "nvidia_smi_sha256": "<sha256-of-nvidia-smi>",
        "runtime_smoke_ref": "<runtime-smoke-ref>",
        "runtime_smoke_sha256": "<sha256-of-runtime-smoke>",
        "pod_spec_ref": "<worker-pod-spec-ref>",
        "runtime_provenance_ref": "<gpu-runtime-provenance-ref>",
        "runtime_provenance_sha256": "<sha256-of-gpu-runtime-provenance>",
        "scheduled_with_gpu_limit": "<true-after-real-review>",
        "non_mock_runtime": "<true-after-real-review>",
        "gpu_runtime_reviewed": "<true-after-real-review>",
    },
    "registry_attestation_refs": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "registry_ref": "<registry-ref>",
        "registry_attestation_ref": "<registry-attestation-ref>",
        "registry_attestation_sha256": "<sha256-of-registry-attestation>",
        "registry_policy_ref": "<registry-policy-ref>",
        "immutable_tag_policy_ref": "<immutable-tag-policy-ref>",
        "admission_policy_ref": "<admission-policy-ref>",
        "registry_scan_ref": "<registry-scan-ref>",
        "registry_review_ref": "<registry-review-ref>",
        "reviewed": "<true-after-real-review>",
    },
    "command_transcripts_digests": {
        "status": "template_required",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "items": [
            {
                "name": "<required-command-name>",
                "command_ref": "<redacted-command-record-ref>",
                "command_sha256": "<sha256-of-command-record>",
                "transcript_ref": "<redacted-transcript-ref>",
                "transcript_sha256": "<sha256-of-transcript>",
                "digest_algorithm": "sha256",
                "expected_exit_code": "<expected-exit-code>",
                "actual_exit_code": "<actual-exit-code>",
                "redacted": "<true-after-redaction-review>",
                "captured_at": "<iso-8601-timestamp>",
            }
        ],
    },
    "aggregate_ledger_refs": {
        "status": "template_required",
        "aggregate_breakdown_ref": "<aggregate-breakdown-ref>",
        "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
        "bhs_ledger_ref": "<bhs-ledger-ref>",
        "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
        "ledger_delta_ref": "<ledger-delta-ref>",
        "ledger_delta_sha256": "<sha256-of-ledger-delta>",
        "strict_bhs_run_ref": "<strict-bhs-run-ref>",
        "strict_bhs_run_sha256": "<sha256-of-strict-bhs-run>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "refs_bind_current_commit": "<true-after-real-review>",
        "captured_at": "<iso-8601-timestamp>",
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<github-pr-ref>",
        "branch_ref": "<current-branch-ref>",
        "head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "hosted_ci_check_ref": "<hosted-ci-check-ref>",
        "hosted_ci_check_sha256": "<sha256-of-hosted-ci-check>",
        "focused_pytest_ref": "<focused-pytest-ref>",
        "focused_pytest_sha256": "<sha256-of-focused-pytest>",
        "ruff_check_ref": "<ruff-check-ref>",
        "ruff_check_sha256": "<sha256-of-ruff-check>",
        "py_compile_ref": "<py-compile-ref>",
        "py_compile_sha256": "<sha256-of-py-compile>",
        "json_validation_ref": "<json-validation-ref>",
        "json_validation_sha256": "<sha256-of-json-validation>",
        "checks_bind_current_commit": "<true-after-real-review>",
        "required_checks_passed": "<true-after-hosted-checks>",
        "checks_reviewed": "<true-after-real-review>",
        "captured_at": "<iso-8601-timestamp>",
    },
    "independent_review_refs": {
        "status": "template_required",
        "reviewer_id": "<independent-reviewer-id>",
        "reviewer_identity_ref": "<reviewer-identity-ref>",
        "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
        "reviewer_authority_ref": "<reviewer-authority-ref>",
        "reviewer_authority_sha256": "<sha256-of-reviewer-authority>",
        "reviewer_independence_ref": "<reviewer-independence-ref>",
        "reviewer_independence_sha256": "<sha256-of-reviewer-independence>",
        "manual_review_ref": "<manual-review-ref>",
        "manual_review_sha256": "<sha256-of-manual-review>",
        "score_artifact_ref": "<score-artifact-ref>",
        "score_artifact_sha256": "<sha256-of-score-artifact>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "implementer_id": "<implementer-id>",
        "independent": "<true-after-real-review>",
        "no_self_review": "<true-after-real-review>",
        "blockers_acknowledged": "<true-after-real-review>",
        "reviewer_accepts_shape_only": "<true-after-real-review>",
        "reviewed_at": "<iso-8601-timestamp>",
    },
    "freshness_policy": {
        "generated_at": "<iso-8601-timestamp>",
        "current_head_checked_at": "<iso-8601-timestamp>",
        "oldest_artifact_captured_at": "<iso-8601-timestamp>",
        "newest_reviewed_at": "<iso-8601-timestamp>",
        "stale_after": "<iso-8601-timestamp>",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "all_artifact_refs_within_window": "<true-after-real-review>",
        "all_review_refs_within_window": "<true-after-real-review>",
        "current_head_verified": "<true-after-real-review>",
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "phase39_score_context": CURRENT_PHASE39_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase39_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_verifies_artifact_existence": False,
        "helper_verifies_signatures": False,
        "helper_runs_scanners": False,
        "helper_queries_registry": False,
        "helper_queries_gpu_runtime": False,
        "helper_authenticates_reviewers": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "real_release_evidence_accepted_by_official_bhs": False,
        "requires_real_reviewed_release_provenance": True,
    },
    "remaining_blockers": [
        "reviewed SBOM refs require external acceptance",
        "image digest/signature refs require external acceptance",
        "vulnerability scan refs require external acceptance",
        "SLSA/build provenance refs require external acceptance",
        "model provenance refs require external acceptance",
        "GPU runtime provenance refs require external acceptance",
        "registry attestation refs require external acceptance",
        "command transcripts/digests require external acceptance",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "independent review refs require external authentication",
        "official BHS remains nonclaiming until real reviewed evidence is accepted",
    ],
}
