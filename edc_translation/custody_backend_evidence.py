"""PHASE-41 local custody/evidence backend evidence helpers.

The helpers in this module inspect checked-in source files only. They do not
execute storage, database, cloud, or cluster commands, and they do not claim
production/live BHS closure.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping


REQUIRED_SOURCE_FILES = {
    "custody_helper": "edc_translation/custody.py",
    "provenance_helper": "edc_translation/provenance.py",
    "provenance_tests": "tests/test_provenance.py",
    "service": "edc_translation/service.py",
    "api": "edc_translation/api.py",
    "cli": "edc_translation/cli.py",
    "stores": "edc_translation/stores.py",
    "postgres_backend": "edc_translation/postgres_backend.py",
    "bhs_evidence": "edc_translation/bhs_evidence.py",
}

CUSTODY_TOKENS = {
    "evidence_bundle_function": "def evidence_bundle_for_job(",
    "custody_validator_function": "def validate_translation_custody(",
    "evidence_bundle_schema_version": (
        '"schema_version": "translation-evidence-bundle-v1"'
    ),
    "uses_canonical_json_hash": "canonical_json_sha256",
    "records_source_bundle_hash": '"source_bundle_sha256"',
    "records_translation_bundle_hash": '"translation_bundle_sha256"',
    "records_custody_chain_head": '"custody_chain_head"',
    "records_artifact_manifest": '"artifact_manifest"',
    "requires_source_document_artifact": '"source_document_bundle"',
    "requires_translation_bundle_artifact": '"translation_bundle"',
}

PROVENANCE_TOKENS = {
    "declares_provenance_file": 'PROVENANCE_FILE_NAME = "provenance.json"',
    "loads_model_provenance_from_dir": "def load_model_provenance_from_dir(",
    "validates_model_provenance": "def validate_model_provenance(",
    "requires_weights_sha256": '"weights_sha256"',
    "requires_runtime_version": '"runtime_version"',
    "requires_license": '"license"',
    "requires_slsa_uri": '"slsa_provenance_uri"',
    "requires_intoto_sha": '"intoto_attestation_sha256"',
    "requires_sbom_sha": '"sbom_sha256"',
}

PROVENANCE_TEST_TOKENS = {
    "tests_supply_chain_rejection": (
        "test_validate_model_provenance_rejects_missing_supply_chain_field"
    ),
    "tests_base_field_rejection": (
        "test_validate_model_provenance_rejects_missing_base_field"
    ),
    "tests_malformed_json_rejection": (
        "test_load_model_provenance_from_dir_rejects_malformed_json"
    ),
    "tests_non_object_rejection": (
        "test_load_model_provenance_from_dir_rejects_non_object"
    ),
}

SERVICE_TOKENS = {
    "exposes_get_evidence_bundle": "def get_evidence_bundle(",
    "delegates_evidence_bundle_for_job": (
        "return evidence_bundle_for_job(job)"
    ),
    "exposes_validate_custody_payload": "def validate_custody_payload(",
    "validates_translation_bundle_schema": (
        "validate_payload(translation_bundle, TRANSLATION_BUNDLE_SCHEMA)"
    ),
    "delegates_custody_validation": (
        "return validate_translation_custody(translation_bundle)"
    ),
    "has_audit_store_boundary": "DEFAULT_AUDIT_STORE: AuditStore",
}

API_TOKENS = {
    "evidence_route": '@app.get("/api/v1/translation/jobs/{job_id}/evidence")',
    "evidence_route_requires_scope": 'require_route_scope(principal, "evidence:read")',
    "custody_validate_route": '@app.post("/api/v1/translation/custody/validate")',
    "bhs_status_route_requires_audit_scope": (
        'require_route_scope(principal, "audit:read")'
    ),
}

CLI_TOKENS = {
    "evidence_bundle_command": 'sub.add_parser("evidence-bundle"',
    # Checked via VALIDATE_CUSTODY_PARSER_RE (Black may split add_parser call).
    "validate_custody_command": 'sub.add_parser("validate-custody"',
    "evidence_command_calls_service": "evidence = get_evidence_bundle(args.job_id)",
    "custody_command_calls_service": '{"custody": validate_custody_payload(bundle)}',
}

# Match sub.add_parser(... "validate-custody" ...) with formatting-tolerant whitespace
# so Black line splits do not break source inspection. Requires the add_parser call,
# not a bare command string or handler occurrence.
VALIDATE_CUSTODY_PARSER_RE = re.compile(
    r"""sub\.add_parser\(\s*["']validate-custody["']""",
    re.MULTILINE,
)

STORE_TOKENS = {
    "evidence_store_protocol": "class EvidenceStore(Protocol):",
    "evidence_store_save": (
        "def save(self, job_id: str, evidence_bundle: dict[str, Any])"
    ),
    "evidence_store_get": "def get(self, job_id: str) -> dict[str, Any]",
    "audit_store_protocol": "class AuditStore(Protocol):",
    "token_store_protocol": "class TokenStore(Protocol):",
    "in_memory_evidence_store": "class InMemoryEvidenceStore:",
}

POSTGRES_BACKEND_TOKENS = {
    "creates_translation_results": (
        "CREATE TABLE IF NOT EXISTS translation_results"
    ),
    "creates_evidence_bundles": "CREATE TABLE IF NOT EXISTS evidence_bundles",
    "creates_audit_events": "CREATE TABLE IF NOT EXISTS audit_events",
    "creates_auth_tokens": "CREATE TABLE IF NOT EXISTS auth_tokens",
    "saves_evidence_bundle_sql": "SAVE_EVIDENCE_BUNDLE_SQL =",
    "gets_evidence_bundle_sql": "GET_EVIDENCE_BUNDLE_SQL =",
    "saves_audit_event_sql": "SAVE_AUDIT_EVENT_SQL =",
    "lists_audit_events_sql": "LIST_AUDIT_EVENTS_SQL =",
    "postgres_evidence_store": "class PostgresEvidenceStore:",
    "postgres_audit_store": "class PostgresAuditStore:",
    "postgres_token_store": "class PostgresTokenStore:",
}

BHS_GUARDRAIL_TOKENS = {
    "local_custody_evidence_is_rubric_surface": '"custody/evidence tests"',
    "token_audit_store_requirement": '"token-audit-store"',
    "local_evidence_limitation": "LOCAL_EVIDENCE_LIMITATION",
    "production_evidence_artifact_type": (
        '"artifact_type") != "edc_translation_production_evidence"'
    ),
    "manual_review_requirement": "MANUAL_REVIEW_REQUIREMENT",
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "evidence_backend": {
        "required_fields": (
            "backend_kind",
            "database_cluster_ref",
            "migration_version",
            "evidence_bundle_table",
            "result_table",
            "tenant_partitioning_ref",
            "retention_policy_ref",
            "backup_restore_ref",
        ),
        "minimum_expectations": (
            "Evidence bundles and translation results are stored in a durable "
            "approved backend.",
            "Backend migration evidence is tied to the repository revision.",
            "Tenant boundaries, retention, backup, and restore evidence are "
            "reviewed externally.",
        ),
    },
    "object_storage": {
        "required_fields": (
            "provider",
            "bucket_or_container_ref",
            "region_or_residency",
            "object_versioning_enabled",
            "object_lock_enabled",
            "kms_key_ref",
            "public_access_blocked",
            "checksum_algorithm",
            "retention_mode",
            "lifecycle_policy_ref",
        ),
        "minimum_expectations": (
            "Evidence exports are stored in private object storage with "
            "versioning and object lock.",
            "Object checksums and KMS encryption are retained by approved "
            "artifact references.",
            "Residency and lifecycle policies match legal and customer "
            "requirements.",
        ),
    },
    "immutable_audit": {
        "required_fields": (
            "audit_store_ref",
            "append_only",
            "tamper_evident_chain",
            "timestamp_source_ref",
            "event_types",
            "retention_policy_ref",
            "review_artifact_ref",
        ),
        "minimum_expectations": (
            "Custody create, evidence export, legal hold, download, and denied "
            "access events are recorded.",
            "Audit events are append-only and tamper-evident.",
            "Audit retention is reviewed by security and legal reviewers.",
        ),
    },
    "legal_hold": {
        "required_fields": (
            "hold_policy_ref",
            "hold_status",
            "active_hold_count",
            "release_requires_legal_approval",
            "retention_override_verified",
            "case_or_matter_ref",
            "review_artifact_ref",
        ),
        "minimum_expectations": (
            "Legal hold state is authoritative and reviewed, not inferred from "
            "application defaults.",
            "Active holds override deletion and lifecycle expiration.",
            "Hold release requires legal approval and an immutable audit event.",
        ),
    },
    "authorized_downloads": {
        "required_fields": (
            "download_surface_ref",
            "auth_provider_ref",
            "scope_enforced",
            "tenant_isolation_verified",
            "signed_url_ttl_seconds",
            "public_downloads_disabled",
            "download_audit_event_recorded",
            "denied_download_audit_ref",
            "legal_hold_download_policy_ref",
        ),
        "minimum_expectations": (
            "Downloads require authenticated principals with evidence:read or "
            "an approved narrower scope.",
            "Tenant isolation and denied-download auditing are proven by "
            "reviewed runtime artifacts.",
            "Signed URLs are short-lived, private, and covered by legal-hold "
            "policy.",
        ),
    },
    "custody_integrity": {
        "required_fields": (
            "custody_chain_head_ref",
            "source_bundle_sha256_ref",
            "translation_bundle_sha256_ref",
            "artifact_manifest_ref",
            "model_provenance_ref",
            "canonical_hash_verification_ref",
            "review_artifact_ref",
        ),
        "minimum_expectations": (
            "Custody chain head and canonical hashes are verified against the "
            "stored evidence bundle.",
            "Artifact manifest, model provenance, and translation bundle hashes "
            "are bound to the same job.",
            "Independent review ties custody integrity evidence to the current "
            "repository revision.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "No reviewed production custody/evidence backend artifact is captured here.",
    "No reviewed object storage artifact proves versioning, object lock, KMS, "
    "private access, checksums, and lifecycle policy.",
    "No reviewed immutable audit artifact proves append-only tamper-evident "
    "events for custody, hold, download, and denied access.",
    "No reviewed legal hold artifact proves hold authority, retention override, "
    "and release approval.",
    "No reviewed authorized download artifact proves scoped identity, tenant "
    "isolation, short-lived signed URLs, denied-path audit, and legal-hold policy.",
    "No manual reviewed BHS score artifact ties PHASE-41 evidence to the "
    "current commit.",
    "Local source inspection cannot raise production/live BHS to 100.",
)


def custody_backend_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-41 local custody/evidence backend contract."""

    return {
        "phase": "PHASE-41",
        "scope": "local_custody_backend_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": [
            "kubectl",
            "psql",
            "aws",
            "az",
            "gsutil",
            "curl",
        ],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "local_source_surfaces": {
            "custody_helper": list(CUSTODY_TOKENS),
            "provenance_helper": list(PROVENANCE_TOKENS),
            "service": list(SERVICE_TOKENS),
            "api": list(API_TOKENS),
            "cli": list(CLI_TOKENS),
            "stores": list(STORE_TOKENS),
            "postgres_backend": list(POSTGRES_BACKEND_TOKENS),
            "bhs_evidence": list(BHS_GUARDRAIL_TOKENS),
        },
        "typed_production_evidence_requirements": (
            phase41_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase41_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed production evidence requirements for PHASE-41 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_custody_backend_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect local custody/evidence source files without invoking backends."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "custody_helper": _token_results(
            texts["custody_helper"],
            CUSTODY_TOKENS,
        ),
        "provenance_helper": _token_results(
            texts["provenance_helper"],
            PROVENANCE_TOKENS,
        ),
        "provenance_tests": _token_results(
            texts["provenance_tests"],
            PROVENANCE_TEST_TOKENS,
        ),
        "service": _token_results(texts["service"], SERVICE_TOKENS),
        "api": _token_results(texts["api"], API_TOKENS),
        "cli": _cli_token_results(texts["cli"]),
        "stores": _token_results(texts["stores"], STORE_TOKENS),
        "postgres_backend": _inspect_postgres_backend(
            texts["postgres_backend"],
        ),
        "bhs_evidence_guardrails": _token_results(
            texts["bhs_evidence"],
            BHS_GUARDRAIL_TOKENS,
        ),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-41",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "production_gap_indicators": _production_gap_indicators(texts),
        "typed_production_evidence_requirements": (
            phase41_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_custody_backend_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the local shape of an external PHASE-41 evidence artifact.

    This validates field presence and basic consistency only. It does not
    authenticate evidence references, contact production systems, or convert
    reviewed artifacts into an automatic BHS 100 claim.
    """

    missing: list[str] = []
    rejected: list[str] = []

    required_top_level = (
        "artifact_type",
        "schema_version",
        "environment",
        "repository_revision",
        "captured_at",
        "reviewer_id",
        "review_ref",
        "manual_reviewed",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase41_custody_backend_evidence":
        rejected.append(
            "artifact_type must be phase41_custody_backend_evidence"
        )
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-41 closure")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")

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

    _validate_backend_section(sections, rejected)
    _validate_object_storage_section(sections, rejected)
    _validate_immutable_audit_section(sections, rejected)
    _validate_legal_hold_section(sections, rejected)
    _validate_authorized_downloads_section(sections, rejected)

    return {
        "phase": "PHASE-41",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "artifact_declares_production_evidence": artifact.get("environment")
        == "production",
        "shape_valid": not missing and not rejected,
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


def phase41_custody_backend_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-41 contract and local source inspection."""

    contract = custody_backend_evidence_contract()
    inspection = inspect_custody_backend_sources(root=root)
    return {
        "phase": "PHASE-41",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase41_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-41 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_postgres_backend(text: str) -> dict[str, Any]:
    checks = _token_results(text, POSTGRES_BACKEND_TOKENS)
    durable_tables = {
        table: f"CREATE TABLE IF NOT EXISTS {table}" in text
        for table in (
            "translation_results",
            "evidence_bundles",
            "audit_events",
            "auth_tokens",
        )
    }
    return {
        "source_contract": checks,
        "durable_custody_tables": durable_tables,
        "has_durable_custody_tables": all(durable_tables.values()),
        "has_evidence_and_audit_adapters": all(
            checks[name]
            for name in (
                "postgres_evidence_store",
                "postgres_audit_store",
                "postgres_token_store",
            )
        ),
    }


def _production_gap_indicators(texts: Mapping[str, str]) -> dict[str, bool]:
    combined = "\n".join(texts.values()).casefold()
    return {
        "object_storage_backend_declared": any(
            token in combined
            for token in (
                "object_storage",
                "object storage",
                "s3://",
                "bucket_or_container",
            )
        ),
        "legal_hold_surface_declared": any(
            token in combined for token in ("legal_hold", "legal hold")
        ),
        "download_route_declared": "/download" in combined
        or "download_surface" in combined,
        "append_only_audit_declared": "audit_events" in combined
        and "save_audit_event_sql" in combined,
    }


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
        "custody_helper",
        "provenance_helper",
        "provenance_tests",
        "service",
        "api",
        "cli",
        "stores",
        "bhs_evidence_guardrails",
    ):
        blockers.extend(_false_checks(section, inspections[section]))

    postgres = inspections["postgres_backend"]
    blockers.extend(
        _false_checks(
            "postgres_backend.source_contract",
            postgres["source_contract"],
        )
    )
    blockers.extend(
        _false_checks(
            "postgres_backend.durable_custody_tables",
            postgres["durable_custody_tables"],
        )
    )
    if postgres["has_durable_custody_tables"] is not True:
        blockers.append("postgres_backend.has_durable_custody_tables is false")
    if postgres["has_evidence_and_audit_adapters"] is not True:
        blockers.append("postgres_backend.has_evidence_and_audit_adapters is false")
    return blockers


def _validate_backend_section(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    payload = sections.get("evidence_backend")
    if not isinstance(payload, Mapping):
        return
    backend_kind = str(payload.get("backend_kind", "")).casefold()
    if backend_kind in {"", "memory", "in_memory", "local_in_memory"}:
        rejected.append(
            "sections.evidence_backend.backend_kind must be a durable production backend"
        )
    if payload.get("evidence_bundle_table") != "evidence_bundles":
        rejected.append(
            "sections.evidence_backend.evidence_bundle_table must be evidence_bundles"
        )
    if payload.get("result_table") != "translation_results":
        rejected.append(
            "sections.evidence_backend.result_table must be translation_results"
        )


def _validate_object_storage_section(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    payload = sections.get("object_storage")
    if not isinstance(payload, Mapping):
        return
    if payload.get("object_versioning_enabled") is not True:
        rejected.append(
            "sections.object_storage.object_versioning_enabled must be true"
        )
    if payload.get("object_lock_enabled") is not True:
        rejected.append("sections.object_storage.object_lock_enabled must be true")
    if payload.get("public_access_blocked") is not True:
        rejected.append("sections.object_storage.public_access_blocked must be true")
    if str(payload.get("checksum_algorithm", "")).casefold() not in {
        "sha256",
        "sha-256",
    }:
        rejected.append(
            "sections.object_storage.checksum_algorithm must be SHA-256"
        )


def _validate_immutable_audit_section(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    payload = sections.get("immutable_audit")
    if not isinstance(payload, Mapping):
        return
    if payload.get("append_only") is not True:
        rejected.append("sections.immutable_audit.append_only must be true")
    if payload.get("tamper_evident_chain") is not True:
        rejected.append(
            "sections.immutable_audit.tamper_evident_chain must be true"
        )
    event_types = payload.get("event_types")
    if not isinstance(event_types, list):
        rejected.append("sections.immutable_audit.event_types must be a list")
        return
    required_events = {
        "custody.evidence.created",
        "custody.legal_hold.updated",
        "custody.download.allowed",
        "custody.download.denied",
    }
    observed = {str(event_type) for event_type in event_types}
    missing = sorted(required_events - observed)
    if missing:
        rejected.append(
            "sections.immutable_audit.event_types missing: "
            + ", ".join(missing)
        )


def _validate_legal_hold_section(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    payload = sections.get("legal_hold")
    if not isinstance(payload, Mapping):
        return
    if payload.get("release_requires_legal_approval") is not True:
        rejected.append(
            "sections.legal_hold.release_requires_legal_approval must be true"
        )
    if payload.get("retention_override_verified") is not True:
        rejected.append(
            "sections.legal_hold.retention_override_verified must be true"
        )
    active_count = _int_or_none(payload.get("active_hold_count"))
    if active_count is None or active_count < 0:
        rejected.append(
            "sections.legal_hold.active_hold_count must be a non-negative integer"
        )


def _validate_authorized_downloads_section(
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    payload = sections.get("authorized_downloads")
    if not isinstance(payload, Mapping):
        return
    scope = str(payload.get("scope_enforced", "")).strip()
    if "evidence:read" not in scope:
        rejected.append(
            "sections.authorized_downloads.scope_enforced must include evidence:read"
        )
    ttl = _int_or_none(payload.get("signed_url_ttl_seconds"))
    if ttl is None or ttl <= 0 or ttl > 900:
        rejected.append(
            "sections.authorized_downloads.signed_url_ttl_seconds must be 1..900"
        )
    for field in (
        "tenant_isolation_verified",
        "public_downloads_disabled",
        "download_audit_event_recorded",
    ):
        if payload.get(field) is not True:
            rejected.append(f"sections.authorized_downloads.{field} must be true")


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, ok in checks.items()
        if not ok
    ]


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _cli_token_results(text: str) -> dict[str, bool]:
    """CLI source checks; validate-custody uses a whitespace-tolerant parser match."""

    results: dict[str, bool] = {}
    for name, token in CLI_TOKENS.items():
        if name == "validate_custody_command":
            results[name] = VALIDATE_CUSTODY_PARSER_RE.search(text) is not None
        else:
            results[name] = token in text
    return results


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
