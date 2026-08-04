"""PHASE-23 CT2 model directory runtime/load acceptance packet validation.

This module validates a local JSON shape for CT2 model-directory acceptance
evidence. It does not import CTranslate2, load a model, dereference artifacts,
verify file bytes, authenticate reviewers, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.ct2_evidence import CT2_MODEL_DIR_ENV_VARS, CT2_REQUIRED_FILES


PHASE_ID = "PHASE-23"
TEMPLATE_ARTIFACT_TYPE = (
    "phase23_ct2_model_directory_runtime_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase23_ct2_model_directory_runtime_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase23.ct2_model_directory_runtime_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase23.ct2_model_directory_runtime_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_acceptance_shape_only"
CT2_RUNTIME_KIND = "ctranslate2_model_directory"
ACCEPTED_RUNTIME_ENVIRONMENTS = frozenset({"approved_staging", "production"})
ACCEPTED_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_acceptance_shape_only",
        "reviewed_with_blockers",
    }
)
TEMPLATE_REVIEW_STATUSES = frozenset(
    {
        "pending_independent_review",
        "template_required",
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
        "live_validated",
        "passed",
        "production_validated",
        "ready",
        "ready_for_claim",
        "reviewed-approved",
        "reviewed-pass",
        "score100",
        "score_100",
        "satisfied",
        "validated",
    }
)
NON_COMMERCIAL_LICENSE_MARKERS = ("-nc", "non-commercial", "noncommercial")
LOCAL_MOCK_DEV_REF_MARKERS = (
    "127.0.0.1",
    "docs/evidence-templates/",
    "fake",
    "file://",
    "fixture",
    "localhost",
    "mock://",
    "/tmp/",
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer_token",
        "client_secret",
        "cookie",
        "credential",
        "credentials",
        "id_token",
        "password",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_VALUE_MARKERS = (
    "-----begin private key-----",
    "authorization: bearer ",
    "password=",
    "api_key=",
    "client_secret=",
    "token=",
)
PLACEHOLDER_VALUES = frozenset({"placeholder", "tbd", "todo", "template_required"})
SHA256_RE = re.compile(r"^(?:sha256:)?[a-f0-9]{64}$")
GIT_SHA_RE = re.compile(r"^[a-f0-9]{40}$")

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "model_directory_artifact",
    "model_digest_provenance",
    "license_security_review",
    "runtime_load_translation_smoke",
    "registry_activation_swap",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_refs",
    "acceptance_rules",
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
REQUIRED_MODEL_DIRECTORY_FIELDS = (
    "model_dir_ref",
    "model_dir_sha256",
    "model_manifest_ref",
    "model_manifest_sha256",
    "model_id",
    "engine_id",
    "engine_family",
    "required_files",
    "file_manifest_sha256",
    "approved_artifact",
    "directory_validated",
)
REQUIRED_MODEL_PROVENANCE_FIELDS = (
    "weights_sha256",
    "config_sha256",
    "source_spm_sha256",
    "target_spm_sha256",
    "provenance_ref",
    "provenance_sha256",
    "sbom_ref",
    "sbom_sha256",
    "slsa_provenance_ref",
    "intoto_attestation_sha256",
    "source_model_id",
    "source_revision",
    "provenance_reviewed",
)
REQUIRED_LICENSE_SECURITY_FIELDS = (
    "license_id",
    "license_ref",
    "license_sha256",
    "acquisition_ref",
    "acquisition_sha256",
    "security_review_ref",
    "security_review_sha256",
    "license_review_ref",
    "license_review_sha256",
    "license_approved_for_production",
    "security_approved",
    "non_commercial_use",
    "reviewer_approved",
)
REQUIRED_RUNTIME_SMOKE_FIELDS = (
    "runtime_kind",
    "provider_id",
    "runtime_version_ref",
    "runtime_version_sha256",
    "model_load_result_ref",
    "model_load_result_sha256",
    "translation_smoke_ref",
    "translation_smoke_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_response_sha256",
    "loaded_model_weights_sha256",
    "exit_code",
    "model_loaded",
    "translation_executed",
    "non_mock_runtime",
    "mock_runtime",
    "production_runtime",
    "runtime_environment",
)
REQUIRED_REGISTRY_FIELDS = (
    "registry_record_ref",
    "registry_record_sha256",
    "activation_ref",
    "activation_sha256",
    "rollback_ref",
    "rollback_sha256",
    "model_id",
    "engine_id",
    "active_model_id",
    "previous_model_id",
    "registry_activation_reviewed",
    "swap_executed_or_planned",
    "rollback_path_reviewed",
    "production_registry",
)
REQUIRED_COMMAND_FIELDS = (
    "model_directory_command_ref",
    "model_directory_command_sha256",
    "model_directory_transcript_ref",
    "model_directory_transcript_sha256",
    "runtime_load_command_ref",
    "runtime_load_command_sha256",
    "runtime_load_transcript_ref",
    "runtime_load_transcript_sha256",
    "registry_command_ref",
    "registry_command_sha256",
    "registry_transcript_ref",
    "registry_transcript_sha256",
    "captured_at",
    "exit_code",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase23_ledger_entry_ref",
    "phase23_ledger_entry_sha256",
    "refs_bind_current_commit",
    "current_commit_sha",
    "reviewed_commit_range",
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
REQUIRED_REVIEW_FIELDS = (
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
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_approved_model_directory_artifact",
    "requires_model_digest_provenance",
    "requires_license_security_review",
    "requires_non_mock_ct2_runtime_load",
    "requires_translation_smoke",
    "requires_registry_activation_swap_refs",
    "requires_command_transcripts_and_digests",
    "requires_current_head_and_range",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_review",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase23_bhs_100_claimed",
    "helper_claims_runtime_load_success",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "model_directory_artifact": REQUIRED_MODEL_DIRECTORY_FIELDS,
    "model_digest_provenance": REQUIRED_MODEL_PROVENANCE_FIELDS,
    "license_security_review": REQUIRED_LICENSE_SECURITY_FIELDS,
    "runtime_load_translation_smoke": REQUIRED_RUNTIME_SMOKE_FIELDS,
    "registry_activation_swap": REQUIRED_REGISTRY_FIELDS,
    "command_transcripts_digests": REQUIRED_COMMAND_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_review_refs": REQUIRED_REVIEW_FIELDS,
    "acceptance_rules": REQUIRED_ACCEPTANCE_RULE_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

REF_FIELDS_BY_SECTION = {
    "model_directory_artifact": ("model_dir_ref", "model_manifest_ref"),
    "model_digest_provenance": (
        "provenance_ref",
        "sbom_ref",
        "slsa_provenance_ref",
    ),
    "license_security_review": (
        "license_ref",
        "acquisition_ref",
        "security_review_ref",
        "license_review_ref",
    ),
    "runtime_load_translation_smoke": (
        "runtime_version_ref",
        "model_load_result_ref",
        "translation_smoke_ref",
        "request_artifact_ref",
        "response_artifact_ref",
    ),
    "registry_activation_swap": (
        "registry_record_ref",
        "activation_ref",
        "rollback_ref",
    ),
    "command_transcripts_digests": (
        "model_directory_command_ref",
        "model_directory_transcript_ref",
        "runtime_load_command_ref",
        "runtime_load_transcript_ref",
        "registry_command_ref",
        "registry_transcript_ref",
    ),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "phase23_ledger_entry_ref",
    ),
    "pr_check_refs": (
        "pr_ref",
        "required_checks_ref",
        "hosted_checks_ref",
        "focused_test_result_ref",
    ),
    "independent_review_refs": (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_separation_ref",
    ),
}

BHS_100_BLOCKERS = (
    "PHASE-23 CT2 runtime/load acceptance packet validation is local "
    "shape-only.",
    "A real approved CT2 model directory artifact must be reviewed with model "
    "file digests and provenance.",
    "A live CTranslate2 load and translation smoke must be captured against "
    "the approved model digest without a mock runtime.",
    "Production registry activation, swap, and rollback references must be "
    "reviewed.",
    "License and security approvals, command transcripts/digests, "
    "aggregate/ledger refs, PR/check refs, and independent review must be "
    "attached.",
    "Official BHS remains 0 and claimable_100 remains false in this helper.",
)


@dataclass(frozen=True)
class Ct2ModelDirectoryRuntimeAcceptancePacketResult:
    """Structured PHASE-23 CT2 runtime/load packet validation result."""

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
    model_id: str
    engine_id: str
    model_dir_ref: str
    runtime_smoke_ref: str
    registry_record_ref: str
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


def ct2_model_directory_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Return the fail-closed PHASE-23 CT2 packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "accepted_packet_evidence_status": PACKET_EVIDENCE_STATUS,
        "requires_approved_model_directory_artifact": True,
        "requires_model_digests_and_provenance": True,
        "requires_license_security_review": True,
        "requires_non_mock_ct2_runtime_load": True,
        "requires_translation_smoke": True,
        "requires_registry_activation_swap_refs": True,
        "requires_command_transcripts_and_digests": True,
        "requires_current_head_and_range": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_independent_review": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_missing_model_digests": True,
        "rejects_missing_license_or_provenance": True,
        "rejects_non_production_runtime_proof": True,
        "rejects_missing_command_transcript_digests": True,
        "rejects_missing_aggregate_ledger_pr_check_refs": True,
        "rejects_secret_like_keys_and_values": True,
        "rejects_official_bhs_or_production_completion_claims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase23_ct2_model_directory_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Compatibility alias for the PHASE-23 CT2 acceptance contract."""

    return ct2_model_directory_runtime_acceptance_packet_contract()


