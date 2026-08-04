"""PHASE-38 secret-manager runtime acceptance packet validation.

This module validates local JSON shape for reviewed External Secrets runtime
and rotation evidence. It never queries Kubernetes, External Secrets, a cloud
secret manager, GitHub, or an artifact store. A valid packet means required
references are shaped for external review only; it does not prove those
references exist and cannot raise official BHS or make PHASE-38 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-38"
TEMPLATE_ARTIFACT_TYPE = (
    "phase38_secret_manager_runtime_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase38_secret_manager_runtime_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase38.secret_manager_runtime_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase38.secret_manager_runtime_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_secret_manager_runtime_acceptance_shape_only"

ACCEPTED_SOURCE_ENVIRONMENTS = frozenset(
    {"approved_staging_cluster", "production_cluster"}
)
PACKET_REVIEW_STATUS = "shape_only_reviewed"
TEMPLATE_REVIEW_STATUSES = frozenset(
    {"pending_independent_review", "pending_operator_review"}
)

RUNTIME_EVIDENCE_FAMILIES = (
    "external_secrets_controller_status",
    "externalsecret_runtime_status",
    "secret_store_runtime_status",
    "rotation_proof",
    "rendered_no_plaintext_scan",
)

COMMON_FAMILY_FIELDS = (
    "family",
    "status",
    "source_environment",
    "proof_ref",
    "proof_sha256",
    "review_ref",
    "review_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "observed_at",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)

FAMILY_FIELDS = {
    "external_secrets_controller_status": COMMON_FAMILY_FIELDS
    + (
        "controller_namespace",
        "controller_deployment_ref",
        "controller_deployment_sha256",
        "external_secrets_operator_version",
        "controller_ready",
        "controller_available_replicas",
        "controller_pod_status_ref",
        "controller_pod_status_sha256",
        "webhook_ready",
        "cert_controller_ready",
    ),
    "externalsecret_runtime_status": COMMON_FAMILY_FIELDS
    + (
        "api_version",
        "kind",
        "namespace",
        "name",
        "target_secret_name",
        "target_secret_created",
        "target_secret_metadata_ref",
        "target_secret_metadata_sha256",
        "synced_condition",
        "refresh_interval",
        "secret_store_ref_kind",
        "secret_store_ref_name",
        "remote_ref_count",
        "jwt_ref_present",
        "ldap_bind_dn_ref_present",
        "ldap_bind_password_ref_present",
    ),
    "secret_store_runtime_status": COMMON_FAMILY_FIELDS
    + (
        "kind",
        "name",
        "namespace_or_scope",
        "provider",
        "status_condition",
        "ready_condition",
        "access_policy_ref",
        "access_policy_sha256",
        "kubectl_get_store_ref",
        "kubectl_get_store_sha256",
        "runtime_identity_ref",
        "runtime_identity_sha256",
        "referenced_by_externalsecret",
    ),
    "rotation_proof": COMMON_FAMILY_FIELDS
    + (
        "refresh_interval",
        "rotation_policy_ref",
        "rotation_policy_sha256",
        "rotation_policy_reviewed",
        "old_version_ref",
        "old_version_sha256",
        "new_version_ref",
        "new_version_sha256",
        "last_refresh_time",
        "target_secret_version_before",
        "target_secret_version_after",
        "newer_version_observed",
        "rotation_test_passed",
        "target_secret_values_redacted",
    ),
    "rendered_no_plaintext_scan": COMMON_FAMILY_FIELDS
    + (
        "helm_template_command_ref",
        "helm_template_command_sha256",
        "values_files",
        "rendered_manifest_ref",
        "rendered_manifest_sha256",
        "scanner",
        "scanner_version",
        "scanner_status",
        "scanned_rendered_manifests",
        "plaintext_secret_values_found",
        "findings",
        "no_secret_kind_rendered",
        "no_string_data_rendered",
        "redaction_reviewed",
    ),
}

REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "phase_id",
    "packet_scope",
    "runtime_acceptance_scope",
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
    "phase38_ledger_entry_ref",
    "phase38_ledger_entry_sha256",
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
REQUIRED_REVIEW_FIELDS = (
    "reviewer_id",
    "evidence_author_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "secret_manager_runtime_acceptance_review_ref",
    "secret_manager_runtime_acceptance_review_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
    "accepted_for_shape_only",
)
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_external_secrets_controller_status",
    "requires_externalsecret_runtime_status",
    "requires_secret_store_runtime_status",
    "requires_rotation_proof",
    "requires_rendered_no_plaintext_scan",
    "requires_command_transcripts_and_digests",
    "requires_current_commit_binding",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_review_acceptance",
    "rejects_plaintext_secret_values",
    "rejects_placeholders",
    "rejects_stale_runtime_data",
)
REQUIRED_STALENESS_FIELDS = (
    "max_artifact_age_hours",
    "oldest_allowed_observed_at",
    "all_runtime_artifacts_within_window",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase38_claimable_100",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "production_completion_claimed",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "local_shape_only",
    "local_shape_validation_can_raise_official_bhs",
    "synthetic_packet_is_evidence",
    "requires_real_secret_manager_runtime_acceptance",
)

SECTION_FIELDS = {
    "subject": REQUIRED_SUBJECT_FIELDS,
    "current_commit_binding": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_review_artifacts": REQUIRED_REVIEW_FIELDS,
    "acceptance_rules": REQUIRED_ACCEPTANCE_RULE_FIELDS,
    "staleness_policy": REQUIRED_STALENESS_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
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
    "runtime_evidence_families",
    *SECTION_FIELDS.keys(),
    "remaining_blockers",
)

CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "completed",
        "passed",
        "production_complete",
        "production_completed",
        "production_ready",
        "production_validated",
        "ready",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "validated",
        "verified",
    }
)
LOCAL_MOCK_DEV_TOKENS = (
    "localhost",
    "127.0.0.1",
    "::1",
    "local-only",
    "local_only",
    "dev-cluster",
    "development",
    "example.com",
    "fixture",
    "synthetic",
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "authorization",
        "bearer_token",
        "client_secret",
        "credential",
        "credentials",
        "id_token",
        "password",
        "plaintext",
        "plaintext_secret",
        "private_key",
        "refresh_token",
        "secret_key",
        "secret_value",
        "token",
    }
)

BHS_100_BLOCKERS = (
    "Local packet validation is shape-only and does not verify referenced artifacts.",
    "External Secrets controller status must be reviewed from an approved cluster.",
    "ExternalSecret sync status and target Secret metadata must be reviewed from runtime output.",
    "SecretStore or ClusterSecretStore Ready status and access policy refs must be reviewed from runtime output.",
    "Rotation proof must show a newer provider version reached the target Secret without recording secret values.",
    "Rendered production manifests must have a reviewed no-plaintext scan.",
    "Command transcripts, digests, current commit, aggregate/ledger, PR/check, freshness, and independent review artifacts must be attached.",
    "Official BHS score remains 0 and claimable_100 remains false until reviewed secret-manager runtime acceptance evidence exists.",
)

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_SECRET_VALUE_RE = re.compile(
    r"(?i)(bearer\s+[a-z0-9._-]{12,}|password\s*[:=]\s*\S+|"
    r"token\s*[:=]\s*\S+|secret\s*[:=]\s*\S+|"
    r"gh[pousr]_[a-z0-9_]{20,}|sk-[a-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|xox[baprs]-[a-z0-9-]{20,}|"
    r"-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----)"
)


@dataclass(frozen=True)
class SecretManagerRuntimeAcceptanceValidation:
    """Structured result for PHASE-38 runtime acceptance packet validation."""

    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_secret_manager_runtime_acceptance_shape_valid: bool
    mode: Literal["template", "packet", "invalid"]
    phase_id: str
    artifact_type: str
    schema_version: str
    evidence_status: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    missing_runtime_families: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    secret_manager_runtime_acceptance_verified: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase38_secret_manager_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-38 local runtime acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase38_secret_manager_runtime_acceptance_shape_validation",
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "secret_manager_runtime_acceptance_verified": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "required_runtime_evidence_families": list(RUNTIME_EVIDENCE_FAMILIES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_FIELDS.items()
        },
        "required_family_fields": {
            family: list(fields) for family, fields in FAMILY_FIELDS.items()
        },
        "accepted_source_environments": sorted(ACCEPTED_SOURCE_ENVIRONMENTS),
        "rejects_templates_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_plaintext_secret_values": True,
        "rejects_missing_controller_status": True,
        "rejects_missing_secret_store_status": True,
        "rejects_missing_rotation_proof": True,
        "rejects_missing_rendered_no_plaintext_scan": True,
        "rejects_missing_command_transcript_digests": True,
        "rejects_missing_aggregate_ledger_pr_check_refs": True,
        "rejects_self_review": True,
        "rejects_stale_runtime_data": True,
        "rejects_bhs_or_production_completion_overclaims": True,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def secret_manager_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Alias for non-phase-prefixed callers."""

    return phase38_secret_manager_runtime_acceptance_packet_contract()


