"""PHASE-35 Strimzi/Kafka fanout and DLQ evidence helpers.

This module performs dependency-free source inspection only. It does not run
Helm, kubectl, kafka CLI tools, or a live broker, and it does not claim
production or live proof.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from edc_translation.keda_evidence import _truthy, _yaml_scalar_values


HELM_CHART_DIR = "helm/edc-translation"

REQUIRED_SOURCE_FILES = {
    "strimzi_template": "helm/edc-translation/templates/strimzi.yaml",
    "keda_template": "helm/edc-translation/templates/keda-scaledobject.yaml",
    "worker_template": "helm/edc-translation/templates/worker-deployment.yaml",
    "data_plane_template": "helm/edc-translation/templates/data-plane-deployments.yaml",
    "default_values": "helm/edc-translation/values.yaml",
    "staging_values": "helm/edc-translation/values-staging.yaml",
    "production_values": "helm/edc-translation/values-production.yaml",
    "kind_overnight_values": "helm/edc-translation/values-kind-overnight.yaml",
    "kafka_backend": "edc_translation/kafka_backend.py",
    "worker_runtime": "edc_translation/worker.py",
    "data_plane_runtime": "edc_translation/data_plane_daemon.py",
}

REQUIRED_STRIMZI_KINDS = ("KafkaNodePool", "Kafka", "KafkaTopic")

REQUIRED_TOPICS = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)

REQUIRED_EVENT_ROUTES = {
    "translation.job.*": "translation-jobs",
    "translation.segment.requested": "translation-segments",
    "translation.result.*": "translation-results",
    "translation.dead_letter.*": "translation-dlq",
}

EXPECTED_CONSUMER_GROUP = "edc-translation-workers"
EXPECTED_SEGMENT_CONSUMER_GROUP = "edc-translation-segment-workers"

PROFILE_VALUES = {
    "default": "values.yaml",
    "staging": "values-staging.yaml",
    "production": "values-production.yaml",
    "kind_overnight": "values-kind-overnight.yaml",
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = (
    "approved Helm-rendered KafkaNodePool, Kafka, and KafkaTopic manifests "
    "applied to the target namespace",
    "Strimzi operator status proving the Kafka cluster is Ready with the "
    "expected bootstrap service",
    "kafka-topics describe/list artifact for translation-jobs, "
    "translation-segments, translation-results, and translation-dlq",
    "producer/consumer transcript showing translation fanout into "
    "translation-segments and result emission into translation-results",
    "consumer-group describe artifacts for edc-translation-workers and "
    "edc-translation-segment-workers with lag before backlog, during fanout, "
    "and after drain",
    "retry evidence showing a failed segment is retried to the configured "
    "limit before terminal handling",
    "DLQ consume artifact proving the terminal failed message lands in "
    "translation-dlq with job_id, tenant_id, source_topic, source_key, "
    "error, payload, and attempts",
    "worker pod log or metrics artifact binding the deployed worker to the "
    "Strimzi bootstrap service and the approved consumer group",
    "manual review artifact tying the live evidence, commit, namespace, "
    "commands, and reviewer independence together",
)

BHS_100_BLOCKERS = (
    "No live Strimzi Kafka cluster status or bootstrap service evidence is "
    "captured by this helper.",
    "No real Kafka topic describe/list artifact is captured for the required "
    "translation topics.",
    "No real job-worker and segment-worker consumer-group lag or offset evidence "
    "is captured.",
    "No real retry-to-DLQ transcript is captured for a failed translation "
    "segment.",
    "No real translation result consume artifact is captured from "
    "translation-results.",
    "No manual reviewed production evidence artifact tied to the current "
    "commit is captured.",
)


def strimzi_kafka_fanout_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-35 local evidence contract."""

    return {
        "phase": "PHASE-35",
        "scope": "local_strimzi_kafka_fanout_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "required_strimzi_kinds": list(REQUIRED_STRIMZI_KINDS),
        "required_topics": list(REQUIRED_TOPICS),
        "required_event_routes": dict(REQUIRED_EVENT_ROUTES),
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_segment_consumer_group": EXPECTED_SEGMENT_CONSUMER_GROUP,
        "runtime_expectations": {
            "fanout_topic": "translation-segments",
            "job_topic": "translation-jobs",
            "result_topic": "translation-results",
            "dlq_topic": "translation-dlq",
            "lag_metric": "consumer group lag for edc-translation-workers",
            "retry_signal": "attempt count increments before terminal DLQ publish",
            "result_signal": "successful worker ack emits translation.result.*",
            "dlq_signal": "terminal worker nack emits translation.dead_letter.*",
        },
        "typed_production_evidence_requirements": list(
            TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_strimzi_kafka_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in Strimzi/Kafka source files without invoking tools."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "strimzi_template": _inspect_strimzi_template(texts["strimzi_template"]),
        "keda_template": _inspect_keda_template(texts["keda_template"]),
        "worker_template": _inspect_worker_template(texts["worker_template"]),
        "data_plane_template": _inspect_data_plane_template(texts["data_plane_template"]),
        "kafka_backend": _inspect_kafka_backend(texts["kafka_backend"]),
        "worker_runtime": _inspect_worker_runtime(texts["worker_runtime"]),
        "data_plane_runtime": _inspect_data_plane_runtime(texts["data_plane_runtime"]),
        "values_profiles": _inspect_values_profiles(root_path),
    }
    source_blockers = _source_blockers(file_existence, inspections)
    runtime_alignment_blockers = _runtime_alignment_blockers(inspections)

    return {
        "phase": "PHASE-35",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "source_blockers": source_blockers,
        "runtime_alignment_blockers": runtime_alignment_blockers,
        "typed_production_evidence_requirements": list(
            TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase35_strimzi_kafka_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-35 contract and source inspection."""

    inspection = inspect_strimzi_kafka_sources(root=root)
    return {
        "phase": "PHASE-35",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": strimzi_kafka_fanout_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase35_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_strimzi_template(text: str) -> dict[str, bool]:
    kinds = set(re.findall(r"(?m)^kind:\s+([A-Za-z]+)\s*$", text))
    return {
        "guarded_by_strimzi_enabled": "{{- if .Values.strimzi.enabled }}" in text,
        "defines_kafka_node_pool": "KafkaNodePool" in kinds,
        "defines_kafka_cluster": "Kafka" in kinds,
        "defines_kafka_topic": "KafkaTopic" in kinds,
        "uses_kraft_node_pools": "strimzi.io/node-pools: enabled" in text
        and "strimzi.io/kraft: enabled" in text,
        "labels_node_pool_with_cluster": "strimzi.io/cluster:" in text,
        "uses_persistent_claim_storage": "type: persistent-claim" in text
        and "deleteClaim: false" in text,
        "declares_topic_and_user_operator": "topicOperator: {}" in text
        and "userOperator: {}" in text,
        "ranges_over_values_topics": (
            "{{- range $name, $topic := .Values.strimzi.topics }}" in text
        ),
        "maps_topic_partitions_and_replicas": (
            "partitions: {{ $topic.partitions }}" in text
            and "replicas: {{ $topic.replicas }}" in text
        ),
        "configures_min_insync_replicas": "min.insync.replicas:" in text
        and "transaction.state.log.min.isr:" in text,
    }


def _inspect_keda_template(text: str) -> dict[str, bool]:
    return {
        "guarded_by_keda_enabled": "{{- if .Values.keda.enabled }}" in text,
        "defines_scaled_object": "kind: ScaledObject" in text,
        "uses_kafka_trigger": "- type: kafka" in text,
        "uses_bootstrap_servers": "bootstrapServers:" in text
        and ".Values.keda.kafka.bootstrapServers" in text,
        "uses_topology_selected_scale_topic": (
            "topic: {{ ternary .Values.dataPlane.segmentWorker.topic "
            ".Values.worker.kafka.topic .Values.dataPlane.segmentWorker.enabled | quote }}"
            in text
        ),
        "uses_topology_selected_consumer_group": (
            "consumerGroup: {{ ternary .Values.dataPlane.segmentWorker.consumerGroup "
            ".Values.worker.kafka.consumerGroup .Values.dataPlane.segmentWorker.enabled | quote }}"
            in text
        ),
        "uses_lag_threshold": (
            "lagThreshold: {{ .Values.keda.kafka.lagThreshold | quote }}" in text
        ),
        "targets_worker_deployment": "-worker" in text and "scaleTargetRef:" in text,
    }


def _inspect_worker_template(text: str) -> dict[str, bool]:
    return {
        "guarded_by_worker_enabled": "{{- if .Values.worker.enabled }}" in text,
        "passes_queue_backend_arg": '"--queue-backend"' in text
        and ".Values.worker.queueBackend" in text,
        "sets_queue_backend_env": "EDC_TRANSLATION_QUEUE_BACKEND" in text
        and ".Values.worker.queueBackend" in text,
        "sets_worker_id_from_pod_name": "EDC_TRANSLATION_WORKER_ID" in text
        and "metadata.name" in text,
        "declares_model_profile": '"--model-profile"' in text
        and ".Values.gpuProfile.selected" in text,
        "injects_kafka_bootstrap_env": "KAFKA_BOOTSTRAP_SERVERS" in text
        or "REDPANDA_BOOTSTRAP" in text,
        "injects_static_kafka_consumer_group_env": "KAFKA_CONSUMER_GROUP" in text
        or EXPECTED_CONSUMER_GROUP in text,
        "injects_kafka_consume_topics_env": "KAFKA_CONSUME_TOPICS" in text
        and ".Values.worker.kafka.topic" in text,
    }


def _inspect_kafka_backend(text: str) -> dict[str, bool]:
    return {
        "declares_contract_version": (
            'KAFKA_CONTRACT_VERSION = "translation-kafka-v1"' in text
        ),
        "declares_required_topics": all(topic in text for topic in REQUIRED_TOPICS),
        "declares_default_consumer_group": (
            f'KAFKA_DEFAULT_GROUP_ID = "{EXPECTED_CONSUMER_GROUP}"' in text
        ),
        "routes_required_event_types": all(
            event_route in text and topic in text
            for event_route, topic in REQUIRED_EVENT_ROUTES.items()
        ),
        "has_segment_message_contract": "class TranslationSegmentMessage" in text
        and "translation.segment.requested" in text,
        "has_result_message_contract": "class TranslationResultMessage" in text
        and "translation.result." in text,
        "has_dead_letter_contract": "class TranslationDeadLetterMessage" in text
        and "translation.dead_letter.recorded" in text,
        "nack_publishes_result_and_dlq": "def nack(" in text
        and "TranslationDeadLetterMessage.from_result" in text
        and "self._publish_with_idempotency(rmsg.to_envelope())" in text
        and "self._transport.commit(record)" in text,
        "factory_accepts_group_id": "def make_kafka_work_queue(" in text
        and "group_id: str = KAFKA_DEFAULT_GROUP_ID" in text,
        "readiness_lists_live_broker_blockers": "KAFKA_REQUIRED_BROKER_EVIDENCE"
        in text
        and "KAFKA_REQUIRED_STRIMZI_EVIDENCE" in text,
    }


def _inspect_worker_runtime(text: str) -> dict[str, bool]:
    return {
        "supports_kafka_backend": 'elif backend == "kafka":' in text,
        "reads_kafka_bootstrap_env": "KAFKA_BOOTSTRAP_SERVERS" in text,
        "falls_back_to_redpanda_env": "REDPANDA_BOOTSTRAP_SERVERS" in text
        and "REDPANDA_BOOTSTRAP" in text,
        "reads_kafka_consumer_group_env": "KAFKA_CONSUMER_GROUP" in text
        and "EDC_TRANSLATION_KAFKA_CONSUMER_GROUP" in text,
        "reads_kafka_consume_topics_env": "KAFKA_CONSUME_TOPICS" in text
        and "EDC_TRANSLATION_KAFKA_CONSUME_TOPICS" in text,
        "creates_kafka_work_queue": "make_kafka_work_queue(" in text,
        "uses_static_consumer_group": (
            f'DEFAULT_KAFKA_CONSUMER_GROUP = "{EXPECTED_CONSUMER_GROUP}"' in text
            and "group_id=consumer_group" in text
        ),
        "does_not_use_worker_specific_consumer_group": (
            "edc-translation-workers-{runtime_settings.worker_id}" not in text
        ),
        "passes_configured_consume_topics": "consume_topics=consume_topics" in text,
    }


def _inspect_data_plane_template(text: str) -> dict[str, bool]:
    return {
        "declares_segment_worker": '"segment-worker" .Values.dataPlane.segmentWorker' in text,
        "injects_segment_topic": "EDC_TRANSLATION_SEGMENT_TOPIC" in text
        and ".Values.dataPlane.segmentWorker.topic" in text,
        "injects_segment_group": "EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP" in text
        and ".Values.dataPlane.segmentWorker.consumerGroup" in text,
    }


def _inspect_data_plane_runtime(text: str) -> dict[str, bool]:
    return {
        "supports_segment_role": '"segment-worker"' in text,
        "reads_segment_topic": "EDC_TRANSLATION_SEGMENT_TOPIC" in text,
        "reads_segment_group": "EDC_TRANSLATION_SEGMENT_CONSUMER_GROUP" in text,
        "passes_segment_group": "group_id=segment_group" in text,
        "consumes_segment_topic": "consume_topics=[segment_topic]" in text,
    }


def _inspect_values_profiles(root_path: Path) -> dict[str, Any]:
    profiles: dict[str, Any] = {}
    base_text = _read_text(root_path / HELM_CHART_DIR / "values.yaml")
    base_values = _yaml_scalar_values(base_text)
    for profile_name, values_name in PROFILE_VALUES.items():
        path = root_path / HELM_CHART_DIR / values_name
        text = _read_text(path)
        topics = _extract_strimzi_topics(text)
        merged = dict(base_values)
        merged.update(_yaml_scalar_values(text))
        segment_enabled = _truthy(merged.get("dataPlane.segmentWorker.enabled"))
        expected_topic = "translation-segments" if segment_enabled else "translation-jobs"
        expected_group = (
            EXPECTED_SEGMENT_CONSUMER_GROUP
            if segment_enabled
            else EXPECTED_CONSUMER_GROUP
        )
        keda = {
            "bootstrapServers": merged.get("keda.kafka.bootstrapServers", ""),
            "topic": merged.get(
                "dataPlane.segmentWorker.topic" if segment_enabled else "worker.kafka.topic", ""
            ),
            "consumerGroup": merged.get(
                "dataPlane.segmentWorker.consumerGroup" if segment_enabled else "worker.kafka.consumerGroup", ""
            ),
            "lagThreshold": merged.get("keda.kafka.lagThreshold", ""),
        }
        if not path.is_file():
            keda = {}
        profiles[profile_name] = {
            "path": str(path),
            "exists": path.is_file(),
            "strimzi_enabled": _truthy(merged.get("strimzi.enabled")),
            "keda_enabled": _truthy(merged.get("keda.enabled")),
            "worker_enabled": _truthy(merged.get("worker.enabled")),
            "worker_queue_backend": merged.get("worker.queueBackend", ""),
            "cluster_name": merged.get("strimzi.clusterName", ""),
            "topics": topics,
            "has_required_topics": all(topic in topics for topic in REQUIRED_TOPICS),
            "topic_partitions_positive": all(
                topic.get("partitions", 0) > 0 for topic in topics.values()
            ),
            "topic_replicas_positive": all(
                topic.get("replicas", 0) > 0 for topic in topics.values()
            ),
            "keda": keda,
            "topology": "segment-worker" if segment_enabled else "job-worker",
            "expected_keda_topic": expected_topic,
            "expected_keda_consumer_group": expected_group,
            "keda_matches_expected_group": keda.get("consumerGroup")
            == expected_group,
            "keda_topic_is_contract_topic": keda.get("topic") == expected_topic,
            "keda_lag_threshold_is_positive_integer": _is_positive_int(
                keda.get("lagThreshold")
            ),
            "bootstrap_points_to_strimzi": "kafka-bootstrap" in (
                keda.get("bootstrapServers") or ""
            ),
        }
    return profiles


def _source_blockers(
    file_existence: dict[str, bool],
    inspections: dict[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]

    for section in (
        "strimzi_template",
        "keda_template",
        "worker_template",
        "data_plane_template",
        "kafka_backend",
        "worker_runtime",
        "data_plane_runtime",
    ):
        for check_name, passed in inspections[section].items():
            if not passed:
                blockers.append(f"{section}.{check_name} did not pass source inspection")

    for profile, details in inspections["values_profiles"].items():
        if not details["exists"]:
            blockers.append(f"values_profiles.{profile}.exists did not pass")
            continue
        for check_name in (
            "has_required_topics",
            "topic_partitions_positive",
            "topic_replicas_positive",
            "keda_matches_expected_group",
            "keda_topic_is_contract_topic",
            "keda_lag_threshold_is_positive_integer",
        ):
            if not details[check_name]:
                blockers.append(
                    f"values_profiles.{profile}.{check_name} did not pass"
                )
        if profile in {"staging", "production", "kind_overnight"}:
            for check_name in (
                "strimzi_enabled",
                "keda_enabled",
                "worker_enabled",
                "bootstrap_points_to_strimzi",
            ):
                if not details[check_name]:
                    blockers.append(
                        f"values_profiles.{profile}.{check_name} did not pass"
                    )
            if details["worker_queue_backend"] != "kafka" and profile in {
                "staging",
                "production",
            }:
                blockers.append(
                    f"values_profiles.{profile}.worker_queue_backend is not kafka"
                )
    return blockers


def _runtime_alignment_blockers(inspections: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    if not inspections["worker_template"]["injects_kafka_bootstrap_env"]:
        blockers.append(
            "worker deployment does not inject KAFKA_BOOTSTRAP_SERVERS from "
            "the Strimzi/KEDA bootstrap value"
        )
    if not inspections["worker_runtime"]["uses_static_consumer_group"]:
        blockers.append(
            "worker runtime does not use the chart/KEDA static "
            "edc-translation-workers consumer group"
        )
    if not inspections["worker_runtime"]["does_not_use_worker_specific_consumer_group"]:
        blockers.append(
            "worker runtime derives a per-pod consumer group, so KEDA lag for "
            "edc-translation-workers may not represent deployed workers"
        )
    if not inspections["worker_template"]["injects_kafka_consume_topics_env"]:
        blockers.append(
            "worker deployment does not inject KAFKA_CONSUME_TOPICS from the "
            "KEDA scale topic"
        )
    if not inspections["worker_runtime"]["passes_configured_consume_topics"]:
        blockers.append(
            "worker runtime does not pass the configured Kafka consume topics "
            "into the Kafka work queue"
        )
    return blockers


def _extract_strimzi_topics(text: str) -> dict[str, dict[str, int]]:
    topics_body = _extract_nested_mapping_body(text, "strimzi", "topics")
    topics: dict[str, dict[str, int]] = {}
    current_topic: str | None = None
    for line in topics_body.splitlines():
        topic_match = re.match(r"^    ([A-Za-z0-9-]+):\s*$", line)
        if topic_match:
            current_topic = topic_match.group(1)
            topics[current_topic] = {}
            continue
        field_match = re.match(r"^      (partitions|replicas):\s*([0-9]+)\s*$", line)
        if current_topic and field_match:
            topics[current_topic][field_match.group(1)] = int(field_match.group(2))
    return topics


def _extract_keda_settings(text: str) -> dict[str, str]:
    kafka_body = _extract_nested_mapping_body(text, "keda", "kafka")
    settings: dict[str, str] = {}
    for key in ("bootstrapServers", "topic", "consumerGroup", "lagThreshold"):
        value = _extract_scalar_from_body(kafka_body, key, indent=4)
        if value is not None:
            settings[key] = value
    return settings


def _extract_bool(text: str, section: str, key: str) -> bool:
    scalar = _extract_nested_scalar(text, section, key)
    return scalar.casefold() == "true"


def _extract_nested_scalar(text: str, section: str, key: str) -> str:
    section_body = _extract_top_level_section_body(text, section)
    value = _extract_scalar_from_body(section_body, key, indent=2)
    return value or ""


def _extract_nested_mapping_body(text: str, section: str, child: str) -> str:
    section_body = _extract_top_level_section_body(text, section)
    match = re.search(
        rf"(?ms)^  {re.escape(child)}:\s*\n(?P<body>.*?)(?:^  \S|^\S|\Z)",
        section_body,
    )
    if not match:
        return ""
    return match.group("body")


def _extract_top_level_section_body(text: str, section: str) -> str:
    match = re.search(
        rf"(?ms)^{re.escape(section)}:\s*\n(?P<body>.*?)(?:^\S|\Z)",
        text,
    )
    if not match:
        return ""
    return match.group("body")


def _extract_scalar_from_body(body: str, key: str, *, indent: int) -> str | None:
    pattern = rf"(?m)^ {{{indent}}}{re.escape(key)}:\s*(?P<value>[^\n#]+)"
    match = re.search(pattern, body)
    if not match:
        return None
    return _clean_scalar(match.group("value"))


def _clean_scalar(value: str) -> str:
    cleaned = value.strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        return cleaned[1:-1]
    return cleaned


def _is_positive_int(value: str | None) -> bool:
    if value is None:
        return False
    try:
        return int(value) > 0
    except ValueError:
        return False


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