def phase23_ct2_model_directory_runtime_acceptance_packet_blockers() -> list[str]:
    """Return blockers left after local PHASE-23 packet shape validation."""

    return list(BHS_100_BLOCKERS)


def ct2_model_directory_runtime_acceptance_packet_template() -> dict[str, Any]:
    """Return the checked-in PHASE-23 non-evidence packet template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not CT2 model directory "
            "proof, runtime-load proof, registry proof, review proof, or "
            "claimable BHS 100 evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "review_subject": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "current_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
            "generated_at": "<capture-timestamp>",
            "acceptance_scope": "PHASE-23 CT2 model directory runtime/load",
        },
        "model_directory_artifact": {
            "model_dir_ref": "<reviewed-ct2-model-directory-ref>",
            "model_dir_sha256": "<sha256-of-model-directory-manifest>",
            "model_manifest_ref": "<reviewed-model-file-manifest-ref>",
            "model_manifest_sha256": "<sha256-of-model-file-manifest>",
            "model_id": "<approved-model-id>",
            "engine_id": "<local_ct2_engine_id>",
            "engine_family": "ct2_nmt",
            "required_files": list(CT2_REQUIRED_FILES),
            "file_manifest_sha256": "<sha256-of-required-file-manifest>",
            "approved_artifact": "<true-after-real-review>",
            "directory_validated": "<true-after-real-review>",
        },
        "model_digest_provenance": {
            "weights_sha256": "<sha256-of-model.bin>",
            "config_sha256": "<sha256-of-config.json>",
            "source_spm_sha256": "<sha256-of-source.spm>",
            "target_spm_sha256": "<sha256-of-target.spm>",
            "provenance_ref": "<reviewed-provenance-json-ref>",
            "provenance_sha256": "<sha256-of-provenance-json>",
            "sbom_ref": "<reviewed-sbom-ref>",
            "sbom_sha256": "<sha256-of-sbom>",
            "slsa_provenance_ref": "<reviewed-slsa-provenance-ref>",
            "intoto_attestation_sha256": "<sha256-of-intoto-attestation>",
            "source_model_id": "<source-model-id>",
            "source_revision": "<source-model-revision>",
            "provenance_reviewed": "<true-after-real-review>",
        },
        "license_security_review": {
            "license_id": "<approved-license-id>",
            "license_ref": "<reviewed-license-ref>",
            "license_sha256": "<sha256-of-license-ref>",
            "acquisition_ref": "<reviewed-acquisition-ref>",
            "acquisition_sha256": "<sha256-of-acquisition-ref>",
            "security_review_ref": "<reviewed-security-review-ref>",
            "security_review_sha256": "<sha256-of-security-review>",
            "license_review_ref": "<reviewed-license-approval-ref>",
            "license_review_sha256": "<sha256-of-license-approval>",
            "license_approved_for_production": "<true-after-real-review>",
            "security_approved": "<true-after-real-review>",
            "non_commercial_use": "<false-after-real-review>",
            "reviewer_approved": "<true-after-real-review>",
        },
        "runtime_load_translation_smoke": {
            "runtime_kind": CT2_RUNTIME_KIND,
            "provider_id": "<local_ct2_engine_id>",
            "runtime_version_ref": "<reviewed-ctranslate2-version-ref>",
            "runtime_version_sha256": "<sha256-of-runtime-version-ref>",
            "model_load_result_ref": "<reviewed-model-load-result-ref>",
            "model_load_result_sha256": "<sha256-of-model-load-result>",
            "translation_smoke_ref": "<reviewed-translation-smoke-ref>",
            "translation_smoke_sha256": "<sha256-of-translation-smoke>",
            "request_artifact_ref": "<reviewed-redacted-request-ref>",
            "request_artifact_sha256": "<sha256-of-request-ref>",
            "response_artifact_ref": "<reviewed-redacted-response-ref>",
            "response_artifact_sha256": "<sha256-of-response-ref>",
            "normalized_response_sha256": "<sha256-of-normalized-response>",
            "loaded_model_weights_sha256": "<sha256-of-loaded-model.bin>",
            "exit_code": "<zero-after-real-run>",
            "model_loaded": "<true-after-real-run>",
            "translation_executed": "<true-after-real-run>",
            "non_mock_runtime": "<true-after-real-run>",
            "mock_runtime": "<false-after-real-run>",
            "production_runtime": "<true-after-real-review>",
            "runtime_environment": "<production-or-approved_staging>",
        },
        "registry_activation_swap": {
            "registry_record_ref": "<reviewed-registry-record-ref>",
            "registry_record_sha256": "<sha256-of-registry-record>",
            "activation_ref": "<reviewed-activation-ref>",
            "activation_sha256": "<sha256-of-activation>",
            "rollback_ref": "<reviewed-rollback-ref>",
            "rollback_sha256": "<sha256-of-rollback>",
            "model_id": "<approved-model-id>",
            "engine_id": "<local_ct2_engine_id>",
            "active_model_id": "<approved-model-id>",
            "previous_model_id": "<previous-model-id>",
            "registry_activation_reviewed": "<true-after-real-review>",
            "swap_executed_or_planned": "<true-after-real-review>",
            "rollback_path_reviewed": "<true-after-real-review>",
            "production_registry": "<true-after-real-review>",
        },
        "command_transcripts_digests": {
            "model_directory_command_ref": "<reviewed-dir-command-ref>",
            "model_directory_command_sha256": "<sha256-of-dir-command>",
            "model_directory_transcript_ref": "<reviewed-dir-transcript-ref>",
            "model_directory_transcript_sha256": "<sha256-of-dir-transcript>",
            "runtime_load_command_ref": "<reviewed-runtime-command-ref>",
            "runtime_load_command_sha256": "<sha256-of-runtime-command>",
            "runtime_load_transcript_ref": "<reviewed-runtime-transcript-ref>",
            "runtime_load_transcript_sha256": "<sha256-of-runtime-transcript>",
            "registry_command_ref": "<reviewed-registry-command-ref>",
            "registry_command_sha256": "<sha256-of-registry-command>",
            "registry_transcript_ref": "<reviewed-registry-transcript-ref>",
            "registry_transcript_sha256": "<sha256-of-registry-transcript>",
            "captured_at": "<capture-timestamp>",
            "exit_code": "<zero-after-real-run>",
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
            "phase23_ledger_entry_ref": "<reviewed-phase23-ledger-entry-ref>",
            "phase23_ledger_entry_sha256": "<sha256-of-phase23-ledger-entry>",
            "refs_bind_current_commit": "<true-after-real-review>",
            "current_commit_sha": "<current-commit-sha>",
            "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-github-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result>",
        },
        "independent_review_refs": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
            "reviewer_authority_ref": "<reviewed-reviewer-authority-ref>",
            "reviewer_authority_sha256": "<sha256-of-reviewer-authority>",
            "reviewer_separation_ref": "<reviewed-reviewer-separation-ref>",
            "reviewer_separation_sha256": "<sha256-of-reviewer-separation>",
            "authority_scope": "PHASE-23 local acceptance shape review only",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent": "<true-after-real-review>",
            "no_self_review": "<true-after-real-review>",
            "implementer_id": "<implementer-id>",
        },
        "acceptance_rules": {
            "requires_approved_model_directory_artifact": True,
            "requires_model_digest_provenance": True,
            "requires_license_security_review": True,
            "requires_non_mock_ct2_runtime_load": True,
            "requires_translation_smoke": True,
            "requires_registry_activation_swap_refs": True,
            "requires_command_transcripts_and_digests": True,
            "requires_current_head_and_range": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_review": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_bhs_claimed": False,
            "phase23_bhs_100_claimed": False,
            "helper_claims_runtime_load_success": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "template_is_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "official_score_authority_attached": False,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def load_ct2_model_directory_runtime_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in PHASE-23 non-evidence template."""

    return validate_ct2_model_directory_runtime_acceptance_packet_template(
        _load_json_object(path)
    )


