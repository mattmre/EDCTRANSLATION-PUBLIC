"""Offline PHASE-43 cloud residency and legal approval evidence helpers.

These helpers inspect checked-in source files only. They do not call cloud
providers, read credentials, contact legal systems, or claim production/live BHS
closure.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping


SCHEMA_VERSION = "phase43.cloud_residency_legal_approvals.v1"

REQUIRED_SOURCE_FILES = {
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "external_provider_policy": "edc_translation/external_provider_policy.py",
    "governance": "edc_translation/governance.py",
    "llm_live": "edc_translation/llm_live.py",
    "models": "edc_translation/models.py",
    "live_provider_setup": "docs/live-provider-setup.md",
    "phase26_external_provider_evidence": (
        "docs/phase26-external-provider-evidence.md"
    ),
    "roadmap_gap_matrix": "docs/roadmap-gap-matrix.md",
    "production_live_plan": "docs/production-live-bhs-execution-plan.md",
}

BHS_EVIDENCE_TOKENS = {
    "declares_cloud_residency_requirement": '"cloud-residency":',
    "uses_cloud_residency_env": '"TRANSLATION_CLOUD_RESIDENCY_EVIDENCE"',
    "requires_cloud_residency_approved": '"cloud_residency_approved"',
    "requires_baa_or_equivalent_reviewed": '"baa_or_equivalent_reviewed"',
    "requires_zero_retention_confirmed": '"zero_retention_confirmed"',
    "places_residency_in_legal_lane": "residency/BAA/zero-retention evidence",
    "requires_manual_review_artifact": "MANUAL_REVIEW_REQUIREMENT =",
    "states_local_evidence_limitation": "LOCAL_EVIDENCE_LIMITATION =",
}

EXTERNAL_PROVIDER_POLICY_TOKENS = {
    "defines_provider_blockers": "PRODUCTION_BHS_100_BLOCKERS =",
    "requires_residency_approval": (
        "residency evidence must be approved for the selected provider and region"
    ),
    "requires_baa_or_equivalent": (
        "BAA or legal equivalent must be approved before PHI-adjacent production use"
    ),
    "requires_zero_retention": (
        "zero-retention or no-training evidence must be approved by legal/security"
    ),
    "checks_residency_policy_key": '"residency_approved"',
    "checks_baa_policy_key": '"baa_or_equivalent_approved"',
    "checks_zero_retention_policy_key": '"zero_retention_approved"',
    "declares_legal_gate": 'id="legal_residency_zero_retention"',
    "keeps_smoke_policy_nonclaimable": '"bhs_100_claimable": False',
}

GOVERNANCE_TOKENS = {
    "blocks_cloud_provider_family_by_default": (
        'blocked_provider_families: list[str] = field(default_factory=lambda: ["llm_cloud"])'
    ),
    "requires_cloud_residency_evidence": (
        "cloud_residency_evidence_required: bool = True"
    ),
    "defaults_to_local_retention_policy": (
        'retention_policy: str = "process_local_only"'
    ),
    "default_provider_is_passthrough": 'default_provider_id: str = "passthrough"',
}

LLM_LIVE_TOKENS = {
    "discovers_cloud_residency_env_name_only": (
        '"TRANSLATION_CLOUD_RESIDENCY_EVIDENCE"'
    ),
    "discovers_provider_env_names": "def discover_env_variable_names(",
    "does_not_emit_secret_values": '"variables": sorted(names)',
}

MODEL_TOKENS = {
    "engine_records_cloud_flag": "is_cloud: bool",
    "engine_records_retention_class": "provider_retention_class: Literal[",
    "names_zero_retention_with_baa": '"zero_retention_with_baa"',
    "names_retention_enabled": '"retention_enabled"',
    "names_unknown_retention": '"unknown"',
}

LIVE_PROVIDER_DOC_TOKENS = {
    "states_cloud_engines_blocked": (
        "Cloud engines are `llm_cloud` and remain blocked by the default tenant policy."
    ),
    "documents_cloud_residency_env": "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
    "states_production_evidence_separate": (
        "separate production evidence prerequisites also validate"
    ),
    "states_checker_does_not_increase_score": (
        "The checker reports readiness for review; it does not assign or increase a"
    ),
}

PHASE26_DOC_TOKENS = {
    "documents_residency_approval_blocker": (
        "Legal/security approval for provider residency."
    ),
    "documents_baa_blocker": (
        "BAA or legally accepted equivalent for the provider and tenant context."
    ),
    "documents_zero_retention_blocker": (
        "Zero-retention, no-training, or equivalent provider commitment approved"
    ),
    "states_no_production_artifact_attached": (
        "No residency, BAA, zero-retention, tenant,"
    ),
}

ROADMAP_DOC_TOKENS = {
    "names_provider_residency_gates": "Provider-specific residency/legal gates",
    "names_legal_residency_external_blocker": (
        "legal/residency approval, zero-retention/BAA evidence"
    ),
    "names_cloud_residency_artifact_class": (
        "typed artifacts for auth provider, token/audit store, CNPG/Postgres,"
    ),
    "states_closure_external_to_code": (
        "All production/legal closure is external to code until supplied and validated."
    ),
}

PRODUCTION_PLAN_TOKENS = {
    "names_cloud_residency_env": "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
    "requires_legal_residency_approval": (
        "For cloud providers, add legal/residency/BAA/zero-retention approval evidence"
    ),
    "prefers_local_gpu_to_avoid_residency_ambiguity": (
        "Avoids cloud residency ambiguity and uses the machine's GPU."
    ),
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "cloud_residency": {
        "required_fields": (
            "residency_policy_ref",
            "approved_regions",
            "requested_region",
            "data_processing_region",
            "data_storage_region",
            "cross_border_transfer_policy_ref",
            "cloud_residency_approved",
            "residency_reviewed",
            "review_ref",
        ),
        "minimum_expectations": (
            "Provider processing and storage regions are reviewed and approved.",
            "Approved regions include the requested, processing, and storage regions.",
            "Cross-border transfer policy is retained by external reference.",
        ),
    },
    "baa_or_equivalent": {
        "required_fields": (
            "agreement_type",
            "agreement_ref",
            "covered_entity_or_equivalent_ref",
            "effective_at",
            "signed_by_ref",
            "baa_or_equivalent_reviewed",
            "legal_reviewed",
            "phi_or_sensitive_data_scope",
            "review_ref",
        ),
        "minimum_expectations": (
            "BAA or legal equivalent is effective for the provider and tenant scope.",
            "Legal review is external evidence, not a local assertion.",
            "Agreement scope covers PHI-adjacent or sensitive translation payloads.",
        ),
    },
    "zero_retention": {
        "required_fields": (
            "provider_policy_ref",
            "zero_retention_confirmed",
            "no_training_confirmed",
            "log_retention_policy",
            "retention_duration",
            "deletion_sla",
            "security_reviewed",
            "review_ref",
        ),
        "minimum_expectations": (
            "Provider retention or no-training commitment is reviewed by security.",
            "Retention duration and deletion SLA are explicit and externally approved.",
            "Provider policy is referenced by digest or approved document id.",
        ),
    },
    "provider_approval": {
        "required_fields": (
            "provider_id",
            "provider_service",
            "provider_account_ref",
            "tenant_policy_ref",
            "tenant_policy_allows_provider",
            "provider_approved",
            "legal_approved",
            "security_reviewed",
            "operator_approved",
            "network_destination_ref",
            "secret_manager_ref",
            "live_smoke_artifact_ref",
            "approval_evidence_ref",
            "approved_at",
            "approved_by",
            "scope",
        ),
        "minimum_expectations": (
            "Legal, security, and operator approval bind provider, tenant, and region.",
            "Secret-manager and network egress controls are externally reviewed.",
            "Approved live-smoke artifact is tied to provider approval scope.",
        ),
    },
}

ALLOWED_AGREEMENT_TYPES = {
    "baa",
    "baa-equivalent",
    "dpa-with-hipaa-equivalent",
    "legal-equivalent",
}

ALLOWED_ZERO_RETENTION_DURATIONS = {
    "0",
    "0d",
    "zero",
    "none",
    "no-retention",
    "request-only",
}

BHS_100_BLOCKERS = (
    "No reviewed cloud residency approval artifact is captured here.",
    "No reviewed BAA or legal equivalent artifact is captured here.",
    "No reviewed zero-retention or no-training provider artifact is captured here.",
    "No reviewed provider approval package binds tenant, provider, region, "
    "network egress, secret manager, and live-smoke scope.",
    "No production cloud-provider smoke artifact tied to approved legal evidence "
    "is captured here.",
    "No manual reviewed score artifact ties PHASE-43 evidence to the current commit.",
    "Local source inspection cannot raise production/live BHS to 100.",
)


def cloud_residency_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-43 local evidence contract."""

    return {
        "phase": "PHASE-43",
        "scope": "local_cloud_residency_source_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "cloud_provider_called": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["curl", "kubectl", "helm", "ssh"],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "local_source_surfaces": {
            "bhs_evidence": list(BHS_EVIDENCE_TOKENS),
            "external_provider_policy": list(EXTERNAL_PROVIDER_POLICY_TOKENS),
            "governance": list(GOVERNANCE_TOKENS),
            "llm_live": list(LLM_LIVE_TOKENS),
            "models": list(MODEL_TOKENS),
            "live_provider_setup": list(LIVE_PROVIDER_DOC_TOKENS),
            "phase26_external_provider_evidence": list(PHASE26_DOC_TOKENS),
            "roadmap_gap_matrix": list(ROADMAP_DOC_TOKENS),
            "production_live_plan": list(PRODUCTION_PLAN_TOKENS),
        },
        "typed_production_evidence_requirements": (
            phase43_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase43_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed production evidence requirements for PHASE-43 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_cloud_residency_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-43 source surfaces without invoking tools."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "bhs_evidence": _token_results(texts["bhs_evidence"], BHS_EVIDENCE_TOKENS),
        "external_provider_policy": _token_results(
            texts["external_provider_policy"],
            EXTERNAL_PROVIDER_POLICY_TOKENS,
        ),
        "governance": _token_results(texts["governance"], GOVERNANCE_TOKENS),
        "llm_live": _token_results(texts["llm_live"], LLM_LIVE_TOKENS),
        "models": _token_results(texts["models"], MODEL_TOKENS),
        "live_provider_setup": _token_results(
            texts["live_provider_setup"],
            LIVE_PROVIDER_DOC_TOKENS,
        ),
        "phase26_external_provider_evidence": _token_results(
            texts["phase26_external_provider_evidence"],
            PHASE26_DOC_TOKENS,
        ),
        "roadmap_gap_matrix": _token_results(
            texts["roadmap_gap_matrix"],
            ROADMAP_DOC_TOKENS,
        ),
        "production_live_plan": _token_results(
            texts["production_live_plan"],
            PRODUCTION_PLAN_TOKENS,
        ),
        "known_local_gaps": _known_local_gaps(texts),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-43",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "cloud_provider_called": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "typed_production_evidence_requirements": (
            phase43_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_cloud_residency_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate local shape for an external PHASE-43 evidence artifact.

    This checks field presence and basic consistency only. It does not verify
    legal authority, authenticate provider documents, call providers, or grant
    production/live BHS credit.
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
        "provider_id",
        "provider_family",
        "region",
        "reviewer_id",
        "review_ref",
        "manual_reviewed",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase43_cloud_residency_legal_approval":
        rejected.append(
            "artifact_type must be phase43_cloud_residency_legal_approval"
        )
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-43 closure")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")
    if artifact.get("provider_family") != "llm_cloud":
        rejected.append("provider_family must be llm_cloud for PHASE-43 closure")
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

    provider_id = str(artifact.get("provider_id", "")).strip()
    region = str(artifact.get("region", "")).strip()
    _validate_cloud_residency_section(
        _mapping(sections.get("cloud_residency")),
        region,
        rejected,
    )
    _validate_baa_section(_mapping(sections.get("baa_or_equivalent")), rejected)
    _validate_zero_retention_section(
        _mapping(sections.get("zero_retention")),
        rejected,
    )
    _validate_provider_approval_section(
        _mapping(sections.get("provider_approval")),
        provider_id,
        rejected,
    )

    shape_valid = not missing and not rejected
    return {
        "phase": "PHASE-43",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_legal_approval": False,
        "helper_claims_provider_approval": False,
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


def phase43_cloud_residency_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-43 contract and local source inspection."""

    contract = cloud_residency_evidence_contract()
    inspection = inspect_cloud_residency_sources(root=root)
    return {
        "phase": "PHASE-43",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "legal_approval_claimed": False,
        "provider_approval_claimed": False,
        "cloud_provider_called": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase43_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-43 source inspection."""

    return list(BHS_100_BLOCKERS)


def _validate_cloud_residency_section(
    section: Mapping[str, Any],
    region: str,
    rejected: list[str],
) -> None:
    approved_regions = _string_set(section.get("approved_regions"))
    requested_region = str(section.get("requested_region", "")).strip()
    processing_region = str(section.get("data_processing_region", "")).strip()
    storage_region = str(section.get("data_storage_region", "")).strip()
    for label, value in (
        ("requested_region", requested_region),
        ("data_processing_region", processing_region),
        ("data_storage_region", storage_region),
    ):
        if value and value not in approved_regions:
            rejected.append(
                f"sections.cloud_residency.{label} must be in approved_regions"
            )
    if region and requested_region and region != requested_region:
        rejected.append(
            "sections.cloud_residency.requested_region must match top-level region"
        )
    if section.get("cloud_residency_approved") is not True:
        rejected.append(
            "sections.cloud_residency.cloud_residency_approved must be true"
        )
    if section.get("residency_reviewed") is not True:
        rejected.append("sections.cloud_residency.residency_reviewed must be true")


def _validate_baa_section(section: Mapping[str, Any], rejected: list[str]) -> None:
    agreement_type = str(section.get("agreement_type", "")).strip().lower()
    if agreement_type not in ALLOWED_AGREEMENT_TYPES:
        rejected.append("sections.baa_or_equivalent.agreement_type is not approved")
    if section.get("baa_or_equivalent_reviewed") is not True:
        rejected.append(
            "sections.baa_or_equivalent.baa_or_equivalent_reviewed must be true"
        )
    if section.get("legal_reviewed") is not True:
        rejected.append("sections.baa_or_equivalent.legal_reviewed must be true")
    if not _parse_timestamp(str(section.get("effective_at", ""))):
        rejected.append("sections.baa_or_equivalent.effective_at must be ISO-8601")


def _validate_zero_retention_section(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("zero_retention_confirmed") is not True:
        rejected.append(
            "sections.zero_retention.zero_retention_confirmed must be true"
        )
    if section.get("no_training_confirmed") is not True:
        rejected.append("sections.zero_retention.no_training_confirmed must be true")
    if section.get("security_reviewed") is not True:
        rejected.append("sections.zero_retention.security_reviewed must be true")
    retention_duration = str(section.get("retention_duration", "")).strip().lower()
    if retention_duration not in ALLOWED_ZERO_RETENTION_DURATIONS:
        rejected.append(
            "sections.zero_retention.retention_duration must indicate zero retention"
        )


def _validate_provider_approval_section(
    section: Mapping[str, Any],
    provider_id: str,
    rejected: list[str],
) -> None:
    if provider_id and section.get("provider_id") != provider_id:
        rejected.append(
            "sections.provider_approval.provider_id must match top-level provider_id"
        )
    for field in (
        "tenant_policy_allows_provider",
        "provider_approved",
        "legal_approved",
        "security_reviewed",
        "operator_approved",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.provider_approval.{field} must be true")
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append("sections.provider_approval.approved_at must be ISO-8601")


def _known_local_gaps(texts: Mapping[str, str]) -> dict[str, bool]:
    joined = "\n".join(texts.values())
    return {
        "no_committed_phase43_artifact_validator_before_this_helper": (
            "phase43_cloud_residency_legal_approval" not in joined
        ),
        "no_baa_artifact_reference_present": (
            "baa-approval:" not in joined and "baa_artifact_ref" not in joined
        ),
        "no_zero_retention_artifact_reference_present": (
            "zero-retention-approval:" not in joined
            and "zero_retention_artifact_ref" not in joined
        ),
        "no_provider_approval_package_reference_present": (
            "provider-approval:" not in joined
            and "provider_approval_package_ref" not in joined
        ),
    }


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers: list[str] = []
    for name, exists in file_existence.items():
        if not exists:
            blockers.append(f"missing required source file: {name}")

    for section, results in inspections.items():
        if section == "known_local_gaps" or not isinstance(results, Mapping):
            continue
        for check, passed in results.items():
            if passed is not True:
                blockers.append(f"{section}.{check} did not pass source inspection")
    return blockers


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""




def _string_set(value: Any) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {item.strip() for item in value.split(",") if item.strip()}
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip() for item in value if str(item).strip()}
    return set()


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "approved"}
    return bool(value)


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return not value
    return False


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None
