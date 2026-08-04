"""Offline PHASE-42 TSA, legal-hold, and retention evidence helpers.

These helpers inspect checked-in source files only. They do not call a TSA,
cluster, object store, legal system, approval workflow, or retention backend,
and they do not claim production/legal approval or BHS 100.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping


SCHEMA_VERSION = "phase42.tsa_legal_retention.v1"

REQUIRED_SOURCE_FILES = {
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "custody": "edc_translation/custody.py",
    "cnpg_evidence": "edc_translation/cnpg_evidence.py",
    "review_evidence": "edc_translation/review_evidence.py",
    "governance": "edc_translation/governance.py",
    "base_values": "helm/edc-translation/values.yaml",
    "production_values": "helm/edc-translation/values-production.yaml",
    "kind_overnight_values": "helm/edc-translation/values-kind-overnight.yaml",
    "cnpg_template": "helm/edc-translation/templates/cnpg.yaml",
    "prod_required_template": "helm/edc-translation/templates/prod-required.yaml",
    "platform_capture_script": "scripts/capture-platform-evidence.ps1",
    "evidence_retention_table": (
        "docs/conventions/brutal-honesty-kit/v3.5/tables/evidence-retention.yaml"
    ),
}

BHS_EVIDENCE_TOKENS = {
    "declares_live_tsa_requirement": '"live-tsa":',
    "uses_translation_tsa_env": '"TRANSLATION_TSA_URL"',
    "requires_tsa_url_reviewed": '"tsa_url_reviewed"',
    "requires_timestamp_roundtrip_verified": '"timestamp_roundtrip_verified"',
    "requires_legal_tsa_approval_recorded": '"legal_tsa_approval_recorded"',
    "requires_cnpg_retention_review": '"retention_policy_reviewed"',
    "requires_manual_review_artifact": "MANUAL_REVIEW_REQUIREMENT =",
    "states_local_evidence_limitation": "LOCAL_EVIDENCE_LIMITATION =",
}

CUSTODY_TOKENS = {
    "builds_evidence_bundle": "def evidence_bundle_for_job",
    "validates_translation_custody": "def validate_translation_custody",
    "records_custody_chain_head": '"custody_chain_head"',
    "records_source_bundle_sha256": '"source_bundle_sha256"',
    "records_artifact_manifest": '"artifact_manifest"',
}

CNPG_LEGAL_RETENTION_TOKENS = {
    "declares_retention_requirement_section": '"retention": {',
    "requires_retention_policy": '"retention_policy"',
    "requires_legal_hold_status": '"legal_hold_status"',
    "requires_retention_review_ref": '"review_ref"',
    "states_legal_hold_must_be_reviewed": (
        "Legal hold status is reviewed, not inferred from Helm defaults."
    ),
    "blocks_without_approved_retention_and_legal_hold": (
        "No approved retention and legal-hold evidence is captured here."
    ),
}

REVIEW_EVIDENCE_TOKENS = {
    "durability_requires_retention_policy_ref": '"retention_policy_ref"',
    "requires_reviewer_identity": '"identity_provider_ref"',
    "requires_no_self_review": '"no_self_review"',
    "requires_audit_binding": '"audit_binding"',
    "caps_local_score_below_100": "score_after_cap",
}

GOVERNANCE_TOKENS = {
    "tenant_policy_requires_cloud_residency": (
        "cloud_residency_evidence_required: bool = True"
    ),
    "tenant_policy_declares_local_retention": (
        'retention_policy: str = "process_local_only"'
    ),
}

HELM_RETENTION_TOKENS = {
    "template_records_external_snapshot_retention": (
        'edc-translation.io/snapshot-retention-management: "external-required"'
    ),
    "template_declares_scheduled_backup": "kind: ScheduledBackup",
    "template_guards_snapshot_api": (
        '.Capabilities.APIVersions.Has "snapshot.storage.k8s.io/v1/VolumeSnapshot"'
    ),
    "template_guards_snapshot_class": (
        'lookup "snapshot.storage.k8s.io/v1" "VolumeSnapshotClass"'
    ),
    "template_marks_offline_nonproof": (
        'edc-translation.io/snapshot-validation: "offline-render-only-not-runtime-proof"'
    ),
    "base_selects_volume_snapshot": "method: volumeSnapshot",
    "base_defines_snapshot_class": "className: edc-translation-postgres-snapshots",
    "base_defaults_offline_validation_off": "offlineRenderValidation: false",
    "production_enables_cnpg": "cnpg:\n  enabled: true",
    "production_enables_backups": "backups:\n    enabled: true",
    "production_enables_immediate_backup": "immediate: true",
    "production_selects_volume_snapshot": "method: volumeSnapshot",
    "production_defines_snapshot_class": "className: edc-translation-postgres-snapshots",
    "kind_overnight_enables_backups": "backups:\n    enabled: true",
    "production_guard_requires_cnpg": "production profile requires cnpg.enabled=true",
}

PLATFORM_CAPTURE_TOKENS = {
    "writes_typed_production_evidence": (
        'artifact_type = "edc_translation_production_evidence"'
    ),
    "captures_cnpg_retention_control": "retention_policy_reviewed",
    "captures_cnpg_postgres_evidence": "TRANSLATION_CNPG_POSTGRES_EVIDENCE",
    "captures_backup_restore_evidence": "TRANSLATION_BACKUP_RESTORE_EVIDENCE",
}

RETENTION_TABLE_TOKENS = {
    "declares_retention_table": "retention:",
    "declares_commit_class": "retention_class: commit",
    "declares_local_only_class": "retention_class: local-only",
    "declares_hash_only_class": "retention_class: hash-only",
    "declares_redacted_summary_class": "retention_class: redacted-summary",
    "declares_external_artifact_class": "retention_class: external-artifact",
    "declares_keep_days": "keep_days:",
    "declares_publication_safe": "publication_safe:",
    "declares_operator_approved_release": "operator-approved-release:",
}

LOCAL_GAP_CHECKS = {
    "custody_has_no_tsa_anchor": ("custody", "TRANSLATION_TSA_URL"),
    "custody_has_no_legal_hold_control": ("custody", "legal_hold"),
    "platform_script_has_no_tsa_roundtrip_capture": (
        "platform_capture_script",
        "TRANSLATION_TSA_URL",
    ),
    "helm_has_no_legal_hold_values": ("production_values", "legalHold"),
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "tsa_url": {
        "required_fields": (
            "tsa_url",
            "tsa_url_reviewed",
            "tsa_policy_ref",
            "rfc3161_profile",
            "tsa_certificate_ref",
            "network_destination_ref",
            "review_ref",
        ),
        "minimum_expectations": (
            "TSA endpoint is HTTPS and approved for production evidence anchoring.",
            "RFC3161 profile and TSA certificate chain are retained by reference.",
            "Endpoint approval is reviewed by legal/security, not inferred from env.",
        ),
    },
    "timestamp_roundtrip": {
        "required_fields": (
            "roundtrip_started_at",
            "roundtrip_completed_at",
            "request_artifact_sha256",
            "response_artifact_sha256",
            "message_digest_sha256",
            "timestamp_token_sha256",
            "verification_command_ref",
            "verification_result",
            "nonce_ref",
        ),
        "minimum_expectations": (
            "A request and response were retained by digest or approved artifact.",
            "Timestamp token verification succeeded against the approved TSA chain.",
            "Completed timestamp is not earlier than the request timestamp.",
        ),
    },
    "legal_hold": {
        "required_fields": (
            "policy_ref",
            "status",
            "legal_hold_reviewed",
            "matter_ref",
            "custodian_scope_ref",
            "hold_start_at",
            "release_authority_ref",
            "review_ref",
        ),
        "minimum_expectations": (
            "Legal-hold status is explicitly reviewed for the evidence scope.",
            "Active, inactive, or none-active status is tied to a matter/reference.",
            "Release authority is recorded even when no active hold exists.",
        ),
    },
    "retention_policy": {
        "required_fields": (
            "policy_name",
            "policy_ref",
            "retention_policy",
            "retention_period",
            "retention_class",
            "keep_days",
            "storage_backend_ref",
            "snapshot_storage_retention_policy",
            "evidence_retention_table_ref",
            "disposition_process_ref",
            "policy_reviewed",
            "review_ref",
        ),
        "minimum_expectations": (
            "Retention period is approved for tenant, evidence class, and storage.",
            "CNPG/object-store retention is aligned with the approved policy.",
            "BHK evidence-retention class is retained with size/publication policy.",
        ),
    },
    "approval_evidence": {
        "required_fields": (
            "approval_status",
            "legal_approved",
            "security_reviewed",
            "operator_approved",
            "approved_by",
            "approved_at",
            "legal_approval_ref",
            "security_approval_ref",
            "operator_approval_ref",
            "approval_evidence_ref",
            "scope",
        ),
        "minimum_expectations": (
            "Legal, security, and operator approvals are reviewed artifacts.",
            "Approval scope binds TSA, legal hold, retention, commit, and tenant.",
            "Approval is external reviewed evidence, not a local test assertion.",
        ),
    },
}

ALLOWED_LEGAL_HOLD_STATUSES = {
    "active",
    "inactive-reviewed",
    "reviewed-none-active",
}

ALLOWED_APPROVAL_STATUSES = {
    "approved",
    "reviewed-approved",
    "approved-with-conditions",
}

ALLOWED_RETENTION_CLASSES = {
    "commit",
    "local-only",
    "hash-only",
    "redacted-summary",
    "external-artifact",
}

BHS_100_BLOCKERS = (
    "No reviewed production TSA URL approval artifact is captured here.",
    "No reviewed RFC3161 timestamp request/response roundtrip is captured here.",
    "No reviewed legal-hold status artifact is captured for the evidence scope.",
    "No approved retention policy artifact binds CNPG/object storage and BHK retention classes.",
    "No reviewed legal, security, and operator approval evidence is captured here.",
    "No manual reviewed score artifact ties PHASE-42 evidence to the current commit.",
    "Local source inspection cannot raise production/live BHS to 100.",
)


def legal_retention_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-42 local evidence contract."""

    return {
        "phase": "PHASE-42",
        "scope": "local_tsa_legal_retention_source_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["openssl", "curl", "kubectl", "helm", "psql"],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "local_source_surfaces": {
            "bhs_evidence": list(BHS_EVIDENCE_TOKENS),
            "custody": list(CUSTODY_TOKENS),
            "cnpg_legal_retention": list(CNPG_LEGAL_RETENTION_TOKENS),
            "review_evidence": list(REVIEW_EVIDENCE_TOKENS),
            "governance": list(GOVERNANCE_TOKENS),
            "helm_retention": list(HELM_RETENTION_TOKENS),
            "platform_capture": list(PLATFORM_CAPTURE_TOKENS),
            "evidence_retention_table": list(RETENTION_TABLE_TOKENS),
        },
        "typed_production_evidence_requirements": (
            phase42_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase42_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed production evidence requirements for PHASE-42 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_legal_retention_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-42 source surfaces without invoking tools."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "bhs_evidence": _token_results(texts["bhs_evidence"], BHS_EVIDENCE_TOKENS),
        "custody": _token_results(texts["custody"], CUSTODY_TOKENS),
        "cnpg_legal_retention": _token_results(
            texts["cnpg_evidence"],
            CNPG_LEGAL_RETENTION_TOKENS,
        ),
        "review_evidence": _token_results(
            texts["review_evidence"],
            REVIEW_EVIDENCE_TOKENS,
        ),
        "governance": _token_results(texts["governance"], GOVERNANCE_TOKENS),
        "helm_retention": _inspect_helm_retention(texts),
        "platform_capture": _token_results(
            texts["platform_capture_script"],
            PLATFORM_CAPTURE_TOKENS,
        ),
        "evidence_retention_table": _token_results(
            texts["evidence_retention_table"],
            RETENTION_TABLE_TOKENS,
        ),
        "known_local_gaps": _known_local_gaps(texts),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-42",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "typed_production_evidence_requirements": (
            phase42_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_legal_retention_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate local shape for an external PHASE-42 evidence artifact.

    This checks field presence and basic consistency only. It does not call the
    TSA, verify timestamp tokens, authenticate reviewers, or grant legal approval.
    """

    missing: list[str] = []
    rejected: list[str] = []

    required_top_level = (
        "artifact_type",
        "schema_version",
        "environment",
        "repository_revision",
        "captured_at",
        "tenant_id",
        "reviewer_id",
        "review_ref",
        "manual_reviewed",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase42_tsa_legal_retention_evidence":
        rejected.append(
            "artifact_type must be phase42_tsa_legal_retention_evidence"
        )
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-42 closure")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")
    if _truthy(artifact.get("bhs_100_claimed")) or _truthy(
        artifact.get("claimable_bhs_100")
    ):
        rejected.append("BHS 100 cannot be claimed by this local helper")
    if not _parse_timestamp(str(artifact.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")

    sections = artifact.get("sections")
    if not isinstance(sections, Mapping):
        rejected.append("sections must be an object keyed by evidence section")
        sections = {}

    for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        section_payload = sections.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(f"sections.{section}")
            continue
        for field in requirement["required_fields"]:
            if _is_blank(section_payload.get(field)):
                missing.append(f"sections.{section}.{field}")

    _validate_tsa_url_section(_mapping(sections.get("tsa_url")), rejected)
    _validate_roundtrip_section(
        _mapping(sections.get("timestamp_roundtrip")),
        rejected,
    )
    _validate_legal_hold_section(_mapping(sections.get("legal_hold")), rejected)
    _validate_retention_policy_section(
        _mapping(sections.get("retention_policy")),
        rejected,
    )
    _validate_approval_section(_mapping(sections.get("approval_evidence")), rejected)

    shape_valid = not missing and not rejected
    return {
        "phase": "PHASE-42",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "artifact_declares_production_evidence": artifact.get("environment")
        == "production",
        "shape_valid": shape_valid,
        "bhs_100_prerequisites_shape_valid": shape_valid,
        "missing": missing,
        "rejected": rejected,
        "validated_sections": [
            section
            for section in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS
            if isinstance(sections.get(section), Mapping)
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase42_legal_retention_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-42 contract and local source inspection."""

    contract = legal_retention_evidence_contract()
    inspection = inspect_legal_retention_sources(root=root)
    return {
        "phase": "PHASE-42",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase42_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-42 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_helm_retention(texts: Mapping[str, str]) -> dict[str, bool]:
    return {
        "template_records_external_snapshot_retention": HELM_RETENTION_TOKENS[
            "template_records_external_snapshot_retention"
        ]
        in texts["cnpg_template"],
        "template_declares_scheduled_backup": HELM_RETENTION_TOKENS[
            "template_declares_scheduled_backup"
        ]
        in texts["cnpg_template"],
        "template_guards_snapshot_api": HELM_RETENTION_TOKENS[
            "template_guards_snapshot_api"
        ]
        in texts["cnpg_template"],
        "template_guards_snapshot_class": HELM_RETENTION_TOKENS[
            "template_guards_snapshot_class"
        ]
        in texts["cnpg_template"],
        "template_marks_offline_nonproof": HELM_RETENTION_TOKENS[
            "template_marks_offline_nonproof"
        ]
        in texts["cnpg_template"],
        "base_selects_volume_snapshot": HELM_RETENTION_TOKENS[
            "base_selects_volume_snapshot"
        ]
        in texts["base_values"],
        "base_defines_snapshot_class": HELM_RETENTION_TOKENS[
            "base_defines_snapshot_class"
        ]
        in texts["base_values"],
        "base_defaults_offline_validation_off": HELM_RETENTION_TOKENS[
            "base_defaults_offline_validation_off"
        ]
        in texts["base_values"],
        "production_enables_cnpg": HELM_RETENTION_TOKENS[
            "production_enables_cnpg"
        ]
        in texts["production_values"],
        "production_enables_backups": HELM_RETENTION_TOKENS[
            "production_enables_backups"
        ]
        in texts["production_values"],
        "production_enables_immediate_backup": HELM_RETENTION_TOKENS[
            "production_enables_immediate_backup"
        ]
        in texts["production_values"],
        "production_selects_volume_snapshot": HELM_RETENTION_TOKENS[
            "production_selects_volume_snapshot"
        ]
        in texts["production_values"],
        "production_defines_snapshot_class": HELM_RETENTION_TOKENS[
            "production_defines_snapshot_class"
        ]
        in texts["production_values"],
        "kind_overnight_enables_backups": HELM_RETENTION_TOKENS[
            "kind_overnight_enables_backups"
        ]
        in texts["kind_overnight_values"],
        "production_guard_requires_cnpg": HELM_RETENTION_TOKENS[
            "production_guard_requires_cnpg"
        ]
        in texts["prod_required_template"],
    }


def _known_local_gaps(texts: Mapping[str, str]) -> dict[str, bool]:
    gaps: dict[str, bool] = {}
    for name, (text_key, forbidden_token) in LOCAL_GAP_CHECKS.items():
        text = texts[text_key]
        gaps[name] = bool(text) and forbidden_token not in text
    return gaps


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    for section in (
        "bhs_evidence",
        "custody",
        "cnpg_legal_retention",
        "review_evidence",
        "governance",
        "helm_retention",
        "platform_capture",
        "evidence_retention_table",
    ):
        blockers.extend(_false_checks(section, inspections[section]))
    return blockers


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, ok in checks.items()
        if ok is not True
    ]


def _validate_tsa_url_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    tsa_url = str(section.get("tsa_url", "")).strip()
    if not _is_https_url(tsa_url):
        rejected.append("sections.tsa_url.tsa_url must be an HTTPS URL")
    if _is_local_url(tsa_url):
        rejected.append("sections.tsa_url.tsa_url must not be localhost")
    if section.get("tsa_url_reviewed") is not True:
        rejected.append("sections.tsa_url.tsa_url_reviewed must be true")
    profile = str(section.get("rfc3161_profile", "")).casefold()
    if "rfc3161" not in profile and "rfc-3161" not in profile:
        rejected.append("sections.tsa_url.rfc3161_profile must name RFC3161")


def _validate_roundtrip_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    started = _parse_timestamp(str(section.get("roundtrip_started_at", "")))
    completed = _parse_timestamp(str(section.get("roundtrip_completed_at", "")))
    if not started:
        rejected.append(
            "sections.timestamp_roundtrip.roundtrip_started_at must be ISO-8601"
        )
    if not completed:
        rejected.append(
            "sections.timestamp_roundtrip.roundtrip_completed_at must be ISO-8601"
        )
    if started and completed and completed < started:
        rejected.append(
            "sections.timestamp_roundtrip.roundtrip_completed_at must be >= started"
        )
    if section.get("verification_result") != "verified":
        rejected.append(
            "sections.timestamp_roundtrip.verification_result must be verified"
        )
    for field in (
        "request_artifact_sha256",
        "response_artifact_sha256",
        "message_digest_sha256",
        "timestamp_token_sha256",
    ):
        if not _is_sha256_ref(str(section.get(field, ""))):
            rejected.append(f"sections.timestamp_roundtrip.{field} must be SHA-256")


def _validate_legal_hold_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    status = str(section.get("status", "")).strip()
    if status not in ALLOWED_LEGAL_HOLD_STATUSES:
        rejected.append("sections.legal_hold.status is not approved")
    if section.get("legal_hold_reviewed") is not True:
        rejected.append("sections.legal_hold.legal_hold_reviewed must be true")
    matter_ref = str(section.get("matter_ref", "")).strip().casefold()
    if status == "active" and matter_ref in {"", "none", "none-active", "n/a"}:
        rejected.append("sections.legal_hold.matter_ref is required for active hold")


def _validate_retention_policy_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("policy_reviewed") is not True:
        rejected.append("sections.retention_policy.policy_reviewed must be true")
    retention_class = str(section.get("retention_class", "")).strip()
    if retention_class not in ALLOWED_RETENTION_CLASSES:
        rejected.append("sections.retention_policy.retention_class is not approved")
    keep_days = _int_or_none(section.get("keep_days"))
    if keep_days is None or keep_days < 1:
        rejected.append("sections.retention_policy.keep_days must be positive")
    retention_policy = str(section.get("retention_policy", "")).strip()
    snapshot_policy = str(
        section.get("snapshot_storage_retention_policy", "")
    ).strip()
    if retention_policy and snapshot_policy and retention_policy != snapshot_policy:
        rejected.append(
            "sections.retention_policy.snapshot_storage_retention_policy must match retention_policy"
        )


def _validate_approval_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    approval_status = str(section.get("approval_status", "")).strip()
    if approval_status not in ALLOWED_APPROVAL_STATUSES:
        rejected.append("sections.approval_evidence.approval_status is not approved")
    for field in ("legal_approved", "security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.approval_evidence.{field} must be true")
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append("sections.approval_evidence.approved_at must be ISO-8601")




def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().casefold() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_https_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme == "https" and bool(parsed.netloc)


def _is_local_url(value: str) -> bool:
    host = (urlparse(value).hostname or "").casefold()
    return host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local")


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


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


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
