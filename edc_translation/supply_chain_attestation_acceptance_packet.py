"""PHASE-39 supply-chain attestation acceptance packet validation.

This module validates a local-only PHASE-39 packet shape for supply-chain
attestation acceptance. It never dereferences artifacts, authenticates
signatures, runs scanners, queries registries or GPU clusters, updates score
artifacts, or makes BHS 100 claimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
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
    "phase39_supply_chain_attestation_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase39_supply_chain_attestation_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase39.supply_chain_attestation_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase39.supply_chain_attestation_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_supply_chain_attestation_acceptance_shape_only"

ATTESTATION_FAMILIES = (
    "reviewed_sbom",
    "image_digest_signature",
    "vulnerability_scan",
    "build_slsa_provenance",
    "model_provenance",
    "gpu_runtime_provenance",
    "registry_attestation",
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "brutal_honesty_kit",
    "subject",
    "attestation_families",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_artifacts",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_commit_sha",
    "current_commit_range",
    "image_ref",
    "image_digest",
    "packet_scope",
)
COMMON_FAMILY_FIELDS = (
    "family",
    "status",
    "source_environment",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "captured_at",
)
FAMILY_REQUIRED_FIELDS = {
    "reviewed_sbom": COMMON_FAMILY_FIELDS
    + (
        "sbom_ref",
        "sbom_sha256",
        "sbom_format",
        "image_ref",
        "image_digest",
        "package_count",
        "reviewed_by",
    ),
    "image_digest_signature": COMMON_FAMILY_FIELDS
    + (
        "image_ref",
        "image_digest",
        "signature_ref",
        "signature_sha256",
        "signing_identity_ref",
        "verified_digest",
        "verification_transcript_ref",
        "signature_reviewed",
    ),
    "vulnerability_scan": COMMON_FAMILY_FIELDS
    + (
        "scanner",
        "scanner_version",
        "scan_ref",
        "scan_sha256",
        "scanned_image_ref",
        "scanned_digest",
        "critical_count",
        "policy_result",
        "scan_reviewed",
    ),
    "build_slsa_provenance": COMMON_FAMILY_FIELDS
    + (
        "build_provenance_ref",
        "build_provenance_sha256",
        "slsa_attestation_ref",
        "slsa_attestation_sha256",
        "slsa_level",
        "builder_identity_ref",
        "build_subject_digest",
        "build_reviewed",
    ),
    "model_provenance": COMMON_FAMILY_FIELDS
    + (
        "model_id",
        "model_artifact_ref",
        "model_provenance_ref",
        "model_provenance_sha256",
        "weights_sha256",
        "model_sbom_ref",
        "model_sbom_sha256",
        "model_review_ref",
        "model_reviewed",
    ),
    "gpu_runtime_provenance": COMMON_FAMILY_FIELDS
    + (
        "cluster_context_ref",
        "worker_pod_ref",
        "gpu_node_ref",
        "gpu_model",
        "gpu_count",
        "driver_version",
        "runtime_provenance_ref",
        "runtime_provenance_sha256",
        "non_mock_runtime",
        "scheduled_with_gpu_limit",
        "gpu_runtime_reviewed",
    ),
    "registry_attestation": COMMON_FAMILY_FIELDS
    + (
        "registry",
        "registry_attestation_ref",
        "registry_attestation_sha256",
        "immutable_tag_policy_ref",
        "admission_policy_ref",
        "registry_review_ref",
        "registry_reviewed",
    ),
}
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
)
REQUIRED_COMMAND_NAMES = ATTESTATION_FAMILIES + (
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_artifacts",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "strict_bhs_run_ref",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_head_sha",
    "required_checks_ref",
    "checks_sha256",
    "checks_passed",
    "checks_reviewed",
)
REQUIRED_REVIEW_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "manual_review_ref",
    "manual_review_sha256",
    "score_artifact_ref",
    "score_artifact_sha256",
    "independent_reviewer",
    "reviewer_not_author",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "blockers_acknowledged",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "phase39_claimable_100",
    "local_shape_only",
    "helper_verifies_artifact_existence",
    "helper_authenticates_attestations",
    "synthetic_packet_is_evidence",
    "production_or_live_bhs_claimed",
    "requires_real_reviewed_attestations",
)

REAL_REVIEW_STATUSES = frozenset(
    {
        "approved-reviewed",
        "attested-reviewed",
        "manual-reviewed",
        "provenance-reviewed",
        "reviewed-approved",
        "scan-reviewed",
        "verified-reviewed",
    }
)
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "pending_real_review", "template_required"}
)
APPROVED_SOURCE_ENVIRONMENTS = frozenset(
    {"approved_staging", "approved_staging_cluster", "production", "production_cluster"}
)
REVIEWED_POLICY_RESULTS = frozenset(
    {"approved-reviewed", "no-critical-reviewed", "passed-reviewed"}
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "valid",
        "validated",
        "verified",
    }
)
LOCAL_PLACEHOLDER_MARKERS = (
    "127.0.0.1",
    "::1",
    "dev-only",
    "example.com",
    "fixture",
    "localhost",
    "mock://",
    "template://",
)
FORBIDDEN_REF_SCHEMES = frozenset({"dev", "file", "local", "mock"})
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "authorization",
        "client_secret",
        "credential",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset({"contains_secret_values"})

SUPPLY_CHAIN_ATTESTATION_ACCEPTANCE_BLOCKERS = (
    "Template and local synthetic packet shapes are non-evidence.",
    "Real reviewed SBOM for the exact immutable image digest is required.",
    "Real immutable image digest and signature verification artifacts are required.",
    "Real reviewed vulnerability scan with zero critical findings is required.",
    "Real SLSA/build provenance and builder identity attestations are required.",
    "Real reviewed model provenance, model SBOM, and model digest artifacts are required.",
    "Real reviewed GPU runtime provenance from a non-mock scheduled worker is required.",
    "Real registry attestation, immutable tag policy, and admission policy refs are required.",
    "Redacted command transcripts and SHA-256 digests are required.",
    "Aggregate/ledger refs, PR/check refs, and independent review artifacts are required.",
    "Local shape validation cannot raise official BHS score or make BHS 100 claimable.",
)


@dataclass(frozen=True)
class Phase39SupplyChainAttestationAcceptanceResult:
    """Structured result for local PHASE-39 attestation packet checks."""

    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_attestation_refs_complete: bool
    missing_attestation_families: list[str]
    validated_attestation_families: list[str]
    missing: list[str]
    rejected: list[str]

    def as_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload.update(
            {
                "phase": PHASE_ID,
                "scope": "phase39_supply_chain_attestation_acceptance_packet",
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "shape_only_valid": self.packet_shape_valid,
                "local_shape_only": True,
                "helper_verifies_artifact_existence": False,
                "helper_authenticates_attestations": False,
                "remaining_blockers_for_bhs_100": (
                    phase39_supply_chain_attestation_acceptance_packet_blockers()
                ),
            }
        )
        return payload


def phase39_supply_chain_attestation_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-39 attestation acceptance contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "local_shape_only": True,
        "shells_out": False,
        "runs_scanners": False,
        "verifies_signatures": False,
        "queries_registry": False,
        "queries_gpu_runtime": False,
        "authenticates_reviewers": False,
        "helper_verifies_artifact_existence": False,
        "helper_authenticates_attestations": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "attestation_families": list(ATTESTATION_FAMILIES),
        "required_command_names": list(REQUIRED_COMMAND_NAMES),
        "required_family_fields": {
            family: list(fields) for family, fields in FAMILY_REQUIRED_FIELDS.items()
        },
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "rejects_stale_commit_or_range": True,
        "rejects_mutable_tags": True,
        "rejects_placeholders_local_or_dev_proof": True,
        "rejects_score_100_overclaims": True,
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_attestation_acceptance_packet_blockers()
        ),
    }


def phase39_supply_chain_attestation_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed PHASE-39 artifacts exist."""

    return list(SUPPLY_CHAIN_ATTESTATION_ACCEPTANCE_BLOCKERS)


