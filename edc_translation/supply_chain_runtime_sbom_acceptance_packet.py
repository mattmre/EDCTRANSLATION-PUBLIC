"""PHASE-39 runtime SBOM and provenance acceptance packet validation.

This module validates local JSON shape for image supply-chain, model, and GPU
runtime provenance evidence. It does not dereference artifacts, verify
signatures, run scanners, query registries or clusters, authenticate reviewers,
or raise official BHS.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-39"
TEMPLATE_ARTIFACT_TYPE = "phase39_supply_chain_runtime_sbom_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase39_supply_chain_runtime_sbom_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase39.supply_chain_runtime_sbom_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase39.supply_chain_runtime_sbom_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_supply_chain_runtime_sbom_shape_only"

SECTION_REQUIRED_FIELDS = {
    "review_subject": (
        "repository",
        "branch",
        "current_commit_sha",
        "reviewed_commit_range",
        "image_ref",
        "image_digest",
        "generated_at",
        "acceptance_scope",
    ),
    "reviewed_sbom_refs": (
        "sbom_ref",
        "sbom_sha256",
        "sbom_format",
        "package_count",
        "reviewed_by",
        "review_ref",
        "review_sha256",
        "reviewed",
    ),
    "image_signature_refs": (
        "image_ref",
        "image_digest",
        "signature_ref",
        "signature_sha256",
        "signing_identity_ref",
        "verified_digest",
        "verification_transcript_ref",
        "immutable_digest",
        "signature_verified",
        "reviewed",
    ),
    "vulnerability_scan_refs": (
        "scanner",
        "scanner_version",
        "scan_ref",
        "scan_sha256",
        "scanned_image_ref",
        "scanned_digest",
        "critical_count",
        "high_count_reviewed",
        "policy_result",
        "reviewed",
    ),
    "slsa_build_provenance_refs": (
        "build_provenance_ref",
        "build_provenance_sha256",
        "slsa_attestation_ref",
        "slsa_attestation_sha256",
        "slsa_level",
        "builder_identity_ref",
        "build_subject_digest",
        "reviewed",
    ),
    "model_provenance_refs": (
        "model_id",
        "model_artifact_ref",
        "model_artifact_sha256",
        "model_license_ref",
        "model_license_sha256",
        "model_sbom_ref",
        "model_sbom_sha256",
        "model_review_ref",
        "reviewed",
    ),
    "gpu_runtime_provenance_refs": (
        "cluster_context_ref",
        "worker_pod_ref",
        "gpu_node_ref",
        "gpu_inventory_ref",
        "runtime_provenance_ref",
        "runtime_provenance_sha256",
        "gpu_driver_version_ref",
        "gpu_driver_version_sha256",
        "non_mock_runtime",
        "gpu_scheduled",
        "reviewed",
    ),
    "registry_attestation_refs": (
        "registry_ref",
        "registry_attestation_ref",
        "registry_attestation_sha256",
        "immutable_tag_policy_ref",
        "admission_policy_ref",
        "provenance_policy_ref",
        "reviewed",
    ),
    "command_transcripts_digests": (
        "sbom_command_ref",
        "sbom_command_sha256",
        "signature_command_ref",
        "signature_command_sha256",
        "scan_command_ref",
        "scan_command_sha256",
        "slsa_command_ref",
        "slsa_command_sha256",
        "model_command_ref",
        "model_command_sha256",
        "gpu_command_ref",
        "gpu_command_sha256",
        "registry_command_ref",
        "registry_command_sha256",
        "transcript_bundle_ref",
        "transcript_bundle_sha256",
        "digest_algorithm",
        "redacted",
        "captured_at",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_breakdown_sha256",
        "bhs_ledger_ref",
        "bhs_ledger_sha256",
        "ledger_delta_ref",
        "ledger_delta_sha256",
        "strict_bhs_run_ref",
        "current_commit_sha",
        "reviewed_commit_range",
        "refs_bind_current_commit",
    ),
    "pr_check_refs": (
        "pr_ref",
        "pr_head_sha",
        "hosted_ci_check_ref",
        "hosted_ci_check_sha256",
        "required_checks_ref",
        "required_checks_sha256",
        "checks_reviewed",
    ),
    "independent_review_refs": (
        "reviewer_id",
        "reviewer_identity_ref",
        "reviewer_identity_sha256",
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "score_artifact_sha256",
        "independent",
        "no_self_review",
        "implementer_id",
        "review_status",
        "blockers_acknowledged",
    ),
    "claimability_guardrails": (
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "phase39_claimable_100",
        "local_shape_only",
        "helper_verifies_artifact_existence",
        "helper_authenticates_artifacts",
        "template_is_evidence",
        "production_or_live_bhs_claimed",
        "requires_real_reviewed_runtime_sbom",
    ),
}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    *SECTION_REQUIRED_FIELDS.keys(),
    "remaining_blockers",
)

REF_FIELD_MARKERS = ("_ref", "_refs")
APPROVED_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_shape_only",
        "reviewed_with_blockers",
    }
)
APPROVED_SCAN_RESULTS = frozenset(
    {
        "no-critical-reviewed",
        "passed-with-reviewed-exceptions",
        "reviewed-policy-accepted",
    }
)
APPROVED_SLSA_LEVELS = frozenset({"SLSA-L2", "SLSA-L3", "SLSA-L4"})
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "current",
        "ok",
        "passed",
        "production_validated",
        "ready",
        "ready_for_claim",
        "score100",
        "score_100",
        "validated",
        "verified",
    }
)
PLACEHOLDER_TOKENS = (
    "127.0.0.1",
    "::1",
    "example.com",
    "fixture",
    "localhost",
    "mock",
    "placeholder",
    "sample",
    "template://",
    "tbd",
    "todo",
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "authorization",
        "client_secret",
        "credential",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "token",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "client_secret=",
    "password=",
    "token=",
)

RUNTIME_SBOM_BLOCKERS = (
    "PHASE-39 runtime SBOM validation is local shape-only.",
    "Real reviewed SBOM for the exact immutable image digest is required.",
    "Real image signature verification and registry attestation are required.",
    "Real vulnerability scan, SLSA/build provenance, model provenance, and GPU "
    "runtime provenance artifacts are required.",
    "Command transcripts, aggregate/ledger refs, PR/check refs, and independent "
    "manual review must be accepted by the official BHS path.",
    "Local packet validation cannot raise official BHS or make BHS 100 claimable.",
)


@dataclass(frozen=True)
class SupplyChainRuntimeSbomAcceptancePacketResult:
    """Structured PHASE-39 runtime SBOM acceptance result."""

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
    image_ref: str
    image_digest: str
    sbom_ref: str
    model_artifact_ref: str
    gpu_runtime_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def supply_chain_runtime_sbom_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-39 runtime SBOM acceptance contract."""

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
        "requires_reviewed_sbom": True,
        "requires_immutable_image_digest_signature": True,
        "requires_vulnerability_scan": True,
        "requires_slsa_build_provenance": True,
        "requires_model_provenance": True,
        "requires_gpu_runtime_provenance": True,
        "requires_registry_attestation": True,
        "requires_command_transcripts_and_digests": True,
        "requires_current_head_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_review": True,
        "rejects_template_as_evidence": True,
        "rejects_production_live_official_bhs_claims": True,
        "rejects_claimable_100_overclaims": True,
        "rejects_mock_or_template_refs": True,
        "rejects_secret_like_keys": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(RUNTIME_SBOM_BLOCKERS),
    }


