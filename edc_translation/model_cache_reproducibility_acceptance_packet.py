"""PHASE-22 model cache reproducibility acceptance packet validation.

This module validates a local-only PHASE-22 acceptance packet shape for model
cache provenance and reproducibility. It does not download models, rebuild a
cache, inspect referenced artifacts, authenticate reviewers, verify digests, or
make PHASE-22 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, TypeGuard

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-22"
TEMPLATE_ARTIFACT_TYPE = (
    "phase22_model_cache_reproducibility_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase22_model_cache_reproducibility_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase22.model_cache_reproducibility_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase22.model_cache_reproducibility_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUSES = {
    "supplied_shape_only",
    "local_model_cache_acceptance_shape_only",
    "pending_external_validation",
}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "template_notice",
    "brutal_honesty_kit",
    "subject",
    "model_cache_manifest",
    "reproduced_cache_evidence",
    "approved_license_chain",
    "model_digest_provenance",
    "runtime_load_smoke_refs",
    "current_commit_binding",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_approval",
    "acceptance_rules",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "phase_id",
    "packet_scope",
    "model_cache_scope",
)
REQUIRED_MANIFEST_FIELDS = (
    "manifest_ref",
    "manifest_sha256",
    "manifest_version",
    "artifact_count",
    "approved_manifest_review_ref",
    "approved_manifest_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "approval_status",
)
REQUIRED_REPRODUCTION_FIELDS = (
    "reproduction_run_ref",
    "reproduction_run_sha256",
    "fresh_checkout_ref",
    "fresh_checkout_sha256",
    "regenerated_hashes_ref",
    "regenerated_hashes_sha256",
    "cache_path_boundary_ref",
    "cache_path_boundary_sha256",
    "reproduced_from_clean_checkout",
    "hashes_match_manifest",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "review_status",
)
REQUIRED_LICENSE_FIELDS = (
    "license_chain_ref",
    "license_chain_sha256",
    "acquisition_evidence_ref",
    "acquisition_evidence_sha256",
    "license_review_ref",
    "license_review_sha256",
    "approved_licenses",
    "reviewer_approved",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_PROVENANCE_FIELDS = (
    "model_id",
    "source_model_id",
    "revision",
    "weights_sha256",
    "provenance_ref",
    "provenance_sha256",
    "sbom_ref",
    "sbom_sha256",
    "slsa_provenance_ref",
    "intoto_attestation_sha256",
    "digest_review_ref",
    "digest_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_RUNTIME_SMOKE_FIELDS = (
    "smoke_result_ref",
    "smoke_result_sha256",
    "runtime_config_ref",
    "runtime_config_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "model_loaded",
    "response_bound_to_model_digest",
    "mock_provider_used",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "review_status",
)
REQUIRED_COMMIT_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "git_status_ref",
    "git_status_sha256",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase22_ledger_entry_ref",
    "phase22_ledger_entry_sha256",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_head_sha",
    "required_checks_ref",
    "required_checks_sha256",
    "hosted_checks_ref",
    "hosted_checks_sha256",
    "focused_test_result_ref",
    "focused_test_result_sha256",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "approval_ref",
    "approval_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
)
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_approved_model_cache_manifest",
    "requires_reproduced_cache_evidence",
    "requires_approved_license_chain",
    "requires_model_digest_and_provenance",
    "requires_runtime_load_smoke_refs",
    "requires_current_commit_binding",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_reviewer_approval",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase22_claimable_100",
    "production_or_live_bhs_claimed",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "local_shape_only",
    "synthetic_packet_is_evidence",
    "requires_real_model_cache_reproduction",
)

SECTION_FIELDS = {
    "subject": REQUIRED_SUBJECT_FIELDS,
    "model_cache_manifest": REQUIRED_MANIFEST_FIELDS,
    "reproduced_cache_evidence": REQUIRED_REPRODUCTION_FIELDS,
    "approved_license_chain": REQUIRED_LICENSE_FIELDS,
    "model_digest_provenance": REQUIRED_PROVENANCE_FIELDS,
    "runtime_load_smoke_refs": REQUIRED_RUNTIME_SMOKE_FIELDS,
    "current_commit_binding": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_approval": REQUIRED_REVIEWER_FIELDS,
    "acceptance_rules": REQUIRED_ACCEPTANCE_RULE_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

SHAPE_ONLY_REVIEW_STATUSES = {
    "pending_external_validation",
    "reviewer_approval_refs_supplied",
    "shape_only_reviewed",
}
TEMPLATE_REVIEW_STATUSES = {
    "missing_real_review",
    "pending_independent_review",
    "template_required",
}
CLAIMING_STATUS_VALUES = {
    "accepted",
    "approved",
    "bhs100",
    "claimable",
    "claimable_100",
    "complete",
    "current",
    "live_validated",
    "passed",
    "production_validated",
    "ready",
    "ready_for_claim",
    "reviewed-pass",
    "score100",
    "score_100",
    "satisfied",
    "validated",
}
LOCAL_OR_MOCK_REF_MARKERS = (
    "127.0.0.1",
    "dev/",
    "dev-",
    "file://",
    "localhost",
    "mock://",
    "/tmp/",
)
TEMPLATE_REF_MARKERS = (
    "docs/evidence-templates/",
    ".template.json",
)
SHA256_RE = re.compile(r"^(?:sha256:)?[a-f0-9]{64}$")
GIT_SHA_RE = re.compile(r"^[a-f0-9]{40}$")

BHS_100_BLOCKERS = (
    "PHASE-22 model cache acceptance packet validation is local shape-only.",
    "A real approved model cache manifest must be reviewed with cache artifact "
    "digests and provenance.",
    "A clean-checkout cache reproduction run must regenerate hashes matching "
    "the approved manifest.",
    "The license chain must be approved against acquisition evidence for each "
    "model artifact.",
    "Runtime load smoke references must prove the approved model digest loaded "
    "without a mock provider.",
    "Current HEAD/range, aggregate/ledger refs, PR/check refs, and independent "
    "reviewer approval must be attached.",
    "Official BHS remains 0 and claimable_100 remains false in this helper.",
)


@dataclass(frozen=True)
class Phase22ModelCacheReproducibilityAcceptancePacketResult:
    """Structured result for PHASE-22 model cache acceptance checks."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_model_cache_acceptance_shape_valid: bool
    missing: list[str]
    rejected: list[str]
    reviewed_commit_sha: str | None
    reviewed_commit_range: str | None
    validated_sections: list[str]
    helper_claims_production_or_live_evidence: bool
    helper_claims_official_bhs_movement: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase22_model_cache_reproducibility_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-22 model cache acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "helper_verifies_digest_contents": False,
        "helper_reproduces_model_cache": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "rejects_templates_as_evidence": True,
        "rejects_local_mock_dev_proof": True,
        "rejects_live_production_or_official_bhs_claims": True,
        "required_sections": list(SECTION_FIELDS),
        "required_acceptance_rules": list(REQUIRED_ACCEPTANCE_RULE_FIELDS),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase22_model_cache_reproducibility_acceptance_packet_blockers() -> list[str]:
    """Return blockers left after local PHASE-22 packet shape validation."""

    return list(BHS_100_BLOCKERS)


