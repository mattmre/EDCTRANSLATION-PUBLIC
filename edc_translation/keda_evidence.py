"""PHASE-36 local KEDA autoscaling evidence helpers.

The helpers in this module inspect checked-in Helm source and values files.
They intentionally do not execute Helm, kubectl, KEDA, Kafka, or Postgres, and
they do not claim production/live autoscaling proof.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any


HELM_CHART_DIR = "helm/edc-translation"
KEDA_TEMPLATE_PATH = f"{HELM_CHART_DIR}/templates/keda-scaledobject.yaml"

KEDA_VALUE_PROFILES: dict[str, tuple[str, ...]] = {
    "default": ("values.yaml",),
    "staging": ("values.yaml", "values-staging.yaml"),
    "production": ("values.yaml", "values-production.yaml"),
    "kind_local": ("values.yaml", "values-kind-local.yaml"),
    "kind_overnight": ("values.yaml", "values-kind-overnight.yaml"),
}

TEMPLATE_TOKENS = {
    "enabled_guard": "{{- if .Values.keda.enabled }}",
    "api_version": "apiVersion: keda.sh/v1alpha1",
    "scaled_object_kind": "kind: ScaledObject",
    "scale_target_ref": "scaleTargetRef:",
    "scale_target_topology_name": (
        'ternary "segment-worker" "worker" .Values.dataPlane.segmentWorker.enabled'
    ),
    "polling_interval": "pollingInterval: {{ .Values.keda.pollingInterval }}",
    "cooldown_period": "cooldownPeriod: {{ .Values.keda.cooldownPeriod }}",
    "min_replica_count": "minReplicaCount: {{ .Values.keda.minReplicaCount }}",
    "max_replica_count": "maxReplicaCount: {{ .Values.keda.maxReplicaCount }}",
    "kafka_trigger": "- type: kafka",
    "kafka_bootstrap_required": (
        'required "keda.kafka.bootstrapServers is required when '
        'keda.enabled=true" .Values.keda.kafka.bootstrapServers'
    ),
    "kafka_topic": (
        "topic: {{ ternary .Values.dataPlane.segmentWorker.topic "
        ".Values.worker.kafka.topic .Values.dataPlane.segmentWorker.enabled | quote }}"
    ),
    "kafka_consumer_group": (
        "consumerGroup: {{ ternary .Values.dataPlane.segmentWorker.consumerGroup "
        ".Values.worker.kafka.consumerGroup .Values.dataPlane.segmentWorker.enabled | quote }}"
    ),
    "kafka_lag_threshold": (
        "lagThreshold: {{ .Values.keda.kafka.lagThreshold | quote }}"
    ),
    "postgres_enabled_guard": (
        "{{- if and .Values.keda.postgres.enabled "
        "(not .Values.dataPlane.segmentWorker.enabled) }}"
    ),
    "postgres_trigger": "- type: postgresql",
    "postgres_connection_from_env": "connectionFromEnv: EDC_TRANSLATION_POSTGRES_DSN",
    "postgres_query": "query: {{ .Values.keda.postgres.query | quote }}",
    "postgres_target_query_value": (
        "targetQueryValue: {{ .Values.keda.postgres.targetQueryValue | quote }}"
    ),
}

REQUIRED_VALUE_PATHS = {
    "enabled": "keda.enabled",
    "polling_interval": "keda.pollingInterval",
    "cooldown_period": "keda.cooldownPeriod",
    "min_replica_count": "keda.minReplicaCount",
    "max_replica_count": "keda.maxReplicaCount",
    "kafka_bootstrap_servers": "keda.kafka.bootstrapServers",
    "kafka_topic": "keda.kafka.topic",
    "kafka_consumer_group": "keda.kafka.consumerGroup",
    "kafka_lag_threshold": "keda.kafka.lagThreshold",
    "postgres_enabled": "keda.postgres.enabled",
    "postgres_connection_from_secret": "keda.postgres.connectionFromSecret",
    "postgres_connection_secret_key": "keda.postgres.connectionSecretKey",
    "postgres_query": "keda.postgres.query",
    "postgres_target_query_value": "keda.postgres.targetQueryValue",
}

REQUIRED_TYPED_PRODUCTION_EVIDENCE = {
    "applied_scaledobject": {
        "kind": "KedaAppliedScaledObjectEvidence",
        "required_fields": [
            "cluster_context",
            "namespace",
            "scaled_object_name",
            "scale_target_ref",
            "trigger_types",
            "observed_generation",
            "ready_condition",
            "artifact_sha256",
            "reviewer",
        ],
    },
    "lag_metric": {
        "kind": "KedaLagMetricEvidence",
        "required_fields": [
            "metric_source",
            "topic",
            "consumer_group",
            "lag_threshold",
            "lag_before_backlog",
            "lag_during_backlog",
            "lag_after_drain",
            "artifact_sha256",
            "reviewer",
        ],
    },
    "scale_out_event": {
        "kind": "KedaScaleOutEventEvidence",
        "required_fields": [
            "deployment_name",
            "replicas_before",
            "replicas_after",
            "event_reason",
            "trigger_lag",
            "artifact_sha256",
            "reviewer",
        ],
    },
    "scale_in_event": {
        "kind": "KedaScaleInEventEvidence",
        "required_fields": [
            "deployment_name",
            "replicas_before",
            "replicas_after",
            "cooldown_period_seconds",
            "lag_after_drain",
            "event_reason",
            "artifact_sha256",
            "reviewer",
        ],
    },
}

BHS_100_BLOCKERS = (
    "No applied KEDA ScaledObject artifact from an approved cluster is captured.",
    "No reviewed consumer lag metric artifact proves threshold crossing and drain.",
    "No reviewed worker scale-out event proves KEDA increased replicas from lag.",
    "No reviewed worker scale-in event proves KEDA reduced replicas after cooldown.",
    "No manual reviewed score artifact ties KEDA evidence to the current commit.",
    "Local Helm source inspection cannot claim production/live BHS 100.",
)


def keda_autoscaling_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-36 local KEDA evidence contract."""

    return {
        "phase": "PHASE-36",
        "scope": "local_helm_keda_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "template_path": KEDA_TEMPLATE_PATH,
        "value_profiles": {
            name: [f"{HELM_CHART_DIR}/{file_name}" for file_name in files]
            for name, files in KEDA_VALUE_PROFILES.items()
        },
        "template_requirements": dict(TEMPLATE_TOKENS),
        "values_requirements": dict(REQUIRED_VALUE_PATHS),
        "typed_production_evidence_requirements": _typed_evidence_requirements(),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_keda_autoscaling_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in KEDA Helm sources without invoking cluster tools."""

    root_path = Path(root)
    template_path = root_path / KEDA_TEMPLATE_PATH
    template_text = _read_text(template_path)
    template_checks = _token_results(template_text, TEMPLATE_TOKENS)
    values_profiles = _inspect_value_profiles(root_path)
    source_blockers = _source_blockers(
        template_exists=template_path.is_file(),
        template_checks=template_checks,
        values_profiles=values_profiles,
    )

    return {
        "phase": "PHASE-36",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "template": {
            "path": str(template_path),
            "exists": template_path.is_file(),
            "tokens": template_checks,
            "trigger_types": _trigger_types(template_checks),
            "scale_target_ref": {
                "declared": template_checks["scale_target_ref"],
                "targets_worker": template_checks["scale_target_topology_name"],
            },
            "replica_settings": {
                "polling_interval": template_checks["polling_interval"],
                "cooldown_period": template_checks["cooldown_period"],
                "min_replica_count": template_checks["min_replica_count"],
                "max_replica_count": template_checks["max_replica_count"],
            },
        },
        "values_profiles": values_profiles,
        "typed_production_evidence_requirements": _typed_evidence_requirements(),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase36_keda_evidence_summary(*, root: str | Path = ".") -> dict[str, Any]:
    """Combine the PHASE-36 contract and local source inspection."""

    inspection = inspect_keda_autoscaling_sources(root=root)
    return {
        "phase": "PHASE-36",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": keda_autoscaling_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase36_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local KEDA source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_value_profiles(root_path: Path) -> dict[str, Any]:
    base_values = _yaml_scalar_values(
        _read_text(root_path / HELM_CHART_DIR / "values.yaml")
    )
    profiles: dict[str, Any] = {}

    for profile_name, value_files in KEDA_VALUE_PROFILES.items():
        merged = dict(base_values)
        file_details = []
        for value_file in value_files:
            path = root_path / HELM_CHART_DIR / value_file
            text = _read_text(path)
            scalars = _yaml_scalar_values(text)
            merged.update(scalars)
            file_details.append(
                {
                    "path": str(path),
                    "exists": path.is_file(),
                    "keda_section_declared": "keda:" in text,
                }
            )

        selected_topic_path = (
            "dataPlane.segmentWorker.topic"
            if _truthy(merged.get("dataPlane.segmentWorker.enabled", ""))
            else "worker.kafka.topic"
        )
        selected_group_path = (
            "dataPlane.segmentWorker.consumerGroup"
            if _truthy(merged.get("dataPlane.segmentWorker.enabled", ""))
            else "worker.kafka.consumerGroup"
        )
        effective_paths = dict(REQUIRED_VALUE_PATHS)
        effective_paths["kafka_topic"] = selected_topic_path
        effective_paths["kafka_consumer_group"] = selected_group_path
        value_presence = {
            name: _has_required_value(merged, value_path)
            for name, value_path in effective_paths.items()
        }
        profiles[profile_name] = {
            "files": file_details,
            "files_exist": all(item["exists"] for item in file_details),
            "keda_section_declared": any(
                item["keda_section_declared"] for item in file_details
            ),
            "effective_values": {
                name: merged.get(value_path, "")
                for name, value_path in effective_paths.items()
            },
            "required_values_present": value_presence,
            "kafka_trigger_ready": all(
                value_presence[name]
                for name in (
                    "kafka_bootstrap_servers",
                    "kafka_topic",
                    "kafka_consumer_group",
                    "kafka_lag_threshold",
                )
            ),
            "postgres_trigger_configured": _truthy(
                merged.get(REQUIRED_VALUE_PATHS["postgres_enabled"], "")
            ),
            "postgres_metadata_ready": all(
                value_presence[name]
                for name in (
                    "postgres_connection_from_secret",
                    "postgres_connection_secret_key",
                    "postgres_query",
                    "postgres_target_query_value",
                )
            ),
            "replica_bounds_valid": _replica_bounds_valid(merged),
            "autoscaling_enabled": _truthy(
                merged.get(REQUIRED_VALUE_PATHS["enabled"], "")
            ),
        }

    return profiles


def _typed_evidence_requirements() -> dict[str, Any]:
    return {
        name: {
            "kind": requirement["kind"],
            "required_fields": list(requirement["required_fields"]),
            "source": "approved_cluster_runtime_artifact",
            "provided_by_local_helper": False,
        }
        for name, requirement in REQUIRED_TYPED_PRODUCTION_EVIDENCE.items()
    }


def _source_blockers(
    *,
    template_exists: bool,
    template_checks: dict[str, bool],
    values_profiles: dict[str, Any],
) -> list[str]:
    blockers: list[str] = []
    if not template_exists:
        blockers.append(f"Missing KEDA template: {KEDA_TEMPLATE_PATH}")
    blockers.extend(
        f"KEDA template missing required token: {name}"
        for name, present in template_checks.items()
        if not present
    )

    for profile_name in ("staging", "production", "kind_overnight"):
        profile = values_profiles.get(profile_name, {})
        if not profile.get("files_exist", False):
            blockers.append(f"KEDA values profile files missing: {profile_name}")
        if not profile.get("autoscaling_enabled", False):
            blockers.append(f"KEDA values profile is not enabled: {profile_name}")
        if not profile.get("kafka_trigger_ready", False):
            blockers.append(
                f"KEDA values profile lacks complete Kafka trigger: {profile_name}"
            )
        if not profile.get("replica_bounds_valid", False):
            blockers.append(
                f"KEDA values profile lacks valid min/max replicas: {profile_name}"
            )

    production = values_profiles.get("production", {})
    if not production.get("postgres_trigger_configured", False):
        blockers.append("Production KEDA profile does not enable PostgreSQL trigger")
    if not production.get("postgres_metadata_ready", False):
        blockers.append("Production KEDA profile lacks PostgreSQL trigger metadata")

    return blockers


def _trigger_types(template_checks: dict[str, bool]) -> list[str]:
    trigger_types = []
    if template_checks["kafka_trigger"]:
        trigger_types.append("kafka")
    if template_checks["postgres_trigger"]:
        trigger_types.append("postgresql")
    return trigger_types


def _replica_bounds_valid(values: dict[str, str]) -> bool:
    min_replicas = _to_int(values.get(REQUIRED_VALUE_PATHS["min_replica_count"]))
    max_replicas = _to_int(values.get(REQUIRED_VALUE_PATHS["max_replica_count"]))
    return min_replicas is not None and max_replicas is not None and min_replicas <= max_replicas


def _has_required_value(values: dict[str, str], path: str) -> bool:
    value = values.get(path)
    if value is None:
        return False
    if value == "":
        return path != "keda.kafka.bootstrapServers" or not _truthy(
            values.get("keda.enabled", "")
        )
    return True


def _yaml_scalar_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    stack: list[tuple[int, str]] = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_-]+):(?:\s*(.*))?$", line)
        if match is None:
            continue
        indent = len(match.group(1))
        key = match.group(2)
        raw_value = (match.group(3) or "").strip()

        while stack and stack[-1][0] >= indent:
            stack.pop()

        path = ".".join([item[1] for item in stack] + [key])
        if raw_value == "" or raw_value in {"|", ">"}:
            stack.append((indent, key))
            continue

        values[path] = _clean_yaml_scalar(raw_value)

    return values


def _clean_yaml_scalar(value: str) -> str:
    value = value.partition(" #")[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _truthy(value: str | None) -> bool:
    return str(value).casefold() == "true"


def _to_int(value: str | None) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _token_results(text: str, tokens: dict[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