def phase39_supply_chain_runtime_sbom_acceptance_packet_contract() -> dict[str, Any]:
    """Compatibility alias for the PHASE-39 contract."""

    return supply_chain_runtime_sbom_acceptance_packet_contract()


def phase39_supply_chain_runtime_sbom_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local shape validation."""

    return list(RUNTIME_SBOM_BLOCKERS)


def supply_chain_runtime_sbom_acceptance_packet_template() -> dict[str, Any]:
    """Return a non-evidence PHASE-39 runtime SBOM template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "template_notice": (
            "Template only. This is not SBOM, signature, vulnerability scan, "
            "SLSA, model, GPU runtime, registry, PR/check, ledger, or independent "
            "review evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "review_subject": {
            "repository": "<repository-url>",
            "branch": "<branch>",
            "current_commit_sha": "<current-40-character-sha>",
            "reviewed_commit_range": "<base-sha>..<current-sha>",
            "image_ref": "<image-ref-pinned-by-sha256>",
            "image_digest": "<sha256:image-digest>",
            "generated_at": "<ISO-8601-time>",
            "acceptance_scope": "PHASE-39 runtime SBOM acceptance",
        },
        "reviewed_sbom_refs": {
            "sbom_ref": "<reviewed-sbom-ref>",
            "sbom_sha256": "<sha256-of-sbom>",
            "sbom_format": "<SPDX-or-CycloneDX>",
            "package_count": "<integer-package-count>",
            "reviewed_by": "<reviewer-id>",
            "review_ref": "<review-record-ref>",
            "review_sha256": "<sha256-of-review-record>",
            "reviewed": "<true-after-review>",
        },
        "image_signature_refs": {
            "image_ref": "<image-ref-pinned-by-sha256>",
            "image_digest": "<sha256:image-digest>",
            "signature_ref": "<signature-bundle-ref>",
            "signature_sha256": "<sha256-of-signature-bundle>",
            "signing_identity_ref": "<signing-identity-ref>",
            "verified_digest": "<sha256:image-digest>",
            "verification_transcript_ref": "<verification-transcript-ref>",
            "immutable_digest": "<true-after-review>",
            "signature_verified": "<true-after-review>",
            "reviewed": "<true-after-review>",
        },
        "vulnerability_scan_refs": {
            "scanner": "<scanner-name>",
            "scanner_version": "<scanner-version>",
            "scan_ref": "<scan-artifact-ref>",
            "scan_sha256": "<sha256-of-scan-artifact>",
            "scanned_image_ref": "<image-ref-pinned-by-sha256>",
            "scanned_digest": "<sha256:image-digest>",
            "critical_count": "<integer-critical-count>",
            "high_count_reviewed": "<true-after-review>",
            "policy_result": "<reviewed-policy-result>",
            "reviewed": "<true-after-review>",
        },
        "slsa_build_provenance_refs": {
            "build_provenance_ref": "<build-provenance-ref>",
            "build_provenance_sha256": "<sha256-of-build-provenance>",
            "slsa_attestation_ref": "<slsa-attestation-ref>",
            "slsa_attestation_sha256": "<sha256-of-slsa-attestation>",
            "slsa_level": "<SLSA-L2-or-higher>",
            "builder_identity_ref": "<builder-identity-ref>",
            "build_subject_digest": "<sha256:image-digest>",
            "reviewed": "<true-after-review>",
        },
        "model_provenance_refs": {
            "model_id": "<approved-model-id>",
            "model_artifact_ref": "<model-artifact-ref>",
            "model_artifact_sha256": "<sha256-of-model-artifact>",
            "model_license_ref": "<model-license-ref>",
            "model_license_sha256": "<sha256-of-model-license>",
            "model_sbom_ref": "<model-sbom-ref>",
            "model_sbom_sha256": "<sha256-of-model-sbom>",
            "model_review_ref": "<model-review-ref>",
            "reviewed": "<true-after-review>",
        },
        "gpu_runtime_provenance_refs": {
            "cluster_context_ref": "<approved-cluster-context-ref>",
            "worker_pod_ref": "<gpu-worker-pod-ref>",
            "gpu_node_ref": "<gpu-node-ref>",
            "gpu_inventory_ref": "<gpu-inventory-ref>",
            "runtime_provenance_ref": "<runtime-provenance-ref>",
            "runtime_provenance_sha256": "<sha256-of-runtime-provenance>",
            "gpu_driver_version_ref": "<gpu-driver-version-ref>",
            "gpu_driver_version_sha256": "<sha256-of-gpu-driver-version>",
            "non_mock_runtime": "<true-after-review>",
            "gpu_scheduled": "<true-after-review>",
            "reviewed": "<true-after-review>",
        },
        "registry_attestation_refs": {
            "registry_ref": "<registry-ref>",
            "registry_attestation_ref": "<registry-attestation-ref>",
            "registry_attestation_sha256": "<sha256-of-registry-attestation>",
            "immutable_tag_policy_ref": "<immutable-tag-policy-ref>",
            "admission_policy_ref": "<admission-policy-ref>",
            "provenance_policy_ref": "<provenance-policy-ref>",
            "reviewed": "<true-after-review>",
        },
        "command_transcripts_digests": {
            "sbom_command_ref": "<sbom-command-ref>",
            "sbom_command_sha256": "<sha256-of-sbom-command>",
            "signature_command_ref": "<signature-command-ref>",
            "signature_command_sha256": "<sha256-of-signature-command>",
            "scan_command_ref": "<scan-command-ref>",
            "scan_command_sha256": "<sha256-of-scan-command>",
            "slsa_command_ref": "<slsa-command-ref>",
            "slsa_command_sha256": "<sha256-of-slsa-command>",
            "model_command_ref": "<model-command-ref>",
            "model_command_sha256": "<sha256-of-model-command>",
            "gpu_command_ref": "<gpu-command-ref>",
            "gpu_command_sha256": "<sha256-of-gpu-command>",
            "registry_command_ref": "<registry-command-ref>",
            "registry_command_sha256": "<sha256-of-registry-command>",
            "transcript_bundle_ref": "<redacted-transcript-bundle-ref>",
            "transcript_bundle_sha256": "<sha256-of-transcript-bundle>",
            "digest_algorithm": "sha256",
            "redacted": "<true-after-redaction-review>",
            "captured_at": "<ISO-8601-time>",
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "ledger_delta_ref": "<ledger-delta-ref>",
            "ledger_delta_sha256": "<sha256-of-ledger-delta>",
            "strict_bhs_run_ref": "<strict-bhs-run-ref>",
            "current_commit_sha": "<current-40-character-sha>",
            "reviewed_commit_range": "<base-sha>..<current-sha>",
            "refs_bind_current_commit": "<true-after-review>",
        },
        "pr_check_refs": {
            "pr_ref": "<github-pr-url>",
            "pr_head_sha": "<current-40-character-sha>",
            "hosted_ci_check_ref": "<hosted-ci-check-ref>",
            "hosted_ci_check_sha256": "<sha256-of-hosted-ci-check>",
            "required_checks_ref": "<required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks>",
            "checks_reviewed": "<true-after-review>",
        },
        "independent_review_refs": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "manual_review_ref": "<manual-review-ref>",
            "manual_review_sha256": "<sha256-of-manual-review>",
            "score_artifact_ref": "<score-artifact-ref>",
            "score_artifact_sha256": "<sha256-of-score-artifact>",
            "independent": "<true-after-review>",
            "no_self_review": "<true-after-review>",
            "implementer_id": "<implementer-id>",
            "review_status": "<reviewed_with_blockers>",
            "blockers_acknowledged": "<true-after-review>",
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase39_claimable_100": False,
            "local_shape_only": True,
            "helper_verifies_artifact_existence": False,
            "helper_authenticates_artifacts": False,
            "template_is_evidence": False,
            "production_or_live_bhs_claimed": False,
            "requires_real_reviewed_runtime_sbom": True,
        },
        "remaining_blockers": list(RUNTIME_SBOM_BLOCKERS),
    }