def validate_ct2_model_directory_runtime_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the PHASE-23 non-evidence template shape."""

    return _validate(payload, mode="template")


def load_ct2_model_directory_runtime_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-23 CT2 acceptance packet shape."""

    return validate_ct2_model_directory_runtime_acceptance_packet(
        _load_json_object(path),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def validate_ct2_model_directory_runtime_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-23 packet shape without claiming BHS movement."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def ct2_model_directory_runtime_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Return a compact nonclaiming PHASE-23 packet summary."""

    result = validate_ct2_model_directory_runtime_acceptance_packet(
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
        "model_id": result["model_id"],
        "engine_id": result["engine_id"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _load_json_object(path: str | Path) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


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
            scope=f"phase23_ct2_model_directory_runtime_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=[],
            rejected=[
                "PHASE-23 CT2 model directory runtime packet must be a JSON object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)

    if mode == "template":
        _validate_template_review_statuses(payload, rejected=rejected)
        _reject_secret_like_fields_and_values(payload, rejected=rejected)
    else:
        _validate_packet_sections(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_local_mock_dev_refs(payload, rejected=rejected)
        _reject_template_refs(payload, rejected=rejected)
        _reject_recursive_overclaims(payload, rejected=rejected)
        _reject_secret_like_fields_and_values(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    acceptance_refs_complete = packet_shape_valid and _required_refs_present(payload)
    return _result(
        payload=payload,
        scope=f"phase23_ct2_model_directory_runtime_{mode}_validation",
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

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "CT2 model directory runtime acceptance packet template must not "
            "be used as evidence"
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


def _validate_packet_sections(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    subject = sections.get("review_subject", {})
    model_dir = sections.get("model_directory_artifact", {})
    provenance = sections.get("model_digest_provenance", {})
    license_review = sections.get("license_security_review", {})
    runtime = sections.get("runtime_load_translation_smoke", {})
    registry = sections.get("registry_activation_swap", {})
    commands = sections.get("command_transcripts_digests", {})
    aggregate = sections.get("aggregate_ledger_refs", {})
    pr_checks = sections.get("pr_check_refs", {})
    review = sections.get("independent_review_refs", {})
    acceptance_rules = sections.get("acceptance_rules", {})
    guardrails = sections.get("claimability_guardrails", {})

    _require_commit_binding(
        subject,
        section_name="review_subject",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_model_directory(model_dir, rejected=rejected)
    _validate_model_provenance(provenance, rejected=rejected)
    _validate_license_security(license_review, rejected=rejected)
    _validate_runtime_smoke(
        runtime,
        model_dir=model_dir,
        provenance=provenance,
        rejected=rejected,
    )
    _validate_registry(registry, model_dir=model_dir, rejected=rejected)
    _validate_commands(commands, rejected=rejected)
    _validate_aggregate_ledger(
        aggregate,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_pr_checks(
        pr_checks,
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_independent_review(review, rejected=rejected)
    _validate_acceptance_rules(acceptance_rules, rejected=rejected)
    _validate_claimability_guardrails(guardrails, rejected=rejected)


def _validate_model_directory(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref_fields("model_directory_artifact", section, rejected=rejected)
    if section.get("engine_id") not in CT2_MODEL_DIR_ENV_VARS:
        rejected.append("model_directory_artifact.engine_id must be a known CT2 engine")
    if section.get("engine_family") != "ct2_nmt":
        rejected.append("model_directory_artifact.engine_family must be ct2_nmt")
    required_files = section.get("required_files")
    if required_files != list(CT2_REQUIRED_FILES):
        rejected.append(
            "model_directory_artifact.required_files must match CT2 required files"
        )
    _require_true(section, "approved_artifact", "model_directory_artifact", rejected)
    _require_true(section, "directory_validated", "model_directory_artifact", rejected)


def _validate_model_provenance(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref_fields("model_digest_provenance", section, rejected=rejected)
    if not str(section.get("source_model_id", "")).strip():
        rejected.append("model_digest_provenance.source_model_id must be populated")
    if not str(section.get("source_revision", "")).strip():
        rejected.append("model_digest_provenance.source_revision must be populated")
    _require_true(section, "provenance_reviewed", "model_digest_provenance", rejected)


def _validate_license_security(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref_fields("license_security_review", section, rejected=rejected)
    license_id = str(section.get("license_id", "")).strip()
    if not license_id:
        rejected.append("license_security_review.license_id must be populated")
    if any(marker in license_id.casefold() for marker in NON_COMMERCIAL_LICENSE_MARKERS):
        rejected.append(
            "license_security_review.license_id must not be non-commercial"
        )
    _require_true(
        section,
        "license_approved_for_production",
        "license_security_review",
        rejected,
    )
    _require_true(section, "security_approved", "license_security_review", rejected)
    _require_false(section, "non_commercial_use", "license_security_review", rejected)
    _require_true(section, "reviewer_approved", "license_security_review", rejected)


def _validate_runtime_smoke(
    section: Mapping[str, Any],
    *,
    model_dir: Mapping[str, Any],
    provenance: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _validate_ref_fields(
        "runtime_load_translation_smoke",
        section,
        rejected=rejected,
    )
    if section.get("runtime_kind") != CT2_RUNTIME_KIND:
        rejected.append(
            f"runtime_load_translation_smoke.runtime_kind must be {CT2_RUNTIME_KIND}"
        )
    if section.get("provider_id") != model_dir.get("engine_id"):
        rejected.append(
            "runtime_load_translation_smoke.provider_id must match model "
            "directory engine_id"
        )
    if section.get("runtime_environment") not in ACCEPTED_RUNTIME_ENVIRONMENTS:
        rejected.append(
            "runtime_load_translation_smoke.runtime_environment must be "
            "production or approved_staging"
        )
    if section.get("exit_code") != 0:
        rejected.append("runtime_load_translation_smoke.exit_code must be 0")
    _require_true(section, "model_loaded", "runtime_load_translation_smoke", rejected)
    _require_true(
        section,
        "translation_executed",
        "runtime_load_translation_smoke",
        rejected,
    )
    _require_true(
        section,
        "non_mock_runtime",
        "runtime_load_translation_smoke",
        rejected,
    )
    _require_false(section, "mock_runtime", "runtime_load_translation_smoke", rejected)
    _require_true(
        section,
        "production_runtime",
        "runtime_load_translation_smoke",
        rejected,
    )
    if section.get("loaded_model_weights_sha256") != provenance.get(
        "weights_sha256"
    ):
        rejected.append(
            "runtime_load_translation_smoke.loaded_model_weights_sha256 "
            "must match model_digest_provenance.weights_sha256"
        )


def _validate_registry(
    section: Mapping[str, Any],
    *,
    model_dir: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _validate_ref_fields("registry_activation_swap", section, rejected=rejected)
    if section.get("model_id") != model_dir.get("model_id"):
        rejected.append("registry_activation_swap.model_id must match model_id")
    if section.get("engine_id") != model_dir.get("engine_id"):
        rejected.append("registry_activation_swap.engine_id must match engine_id")
    if section.get("active_model_id") != model_dir.get("model_id"):
        rejected.append("registry_activation_swap.active_model_id must match model_id")
    previous = section.get("previous_model_id")
    if not isinstance(previous, str) or not previous.strip():
        rejected.append("registry_activation_swap.previous_model_id must be populated")
    elif previous == model_dir.get("model_id"):
        rejected.append(
            "registry_activation_swap.previous_model_id must differ from model_id"
        )
    _require_true(
        section,
        "registry_activation_reviewed",
        "registry_activation_swap",
        rejected,
    )
    _require_true(
        section,
        "swap_executed_or_planned",
        "registry_activation_swap",
        rejected,
    )
    _require_true(
        section,
        "rollback_path_reviewed",
        "registry_activation_swap",
        rejected,
    )
    _require_true(section, "production_registry", "registry_activation_swap", rejected)


def _validate_commands(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref_fields("command_transcripts_digests", section, rejected=rejected)
    if not str(section.get("captured_at", "")).strip():
        rejected.append("command_transcripts_digests.captured_at must be populated")
    if section.get("exit_code") != 0:
        rejected.append("command_transcripts_digests.exit_code must be 0")


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("aggregate_ledger_refs", section, rejected=rejected)
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)
    _require_commit_binding(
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
    _validate_ref_fields("pr_check_refs", section, rejected=rejected)
    if section.get("pr_head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha must match current HEAD")
    if not _is_commit_sha(str(section.get("pr_head_sha", ""))):
        rejected.append("pr_check_refs.pr_head_sha must be a 40-char SHA")
    pr_ref = str(section.get("pr_ref", "")).strip()
    if not pr_ref.startswith("https://github.com/"):
        rejected.append("pr_check_refs.pr_ref must be a GitHub PR URL")


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref_fields("independent_review_refs", section, rejected=rejected)
    if section.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        rejected.append(
            "independent_review_refs.review_status must be an accepted "
            "nonclaiming review status"
        )
    _require_true(section, "independent", "independent_review_refs", rejected)
    _require_true(section, "no_self_review", "independent_review_refs", rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    implementer_id = str(section.get("implementer_id", "")).strip()
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append(
            "independent_review_refs.reviewer_id must differ from implementer_id"
        )


def _validate_acceptance_rules(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REQUIRED_ACCEPTANCE_RULE_FIELDS:
        _require_true(section, field, "acceptance_rules", rejected)


def _validate_claimability_guardrails(
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase23_bhs_100_claimed",
        "helper_claims_runtime_load_success",
        "helper_verifies_artifact_existence",
        "references_verified_by_helper",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "official_score_authority_attached",
    ):
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _require_commit_binding(
    section: Mapping[str, Any],
    *,
    section_name: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = str(section.get("current_commit_sha", ""))
    commit_range = str(section.get("reviewed_commit_range", ""))
    if commit_sha != current_commit_sha:
        rejected.append(f"{section_name}.current_commit_sha does not match current HEAD")
    if commit_range != current_commit_range:
        rejected.append(
            f"{section_name}.reviewed_commit_range does not match reviewed range"
        )
    if not _is_commit_sha(commit_sha):
        rejected.append(f"{section_name}.current_commit_sha must be a 40-char SHA")
    if ".." not in commit_range:
        rejected.append(f"{section_name}.reviewed_commit_range must be a commit range")


def _validate_template_review_statuses(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not path.endswith("review_status"):
            continue
        if isinstance(value, str) and value not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                f"{path} must be a template review status in template mode"
            )


def _validate_ref_fields(
    section_name: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REF_FIELDS_BY_SECTION.get(section_name, ()):
        value = section.get(field)
        if not isinstance(value, str) or not value.strip():
            rejected.append(f"{section_name}.{field} must be a non-empty ref")
    for field, value in section.items():
        if field.endswith("_sha256"):
            if not _is_sha256(value):
                rejected.append(f"{section_name}.{field} must be a SHA-256 digest")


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
    payload: Mapping[str, Any],
    required_fields: tuple[str, ...],
    section_name: str,
    *,
    missing: list[str],
) -> None:
    for field in required_fields:
        path = f"{section_name}.{field}" if section_name else field
        if field not in payload:
            missing.append(path)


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


def _reject_supplied_placeholders(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if isinstance(value, str) and _is_placeholder(value):
            rejected.append(f"{path} must not contain placeholder values")


def _reject_local_mock_dev_refs(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if not _is_ref_path(path) or not isinstance(value, str):
            continue
        lowered = value.casefold()
        if any(marker in lowered for marker in LOCAL_MOCK_DEV_REF_MARKERS):
            rejected.append(f"{path} must not reference local/mock/dev proof")


def _reject_template_refs(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for path, value in _walk(payload):
        if _is_ref_path(path) and isinstance(value, str):
            if "template" in value.casefold():
                rejected.append(f"{path} must not reference a template artifact")


def _reject_recursive_overclaims(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    claiming_text = (
        "bhs 100",
        "claimable_100=true",
        "official bhs 100",
        "official_bhs_score=100",
        "production completion",
        "production validated",
        "score100",
        "score_100",
    )
    for path, value in _walk(payload):
        lowered_path = path.casefold()
        if isinstance(value, str):
            lowered = value.strip().casefold()
            if lowered in CLAIMING_STATUSES or any(
                token in lowered for token in claiming_text
            ):
                rejected.append(f"{path} must not contain official-BHS claim wording")
        elif path.endswith("official_bhs_score") and value not in (0, None):
            rejected.append(f"{path} must not claim a non-zero official BHS score")
        elif lowered_path.endswith("claimable_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif lowered_path.endswith("claimable_bhs_100") and value is True:
            rejected.append(f"{path} must not claim BHS 100")
        elif lowered_path.endswith("production_or_live_bhs_claimed") and value is True:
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


def _required_refs_present(payload: Mapping[str, Any]) -> bool:
    for section_name, fields in REF_FIELDS_BY_SECTION.items():
        section = _mapping(payload.get(section_name))
        for field in fields:
            value = section.get(field)
            if not isinstance(value, str) or not value.strip():
                return False
    return True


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
    model_dir = _mapping(payload.get("model_directory_artifact"))
    runtime = _mapping(payload.get("runtime_load_translation_smoke"))
    registry = _mapping(payload.get("registry_activation_swap"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    result = Ct2ModelDirectoryRuntimeAcceptancePacketResult(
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
        acceptance_refs_complete=acceptance_refs_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        model_id=str(model_dir.get("model_id", "")),
        engine_id=str(model_dir.get("engine_id", "")),
        model_dir_ref=str(model_dir.get("model_dir_ref", "")),
        runtime_smoke_ref=str(runtime.get("translation_smoke_ref", "")),
        registry_record_ref=str(registry.get("registry_record_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(review.get("reviewer_id", "")),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        blockers=[] if packet_shape_valid or template_shape_valid else sorted(
            set(rejected)
        ),
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    )
    return result.to_dict()




def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


def _is_commit_sha(value: str) -> bool:
    return bool(GIT_SHA_RE.fullmatch(value))


def _is_ref_path(path: str) -> bool:
    return path.endswith("_ref") or path.endswith("_url") or path.endswith("_uri")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    return (
        not stripped
        or lowered in PLACEHOLDER_VALUES
        or (stripped.startswith("<") and stripped.endswith(">"))
    )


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