def phase39_supply_chain_attestation_acceptance_packet_template() -> dict[str, Any]:
    """Return a non-evidence PHASE-39 attestation acceptance template."""

    families = {
        family: _template_family(family)
        for family in ATTESTATION_FAMILIES
    }
    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "template_notice": (
            "This template is not SBOM, signature, vulnerability, provenance, "
            "registry, command transcript, PR/check, ledger, or independent review "
            "evidence and cannot make BHS 100 claimable."
        ),
        "generated_at": "<ISO-8601-template-generation-time>",
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "<repository-url>",
            "branch": "<branch-name>",
            "current_commit_sha": "<current-40-character-commit-sha>",
            "current_commit_range": "<base-sha>..<current-sha>",
            "image_ref": "<immutable-image-ref-with-sha256-digest>",
            "image_digest": "<sha256-image-digest>",
            "packet_scope": "phase39_supply_chain_attestation_acceptance",
        },
        "attestation_families": families,
        "command_transcripts_digests": {
            "items": [
                {
                    "name": "<required-command-name>",
                    "command_ref": "<path-to-redacted-command-record>",
                    "command_sha256": "<sha256-of-command-record>",
                    "transcript_ref": "<path-to-redacted-transcript>",
                    "transcript_sha256": "<sha256-of-transcript>",
                    "digest_algorithm": "sha256",
                    "expected_exit_code": "<expected-exit-code>",
                    "actual_exit_code": "<actual-exit-code>",
                    "redacted": "<true-after-redaction-review>",
                }
            ]
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<path-to-aggregate-breakdown>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<path-to-bhs-ledger>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "ledger_delta_ref": "<path-to-ledger-delta>",
            "strict_bhs_run_ref": "<path-to-strict-bhs-run>",
            "refs_bind_current_commit": "<true-after-review>",
        },
        "pr_check_refs": {
            "pr_ref": "<pull-request-ref>",
            "pr_head_sha": "<current-40-character-commit-sha>",
            "required_checks_ref": "<path-to-required-checks>",
            "checks_sha256": "<sha256-of-checks-summary>",
            "checks_passed": "<true-after-hosted-checks>",
            "checks_reviewed": "<true-after-review>",
        },
        "independent_review_artifacts": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<path-to-reviewer-identity>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "manual_review_ref": "<path-to-manual-review>",
            "manual_review_sha256": "<sha256-of-manual-review>",
            "score_artifact_ref": "<path-to-score-artifact>",
            "score_artifact_sha256": "<sha256-of-score-artifact>",
            "independent_reviewer": "<true-after-independent-review>",
            "reviewer_not_author": "<true-after-independent-review>",
            "reviewed_commit_sha": "<current-40-character-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-sha>",
            "blockers_acknowledged": "<true-after-review>",
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase39_claimable_100": False,
            "local_shape_only": True,
            "helper_verifies_artifact_existence": False,
            "helper_authenticates_attestations": False,
            "synthetic_packet_is_evidence": False,
            "production_or_live_bhs_claimed": False,
            "requires_real_reviewed_attestations": True,
        },
        "remaining_blockers": phase39_supply_chain_attestation_acceptance_packet_blockers(),
    }