def model_cache_reproducibility_acceptance_packet_template() -> dict[str, Any]:
    """Return the checked-in PHASE-22 non-evidence packet template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not model cache proof, "
            "license approval proof, runtime smoke proof, independent review "
            "proof, or claimable BHS 100 evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": PHASE_ID,
            "packet_scope": "local_shape_only",
            "model_cache_scope": "requires_real_reproduction_and_review",
        },
        "model_cache_manifest": {
            "manifest_ref": "<reviewed-approved-model-cache-manifest-ref>",
            "manifest_sha256": "<sha256-of-model-cache-manifest>",
            "manifest_version": "<approved-manifest-version>",
            "artifact_count": "<integer-greater-than-or-equal-to-1>",
            "approved_manifest_review_ref": (
                "<reviewed-approved-manifest-review-ref>"
            ),
            "approved_manifest_review_sha256": (
                "<sha256-of-approved-manifest-review>"
            ),
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "approval_status": "template_required",
        },
        "reproduced_cache_evidence": {
            "reproduction_run_ref": "<reviewed-cache-reproduction-run-ref>",
            "reproduction_run_sha256": "<sha256-of-cache-reproduction-run>",
            "fresh_checkout_ref": "<reviewed-fresh-checkout-proof-ref>",
            "fresh_checkout_sha256": "<sha256-of-fresh-checkout-proof>",
            "regenerated_hashes_ref": "<reviewed-regenerated-hashes-ref>",
            "regenerated_hashes_sha256": "<sha256-of-regenerated-hashes>",
            "cache_path_boundary_ref": "<reviewed-cache-path-boundary-ref>",
            "cache_path_boundary_sha256": "<sha256-of-cache-path-boundary>",
            "reproduced_from_clean_checkout": "<true-after-real-review>",
            "hashes_match_manifest": "<true-after-real-review>",
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "review_status": "template_required",
        },
        "approved_license_chain": {
            "license_chain_ref": "<reviewed-license-chain-ref>",
            "license_chain_sha256": "<sha256-of-license-chain>",
            "acquisition_evidence_ref": "<reviewed-acquisition-evidence-ref>",
            "acquisition_evidence_sha256": "<sha256-of-acquisition-evidence>",
            "license_review_ref": "<reviewed-license-approval-ref>",
            "license_review_sha256": "<sha256-of-license-approval>",
            "approved_licenses": ["<approved-license-id>"],
            "reviewer_approved": "<true-after-real-review>",
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "model_digest_provenance": {
            "model_id": "<approved-model-id>",
            "source_model_id": "<source-model-id>",
            "revision": "<source-model-revision>",
            "weights_sha256": "<sha256-of-model-weights>",
            "provenance_ref": "<reviewed-model-provenance-ref>",
            "provenance_sha256": "<sha256-of-model-provenance>",
            "sbom_ref": "<reviewed-model-sbom-ref>",
            "sbom_sha256": "<sha256-of-model-sbom>",
            "slsa_provenance_ref": "<reviewed-slsa-provenance-ref>",
            "intoto_attestation_sha256": "<sha256-of-intoto-attestation>",
            "digest_review_ref": "<reviewed-digest-review-ref>",
            "digest_review_sha256": "<sha256-of-digest-review>",
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "runtime_load_smoke_refs": {
            "smoke_result_ref": "<reviewed-runtime-load-smoke-result-ref>",
            "smoke_result_sha256": "<sha256-of-runtime-load-smoke-result>",
            "runtime_config_ref": "<reviewed-runtime-config-ref>",
            "runtime_config_sha256": "<sha256-of-runtime-config>",
            "command_transcript_ref": "<reviewed-command-transcript-ref>",
            "command_transcript_sha256": "<sha256-of-command-transcript>",
            "model_loaded": "<true-after-real-review>",
            "response_bound_to_model_digest": "<true-after-real-review>",
            "mock_provider_used": "<false-after-real-review>",
            "reviewed_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "review_status": "template_required",
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "commit_sha": "<current-commit-sha>",
            "commit_range": "<base-sha>..<current-commit-sha>",
            "git_status_ref": "<reviewed-git-status-ref>",
            "git_status_sha256": "<sha256-of-git-status-ref>",
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "phase22_ledger_entry_ref": "<reviewed-phase22-ledger-entry-ref>",
            "phase22_ledger_entry_sha256": "<sha256-of-phase22-ledger-entry>",
            "refs_bind_current_commit": "<true-after-real-review>",
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result>",
        },
        "reviewer_approval": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "approval_ref": "<reviewed-model-cache-approval-ref>",
            "approval_sha256": "<sha256-of-model-cache-approval>",
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent_reviewer": "<true-after-real-review>",
            "reviewer_not_author": "<true-after-real-review>",
        },
        "acceptance_rules": {
            "requires_approved_model_cache_manifest": True,
            "requires_reproduced_cache_evidence": True,
            "requires_approved_license_chain": True,
            "requires_model_digest_and_provenance": True,
            "requires_runtime_load_smoke_refs": True,
            "requires_current_commit_binding": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_reviewer_approval": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase22_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "synthetic_packet_is_evidence": False,
            "requires_real_model_cache_reproduction": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def load_model_cache_reproducibility_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-22 packet template."""

    return validate_model_cache_reproducibility_acceptance_packet(
        _load_json_object(path)
    )


