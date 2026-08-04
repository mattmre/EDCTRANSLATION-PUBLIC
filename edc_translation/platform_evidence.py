"""Dependency-free platform evidence contracts for local chart readiness."""

from __future__ import annotations

from typing import Any


PHASE18_STRIMZI_RESOURCE_KINDS: tuple[str, ...] = (
    "KafkaNodePool",
    "Kafka",
    "KafkaTopic",
)

PHASE18_REQUIRED_KAFKA_TOPICS: tuple[str, ...] = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)

PHASE18_KEDA_TRIGGER_TYPES: tuple[str, ...] = (
    "kafka",
    "postgresql",
)

PHASE18_KEDA_CONSUMER_GROUP = "edc-translation-workers"

PHASE18_KEDA_LAG_THRESHOLD_CONTRACT: dict[str, Any] = {
    "values_path": "keda.kafka.lagThreshold",
    "type": "stringified_integer",
    "unit": "Kafka messages of consumer-group lag",
    "default": "10",
    "staging": "5",
    "production": "20",
    "scale_topic": {
        "default": "translation-jobs",
        "staging": "translation-jobs",
        "production": "translation-segments",
    },
}

PHASE18_REQUIRED_PRODUCTION_EVIDENCE: tuple[str, ...] = (
    "Helm-rendered Strimzi KafkaNodePool, Kafka, and KafkaTopic manifests applied "
    "to an approved staging or production cluster.",
    "kubectl or operator status evidence showing the Strimzi Kafka cluster is Ready.",
    "Kafka topic creation evidence for translation-jobs, translation-segments, "
    "translation-results, and translation-dlq.",
    "Producer/consumer transcript showing translation work enters the configured "
    "KEDA scale topic and is consumed by edc-translation-workers.",
    "Consumer-group lag evidence for edc-translation-workers before, during, and "
    "after backlog drain.",
    "KEDA ScaledObject status or event evidence showing Kafka trigger activation "
    "and worker replica scale-out from observed lag.",
    "Failure-path evidence proving terminal failed translation messages route to "
    "the chart dead-letter topic.",
)


def phase18_strimzi_keda_chart_evidence() -> dict[str, Any]:
    """Return local static chart evidence for Strimzi/KEDA readiness.

    This function intentionally does not shell out to helm, kubectl, Kafka, or a
    live cluster. It exposes only what the checked-in chart contract can prove.
    """

    return {
        "phase": "PHASE-18",
        "evidence_scope": "local-static-chart-contract",
        "production_claim": False,
        "bhs_100_ready": False,
        "strimzi": {
            "enabled_values_path": "strimzi.enabled",
            "resource_kinds": list(PHASE18_STRIMZI_RESOURCE_KINDS),
            "topic_cr_kind": "KafkaTopic",
            "required_topics": list(PHASE18_REQUIRED_KAFKA_TOPICS),
            "topic_values_path": "strimzi.topics",
        },
        "keda": {
            "enabled_values_path": "keda.enabled",
            "scaled_object_kind": "ScaledObject",
            "trigger_types": list(PHASE18_KEDA_TRIGGER_TYPES),
            "consumer_group": PHASE18_KEDA_CONSUMER_GROUP,
            "consumer_group_values_path": "keda.kafka.consumerGroup",
            "lag_threshold_contract": dict(PHASE18_KEDA_LAG_THRESHOLD_CONTRACT),
        },
        "local_evidence_supported": [
            "Chart templates define Strimzi KafkaNodePool, Kafka, and KafkaTopic resources.",
            "Chart values define required Kafka topic names for local/staging/production overlays.",
            "KEDA template defines a Kafka trigger for consumer-group lag.",
            "KEDA template can optionally define a PostgreSQL trigger when enabled.",
        ],
        "remaining_blockers": [
            "No live topic creation output is supplied by this local helper.",
            "No live consumer-group lag or offset output is supplied by this local helper.",
            "No KEDA ScaledObject status, event, or replica scale evidence is supplied.",
            "No production retry-to-DLQ transcript proves terminal failed messages "
            "arrive at the chart and runtime translation-dlq topic.",
        ],
        "required_for_bhs_100": list(PHASE18_REQUIRED_PRODUCTION_EVIDENCE),
    }