def load_phase39_supply_chain_attestation_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the PHASE-39 attestation acceptance template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase39_supply_chain_attestation_acceptance_packet(payload)


def load_phase39_supply_chain_attestation_acceptance_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-39 attestation acceptance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase39_supply_chain_attestation_acceptance_packet(
        payload,
        **kwargs,
    )


def phase39_supply_chain_attestation_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Return a nonclaiming summary for a PHASE-39 attestation packet."""

    result = (
        validate_phase39_supply_chain_attestation_acceptance_packet(payload, **kwargs)
        if payload is not None
        else None
    )
    return {
        "phase": PHASE_ID,
        "scope": "phase39_supply_chain_attestation_acceptance_summary",
        "status": (
            "attestation_refs_shape_supplied"
            if result and result["packet_shape_valid"]
            else "blocked"
        ),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "helper_authenticates_attestations": False,
        "remaining_blockers_for_bhs_100": (
            phase39_supply_chain_attestation_acceptance_packet_blockers()
        ),
    }


def validate_phase39_supply_chain_attestation_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-39 template or supplied packet shape.

    A valid packet means all required references are shaped consistently. It does
    not prove that the referenced artifacts are real, reviewed, retained, fresh,
    immutable, or sufficient for BHS closure.
    """

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            missing=[],
            rejected=["PHASE-39 attestation acceptance packet must be a JSON object"],
            missing_attestation_families=[],
            validated_attestation_families=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    template_only = payload.get("template_only") is True
    packet_mode = payload.get("template_only") is False

    _validate_top_level(
        payload,
        expected_bhk_version=expected_bhk_version,
        template_only=template_only,
        packet_mode=packet_mode,
        missing=missing,
        rejected=rejected,
    )

    subject = _mapping(payload.get("subject"))
    _validate_required_fields("subject", subject, REQUIRED_SUBJECT_FIELDS, missing)
    if packet_mode:
        _validate_commit_pair(
            "subject",
            subject.get("current_commit_sha"),
            subject.get("current_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_image_ref(
            "subject.image_ref",
            subject.get("image_ref"),
            expected_digest=str(subject.get("image_digest", "")),
            rejected=rejected,
        )
        _validate_digest_ref("subject.image_digest", subject.get("image_digest"), rejected)

    families = _mapping(payload.get("attestation_families"))
    missing_families: list[str] = []
    validated_families: list[str] = []
    for family in ATTESTATION_FAMILIES:
        section = families.get(family)
        if not isinstance(section, Mapping):
            missing.append(f"attestation_families.{family}")
            missing_families.append(family)
            continue
        validated_families.append(family)
        _validate_family(
            family,
            section,
            template_only=template_only,
            packet_mode=packet_mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            expected_image_digest=str(subject.get("image_digest", "")),
            missing=missing,
            rejected=rejected,
        )

    _validate_command_transcripts(
        _mapping(payload.get("command_transcripts_digests")),
        template_only=template_only,
        packet_mode=packet_mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_section(
        "aggregate_ledger_refs",
        _mapping(payload.get("aggregate_ledger_refs")),
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        packet_mode=packet_mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_named_section(
        "pr_check_refs",
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_FIELDS,
        packet_mode=packet_mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_independent_review_artifacts(
        _mapping(payload.get("independent_review_artifacts")),
        packet_mode=packet_mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    if not _string_list(payload.get("remaining_blockers")):
        missing.append("remaining_blockers")

    if packet_mode:
        _validate_real_refs(payload, rejected=rejected)
        _validate_digest_fields(payload, rejected=rejected)
        _reject_local_placeholder_values(payload, rejected=rejected)

    if packet_mode:
        _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        template_shape_valid=template_only and not missing and not rejected,
        packet_shape_valid=packet_mode and not missing and not rejected,
        missing=missing,
        rejected=rejected,
        missing_attestation_families=missing_families,
        validated_attestation_families=validated_families,
    )


def _template_family(family: str) -> dict[str, Any]:
    section = {
        "family": family,
        "status": "missing_real_evidence",
        "source_environment": "<production-or-approved-staging>",
        "artifact_ref": f"<path-to-reviewed-{family}-artifact>",
        "artifact_sha256": f"<sha256-of-{family}-artifact>",
        "review_ref": f"<path-to-reviewed-{family}-review>",
        "review_sha256": f"<sha256-of-{family}-review>",
        "reviewed_commit_sha": "<current-40-character-commit-sha>",
        "reviewed_commit_range": "<base-sha>..<current-sha>",
        "captured_at": "<ISO-8601-capture-time>",
    }
    section.update(
        {
            key: f"<{key.replace('_', '-')}-real-reviewed-value>"
            for key in FAMILY_REQUIRED_FIELDS[family]
            if key not in section
        }
    )
    return section


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    template_only: bool,
    packet_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_fields("", payload, REQUIRED_TOP_LEVEL_FIELDS, missing)
    if template_only and _is_blank(payload.get("template_notice")):
        missing.append("template_notice")

    if template_only:
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif packet_mode:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied packets")
    else:
        rejected.append("template_only must be true for templates or false for packets")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")


def _validate_family(
    family: str,
    section: Mapping[str, Any],
    *,
    template_only: bool,
    packet_mode: bool,
    current_commit_sha: str,
    current_commit_range: str,
    expected_image_digest: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"attestation_families.{family}"
    _validate_required_fields(prefix, section, FAMILY_REQUIRED_FIELDS[family], missing)
    if section.get("family") != family:
        rejected.append(f"{prefix}.family must be {family}")
    if template_only:
        if str(section.get("status", "")) not in TEMPLATE_STATUSES:
            rejected.append(f"{prefix}.status must be a template missing-evidence status")
        return

    if not packet_mode:
        return

    if str(section.get("status", "")) not in REAL_REVIEW_STATUSES:
        rejected.append(f"{prefix}.status must be a reviewed attestation status")
    if str(section.get("source_environment", "")) not in APPROVED_SOURCE_ENVIRONMENTS:
        rejected.append(
            f"{prefix}.source_environment must be production or approved staging"
        )
    _validate_commit_pair(
        prefix,
        section.get("reviewed_commit_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_family_semantics(
        family,
        section,
        prefix=prefix,
        expected_image_digest=expected_image_digest,
        rejected=rejected,
    )


def _validate_family_semantics(
    family: str,
    section: Mapping[str, Any],
    *,
    prefix: str,
    expected_image_digest: str,
    rejected: list[str],
) -> None:
    if family == "reviewed_sbom":
        _validate_image_ref(
            f"{prefix}.image_ref",
            section.get("image_ref"),
            expected_digest=expected_image_digest,
            rejected=rejected,
        )
        _validate_digest_match(
            f"{prefix}.image_digest",
            section.get("image_digest"),
            expected_image_digest,
            rejected,
        )
        if _int_or_none(section.get("package_count")) is None:
            rejected.append(f"{prefix}.package_count must be an integer")
    elif family == "image_digest_signature":
        _validate_image_ref(
            f"{prefix}.image_ref",
            section.get("image_ref"),
            expected_digest=expected_image_digest,
            rejected=rejected,
        )
        for field in ("image_digest", "verified_digest"):
            _validate_digest_match(
                f"{prefix}.{field}",
                section.get(field),
                expected_image_digest,
                rejected,
            )
        if section.get("signature_reviewed") is not True:
            rejected.append(f"{prefix}.signature_reviewed must be true")
    elif family == "vulnerability_scan":
        _validate_image_ref(
            f"{prefix}.scanned_image_ref",
            section.get("scanned_image_ref"),
            expected_digest=expected_image_digest,
            rejected=rejected,
        )
        _validate_digest_match(
            f"{prefix}.scanned_digest",
            section.get("scanned_digest"),
            expected_image_digest,
            rejected,
        )
        if _int_or_none(section.get("critical_count")) != 0:
            rejected.append(f"{prefix}.critical_count must be 0")
        if str(section.get("policy_result", "")) not in REVIEWED_POLICY_RESULTS:
            rejected.append(f"{prefix}.policy_result must be reviewed, not a bare pass")
        if section.get("scan_reviewed") is not True:
            rejected.append(f"{prefix}.scan_reviewed must be true")
    elif family == "build_slsa_provenance":
        _validate_digest_match(
            f"{prefix}.build_subject_digest",
            section.get("build_subject_digest"),
            expected_image_digest,
            rejected,
        )
        if section.get("build_reviewed") is not True:
            rejected.append(f"{prefix}.build_reviewed must be true")
    elif family == "model_provenance":
        if _is_placeholder_or_local(str(section.get("model_id", ""))):
            rejected.append(f"{prefix}.model_id must not be mock/fake/local/dev")
        if section.get("model_reviewed") is not True:
            rejected.append(f"{prefix}.model_reviewed must be true")
    elif family == "gpu_runtime_provenance":
        if _int_or_none(section.get("gpu_count")) is None or int(section["gpu_count"]) < 1:
            rejected.append(f"{prefix}.gpu_count must be an integer >= 1")
        if section.get("non_mock_runtime") is not True:
            rejected.append(f"{prefix}.non_mock_runtime must be true")
        if section.get("scheduled_with_gpu_limit") is not True:
            rejected.append(f"{prefix}.scheduled_with_gpu_limit must be true")
        if section.get("gpu_runtime_reviewed") is not True:
            rejected.append(f"{prefix}.gpu_runtime_reviewed must be true")
    elif family == "registry_attestation":
        if section.get("registry_reviewed") is not True:
            rejected.append(f"{prefix}.registry_reviewed must be true")


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    template_only: bool,
    packet_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("command_transcripts_digests.items")
        return
    if template_only:
        return
    if not packet_mode:
        return

    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            continue
        _validate_required_fields(prefix, item, REQUIRED_COMMAND_ITEM_FIELDS, missing)
        name = str(item.get("name", ""))
        seen.add(name)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        expected = _int_or_none(item.get("expected_exit_code"))
        actual = _int_or_none(item.get("actual_exit_code"))
        if expected is None or actual is None or expected != actual:
            rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
    for required_name in REQUIRED_COMMAND_NAMES:
        if required_name not in seen:
            missing.append(f"command_transcripts_digests.items.{required_name}")


def _validate_named_section(
    name: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    *,
    packet_mode: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_fields(name, section, required_fields, missing)
    if not packet_mode:
        return
    for field in (
        "refs_bind_current_commit",
        "checks_passed",
        "checks_reviewed",
    ):
        if field in section and section.get(field) is not True:
            rejected.append(f"{name}.{field} must be true")


def _validate_independent_review_artifacts(
    section: Mapping[str, Any],
    *,
    packet_mode: bool,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    name = "independent_review_artifacts"
    _validate_required_fields(name, section, REQUIRED_REVIEW_FIELDS, missing)
    if not packet_mode:
        return
    if section.get("independent_reviewer") is not True:
        rejected.append(f"{name}.independent_reviewer must be true")
    if section.get("reviewer_not_author") is not True:
        rejected.append(f"{name}.reviewer_not_author must be true")
    if section.get("blockers_acknowledged") is not True:
        rejected.append(f"{name}.blockers_acknowledged must be true")
    reviewer_id = str(section.get("reviewer_id", "")).strip().casefold()
    if reviewer_id in {"", "self", "author", "reviewer", "tbd"}:
        rejected.append(f"{name}.reviewer_id must identify an independent reviewer")
    _validate_commit_pair(
        name,
        section.get("reviewed_commit_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_guardrails(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    name = "claimability_guardrails"
    _validate_required_fields(name, section, REQUIRED_GUARDRAIL_FIELDS, missing)
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase39_claimable_100",
        "helper_verifies_artifact_existence",
        "helper_authenticates_attestations",
        "synthetic_packet_is_evidence",
        "production_or_live_bhs_claimed",
    )
    if section.get("official_bhs_score") not in (0, None):
        rejected.append(f"{name}.official_bhs_score must be 0")
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{name}.{field} must be false")
    for field in ("local_shape_only", "requires_real_reviewed_attestations"):
        if section.get(field) is not True:
            rejected.append(f"{name}.{field} must be true")


def _validate_required_fields(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    missing: list[str],
) -> None:
    if not section and prefix:
        missing.append(prefix)
    for field in required_fields:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}" if prefix else field)


def _validate_commit_pair(
    prefix: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit = str(commit_sha or "").strip()
    commit_range_text = str(commit_range or "").strip()
    if not _is_full_sha(commit):
        rejected.append(f"{prefix}.current_commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current revision")
    if ".." not in commit_range_text:
        rejected.append(f"{prefix}.current_commit_range must contain '..'")
    elif current_commit_range and commit_range_text != current_commit_range:
        rejected.append(f"{prefix}.current_commit_range does not match reviewed range")
    if commit and commit_range_text and commit not in commit_range_text:
        rejected.append(f"{prefix}.current_commit_range must include current_commit_sha")


def _validate_real_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if _is_ref_key(key_text):
                _validate_ref_value(nested_path, nested, rejected=rejected)
            _validate_real_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_real_refs(nested, rejected=rejected, path=f"{path}[{index}]")


def _validate_ref_value(path: str, value: Any, *, rejected: list[str]) -> None:
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_ref_value(f"{path}[{index}]", item, rejected=rejected)
        return
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_or_local(text):
        rejected.append(f"{path} must reference a real reviewed non-local artifact")
    parsed = urlparse(text)
    if parsed.scheme in FORBIDDEN_REF_SCHEMES:
        rejected.append(f"{path} must not use local/mock/dev/file refs")


def _validate_digest_fields(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered.endswith("_sha256") or lowered == "sha256":
                _validate_sha256(nested_path, nested, rejected)
            elif lowered.endswith("_digest") or lowered in {
                "image_digest",
                "scanned_digest",
                "verified_digest",
            }:
                _validate_digest_ref(nested_path, nested, rejected)
            _validate_digest_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_digest_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _validate_image_ref(
    path: str,
    value: Any,
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    text = str(value or "").strip()
    if not text:
        return
    lowered = text.casefold()
    if ":latest" in lowered or lowered.endswith("/latest"):
        rejected.append(f"{path} must not use a mutable latest tag")
    if "@sha256:" not in lowered:
        rejected.append(f"{path} must be pinned by immutable sha256 digest")
        return
    digest = "sha256:" + text.rsplit("@sha256:", 1)[1].split("/", 1)[0]
    _validate_digest_ref(f"{path}.digest", digest, rejected)
    if expected_digest and digest != expected_digest:
        rejected.append(f"{path} digest must match subject.image_digest")


def _validate_digest_match(
    path: str,
    value: Any,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_digest_ref(path, value, rejected)
    if expected_digest and str(value or "").strip() != expected_digest:
        rejected.append(f"{path} must match subject.image_digest")


def _validate_sha256(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    normalized = text.removeprefix("sha256:")
    if len(normalized) != 64 or not all(char in "0123456789abcdefABCDEF" for char in normalized):
        rejected.append(f"{path} must be SHA-256")


def _validate_digest_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text.startswith("sha256:"):
        rejected.append(f"{path} must be sha256:<64 hex chars>")
        return
    _validate_sha256(path, text, rejected)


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
            lowered = key_text.casefold()
            if lowered.endswith("claimable_100") and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if _is_score_key(lowered) and _int_or_none(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                (lowered.endswith("status") or lowered.endswith("result"))
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
                rejected.append(f"{nested_path} must not use claiming language")
            if isinstance(nested, str):
                lowered_value = nested.casefold()
                is_blocker_text = "remaining_blockers" in nested_path
                is_negative_boundary = "cannot" in lowered_value or "not " in lowered_value
                if (
                    not is_blocker_text
                    and not is_negative_boundary
                    and any(token in lowered_value for token in ("bhs 100", "score100"))
                ):
                    rejected.append(f"{nested_path} must not claim BHS 100")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_secret_like_keys(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_local_placeholder_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_local_placeholder_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_placeholder_values(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder_or_local(value):
        rejected.append(f"{path} must not be placeholder, local, mock, fixture, or dev")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    missing_attestation_families: list[str],
    validated_attestation_families: list[str],
) -> dict[str, Any]:
    return Phase39SupplyChainAttestationAcceptanceResult(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_attestation_refs_complete=packet_shape_valid,
        missing_attestation_families=missing_attestation_families,
        validated_attestation_families=validated_attestation_families,
        missing=missing,
        rejected=rejected,
    ).as_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _is_ref_key(key: str) -> bool:
    lowered = key.casefold()
    return lowered.endswith("_ref") or lowered.endswith("_refs") or lowered == "artifact_ref"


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


def _is_placeholder_or_local(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    return (
        (text.startswith("<") and text.endswith(">"))
        or lowered in {"", "dev", "local", "mock", "placeholder", "sample", "tbd", "todo"}
        or any(marker in lowered for marker in LOCAL_PLACEHOLDER_MARKERS)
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


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _is_score_key(key: str) -> bool:
    return key in {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase39_bhs_score",
        "phase39_score_claimed",
    } or key.endswith("_score")