def load_model_cache_reproducibility_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-22 model cache packet."""

    return validate_model_cache_reproducibility_acceptance_packet(
        _load_json_object(path),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_model_cache_reproducibility_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-22 template or supplied acceptance packet shape."""

    if not isinstance(payload, Mapping):
        result = Phase22ModelCacheReproducibilityAcceptancePacketResult(
            phase=PHASE_ID,
            scope="local_shape_only",
            template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
            packet_artifact_type=PACKET_ARTIFACT_TYPE,
            template_schema_version=(
                TEMPLATE_SCHEMA_VERSION
            ),
            packet_schema_version=(
                PACKET_SCHEMA_VERSION
            ),
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_model_cache_acceptance_shape_valid=False,
            missing=[],
            rejected=["PHASE-22 model cache acceptance packet must be a JSON object"],
            reviewed_commit_sha=None,
            reviewed_commit_range=None,
            validated_sections=[],
            helper_claims_production_or_live_evidence=False,
            helper_claims_official_bhs_movement=False,
            official_bhs_score=0,
            claimable_100=False,
            claimable_bhs_100=False,
            summary=_summary(False),
            remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
        )
        return result.to_dict()

    payload = dict(payload)
    template_missing, template_rejected = _validate_common_shape(
        payload,
        template_mode=True,
        current_commit_sha=None,
        current_commit_range=None,
    )
    packet_missing, packet_rejected = _validate_common_shape(
        payload,
        template_mode=False,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    template_shape_valid = not template_missing and not template_rejected
    packet_shape_valid = not packet_missing and not packet_rejected
    commit_binding = _mapping_at(payload, "current_commit_binding")
    reviewed_commit_sha = _string_or_none(commit_binding.get("commit_sha"))
    reviewed_commit_range = _string_or_none(commit_binding.get("commit_range"))
    result = Phase22ModelCacheReproducibilityAcceptancePacketResult(
        phase=PHASE_ID,
        scope="local_shape_only",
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
        supplied_model_cache_acceptance_shape_valid=packet_shape_valid,
        missing=packet_missing if not template_shape_valid else template_missing,
        rejected=packet_rejected if not template_shape_valid else template_rejected,
        reviewed_commit_sha=reviewed_commit_sha,
        reviewed_commit_range=reviewed_commit_range,
        validated_sections=_validated_sections(payload),
        helper_claims_production_or_live_evidence=False,
        helper_claims_official_bhs_movement=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=_summary(packet_shape_valid),
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    )
    return result.to_dict()


def _load_json_object(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _validate_common_shape(
    payload: Mapping[str, Any],
    *,
    template_mode: bool,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    rejected: list[str] = []
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
    for section, fields in SECTION_FIELDS.items():
        section_payload = payload.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(section)
            continue
        _require_fields(section_payload, fields, section, missing)

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if template_mode else PACKET_ARTIFACT_TYPE
    )
    expected_schema = TEMPLATE_SCHEMA_VERSION if template_mode else PACKET_SCHEMA_VERSION
    expected_template_only = template_mode
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        expected = "true" if expected_template_only else "false"
        rejected.append(f"template_only must be {expected}")

    bhk = payload.get("brutal_honesty_kit")
    if isinstance(bhk, Mapping):
        if bhk.get("name") != BRUTAL_HONESTY_KIT_NAME:
            rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
        if bhk.get("version") != BRUTAL_HONESTY_KIT_VERSION:
            rejected.append("brutal_honesty_kit.version must be 3.7.1")
    else:
        missing.append("brutal_honesty_kit")

    evidence_status = payload.get("evidence_status")
    if template_mode:
        if evidence_status != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        _validate_template_statuses(payload, rejected)
        return _dedupe(missing), _dedupe(rejected)

    if evidence_status not in PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be one of "
            f"{', '.join(sorted(PACKET_EVIDENCE_STATUSES))}"
        )
    _reject_placeholders(payload, rejected)
    _reject_template_refs(payload, rejected)
    _reject_local_or_mock_refs(payload, rejected)
    _reject_claiming_values(payload, rejected)
    _validate_packet_sections(payload, rejected)
    _validate_commit_binding(
        payload,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_sha256_fields(payload, rejected)
    return _dedupe(missing), _dedupe(rejected)


def _validate_template_statuses(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not path.endswith("review_status") and not path.endswith(
            "approval_status"
        ):
            continue
        if not isinstance(value, str):
            continue
        if value not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                f"{path} must be one of {', '.join(sorted(TEMPLATE_REVIEW_STATUSES))}"
            )


def _validate_packet_sections(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    manifest = _mapping_at(payload, "model_cache_manifest")
    _require_integer_at_least(
        manifest,
        "model_cache_manifest.artifact_count",
        "artifact_count",
        1,
        rejected,
    )
    _require_status(
        manifest,
        "model_cache_manifest.approval_status",
        "approval_status",
        rejected,
    )

    reproduction = _mapping_at(payload, "reproduced_cache_evidence")
    _require_true(
        reproduction,
        "reproduced_cache_evidence.reproduced_from_clean_checkout",
        "reproduced_from_clean_checkout",
        rejected,
    )
    _require_true(
        reproduction,
        "reproduced_cache_evidence.hashes_match_manifest",
        "hashes_match_manifest",
        rejected,
    )
    _require_status(
        reproduction,
        "reproduced_cache_evidence.review_status",
        "review_status",
        rejected,
    )

    license_chain = _mapping_at(payload, "approved_license_chain")
    licenses = license_chain.get("approved_licenses")
    if not _is_non_empty_string_list(licenses):
        rejected.append(
            "approved_license_chain.approved_licenses must be a non-empty "
            "list of license identifiers"
        )
    _require_true(
        license_chain,
        "approved_license_chain.reviewer_approved",
        "reviewer_approved",
        rejected,
    )

    runtime = _mapping_at(payload, "runtime_load_smoke_refs")
    _require_true(
        runtime,
        "runtime_load_smoke_refs.model_loaded",
        "model_loaded",
        rejected,
    )
    _require_true(
        runtime,
        "runtime_load_smoke_refs.response_bound_to_model_digest",
        "response_bound_to_model_digest",
        rejected,
    )
    if runtime.get("mock_provider_used") is not False:
        rejected.append("runtime_load_smoke_refs.mock_provider_used must be false")
    _require_status(
        runtime,
        "runtime_load_smoke_refs.review_status",
        "review_status",
        rejected,
    )

    aggregate = _mapping_at(payload, "aggregate_ledger_refs")
    _require_true(
        aggregate,
        "aggregate_ledger_refs.refs_bind_current_commit",
        "refs_bind_current_commit",
        rejected,
    )

    reviewer = _mapping_at(payload, "reviewer_approval")
    _require_status(
        reviewer,
        "reviewer_approval.review_status",
        "review_status",
        rejected,
    )
    _require_true(
        reviewer,
        "reviewer_approval.independent_reviewer",
        "independent_reviewer",
        rejected,
    )
    _require_true(
        reviewer,
        "reviewer_approval.reviewer_not_author",
        "reviewer_not_author",
        rejected,
    )

    acceptance_rules = _mapping_at(payload, "acceptance_rules")
    for field in REQUIRED_ACCEPTANCE_RULE_FIELDS:
        _require_true(
            acceptance_rules,
            f"acceptance_rules.{field}",
            field,
            rejected,
        )

    guardrails = _mapping_at(payload, "claimability_guardrails")
    _validate_guardrails(guardrails, rejected)


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    for field in ("claimable_100", "phase22_claimable_100"):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in (
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "references_verified_by_helper",
        "synthetic_packet_is_evidence",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("local_shape_only", "requires_real_model_cache_reproduction"):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_commit_binding(
    payload: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    binding = _mapping_at(payload, "current_commit_binding")
    commit_sha = binding.get("commit_sha")
    commit_range = binding.get("commit_range")
    if not isinstance(commit_sha, str) or not GIT_SHA_RE.fullmatch(commit_sha):
        rejected.append("current_commit_binding.commit_sha must be a 40-char git SHA")
    if not _is_commit_range(commit_range):
        rejected.append(
            "current_commit_binding.commit_range must be <base-sha>..<head-sha> "
            "with two 40-char git SHAs"
        )
    elif isinstance(commit_sha, str) and not commit_range.endswith(
        f"..{commit_sha}"
    ):
        rejected.append(
            "current_commit_binding.commit_range head must equal commit_sha"
        )
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("current_commit_binding.commit_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("current_commit_binding.commit_range does not match current range")
    for section in (
        "model_cache_manifest",
        "reproduced_cache_evidence",
        "approved_license_chain",
        "model_digest_provenance",
        "runtime_load_smoke_refs",
    ):
        section_payload = _mapping_at(payload, section)
        if section_payload.get("reviewed_commit_sha") != commit_sha:
            rejected.append(f"{section}.reviewed_commit_sha must match current commit")
        if section_payload.get("reviewed_commit_range") != commit_range:
            rejected.append(f"{section}.reviewed_commit_range must match current range")
    pr_refs = _mapping_at(payload, "pr_check_refs")
    if pr_refs.get("pr_head_sha") != commit_sha:
        rejected.append("pr_check_refs.pr_head_sha must match current commit")


def _validate_sha256_fields(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not _is_sha256_field(path):
            continue
        if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
            rejected.append(f"{path} must be a SHA-256 digest")


def _reject_placeholders(payload: Mapping[str, Any], rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if isinstance(value, str) and _is_placeholder(value):
            rejected.append(f"{path} must not be a placeholder in a supplied packet")


def _reject_template_refs(payload: Mapping[str, Any], rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not _is_reference_path(path) or not isinstance(value, str):
            continue
        lowered = value.lower()
        if any(marker in lowered for marker in TEMPLATE_REF_MARKERS):
            rejected.append(f"{path} must not reference a template")


def _reject_local_or_mock_refs(payload: Mapping[str, Any], rejected: list[str]) -> None:
    for path, value in _walk(payload):
        if not _is_reference_path(path) or not isinstance(value, str):
            continue
        lowered = value.lower()
        if any(marker in lowered for marker in LOCAL_OR_MOCK_REF_MARKERS):
            rejected.append(f"{path} must not reference local/mock/dev proof")


def _reject_claiming_values(payload: Mapping[str, Any], rejected: list[str]) -> None:
    for path, value in _walk(payload):
        lowered_path = path.lower()
        if isinstance(value, bool) and value:
            if "claimable" in lowered_path or "production_or_live_bhs_claimed" in lowered_path:
                rejected.append(f"{path} must not claim BHS 100 or production/live proof")
        if "official_bhs_score" in lowered_path and value not in (None, 0):
            rejected.append(f"{path} must be null or 0")
        if not isinstance(value, str):
            continue
        lowered = value.lower().strip()
        if lowered in CLAIMING_STATUS_VALUES:
            rejected.append(f"{path} must not claim ready/approved/score100/claimable")
        if path.endswith("evidence_status") and (
            "official" in lowered or "production" in lowered or "live" in lowered
        ):
            rejected.append(f"{path} must not claim official/live/production evidence")


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        path = f"{prefix}.{field}" if prefix else field
        if field not in payload:
            missing.append(path)


def _require_true(
    payload: Mapping[str, Any],
    path: str,
    field: str,
    rejected: list[str],
) -> None:
    if payload.get(field) is not True:
        rejected.append(f"{path} must be true")


def _require_status(
    payload: Mapping[str, Any],
    path: str,
    field: str,
    rejected: list[str],
) -> None:
    value = payload.get(field)
    if value not in SHAPE_ONLY_REVIEW_STATUSES:
        rejected.append(
            f"{path} must be one of {', '.join(sorted(SHAPE_ONLY_REVIEW_STATUSES))}"
        )


def _require_integer_at_least(
    payload: Mapping[str, Any],
    path: str,
    field: str,
    minimum: int,
    rejected: list[str],
) -> None:
    value = payload.get(field)
    if not isinstance(value, int) or value < minimum:
        rejected.append(f"{path} must be an integer >= {minimum}")


def _mapping_at(payload: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    value = payload.get(key)
    return value if isinstance(value, Mapping) else {}


def _walk(value: Any, prefix: str = "") -> list[tuple[str, Any]]:
    entries: list[tuple[str, Any]] = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            entries.extend(_walk(child, child_path))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            entries.extend(_walk(child, f"{prefix}[{index}]"))
    else:
        entries.append((prefix, value))
    return entries


def _validated_sections(payload: Mapping[str, Any]) -> list[str]:
    return [
        section
        for section, fields in SECTION_FIELDS.items()
        if isinstance(payload.get(section), Mapping)
        and all(field in payload[section] for field in fields)
    ]


def _summary(packet_shape_valid: bool) -> dict[str, Any]:
    return {
        "local_shape_only": True,
        "packet_shape_valid": packet_shape_valid,
        "requires_real_approved_model_cache_manifest": True,
        "requires_real_cache_reproduction": True,
        "requires_real_license_approval": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }


def _is_reference_path(path: str) -> bool:
    return path.endswith("_ref") or path.endswith("_url") or path.endswith("_uri")


def _is_sha256_field(path: str) -> bool:
    return path.endswith("_sha256") or path.endswith(".weights_sha256")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return (
        not stripped
        or stripped == "template_required"
        or (stripped.startswith("<") and stripped.endswith(">"))
    )


def _is_non_empty_string_list(value: Any) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, str) and item.strip() for item in value)
    )


def _is_commit_range(value: Any) -> TypeGuard[str]:
    """Return True for a ``<base-sha>..<head-sha>`` pair of 40-char git SHAs."""

    if not isinstance(value, str):
        return False
    parts = value.split("..")
    if len(parts) != 2:
        return False
    base, head = parts
    return bool(GIT_SHA_RE.fullmatch(base)) and bool(GIT_SHA_RE.fullmatch(head))


def _string_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))