def phase38_secret_manager_runtime_acceptance_packet_template() -> dict[str, Any]:
    """Alias for phase-prefixed callers."""

    return secret_manager_runtime_acceptance_packet_template()


def secret_manager_runtime_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-38 runtime acceptance template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not External Secrets "
            "runtime proof, rotation proof, independent review proof, "
            "official BHS proof, or claimable BHS 100 evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": PHASE_ID,
            "packet_scope": "local_shape_only",
            "runtime_acceptance_scope": (
                "requires_real_secret_manager_runtime_artifacts"
            ),
        },
        "runtime_evidence_families": _template_runtime_families(),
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
            "aggregate_breakdown_sha256": (
                "<sha256-of-aggregate-breakdown-ref>"
            ),
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger-ref>",
            "phase38_ledger_entry_ref": "<reviewed-phase38-ledger-entry-ref>",
            "phase38_ledger_entry_sha256": (
                "<sha256-of-phase38-ledger-entry-ref>"
            ),
            "refs_bind_current_commit": "<true-after-review>",
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks-ref>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks-ref>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": (
                "<sha256-of-focused-test-result-ref>"
            ),
        },
        "independent_review_artifacts": {
            "reviewer_id": "<independent-reviewer-id>",
            "evidence_author_id": "<evidence-author-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity-ref>",
            "secret_manager_runtime_acceptance_review_ref": (
                "<reviewed-secret-manager-runtime-acceptance-review-ref>"
            ),
            "secret_manager_runtime_acceptance_review_sha256": (
                "<sha256-of-secret-manager-runtime-acceptance-review-ref>"
            ),
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes-ref>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent_reviewer": "<true-after-review>",
            "reviewer_not_author": "<true-after-review>",
            "accepted_for_shape_only": "<true-after-review>",
        },
        "acceptance_rules": {
            field: True for field in REQUIRED_ACCEPTANCE_RULE_FIELDS
        },
        "staleness_policy": {
            "max_artifact_age_hours": "<max-runtime-artifact-age-hours>",
            "oldest_allowed_observed_at": "<oldest-allowed-observed-at>",
            "all_runtime_artifacts_within_window": "<true-after-review>",
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase38_claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_bhs_claimed": False,
            "production_completion_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "synthetic_packet_is_evidence": False,
            "requires_real_secret_manager_runtime_acceptance": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def phase38_secret_manager_runtime_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain before PHASE-38 can claim BHS 100."""

    return list(BHS_100_BLOCKERS)


def load_secret_manager_runtime_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: str | datetime | None = None,
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Load and validate a PHASE-38 secret-manager runtime packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_secret_manager_runtime_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
        require_supplied_packet=require_supplied_packet,
    )


def validate_phase38_secret_manager_runtime_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: str | datetime | None = None,
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Alias for the PHASE-38 secret-manager runtime validator."""

    return validate_secret_manager_runtime_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
        require_supplied_packet=require_supplied_packet,
    )


