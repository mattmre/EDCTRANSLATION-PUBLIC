"""Offline PHASE-34 CNPG/Postgres evidence helpers.

These helpers inspect checked-in Helm and Postgres backend source files only.
They intentionally do not shell out to helm, kubectl, psql, or any cluster
runtime, and they do not claim production/live proof.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

HELM_CHART_DIR = "helm/edc-translation"

REQUIRED_SOURCE_FILES = {
    "cnpg_template": "helm/edc-translation/templates/cnpg.yaml",
    "network_policy_template": "helm/edc-translation/templates/networkpolicy.yaml",
    "keda_template": "helm/edc-translation/templates/keda-scaledobject.yaml",
    "prod_required_template": "helm/edc-translation/templates/prod-required.yaml",
    "base_values": "helm/edc-translation/values.yaml",
    "production_values": "helm/edc-translation/values-production.yaml",
    "staging_values": "helm/edc-translation/values-staging.yaml",
    "kind_overnight_values": "helm/edc-translation/values-kind-overnight.yaml",
    "postgres_backend": "edc_translation/postgres_backend.py",
}

POSTGRES_DURABLE_TABLES = (
    "edc_schema_migrations",
    "translation_jobs",
    "translation_work_queue",
    "translation_results",
    "auth_tokens",
    "audit_events",
    "model_registry",
    "current_model_state",
    "evidence_bundles",
    "translation_outbox",
    "translation_dead_letters",
)

CNPG_TEMPLATE_TOKENS = {
    "gates_on_cnpg_enabled": "{{- if .Values.cnpg.enabled }}",
    "declares_cnpg_api": "apiVersion: postgresql.cnpg.io/v1",
    "declares_cluster_kind": "kind: Cluster",
    "uses_configured_cluster_name": "name: {{ .Values.cnpg.clusterName }}",
    "sets_instance_count": "instances: {{ .Values.cnpg.instances }}",
    "sets_postgres_image": "imageName: {{ .Values.cnpg.imageName | quote }}",
    "bootstraps_initdb": "bootstrap:\n    initdb:",
    "sets_database": "database: {{ .Values.cnpg.database | quote }}",
    "sets_owner": "owner: {{ .Values.cnpg.owner | quote }}",
    "sets_storage_size": "size: {{ .Values.cnpg.storage.size | quote }}",
    "declares_scheduled_backup": "kind: ScheduledBackup",
    "records_external_snapshot_retention": (
        'edc-translation.io/snapshot-retention-management: "external-required"'
    ),
    "sets_volume_snapshot_method": "method: {{ $backupMethod | quote }}",
    "guards_volume_snapshot_api": (
        '.Capabilities.APIVersions.Has "snapshot.storage.k8s.io/v1/VolumeSnapshot"'
    ),
    "guards_snapshot_class_lookup": (
        'lookup "snapshot.storage.k8s.io/v1" "VolumeSnapshotClass"'
    ),
    "marks_offline_render_nonproof": (
        'edc-translation.io/snapshot-validation: "offline-render-only-not-runtime-proof"'
    ),
    "sets_backup_schedule": "schedule: {{ .Values.cnpg.backups.schedule | quote }}",
    "ties_backup_to_cluster": "backupOwnerReference: self",
    "declares_pooler_kind": "kind: Pooler",
    "pooler_targets_rw": "type: rw",
    "sets_pooler_mode": "poolMode: {{ .Values.cnpg.pooler.poolMode | quote }}",
    "declares_immediate_backup": "kind: Backup",
    "sets_immediate_backup_name": "name: {{ .Values.cnpg.backups.immediateName }}",
}

BASE_VALUES_TOKENS = {
    "defaults_cnpg_off": "cnpg:\n  enabled: false",
    "defines_cluster_name": "clusterName: edc-translation-postgres",
    "defines_three_instances": "instances: 3",
    "defines_postgres_image": "imageName: ghcr.io/cloudnative-pg/postgresql:16@sha256:",
    "defines_database": "database: edc_translation",
    "defines_owner": "owner: edc_translation",
    "defines_storage": "size: 50Gi",
    "defaults_pooler_off": "pooler:\n    enabled: false",
    "defaults_backups_on": "backups:\n    enabled: true",
    "defines_volume_snapshot_method": "method: volumeSnapshot",
    "defines_snapshot_class": "className: edc-translation-postgres-snapshots",
    "defaults_offline_validation_off": "offlineRenderValidation: false",
}

PRODUCTION_VALUES_TOKENS = {
    "declares_production_environment": "environment: production",
    "declares_production_flag": "production: true",
    "enables_cnpg": "cnpg:\n  enabled: true",
    "sets_cluster_name": "clusterName: edc-translation-postgres",
    "sets_three_instances": "instances: 3",
    "sets_large_storage": "size: 200Gi",
    "enables_pooler": "pooler:\n    enabled: true",
    "sets_pooler_instances": "instances: 3",
    "enables_backups": "backups:\n    enabled: true",
    "enables_immediate_backup": "immediate: true",
    "sets_backup_schedule": 'schedule: "0 0 3 * * *"',
    "sets_volume_snapshot_method": "method: volumeSnapshot",
    "sets_snapshot_class": "className: edc-translation-postgres-snapshots",
    "enables_keda_postgres_trigger": "postgres:\n    enabled: true",
    "selects_cnpg_network_policy": "cnpg.io/cluster: edc-translation-postgres",
}

STAGING_VALUES_TOKENS = {
    "declares_staging_environment": "environment: approved_staging",
    "enables_cnpg": "cnpg:\n  enabled: true",
    "sets_single_instance": "instances: 1",
    "sets_staging_storage": "size: 20Gi",
    "disables_backups": "backups:\n    enabled: false",
}

KIND_OVERNIGHT_VALUES_TOKENS = {
    "declares_local_staging_candidate": "environment: local-staging-candidate",
    "enables_cnpg": "cnpg:\n  enabled: true",
    "sets_single_instance": "instances: 1",
    "defines_postgres_image": "imageName: ghcr.io/cloudnative-pg/postgresql:16@sha256:",
    "defines_database": "database: edc_translation",
    "defines_owner": "owner: edc_translation",
    "sets_small_storage": "size: 1Gi",
    "disables_pooler": "pooler:\n    enabled: false",
    "enables_backups": "backups:\n    enabled: true",
    "sets_backup_schedule": 'schedule: "0 0 3 * * *"',
    "inherits_external_snapshot_retention": "backups:\n    enabled: true",
}

CONTROL_TEMPLATE_TOKENS = {
    "production_requires_cnpg": "production profile requires cnpg.enabled=true",
    "keda_has_postgres_trigger": "- type: postgresql",
    "keda_uses_postgres_dsn_env": "connectionFromEnv: EDC_TRANSLATION_POSTGRES_DSN",
    "keda_wires_postgres_query": "query: {{ .Values.keda.postgres.query | quote }}",
    "network_policy_gates_cnpg": "{{- if .Values.cnpg.enabled }}",
    "network_policy_uses_cnpg_selector": "cnpg.io/cluster",
    "network_policy_uses_cluster_name": ".Values.cnpg.clusterName",
}

POSTGRES_BACKEND_TOKENS = {
    "defines_schema_version": "SCHEMA_VERSION =",
    "creates_migration_table": "CREATE TABLE IF NOT EXISTS edc_schema_migrations",
    "inserts_migration_marker": "INSERT INTO edc_schema_migrations (version)",
    "migration_idempotent": "ON CONFLICT (version) DO NOTHING",
    "exposes_migration_sql": "def migration_sql()",
    "has_migration_runner": "class PostgresMigrationRunner",
    "has_ensure_schema": "def ensure_schema",
    "uses_default_dsn_env": "POSTGRES_DSN_ENV_VAR",
    "has_skip_locked_queue_claim": "FOR UPDATE SKIP LOCKED",
    "has_dead_letter_path": "INSERT INTO translation_dead_letters",
    "has_outbox_path": "INSERT INTO translation_outbox",
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "cluster": {
        "required_fields": (
            "cluster_name",
            "namespace",
            "cnpg_operator_version",
            "postgres_image",
            "instances",
            "ready_instances",
            "primary_pod",
            "replication_state",
            "storage_class",
            "storage_size",
            "kubectl_get_cluster_sha256",
        ),
        "minimum_expectations": (
            "CNPG Cluster exists in the approved production namespace.",
            "Ready instances meet or exceed configured instances.",
            "Cluster evidence is tied to the repository revision and value files.",
        ),
    },
    "migrations": {
        "required_fields": (
            "schema_version",
            "migration_table",
            "applied_versions",
            "migration_command_sha256",
            "post_migration_table_count",
            "app_revision",
        ),
        "minimum_expectations": (
            "edc_schema_migrations contains the expected schema version.",
            "Migration command output is retained by digest or approved artifact.",
            "Durable tables are present after migration.",
        ),
    },
    "pooler": {
        "required_fields": (
            "pooler_name",
            "pool_mode",
            "instances",
            "ready_instances",
            "service_name",
            "connection_test_ref",
        ),
        "minimum_expectations": (
            "CNPG Pooler exists for the read/write service.",
            "PgBouncer mode is transaction or an explicitly reviewed alternative.",
            "Connection test proves the app path can use the pooler.",
        ),
    },
    "retention": {
        "required_fields": (
            "policy_name",
            "retention_policy",
            "snapshot_storage_lifecycle_ref",
            "legal_hold_status",
            "review_ref",
        ),
        "minimum_expectations": (
            "Retention policy is approved for the tenant and data class.",
            "Snapshot lifecycle and retention are bound to approved external storage evidence.",
            "Legal hold status is reviewed, not inferred from Helm defaults.",
        ),
    },
    "backup": {
        "required_fields": (
            "scheduled_backup_name",
            "schedule",
            "last_successful_backup",
            "backup_snapshot_ref",
            "backup_status_ref",
        ),
        "minimum_expectations": (
            "ScheduledBackup exists and has a successful recent backup.",
            "Backup artifact location is retained by approved external reference.",
            "Backup status is captured from the approved production cluster.",
        ),
    },
    "restore": {
        "required_fields": (
            "restore_drill_id",
            "source_backup_name",
            "target_cluster_name",
            "restore_started_at",
            "restore_completed_at",
            "recovered_schema_version",
            "post_restore_smoke_ref",
        ),
        "minimum_expectations": (
            "Restore drill creates an isolated target from a reviewed backup.",
            "Recovered schema version matches the migrated production schema.",
            "Post-restore smoke proves the durable data plane can serve reads.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "No reviewed production CNPG Cluster status artifact is captured here.",
    "No reviewed production migration run artifact is captured here.",
    "No reviewed production Pooler readiness and connection artifact is captured here.",
    "No approved retention and legal-hold evidence is captured here.",
    "No reviewed successful backup artifact from the production cluster is captured here.",
    "No reviewed restore drill artifact proving recovery is captured here.",
    "Local source inspection cannot raise production/live BHS to 100.",
)


def cnpg_postgres_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-34 local CNPG/Postgres evidence contract."""

    return {
        "phase": "PHASE-34",
        "scope": "local_cnpg_postgres_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["helm", "kubectl", "psql"],
        "source_files": dict(REQUIRED_SOURCE_FILES),
        "postgres_durable_tables": list(POSTGRES_DURABLE_TABLES),
        "typed_production_evidence_requirements": (
            phase34_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase34_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed production evidence requirements for PHASE-34 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_cnpg_postgres_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in CNPG Helm and Postgres backend source text."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}
    file_existence = {key: path.is_file() for key, path in paths.items()}

    cnpg_template = _token_results(texts["cnpg_template"], CNPG_TEMPLATE_TOKENS)
    values_profiles = {
        "base": _token_results(texts["base_values"], BASE_VALUES_TOKENS),
        "production": _token_results(
            texts["production_values"],
            PRODUCTION_VALUES_TOKENS,
        ),
        "staging": _token_results(texts["staging_values"], STAGING_VALUES_TOKENS),
        "kind_overnight": _token_results(
            texts["kind_overnight_values"],
            KIND_OVERNIGHT_VALUES_TOKENS,
        ),
    }
    control_templates = _inspect_control_templates(texts)
    postgres_backend = _inspect_postgres_backend(texts["postgres_backend"])

    source_blockers = _source_blockers(
        file_existence=file_existence,
        cnpg_template=cnpg_template,
        values_profiles=values_profiles,
        control_templates=control_templates,
        postgres_backend=postgres_backend,
    )

    return {
        "phase": "PHASE-34",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        "cnpg_template": cnpg_template,
        "values_profiles": values_profiles,
        "control_templates": control_templates,
        "postgres_backend": postgres_backend,
        "typed_production_evidence_requirements": (
            phase34_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_cnpg_postgres_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the local shape of an external PHASE-34 evidence artifact.

    This checks field presence and basic consistency only. It does not verify
    that referenced cluster artifacts are authentic or sufficient for BHS 100.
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

    if artifact.get("artifact_type") != "cnpg_postgres_data_plane_evidence":
        rejected.append("artifact_type must be cnpg_postgres_data_plane_evidence")
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-34 closure")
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

    _validate_numeric_readiness(sections, "cluster", rejected)
    _validate_numeric_readiness(sections, "pooler", rejected)
    migrations = sections.get("migrations", {})
    restore = sections.get("restore", {})
    if isinstance(migrations, Mapping):
        if migrations.get("migration_table") != "edc_schema_migrations":
            rejected.append(
                "sections.migrations.migration_table must be edc_schema_migrations"
            )
        table_count = _int_or_none(migrations.get("post_migration_table_count"))
        if table_count is not None and table_count < len(POSTGRES_DURABLE_TABLES):
            rejected.append(
                "sections.migrations.post_migration_table_count must be >= "
                f"{len(POSTGRES_DURABLE_TABLES)} durable tables"
            )
    if isinstance(restore, Mapping):
        started_at = restore.get("restore_started_at")
        completed_at = restore.get("restore_completed_at")
        if (
            isinstance(started_at, str)
            and isinstance(completed_at, str)
            and not _is_blank(started_at)
            and not _is_blank(completed_at)
            and not _restore_window_is_ordered(started_at, completed_at)
        ):
            rejected.append(
                "sections.restore.restore_completed_at must be at or after "
                "restore_started_at"
            )
    if isinstance(migrations, Mapping) and isinstance(restore, Mapping):
        migrated = migrations.get("schema_version")
        recovered = restore.get("recovered_schema_version")
        if migrated and recovered and migrated != recovered:
            rejected.append(
                "sections.restore.recovered_schema_version must match migrations.schema_version"
            )

    return {
        "phase": "PHASE-34",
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


def phase34_cnpg_postgres_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-34 contract and local source inspection."""

    contract = cnpg_postgres_evidence_contract()
    inspection = inspect_cnpg_postgres_sources(root=root)
    return {
        "phase": "PHASE-34",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase34_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_control_templates(texts: Mapping[str, str]) -> dict[str, bool]:
    combined = "\n".join(
        (
            texts["prod_required_template"],
            texts["keda_template"],
            texts["network_policy_template"],
        )
    )
    return _token_results(combined, CONTROL_TEMPLATE_TOKENS)


def _inspect_postgres_backend(text: str) -> dict[str, Any]:
    table_checks = {
        table: f"CREATE TABLE IF NOT EXISTS {table}" in text
        for table in POSTGRES_DURABLE_TABLES
    }
    return {
        "source_contract": _token_results(text, POSTGRES_BACKEND_TOKENS),
        "durable_tables": table_checks,
        "all_durable_tables_declared": all(table_checks.values()),
    }


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    cnpg_template: Mapping[str, bool],
    values_profiles: Mapping[str, Mapping[str, bool]],
    control_templates: Mapping[str, bool],
    postgres_backend: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(_false_checks("cnpg_template", cnpg_template))
    for profile, checks in values_profiles.items():
        blockers.extend(_false_checks(f"values_profiles.{profile}", checks))
    blockers.extend(_false_checks("control_templates", control_templates))
    blockers.extend(
        _false_checks("postgres_backend.source_contract", postgres_backend["source_contract"])
    )
    blockers.extend(
        _false_checks("postgres_backend.durable_tables", postgres_backend["durable_tables"])
    )
    if postgres_backend["all_durable_tables_declared"] is not True:
        blockers.append("postgres_backend.all_durable_tables_declared is false")
    return blockers


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [f"{prefix}.{name} did not pass source inspection" for name, ok in checks.items() if not ok]


def _validate_numeric_readiness(
    sections: Mapping[str, Any],
    section: str,
    rejected: list[str],
) -> None:
    payload = sections.get(section)
    if not isinstance(payload, Mapping):
        return
    instances = _int_or_none(payload.get("instances"))
    ready_instances = _int_or_none(payload.get("ready_instances"))
    if instances is None or instances < 1:
        rejected.append(f"sections.{section}.instances must be a positive integer")
    if ready_instances is None or ready_instances < 1:
        rejected.append(
            f"sections.{section}.ready_instances must be a positive integer"
        )
    if (
        instances is not None
        and ready_instances is not None
        and ready_instances < instances
    ):
        rejected.append(
            f"sections.{section}.ready_instances must be >= sections.{section}.instances"
        )


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _restore_window_is_ordered(started_at: str, completed_at: str) -> bool:
    """Return True when completion is at or after start.

    This is a local consistency check on the restore drill window. When either
    value is not an ISO-8601 timestamp this stays permissive (returns True) so
    the dedicated field-presence checks remain the source of truth for shape;
    only a clearly inverted, parseable window is rejected.
    """

    start = _parse_iso_timestamp(started_at)
    end = _parse_iso_timestamp(completed_at)
    if start is None or end is None:
        return True
    if (start.tzinfo is None) != (end.tzinfo is None):
        # Mixed naive/aware timestamps are not safely comparable; stay
        # permissive and let field-presence checks govern the shape.
        return True
    return end >= start


def _parse_iso_timestamp(value: str) -> datetime | None:
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = f"{text[:-1]}+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