def phase39_supply_chain_runtime_sbom_acceptance_packet_template() -> dict[str, Any]:
    """Compatibility alias for the PHASE-39 template."""

    return supply_chain_runtime_sbom_acceptance_packet_template()


def load_supply_chain_runtime_sbom_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-39 non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_supply_chain_runtime_sbom_acceptance_packet_template(payload)


def validate_supply_chain_runtime_sbom_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a PHASE-39 runtime SBOM template shape."""

    return _validate(payload, mode="template")


def validate_supply_chain_runtime_sbom_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-39 runtime SBOM packet shape.

    A valid result proves only local structure. It does not prove referenced
    artifacts exist, are fresh, are reviewed, or are sufficient for BHS closure.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def supply_chain_runtime_sbom_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming PHASE-39 packet summary."""

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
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
        "image_digest": result["image_digest"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(RUNTIME_SBOM_BLOCKERS),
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
            scope=f"phase39_runtime_sbom_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=[],
            rejected=["PHASE-39 runtime SBOM acceptance packet must be a JSON object"],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)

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
        expected_digest = str(
            sections.get("review_subject", {}).get("image_digest", "")
        )
        _validate_commit_binding(
            sections.get("review_subject", {}),
            section_name="review_subject",
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_image_binding(
            sections.get("review_subject", {}),
            section_name="review_subject",
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_reviewed_sbom(sections.get("reviewed_sbom_refs", {}), rejected)
        _validate_image_signature(
            sections.get("image_signature_refs", {}),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_vulnerability_scan(
            sections.get("vulnerability_scan_refs", {}),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_slsa_provenance(
            sections.get("slsa_build_provenance_refs", {}),
            expected_digest=expected_digest,
            rejected=rejected,
        )
        _validate_model_provenance(sections.get("model_provenance_refs", {}), rejected)
        _validate_gpu_runtime(
            sections.get("gpu_runtime_provenance_refs", {}),
            rejected,
        )
        _validate_registry_attestation(
            sections.get("registry_attestation_refs", {}),
            rejected,
        )
        _validate_commands(sections.get("command_transcripts_digests", {}), rejected)
        _validate_aggregate_ledger(
            sections.get("aggregate_ledger_refs", {}),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_pr_checks(
            sections.get("pr_check_refs", {}),
            current_commit_sha=current_commit_sha,
            rejected=rejected,
        )
        _validate_independent_review(
            sections.get("independent_review_refs", {}),
            rejected,
        )
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
        _validate_digest_fields(payload, rejected=rejected)
    _validate_claimability_guardrails(
        sections.get("claimability_guardrails", {}),
        rejected=rejected,
    )
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase39_runtime_sbom_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=packet_shape_valid,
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
            "PHASE-39 runtime SBOM acceptance packet template must not be used as evidence"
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
    rejected: list[str],
) -> None:
    if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must match Brutal Honesty Kit")
    if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_reviewed_sbom(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(section, "reviewed", "reviewed_sbom_refs", rejected)
    package_count = section.get("package_count")
    if not isinstance(package_count, int) or isinstance(package_count, bool):
        rejected.append("reviewed_sbom_refs.package_count must be an integer")
    elif package_count < 1:
        rejected.append("reviewed_sbom_refs.package_count must be positive")
    if str(section.get("sbom_format", "")).upper() not in {"SPDX-2.3", "CYCLONEDX-1.5"}:
        rejected.append("reviewed_sbom_refs.sbom_format must be SPDX-2.3 or CycloneDX-1.5")


def _validate_image_signature(
    section: Mapping[str, Any],
    *,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_image_binding(
        section,
        section_name="image_signature_refs",
        expected_digest=expected_digest,
        rejected=rejected,
    )
    _validate_digest_match(
        "image_signature_refs.verified_digest",
        section.get("verified_digest"),
        expected_digest,
        rejected,
    )
    _require_true(section, "immutable_digest", "image_signature_refs", rejected)
    _require_true(section, "signature_verified", "image_signature_refs", rejected)
    _require_true(section, "reviewed", "image_signature_refs", rejected)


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
    if section.get("critical_count") != 0:
        rejected.append("vulnerability_scan_refs.critical_count must be 0")
    _require_true(section, "high_count_reviewed", "vulnerability_scan_refs", rejected)
    _require_true(section, "reviewed", "vulnerability_scan_refs", rejected)
    if section.get("policy_result") not in APPROVED_SCAN_RESULTS:
        rejected.append(
            "vulnerability_scan_refs.policy_result must be a reviewed nonclaiming result"
        )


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
    rejected: list[str],
) -> None:
    model_id = str(section.get("model_id", "")).casefold()
    if not model_id:
        rejected.append("model_provenance_refs.model_id must be populated")
    if any(token in model_id for token in ("fixture", "mock", "sample", "test-model")):
        rejected.append("model_provenance_refs.model_id must not be mock or fixture")
    _require_true(section, "reviewed", "model_provenance_refs", rejected)


def _validate_gpu_runtime(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(section, "non_mock_runtime", "gpu_runtime_provenance_refs", rejected)
    _require_true(section, "gpu_scheduled", "gpu_runtime_provenance_refs", rejected)
    _require_true(section, "reviewed", "gpu_runtime_provenance_refs", rejected)


def _validate_registry_attestation(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(section, "reviewed", "registry_attestation_refs", rejected)


def _validate_commands(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("digest_algorithm") != "sha256":
        rejected.append("command_transcripts_digests.digest_algorithm must be sha256")
    _require_true(section, "redacted", "command_transcripts_digests", rejected)
    if not str(section.get("captured_at", "")).strip():
        rejected.append("command_transcripts_digests.captured_at must be populated")


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)
    _validate_commit_binding(
        section,
        section_name="aggregate_ledger_refs",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    pr_ref = str(section.get("pr_ref", "")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")
    if section.get("pr_head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha does not match current HEAD")
    if not _is_commit_sha(str(section.get("pr_head_sha", ""))):
        rejected.append("pr_check_refs.pr_head_sha must be a 40-char SHA")
    _require_true(section, "checks_reviewed", "pr_check_refs", rejected)


def _validate_independent_review(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("review_status") not in APPROVED_REVIEW_STATUSES:
        rejected.append(
            "independent_review_refs.review_status must be an accepted nonclaiming status"
        )
    _require_true(section, "independent", "independent_review_refs", rejected)
    _require_true(section, "no_self_review", "independent_review_refs", rejected)
    _require_true(section, "blockers_acknowledged", "independent_review_refs", rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    implementer_id = str(section.get("implementer_id", "")).strip()
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append(
            "independent_review_refs.reviewer_id must differ from implementer_id"
        )


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") not in (0, None):
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "phase39_claimable_100",
        "helper_verifies_artifact_existence",
        "helper_authenticates_artifacts",
        "template_is_evidence",
        "production_or_live_bhs_claimed",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("local_shape_only", "requires_real_reviewed_runtime_sbom"):
        if section.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_commit_binding(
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
        rejected.append(
            f"{section_name}.reviewed_commit_range does not match reviewed range"
        )
    if not _is_commit_sha(str(section.get("current_commit_sha", ""))):
        rejected.append(f"{section_name}.current_commit_sha must be a 40-char SHA")
    reviewed_range = str(section.get("reviewed_commit_range", ""))
    if ".." not in reviewed_range:
        rejected.append(f"{section_name}.reviewed_commit_range must be a commit range")


def _validate_image_binding(
    section: Mapping[str, Any],
    *,
    section_name: str,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_image_ref(
        f"{section_name}.image_ref",
        section.get("image_ref"),
        expected_digest=expected_digest,
        rejected=rejected,
    )
    _validate_digest_match(
        f"{section_name}.image_digest",
        section.get("image_digest"),
        expected_digest,
        rejected,
    )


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
        rejected.append(f"{path} digest must match review_subject.image_digest")


def _validate_digest_match(
    path: str,
    value: Any,
    expected_digest: str,
    rejected: list[str],
) -> None:
    _validate_digest_ref(path, value, rejected)
    if expected_digest and str(value or "").strip() != expected_digest:
        rejected.append(f"{path} must match review_subject.image_digest")


def _validate_digest_fields(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        field_name = path.rsplit(".", 1)[-1]
        if field_name.endswith("_sha256"):
            if not _is_sha256(value):
                rejected.append(f"{path} must be SHA-256")
        elif (
            field_name.endswith("_digest")
            and field_name != "immutable_digest"
        ) or field_name == "verified_digest":
            _validate_digest_ref(path, value, rejected)


def _validate_digest_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text.startswith("sha256:"):
        rejected.append(f"{path} must be sha256:<64 hex chars>")
        return
    if not _is_sha256(text.removeprefix("sha256:")):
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
        if field not in section:
            missing.append(f"{section_name}.{field}" if section_name else field)


def _reject_supplied_placeholders(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        text = value.strip()
        lowered = text.casefold()
        if text.startswith("<") and text.endswith(">"):
            rejected.append(f"{path} must not contain template placeholders")
        if any(token in lowered for token in PLACEHOLDER_TOKENS):
            rejected.append(f"{path} must not contain placeholder, mock, or local proof")


def _reject_template_refs(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not isinstance(value, str):
            continue
        field_name = path.rsplit(".", 1)[-1].casefold()
        if field_name.endswith(REF_FIELD_MARKERS) and "template" in value.casefold():
            rejected.append(f"{path} must not reference a template artifact")


def _reject_recursive_overclaims(payload: Mapping[str, Any], *, rejected: list[str]) -> None:
    claiming_text = (
        "bhs 100",
        "claimable_100=true",
        "official bhs 100",
        "official_bhs_score=100",
        "production/live proof",
        "production validated",
        "score100",
        "score_100",
    )
    for path, value in _walk(payload):
        if isinstance(value, str):
            lowered = value.strip().casefold()
            is_blocker_text = "remaining_blockers" in path
            is_negative_boundary = "cannot" in lowered or "not " in lowered
            if lowered in CLAIMING_STATUSES or (
                not (is_blocker_text and is_negative_boundary)
                and any(token in lowered for token in claiming_text)
            ):
                rejected.append(f"{path} must not contain official-BHS claim wording")
        elif path.endswith("official_bhs_score") and value not in (0, None):
            rejected.append(f"{path} must not claim a non-zero official BHS score")
        elif path.endswith("claimable_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif path.endswith("claimable_bhs_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif path.endswith("production_or_live_bhs_claimed") and value is True:
            rejected.append(f"{path} must not claim production/live BHS")


def _reject_secret_like_fields_and_values(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        field_name = path.rsplit(".", 1)[-1].casefold()
        if field_name in FORBIDDEN_SECRET_KEYS:
            rejected.append(f"{path} must not contain secret-like keys")
        if isinstance(value, str):
            lowered = value.casefold()
            if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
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
    subject = _mapping(payload.get("review_subject"))
    sbom = _mapping(payload.get("reviewed_sbom_refs"))
    model = _mapping(payload.get("model_provenance_refs"))
    gpu = _mapping(payload.get("gpu_runtime_provenance_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    result = SupplyChainRuntimeSbomAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        **{
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
        },
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=acceptance_refs_complete,
        reviewed_commit_sha=str(subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(subject.get("reviewed_commit_range", "")),
        image_ref=str(subject.get("image_ref", "")),
        image_digest=str(subject.get("image_digest", "")),
        sbom_ref=str(sbom.get("sbom_ref", "")),
        model_artifact_ref=str(model.get("model_artifact_ref", "")),
        gpu_runtime_ref=str(gpu.get("runtime_provenance_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(review.get("reviewer_id", "")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        blockers=[] if packet_shape_valid or template_shape_valid else rejected,
        remaining_blockers_for_bhs_100=list(RUNTIME_SBOM_BLOCKERS),
    )
    return result.to_dict()




def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in value
    )


def _is_commit_sha(value: str) -> bool:
    return len(value) == 40 and all(char in "0123456789abcdefABCDEF" for char in value)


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
    items.append((prefix, value))
    return items