def validate_secret_manager_runtime_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: str | datetime | None = None,
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Validate a template or supplied PHASE-38 runtime packet shape."""

    missing: list[str] = []
    rejected: list[str] = []
    missing_runtime_families: list[str] = []
    mode: Literal["template", "packet", "invalid"] = "invalid"

    if not isinstance(payload, Mapping):
        return _result(
            mode=mode,
            payload={},
            missing=[],
            missing_runtime_families=[],
            rejected=[
                "secret-manager runtime acceptance packet must be a JSON object"
            ],
        )

    if payload.get("template_only") is True:
        mode = "template"
    elif payload.get("template_only") is False:
        mode = "packet"

    _validate_top_level(
        payload,
        mode=mode,
        require_supplied_packet=require_supplied_packet,
        missing=missing,
        rejected=rejected,
    )

    for section_name, fields in SECTION_FIELDS.items():
        section = _section(
            payload,
            section_name,
            missing=missing,
            rejected=rejected,
        )
        if section is not None:
            _require_fields(section, fields, section_name, missing=missing)

    families = _section(
        payload,
        "runtime_evidence_families",
        missing=missing,
        rejected=rejected,
    )
    if families is not None:
        _validate_runtime_families(
            families,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            current_time=current_time,
            staleness_policy=_mapping(payload.get("staleness_policy")),
            missing=missing,
            missing_runtime_families=missing_runtime_families,
            rejected=rejected,
        )

    _validate_commit_binding(
        _mapping(payload.get("current_commit_binding")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_independent_review(
        _mapping(payload.get("independent_review_artifacts")),
        mode=mode,
        current_time=current_time,
        rejected=rejected,
    )
    _validate_acceptance_rules(
        _mapping(payload.get("acceptance_rules")),
        rejected=rejected,
    )
    _validate_staleness_policy(
        _mapping(payload.get("staleness_policy")),
        mode=mode,
        current_time=current_time,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        rejected=rejected,
    )

    if mode == "packet":
        _validate_template_placeholders(
            payload,
            mode=mode,
            path="packet",
            rejected=rejected,
        )
        _reject_local_mock_dev_refs(payload, rejected=rejected)
        _reject_secret_like_content(payload, rejected=rejected)
        _reject_overclaims(payload, rejected=rejected)

    return _result(
        mode=mode,
        payload=payload,
        missing=missing,
        missing_runtime_families=missing_runtime_families,
        rejected=rejected,
    )


def summarize_secret_manager_runtime_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    current_time: str | datetime | None = None,
) -> dict[str, Any]:
    """Return a compact local summary for a PHASE-38 runtime packet."""

    result = validate_secret_manager_runtime_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=current_time,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_local_acceptance_review"
            if result["packet_shape_valid"]
            else "not_shape_ready"
        ),
        "mode": result["mode"],
        "packet_shape_valid": result["packet_shape_valid"],
        "template_shape_valid": result["template_shape_valid"],
        "missing_runtime_families": result["missing_runtime_families"],
        "missing": result["missing"],
        "rejected": result["rejected"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "secret_manager_runtime_acceptance_verified": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    require_supplied_packet: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing=missing)

    if require_supplied_packet and mode != "packet":
        rejected.append("a supplied PHASE-38 secret-manager runtime packet is required")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "packet":
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    else:
        rejected.append("template_only must be true for a template or false for a packet")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")


def _validate_runtime_families(
    families: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    current_time: str | datetime | None,
    staleness_policy: Mapping[str, Any],
    missing: list[str],
    missing_runtime_families: list[str],
    rejected: list[str],
) -> None:
    for family in RUNTIME_EVIDENCE_FAMILIES:
        item = families.get(family)
        if not isinstance(item, Mapping):
            missing.append(f"runtime_evidence_families.{family}")
            missing_runtime_families.append(family)
            continue
        _require_fields(
            item,
            FAMILY_FIELDS[family],
            f"runtime_evidence_families.{family}",
            missing=missing,
        )
        _validate_family_common(
            family,
            item,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            current_time=current_time,
            staleness_policy=staleness_policy,
            rejected=rejected,
        )
        _validate_family_semantics(family, item, mode=mode, rejected=rejected)


def _validate_family_common(
    family: str,
    item: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    current_time: str | datetime | None,
    staleness_policy: Mapping[str, Any],
    rejected: list[str],
) -> None:
    path = f"runtime_evidence_families.{family}"

    if item.get("family") != family:
        rejected.append(f"{path}.family must be {family}")

    expected_status = "template_required" if mode == "template" else PACKET_REVIEW_STATUS
    if item.get("status") != expected_status:
        rejected.append(f"{path}.status must be {expected_status}")

    if mode != "packet":
        return

    for field in FAMILY_FIELDS[family]:
        if _is_blank(item.get(field)):
            rejected.append(f"{path}.{field} must be non-empty")
    if item.get("source_environment") not in ACCEPTED_SOURCE_ENVIRONMENTS:
        rejected.append(
            f"{path}.source_environment must be approved_staging_cluster or production_cluster"
        )
    _validate_reviewed_commit(
        item,
        path=path,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_sha256_fields(item, path, rejected=rejected)
    _validate_observed_at(
        item.get("observed_at"),
        path=f"{path}.observed_at",
        current_time=current_time,
        max_age_hours=_max_artifact_age_hours(staleness_policy),
        oldest_allowed=_parse_datetime(
            staleness_policy.get("oldest_allowed_observed_at")
        ),
        rejected=rejected,
    )


def _validate_family_semantics(
    family: str,
    item: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    path = f"runtime_evidence_families.{family}"

    if family == "external_secrets_controller_status":
        _require_true(path, item, "controller_ready", rejected=rejected)
        _require_true(path, item, "webhook_ready", rejected=rejected)
        _require_true(path, item, "cert_controller_ready", rejected=rejected)
        _require_int_at_least(
            item,
            "controller_available_replicas",
            1,
            path,
            rejected=rejected,
        )

    if family == "externalsecret_runtime_status":
        if item.get("kind") != "ExternalSecret":
            rejected.append(f"{path}.kind must be ExternalSecret")
        if not str(item.get("api_version", "")).startswith("external-secrets.io/"):
            rejected.append(f"{path}.api_version must be external-secrets.io/*")
        if item.get("secret_store_ref_kind") not in {
            "SecretStore",
            "ClusterSecretStore",
        }:
            rejected.append(
                f"{path}.secret_store_ref_kind must be SecretStore or ClusterSecretStore"
            )
        _require_true(path, item, "target_secret_created", rejected=rejected)
        _require_true(path, item, "synced_condition", rejected=rejected)
        _require_true(path, item, "jwt_ref_present", rejected=rejected)
        _require_true(path, item, "ldap_bind_dn_ref_present", rejected=rejected)
        _require_true(
            path,
            item,
            "ldap_bind_password_ref_present",
            rejected=rejected,
        )
        _require_int_at_least(item, "remote_ref_count", 3, path, rejected=rejected)

    if family == "secret_store_runtime_status":
        if item.get("kind") not in {"SecretStore", "ClusterSecretStore"}:
            rejected.append(f"{path}.kind must be SecretStore or ClusterSecretStore")
        if str(item.get("status_condition", "")).casefold() not in {
            "ready",
            "true",
        }:
            rejected.append(f"{path}.status_condition must be Ready")
        _require_true(path, item, "ready_condition", rejected=rejected)
        _require_true(path, item, "referenced_by_externalsecret", rejected=rejected)

    if family == "rotation_proof":
        _require_true(path, item, "rotation_policy_reviewed", rejected=rejected)
        _require_true(path, item, "newer_version_observed", rejected=rejected)
        _require_true(path, item, "rotation_test_passed", rejected=rejected)
        _require_true(path, item, "target_secret_values_redacted", rejected=rejected)
        if item.get("target_secret_version_before") == item.get(
            "target_secret_version_after"
        ):
            rejected.append(
                f"{path}.target_secret_version_after must differ from target_secret_version_before"
            )
        if item.get("old_version_ref") == item.get("new_version_ref"):
            rejected.append(f"{path}.new_version_ref must differ from old_version_ref")
        _validate_timestamp_string(
            item.get("last_refresh_time"),
            path=f"{path}.last_refresh_time",
            rejected=rejected,
        )

    if family == "rendered_no_plaintext_scan":
        _require_true(path, item, "scanned_rendered_manifests", rejected=rejected)
        _require_true(path, item, "no_secret_kind_rendered", rejected=rejected)
        _require_true(path, item, "no_string_data_rendered", rejected=rejected)
        _require_true(path, item, "redaction_reviewed", rejected=rejected)
        if item.get("plaintext_secret_values_found") is not False:
            rejected.append(f"{path}.plaintext_secret_values_found must be false")
        if item.get("findings") not in ([], ()):
            rejected.append(f"{path}.findings must be empty")
        if str(item.get("scanner_status", "")).casefold() not in {
            "passed",
            "clean",
        }:
            rejected.append(f"{path}.scanner_status must be passed or clean")
        values_files = item.get("values_files")
        if not isinstance(values_files, list):
            rejected.append(f"{path}.values_files must be a list")
        elif not {"values.yaml", "values-production.yaml"}.issubset(
            {str(value) for value in values_files}
        ):
            rejected.append(
                f"{path}.values_files must include values.yaml and values-production.yaml"
            )


def _validate_commit_binding(
    commit: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    _validate_reviewed_commit(
        commit,
        path="current_commit_binding",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
        sha_field="commit_sha",
        range_field="commit_range",
    )
    _validate_sha256_fields(commit, "current_commit_binding", rejected=rejected)


def _validate_aggregate_ledger_refs(
    refs: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(refs.get(field)):
            rejected.append(f"aggregate_ledger_refs.{field} must be non-empty")
    if refs.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    _validate_sha256_fields(refs, "aggregate_ledger_refs", rejected=rejected)


def _validate_pr_check_refs(
    refs: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(refs.get(field)):
            rejected.append(f"pr_check_refs.{field} must be non-empty")
    if current_commit_sha and refs.get("pr_head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha does not match current revision")
    _validate_sha256_fields(refs, "pr_check_refs", rejected=rejected)


def _validate_independent_review(
    review: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_time: str | datetime | None,
    rejected: list[str],
) -> None:
    status = str(review.get("review_status", "")).strip()
    if mode == "template":
        if status not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                "independent_review_artifacts.review_status must be pending_operator_review or pending_independent_review"
            )
        return
    if mode != "packet":
        return
    if status != PACKET_REVIEW_STATUS:
        rejected.append(
            f"independent_review_artifacts.review_status must be {PACKET_REVIEW_STATUS}"
        )
    for field in (
        "independent_reviewer",
        "reviewer_not_author",
        "accepted_for_shape_only",
    ):
        if review.get(field) is not True:
            rejected.append(f"independent_review_artifacts.{field} must be true")
    for field in REQUIRED_REVIEW_FIELDS:
        if _is_blank(review.get(field)):
            rejected.append(f"independent_review_artifacts.{field} must be non-empty")
    reviewer = str(review.get("reviewer_id", "")).strip().casefold()
    author = str(review.get("evidence_author_id", "")).strip().casefold()
    if reviewer and author and reviewer == author:
        rejected.append(
            "independent_review_artifacts.reviewer_id must differ from evidence_author_id"
        )
    _validate_sha256_fields(review, "independent_review_artifacts", rejected=rejected)
    _validate_observed_at(
        review.get("reviewed_at"),
        path="independent_review_artifacts.reviewed_at",
        current_time=current_time,
        rejected=rejected,
    )


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REQUIRED_ACCEPTANCE_RULE_FIELDS:
        if rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")


def _validate_staleness_policy(
    policy: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_time: str | datetime | None,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    max_age = policy.get("max_artifact_age_hours")
    if not isinstance(max_age, (int, float)) or isinstance(max_age, bool):
        rejected.append("staleness_policy.max_artifact_age_hours must be numeric")
    elif max_age <= 0:
        rejected.append("staleness_policy.max_artifact_age_hours must be positive")
    if policy.get("all_runtime_artifacts_within_window") is not True:
        rejected.append(
            "staleness_policy.all_runtime_artifacts_within_window must be true"
        )
    parsed_oldest = _parse_datetime(policy.get("oldest_allowed_observed_at"))
    if parsed_oldest is None:
        rejected.append(
            "staleness_policy.oldest_allowed_observed_at must be an ISO-8601 timestamp"
        )
    now = _coerce_now(current_time)
    if (
        isinstance(max_age, (int, float))
        and not isinstance(max_age, bool)
        and parsed_oldest is not None
    ):
        expected_oldest = now - timedelta(hours=float(max_age))
        if parsed_oldest < expected_oldest - timedelta(minutes=5):
            rejected.append(
                "staleness_policy.oldest_allowed_observed_at is older than max_artifact_age_hours"
            )


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    false_fields = (
        "claimable_100",
        "phase38_claimable_100",
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "production_completion_claimed",
        "helper_verifies_artifact_existence",
        "references_verified_by_helper",
        "local_shape_validation_can_raise_official_bhs",
        "synthetic_packet_is_evidence",
    )
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("local_shape_only") is not True:
        rejected.append("claimability_guardrails.local_shape_only must be true")
    if guardrails.get("requires_real_secret_manager_runtime_acceptance") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_secret_manager_runtime_acceptance must be true"
        )


def _validate_reviewed_commit(
    item: Mapping[str, Any],
    *,
    path: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
    sha_field: str = "reviewed_commit_sha",
    range_field: str = "reviewed_commit_range",
) -> None:
    commit_sha = str(item.get(sha_field, "")).strip()
    commit_range = str(item.get(range_field, "")).strip()
    if not _is_git_sha(commit_sha):
        rejected.append(f"{path}.{sha_field} must be a 40-character hex SHA")
    if ".." not in commit_range:
        rejected.append(f"{path}.{range_field} must contain '..'")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{path}.{range_field} must include {sha_field}")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{path}.{sha_field} does not match current revision")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{path}.{range_field} does not match reviewed range")


def _validate_sha256_fields(
    item: Mapping[str, Any],
    path: str,
    *,
    rejected: list[str],
) -> None:
    for field, value in item.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"{path}.{field} must be SHA-256")


def _validate_observed_at(
    value: Any,
    *,
    path: str,
    current_time: str | datetime | None,
    max_age_hours: float = 72,
    oldest_allowed: datetime | None = None,
    rejected: list[str],
) -> None:
    observed = _parse_datetime(value)
    if observed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    now = _coerce_now(current_time)
    if observed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
    if observed < now - timedelta(hours=max_age_hours):
        rejected.append(
            f"{path} is stale; runtime evidence must be <= {max_age_hours:g} hours old"
        )
    if oldest_allowed is not None and observed < oldest_allowed:
        rejected.append(f"{path} is older than oldest_allowed_observed_at")


def _validate_timestamp_string(
    value: Any,
    *,
    path: str,
    rejected: list[str],
) -> None:
    if _parse_datetime(value) is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")


def _require_int_at_least(
    item: Mapping[str, Any],
    field: str,
    minimum: int,
    path: str,
    *,
    rejected: list[str],
) -> None:
    value = item.get(field)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        rejected.append(f"{path}.{field} must be an integer >= {minimum}")


def _require_true(
    prefix: str,
    item: Mapping[str, Any],
    field: str,
    *,
    rejected: list[str],
) -> None:
    if item.get(field) is not True:
        rejected.append(f"{prefix}.{field} must be true")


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
        rejected.append(f"{name} must be an object")
        return None
    return value


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    path: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{path}.{field}" if path else field)


def _validate_template_placeholders(
    value: Any,
    *,
    mode: Literal["template", "packet", "invalid"],
    path: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            _validate_template_placeholders(
                nested,
                mode=mode,
                path=f"{path}.{key}",
                rejected=rejected,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(
                nested,
                mode=mode,
                path=f"{path}[{index}]",
                rejected=rejected,
            )
        return
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if (
            normalized.startswith("<")
            or "replace-me" in normalized
            or "todo" in normalized
            or "tbd" in normalized
            or "placeholder" in normalized
            or "template://" in normalized
        ):
            rejected.append(f"{path} must not contain template placeholders")


def _reject_local_mock_dev_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            _reject_local_mock_dev_refs(nested, rejected=rejected, path=child)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_mock_dev_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if not isinstance(value, str) or not _proof_sensitive_path(path):
        return
    if _looks_local_mock_dev(value):
        rejected.append(f"{path} must not reference local/mock/dev proof")


def _reject_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            normalized_key = str(key).casefold()
            if normalized_key == "official_bhs_score" and _claims_positive_score(nested):
                rejected.append(f"{child} must not claim official BHS > 0")
            if normalized_key in {
                "score100",
                "score_100",
                "claimable_bhs_100",
                "claimable_100",
                "phase38_claimable_100",
            } and nested:
                rejected.append(f"{child} must not claim BHS 100")
            if normalized_key in {
                "production_complete",
                "production_completed",
                "production_completion_claimed",
                "production_ready",
                "production_validated",
            } and nested:
                rejected.append(f"{child} must not claim production completion")
            _reject_overclaims(nested, rejected=rejected, path=child)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
        return
    if isinstance(value, str):
        if path.endswith(("status_condition", "scanner_status")):
            return
        normalized = value.strip().casefold().replace("-", "_")
        if normalized in CLAIMING_STATUS_VALUES:
            rejected.append(f"{path} must not claim {normalized}")
        if any(
            term in normalized
            for term in ("score100", "score_100", "bhs100", "bhs_100")
        ):
            rejected.append(f"{path} must not claim BHS 100")


def _reject_secret_like_content(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            lowered = str(key).casefold()
            if lowered in FORBIDDEN_SECRET_KEYS:
                rejected.append(f"{child} must not contain secret-like keys")
            _reject_secret_like_content(nested, rejected=rejected, path=child)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_content(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _SECRET_VALUE_RE.search(value):
        rejected.append(f"{path} must not contain secret-looking values")


def _result(
    *,
    mode: Literal["template", "packet", "invalid"],
    payload: Mapping[str, Any],
    missing: list[str],
    missing_runtime_families: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    commit = _mapping(payload.get("current_commit_binding"))
    valid = not missing and not missing_runtime_families and not rejected
    return SecretManagerRuntimeAcceptanceValidation(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_secret_manager_runtime_acceptance_shape_valid=(
            mode == "packet" and valid
        ),
        mode=mode,
        phase_id=str(payload.get("phase_id", "")),
        artifact_type=str(payload.get("artifact_type", "")),
        schema_version=str(payload.get("schema_version", "")),
        evidence_status=str(payload.get("evidence_status", "")),
        reviewed_commit_sha=str(commit.get("commit_sha", "")),
        reviewed_commit_range=str(commit.get("commit_range", "")),
        missing_runtime_families=missing_runtime_families,
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        secret_manager_runtime_acceptance_verified=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _template_runtime_families() -> dict[str, dict[str, Any]]:
    return {
        "external_secrets_controller_status": _template_family(
            "external_secrets_controller_status",
            controller_namespace="<reviewed-external-secrets-namespace>",
            controller_deployment_ref="<reviewed-controller-deployment-ref>",
            controller_deployment_sha256="<sha256-of-controller-deployment-ref>",
            external_secrets_operator_version="<reviewed-eso-version>",
            controller_ready="<true-after-review>",
            controller_available_replicas="<available-replica-count>",
            controller_pod_status_ref="<reviewed-controller-pod-status-ref>",
            controller_pod_status_sha256=(
                "<sha256-of-controller-pod-status-ref>"
            ),
            webhook_ready="<true-after-review>",
            cert_controller_ready="<true-after-review>",
        ),
        "externalsecret_runtime_status": _template_family(
            "externalsecret_runtime_status",
            api_version="<external-secrets.io/v1>",
            kind="ExternalSecret",
            namespace="<approved-namespace>",
            name="<reviewed-externalsecret-name>",
            target_secret_name="<reviewed-target-secret-name>",
            target_secret_created="<true-after-review>",
            target_secret_metadata_ref="<reviewed-target-secret-metadata-ref>",
            target_secret_metadata_sha256=(
                "<sha256-of-target-secret-metadata-ref>"
            ),
            synced_condition="<true-after-review>",
            refresh_interval="<reviewed-refresh-interval>",
            secret_store_ref_kind="<SecretStore-or-ClusterSecretStore>",
            secret_store_ref_name="<reviewed-secret-store-name>",
            remote_ref_count="<remote-ref-count>",
            jwt_ref_present="<true-after-review>",
            ldap_bind_dn_ref_present="<true-after-review>",
            ldap_bind_password_ref_present="<true-after-review>",
        ),
        "secret_store_runtime_status": _template_family(
            "secret_store_runtime_status",
            kind="<SecretStore-or-ClusterSecretStore>",
            name="<reviewed-secret-store-name>",
            namespace_or_scope="<reviewed-namespace-or-cluster-scope>",
            provider="<reviewed-external-secret-manager-provider>",
            status_condition="<Ready>",
            ready_condition="<true-after-review>",
            access_policy_ref="<reviewed-access-policy-ref>",
            access_policy_sha256="<sha256-of-access-policy-ref>",
            kubectl_get_store_ref="<reviewed-kubectl-get-store-ref>",
            kubectl_get_store_sha256="<sha256-of-kubectl-get-store-ref>",
            runtime_identity_ref="<reviewed-runtime-identity-ref>",
            runtime_identity_sha256="<sha256-of-runtime-identity-ref>",
            referenced_by_externalsecret="<true-after-review>",
        ),
        "rotation_proof": _template_family(
            "rotation_proof",
            refresh_interval="<reviewed-refresh-interval>",
            rotation_policy_ref="<reviewed-rotation-policy-ref>",
            rotation_policy_sha256="<sha256-of-rotation-policy-ref>",
            rotation_policy_reviewed="<true-after-review>",
            old_version_ref="<redacted-old-version-ref>",
            old_version_sha256="<sha256-of-old-version-ref>",
            new_version_ref="<redacted-new-version-ref>",
            new_version_sha256="<sha256-of-new-version-ref>",
            last_refresh_time="<reviewed-last-refresh-time>",
            target_secret_version_before="<redacted-target-version-before>",
            target_secret_version_after="<redacted-target-version-after>",
            newer_version_observed="<true-after-review>",
            rotation_test_passed="<true-after-review>",
            target_secret_values_redacted="<true-after-review>",
        ),
        "rendered_no_plaintext_scan": _template_family(
            "rendered_no_plaintext_scan",
            helm_template_command_ref="<reviewed-helm-template-command-ref>",
            helm_template_command_sha256="<sha256-of-helm-template-command-ref>",
            values_files=["values.yaml", "values-production.yaml"],
            rendered_manifest_ref="<reviewed-rendered-manifest-ref>",
            rendered_manifest_sha256="<sha256-of-rendered-manifest-ref>",
            scanner="<reviewed-secret-scanner>",
            scanner_version="<reviewed-scanner-version>",
            scanner_status="<passed-or-clean>",
            scanned_rendered_manifests="<true-after-review>",
            plaintext_secret_values_found="<false-after-review>",
            findings=[],
            no_secret_kind_rendered="<true-after-review>",
            no_string_data_rendered="<true-after-review>",
            redaction_reviewed="<true-after-review>",
        ),
    }


def _template_family(family: str, **extra: Any) -> dict[str, Any]:
    item = {
        "family": family,
        "status": "template_required",
        "source_environment": "<approved-staging-or-production-cluster>",
        "proof_ref": f"<reviewed-phase38-{family}-proof-ref>",
        "proof_sha256": f"<sha256-of-phase38-{family}-proof>",
        "review_ref": f"<reviewed-phase38-{family}-review-ref>",
        "review_sha256": f"<sha256-of-phase38-{family}-review>",
        "command_transcript_ref": (
            f"<reviewed-phase38-{family}-command-transcript>"
        ),
        "command_transcript_sha256": (
            f"<sha256-of-phase38-{family}-command-transcript>"
        ),
        "observed_at": "<iso-8601-observed-at>",
        "reviewed_commit_sha": "<current-commit-sha>",
        "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
    }
    item.update(extra)
    return item




def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value))


def _is_git_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(_GIT_SHA_RE.fullmatch(value))


def _claims_positive_score(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0


def _max_artifact_age_hours(policy: Mapping[str, Any]) -> float:
    value = policy.get("max_artifact_age_hours")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return float(value)
    return 72.0


def _proof_sensitive_path(path: str) -> bool:
    lowered = path.casefold()
    return (
        lowered.endswith("_ref")
        or "proof_ref" in lowered
        or "source_environment" in lowered
        or "cluster_context" in lowered
        or "runtime_identity" in lowered
        or "provider" in lowered
    )


def _looks_local_mock_dev(value: str) -> bool:
    normalized = value.casefold()
    if any(token in normalized for token in LOCAL_MOCK_DEV_TOKENS):
        return True
    mock_or_fake = re.search(
        r"(?:^|[:/_.-])(?<!non[_-])(mock|fake)(?:[:/_.-]|$)",
        normalized,
    )
    return mock_or_fake is not None


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _coerce_now(value: str | datetime | None) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    parsed = _parse_datetime(value)
    if parsed is not None:
        return parsed
    return datetime.now(UTC)
