"""PHASE-18 Strimzi/KEDA runtime closure acceptance packet validation.

This module validates a local-only, fail-closed packet shape for PHASE-18
Strimzi/KEDA runtime closure evidence. It tightens the existing local packet
lanes by requiring cross-binding between Strimzi topics, KEDA trigger metadata,
consumer lag, scale activity, DLQ routing, cluster identity, command digests,
redaction scans, PR/check refs, aggregate/ledger refs, and independent review.

The validator never contacts Kubernetes, Kafka, KEDA, GitHub, aggregate ledgers,
or reviewers. A valid supplied packet is only ready for external review; it does
not authenticate evidence, does not prove production completion, does not move
official BHS, and never makes ``claimable_100`` true.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-18"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 80
TEMPLATE_ARTIFACT_TYPE = (
    "phase18_strimzi_keda_runtime_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase18_strimzi_keda_runtime_closure_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase18.strimzi_keda_runtime_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase18.strimzi_keda_runtime_closure_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_runtime_closure_acceptance_shape_only"

EXPECTED_CONSUMER_GROUP = "edc-translation-workers"
EXPECTED_SCALE_TOPIC = "translation-segments"
EXPECTED_DLQ_TOPIC = "translation-dlq"
EXPECTED_STRIMZI_ENV_VAR = "TRANSLATION_STRIMZI_KAFKA_EVIDENCE"
EXPECTED_KEDA_ENV_VAR = "TRANSLATION_KEDA_EVIDENCE"
REQUIRED_TOPICS = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)
REQUIRED_EVIDENCE_FAMILIES = (
    "production_runtime_identity",
    "strimzi_topic_runtime",
    "kafka_lag_runtime",
    "keda_scaledobject_runtime",
    "scale_cycle_runtime",
    "dlq_runtime_binding",
    "runtime_correlation",
    "production_closure_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
    "independent_review_refs",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "cluster_identity",
        "strimzi_topic_status",
        "kafka_consumer_lag",
        "keda_scaledobject_status",
        "keda_scale_out",
        "keda_scale_in",
        "dlq_binding",
        "runtime_correlation",
        "production_closure_refs",
        "current_commit_range",
        "aggregate_ledger_binding",
        "pr_checks",
        "redaction_scan",
        "independent_review",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "production_runtime_identity",
    "strimzi_topic_runtime",
    "kafka_lag_runtime",
    "keda_scaledobject_runtime",
    "scale_cycle_runtime",
    "dlq_runtime_binding",
    "runtime_correlation",
    "production_closure_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
    "independent_review_refs",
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
REQUIRED_IDENTITY_FIELDS = (
    "environment_kind",
    "cluster_context_ref",
    "cluster_context_sha256",
    "cluster_uid",
    "cluster_uid_ref",
    "cluster_uid_sha256",
    "namespace",
    "namespace_ref",
    "namespace_sha256",
    "strimzi_operator_ref",
    "strimzi_operator_sha256",
    "keda_operator_ref",
    "keda_operator_sha256",
    "approved_cluster",
    "no_cross_environment_refs",
)
REQUIRED_STRIMZI_TOPIC_FIELDS = (
    "kafka_cluster_name",
    "kafka_cluster_uid",
    "kafka_status_ref",
    "kafka_status_sha256",
    "kafkatopic_status_ref",
    "kafkatopic_status_sha256",
    "topic_creation_transcript_ref",
    "topic_creation_transcript_sha256",
    "topic_list_ref",
    "topic_list_sha256",
    "required_topics",
    "observed_topics",
    "scale_topic",
    "dlq_topic",
    "topic_uids_ref",
    "topic_uids_sha256",
)
REQUIRED_LAG_FIELDS = (
    "consumer_group",
    "scale_topic",
    "lag_threshold",
    "lag_before",
    "lag_during",
    "lag_after",
    "lag_before_ref",
    "lag_before_sha256",
    "lag_during_ref",
    "lag_during_sha256",
    "lag_after_ref",
    "lag_after_sha256",
    "lag_summary_ref",
    "lag_summary_sha256",
    "threshold_crossed",
    "lag_drained",
)
REQUIRED_KEDA_FIELDS = (
    "scaledobject_name",
    "scaledobject_namespace",
    "trigger_type",
    "trigger_topic",
    "trigger_consumer_group",
    "lag_threshold",
    "min_replicas",
    "max_replicas",
    "scale_target_kind",
    "scale_target_name",
    "scaledobject_status_ref",
    "scaledobject_status_sha256",
    "scaledobject_events_ref",
    "scaledobject_events_sha256",
    "scaler_metrics_ref",
    "scaler_metrics_sha256",
    "keda_operator_version_ref",
    "keda_operator_version_sha256",
    "fallback_or_paused",
)
REQUIRED_SCALE_FIELDS = (
    "scale_target_name",
    "min_replicas",
    "max_replicas",
    "replicas_before",
    "replicas_during",
    "replicas_after",
    "scale_out_observed",
    "scale_in_observed",
    "scale_out_ref",
    "scale_out_sha256",
    "scale_in_ref",
    "scale_in_sha256",
    "replica_history_ref",
    "replica_history_sha256",
    "deployment_status_ref",
    "deployment_status_sha256",
)
REQUIRED_DLQ_FIELDS = (
    "dlq_topic",
    "dlq_topic_ref",
    "dlq_topic_sha256",
    "dlq_binding_ref",
    "dlq_binding_sha256",
    "dlq_consume_ref",
    "dlq_consume_sha256",
    "dead_letter_event_ref",
    "dead_letter_event_sha256",
    "terminal_message_observed",
    "dlq_record_count",
    "dlq_binding_verified",
)
REQUIRED_CORRELATION_FIELDS = (
    "cluster_uid",
    "kafka_cluster_uid",
    "namespace",
    "strimzi_scale_topic",
    "keda_trigger_topic",
    "keda_trigger_consumer_group",
    "worker_deployment",
    "dlq_topic",
    "correlation_matrix_ref",
    "correlation_matrix_sha256",
    "correlation_review_ref",
    "correlation_review_sha256",
    "bindings_match_current_cluster",
    "trigger_matches_strimzi_topic",
    "worker_consumes_scale_topic",
    "dlq_binding_matches_runtime",
    "no_cross_environment_refs",
)
REQUIRED_CLOSURE_FIELDS = (
    "strimzi_evidence_class",
    "strimzi_env_var",
    "strimzi_artifact_ref",
    "strimzi_artifact_sha256",
    "strimzi_review_ref",
    "strimzi_review_sha256",
    "keda_evidence_class",
    "keda_env_var",
    "keda_artifact_ref",
    "keda_artifact_sha256",
    "keda_review_ref",
    "keda_review_sha256",
    "strict_bhs_run_ref",
    "strict_bhs_run_sha256",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase_scorecard_ref",
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "closure_review_status",
    "production_completion_claimed",
    "closure_decision_claims_official_bhs",
    "closure_decision_claims_claimable_100",
)
REQUIRED_COMMAND_SECTION_FIELDS = (
    "items",
    "coverage_manifest_ref",
    "coverage_manifest_sha256",
    "all_required_commands_present",
)
REQUIRED_COMMAND_ITEM_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "transcript_ref",
    "transcript_sha256",
    "digest_algorithm",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
)
REQUIRED_REDACTION_FIELDS = (
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "scanned_refs",
    "scan_result",
    "no_credentials_or_secret_values",
    "scanner_version",
    "review_ref",
    "review_sha256",
)
REQUIRED_REVIEW_FIELDS = (
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "review_artifact_ref",
    "review_artifact_sha256",
    "review_transcript_ref",
    "review_transcript_sha256",
    "disproof_attempt_ref",
    "disproof_attempt_sha256",
    "acceptance_status",
    "reviewed_at",
    "independent",
    "no_self_review",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase18_bhs_100_claimed",
    "production_completion_claimed",
    "helper_authenticates_reviewed_runtime_evidence",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "real_reviewed_runtime_closure_complete",
    "official_score_authority_attached",
)

APPROVED_ENVIRONMENTS = {
    "approved_staging_strimzi_keda",
    "approved_production_strimzi_keda",
}
NONCLAIMING_REVIEW_STATUSES = {
    "external_review_pending",
    "reviewed_local_shape_only",
    "refs_supplied_for_external_review",
    "pending_external_validation",
}
TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
PACKET_STATUSES = NONCLAIMING_REVIEW_STATUSES | {
    "runtime_closure_refs_supplied",
    "shape_only_local_packet",
}
REDACTION_CLEAN_RESULTS = {"clean", "passed_no_secrets", "no_secrets_detected"}
CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "claimable_100",
    "complete",
    "current",
    "healthy",
    "ok",
    "pass",
    "passed",
    "production_complete",
    "production_validated",
    "ready",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "score100",
    "score_100",
    "validated",
}
FORBIDDEN_SECRET_FIELD_NAMES = {
    "access_token",
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "bearer_token",
    "client_secret",
    "cookie",
    "credential",
    "credentials",
    "password",
    "passwd",
    "private_key",
    "raw_secret",
    "refresh_token",
    "secret",
    "secret_material",
    "secret_value",
    "session_key",
    "token",
}
ALLOWED_SECRET_GUARD_KEYS = {
    "no_credentials_or_secret_values",
    "redaction_scan_ref",
    "redaction_scan_refs",
    "redaction_scan_sha256",
}
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "apikey=",
    "client_secret=",
    "secret=",
    "token=",
    "-----begin private key-----",
)
DISALLOWED_REF_MARKERS = (
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "::1",
    "local://",
    "mock://",
    "dev/",
    "/dev/",
    "kind-dev",
    "minikube",
    "test-only",
)
CLAIM_LANGUAGE_MARKERS = (
    "bhs 100",
    "bhs100",
    "claimable_100=true",
    "claimable 100",
    "official_bhs_score=100",
    "production complete",
    "score100",
)

BHS_100_BLOCKERS = (
    "PHASE-18 runtime closure acceptance validation is local shape-only.",
    "Real reviewed Strimzi Kafka/KafkaTopic status, topic creation, topic UID, "
    "and live topic list artifacts must be captured from an approved cluster.",
    "Real reviewed KEDA ScaledObject status/events, scaler metric, lag "
    "threshold, scale-out, drain, and scale-in artifacts must be captured and "
    "bound to the same cluster, namespace, worker deployment, topic, and "
    "consumer group.",
    "Real reviewed DLQ topic and runtime dead-letter routing artifacts must "
    "prove terminal failed messages reach translation-dlq through the deployed "
    "runtime path.",
    "Command transcripts, SHA-256 digests, redaction scan results, aggregate/"
    "ledger refs, PR/check refs, and independent reviewer artifacts still "
    "require external authentication.",
    "This helper rejects templates, placeholders, local/mock/dev refs, invalid "
    "digests, stale commit ranges, fake readiness/pass/score overclaim "
    "language, and secret-like metadata.",
    "Official BHS remains 0 and claimable_100 remains false in this helper.",
)


@dataclass(frozen=True)
class Phase18StrimziKedaRuntimeClosureAcceptancePacketResult:
    """Structured result for PHASE-18 runtime closure packet validation."""

    phase_id: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_runtime_closure_refs_complete: bool
    validated_evidence_families: list[str]
    reviewed_commit_sha: str
    reviewed_commit_range: str
    environment_kind: str
    cluster_uid: str
    namespace: str
    kafka_cluster_name: str
    scale_topic: str
    keda_scaledobject_ref: str
    scale_out_ref: str
    scale_in_ref: str
    dlq_binding_ref: str
    strict_bhs_run_ref: str
    pr_ref: str
    reviewer_id: str
    command_transcript_names: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    production_completion_claimed: bool
    remaining_blockers_for_bhs_100: list[str]


def phase18_strimzi_keda_runtime_closure_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-18 runtime closure acceptance packet contract."""

    return {
        "phase_id": PHASE_ID,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_scale_topic": EXPECTED_SCALE_TOPIC,
        "expected_dlq_topic": EXPECTED_DLQ_TOPIC,
        "expected_strimzi_env_var": EXPECTED_STRIMZI_ENV_VAR,
        "expected_keda_env_var": EXPECTED_KEDA_ENV_VAR,
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "requires_strimzi_keda_cross_binding": True,
        "requires_lag_threshold_and_drain_proof_refs": True,
        "requires_scale_out_scale_in_runtime_refs": True,
        "requires_dlq_runtime_binding_refs": True,
        "requires_redaction_scan_refs": True,
        "requires_independent_reviewer_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_and_local_mock_refs": True,
        "rejects_invalid_digests": True,
        "rejects_score_100_overclaims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase18_strimzi_keda_runtime_closure_acceptance_packet_template() -> dict[str, Any]:
    """Return a non-evidence PHASE-18 runtime closure packet template."""

    return json.loads(
        json.dumps(
            {
                "artifact_type": TEMPLATE_ARTIFACT_TYPE,
                "schema_version": TEMPLATE_SCHEMA_VERSION,
                "phase_id": PHASE_ID,
                "template_only": True,
                "evidence_status": TEMPLATE_EVIDENCE_STATUS,
                "template_notice": (
                    "This checked-in template is not evidence. Populate a "
                    "supplied packet with reviewed Strimzi/KEDA runtime closure "
                    "refs before external review."
                ),
                "brutal_honesty_kit": {
                    "name": BRUTAL_HONESTY_KIT_NAME,
                    "version": BRUTAL_HONESTY_KIT_VERSION,
                },
                "review_subject": {
                    "repository": "<repository-url-or-path>",
                    "branch": "<branch-name>",
                    "current_commit_sha": "<current-40-character-head-sha>",
                    "reviewed_commit_range": "<base-sha>..<head-sha>",
                    "generated_at": "<iso-8601-timestamp>",
                    "acceptance_scope": (
                        "PHASE-18 Strimzi/KEDA runtime closure acceptance"
                    ),
                },
                "production_runtime_identity": {
                    "environment_kind": (
                        "<approved_staging_strimzi_keda-or-"
                        "approved_production_strimzi_keda>"
                    ),
                    "cluster_context_ref": "<path-to-cluster-context-artifact>",
                    "cluster_context_sha256": "<sha256-of-cluster-context-artifact>",
                    "cluster_uid": "<cluster-uid>",
                    "cluster_uid_ref": "<path-to-cluster-uid-artifact>",
                    "cluster_uid_sha256": "<sha256-of-cluster-uid-artifact>",
                    "namespace": "<runtime-namespace>",
                    "namespace_ref": "<path-to-namespace-artifact>",
                    "namespace_sha256": "<sha256-of-namespace-artifact>",
                    "strimzi_operator_ref": "<path-to-strimzi-operator-artifact>",
                    "strimzi_operator_sha256": (
                        "<sha256-of-strimzi-operator-artifact>"
                    ),
                    "keda_operator_ref": "<path-to-keda-operator-artifact>",
                    "keda_operator_sha256": "<sha256-of-keda-operator-artifact>",
                    "approved_cluster": True,
                    "no_cross_environment_refs": True,
                },
                "strimzi_topic_runtime": {
                    "kafka_cluster_name": "<strimzi-kafka-cluster-name>",
                    "kafka_cluster_uid": "<strimzi-kafka-cluster-uid>",
                    "kafka_status_ref": "<path-to-kafka-status-artifact>",
                    "kafka_status_sha256": "<sha256-of-kafka-status-artifact>",
                    "kafkatopic_status_ref": "<path-to-kafkatopic-status-artifact>",
                    "kafkatopic_status_sha256": (
                        "<sha256-of-kafkatopic-status-artifact>"
                    ),
                    "topic_creation_transcript_ref": (
                        "<path-to-topic-creation-transcript>"
                    ),
                    "topic_creation_transcript_sha256": (
                        "<sha256-of-topic-creation-transcript>"
                    ),
                    "topic_list_ref": "<path-to-live-topic-list-artifact>",
                    "topic_list_sha256": "<sha256-of-live-topic-list-artifact>",
                    "required_topics": list(REQUIRED_TOPICS),
                    "observed_topics": list(REQUIRED_TOPICS),
                    "scale_topic": EXPECTED_SCALE_TOPIC,
                    "dlq_topic": EXPECTED_DLQ_TOPIC,
                    "topic_uids_ref": "<path-to-topic-uid-artifact>",
                    "topic_uids_sha256": "<sha256-of-topic-uid-artifact>",
                },
                "kafka_lag_runtime": {
                    "consumer_group": EXPECTED_CONSUMER_GROUP,
                    "scale_topic": EXPECTED_SCALE_TOPIC,
                    "lag_threshold": 1,
                    "lag_before": 0,
                    "lag_during": 1,
                    "lag_after": 0,
                    "lag_before_ref": "<path-to-lag-before-artifact>",
                    "lag_before_sha256": "<sha256-of-lag-before-artifact>",
                    "lag_during_ref": "<path-to-lag-during-artifact>",
                    "lag_during_sha256": "<sha256-of-lag-during-artifact>",
                    "lag_after_ref": "<path-to-lag-after-artifact>",
                    "lag_after_sha256": "<sha256-of-lag-after-artifact>",
                    "lag_summary_ref": "<path-to-lag-summary-artifact>",
                    "lag_summary_sha256": "<sha256-of-lag-summary-artifact>",
                    "threshold_crossed": True,
                    "lag_drained": True,
                },
                "keda_scaledobject_runtime": {
                    "scaledobject_name": "<keda-scaledobject-name>",
                    "scaledobject_namespace": "<runtime-namespace>",
                    "trigger_type": "kafka",
                    "trigger_topic": EXPECTED_SCALE_TOPIC,
                    "trigger_consumer_group": EXPECTED_CONSUMER_GROUP,
                    "lag_threshold": 1,
                    "min_replicas": 1,
                    "max_replicas": 3,
                    "scale_target_kind": "Deployment",
                    "scale_target_name": "<worker-deployment-name>",
                    "scaledobject_status_ref": "<path-to-scaledobject-status>",
                    "scaledobject_status_sha256": "<sha256-of-scaledobject-status>",
                    "scaledobject_events_ref": "<path-to-scaledobject-events>",
                    "scaledobject_events_sha256": "<sha256-of-scaledobject-events>",
                    "scaler_metrics_ref": "<path-to-scaler-metrics>",
                    "scaler_metrics_sha256": "<sha256-of-scaler-metrics>",
                    "keda_operator_version_ref": "<path-to-keda-operator-version>",
                    "keda_operator_version_sha256": (
                        "<sha256-of-keda-operator-version>"
                    ),
                    "fallback_or_paused": False,
                },
                "scale_cycle_runtime": {
                    "scale_target_name": "<worker-deployment-name>",
                    "min_replicas": 1,
                    "max_replicas": 3,
                    "replicas_before": 1,
                    "replicas_during": 3,
                    "replicas_after": 1,
                    "scale_out_observed": True,
                    "scale_in_observed": True,
                    "scale_out_ref": "<path-to-scale-out-artifact>",
                    "scale_out_sha256": "<sha256-of-scale-out-artifact>",
                    "scale_in_ref": "<path-to-scale-in-artifact>",
                    "scale_in_sha256": "<sha256-of-scale-in-artifact>",
                    "replica_history_ref": "<path-to-replica-history>",
                    "replica_history_sha256": "<sha256-of-replica-history>",
                    "deployment_status_ref": "<path-to-deployment-status>",
                    "deployment_status_sha256": "<sha256-of-deployment-status>",
                },
                "dlq_runtime_binding": {
                    "dlq_topic": EXPECTED_DLQ_TOPIC,
                    "dlq_topic_ref": "<path-to-dlq-topic-artifact>",
                    "dlq_topic_sha256": "<sha256-of-dlq-topic-artifact>",
                    "dlq_binding_ref": "<path-to-dlq-binding-artifact>",
                    "dlq_binding_sha256": "<sha256-of-dlq-binding-artifact>",
                    "dlq_consume_ref": "<path-to-dlq-consume-artifact>",
                    "dlq_consume_sha256": "<sha256-of-dlq-consume-artifact>",
                    "dead_letter_event_ref": "<path-to-dead-letter-event>",
                    "dead_letter_event_sha256": "<sha256-of-dead-letter-event>",
                    "terminal_message_observed": True,
                    "dlq_record_count": 1,
                    "dlq_binding_verified": True,
                },
                "runtime_correlation": {
                    "cluster_uid": "<cluster-uid>",
                    "kafka_cluster_uid": "<strimzi-kafka-cluster-uid>",
                    "namespace": "<runtime-namespace>",
                    "strimzi_scale_topic": EXPECTED_SCALE_TOPIC,
                    "keda_trigger_topic": EXPECTED_SCALE_TOPIC,
                    "keda_trigger_consumer_group": EXPECTED_CONSUMER_GROUP,
                    "worker_deployment": "<worker-deployment-name>",
                    "dlq_topic": EXPECTED_DLQ_TOPIC,
                    "correlation_matrix_ref": "<path-to-correlation-matrix>",
                    "correlation_matrix_sha256": "<sha256-of-correlation-matrix>",
                    "correlation_review_ref": "<path-to-correlation-review>",
                    "correlation_review_sha256": "<sha256-of-correlation-review>",
                    "bindings_match_current_cluster": True,
                    "trigger_matches_strimzi_topic": True,
                    "worker_consumes_scale_topic": True,
                    "dlq_binding_matches_runtime": True,
                    "no_cross_environment_refs": True,
                },
                "production_closure_refs": {
                    "strimzi_evidence_class": "strimzi-kafka",
                    "strimzi_env_var": EXPECTED_STRIMZI_ENV_VAR,
                    "strimzi_artifact_ref": "<path-to-strimzi-evidence-artifact>",
                    "strimzi_artifact_sha256": (
                        "<sha256-of-strimzi-evidence-artifact>"
                    ),
                    "strimzi_review_ref": "<path-to-strimzi-review>",
                    "strimzi_review_sha256": "<sha256-of-strimzi-review>",
                    "keda_evidence_class": "keda-scaling",
                    "keda_env_var": EXPECTED_KEDA_ENV_VAR,
                    "keda_artifact_ref": "<path-to-keda-evidence-artifact>",
                    "keda_artifact_sha256": "<sha256-of-keda-evidence-artifact>",
                    "keda_review_ref": "<path-to-keda-review>",
                    "keda_review_sha256": "<sha256-of-keda-review>",
                    "strict_bhs_run_ref": "<path-to-strict-bhs-run-manifest>",
                    "strict_bhs_run_sha256": "<sha256-of-strict-bhs-run-manifest>",
                    "aggregate_breakdown_ref": "<path-to-aggregate-breakdown>",
                    "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
                    "bhs_ledger_ref": "<path-to-bhs-ledger>",
                    "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
                    "phase_scorecard_ref": "<path-to-phase18-scorecard-ref>",
                    "pr_ref": "<path-or-url-to-pr>",
                    "hosted_ci_check_ref": "<path-to-hosted-ci-checks>",
                    "hosted_ci_check_sha256": "<sha256-of-hosted-ci-checks>",
                    "closure_review_status": "external_review_pending",
                    "production_completion_claimed": False,
                    "closure_decision_claims_official_bhs": False,
                    "closure_decision_claims_claimable_100": False,
                },
                "command_transcripts_digests": {
                    "items": [
                        {
                            "name": name,
                            "command_ref": "<path-to-command-record>",
                            "command_sha256": "<sha256-of-command-record>",
                            "transcript_ref": "<path-to-command-transcript>",
                            "transcript_sha256": "<sha256-of-command-transcript>",
                            "digest_algorithm": "sha256",
                            "expected_exit_code": 0,
                            "actual_exit_code": 0,
                            "redacted": True,
                        }
                        for name in sorted(REQUIRED_COMMAND_NAMES)
                    ],
                    "coverage_manifest_ref": "<path-to-command-coverage-manifest>",
                    "coverage_manifest_sha256": (
                        "<sha256-of-command-coverage-manifest>"
                    ),
                    "all_required_commands_present": True,
                },
                "redaction_scan_refs": {
                    "redaction_scan_ref": "<path-to-redaction-scan>",
                    "redaction_scan_sha256": "<sha256-of-redaction-scan>",
                    "scanned_refs": [
                        "<path-to-runtime-closure-packet-or-bundle>",
                    ],
                    "scan_result": "template_required",
                    "no_credentials_or_secret_values": False,
                    "scanner_version": "<scanner-version>",
                    "review_ref": "<path-to-redaction-review>",
                    "review_sha256": "<sha256-of-redaction-review>",
                },
                "independent_review_refs": {
                    "reviewer_id": "<independent-reviewer-id>",
                    "candidate_implementer_id": "<candidate-implementer-id>",
                    "reviewer_identity_ref": "<path-to-reviewer-identity>",
                    "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
                    "reviewer_independence_ref": "<path-to-reviewer-independence>",
                    "reviewer_independence_sha256": (
                        "<sha256-of-reviewer-independence>"
                    ),
                    "reviewer_separation_ref": "<path-to-reviewer-separation>",
                    "reviewer_separation_sha256": (
                        "<sha256-of-reviewer-separation>"
                    ),
                    "review_artifact_ref": "<path-to-independent-review-artifact>",
                    "review_artifact_sha256": (
                        "<sha256-of-independent-review-artifact>"
                    ),
                    "review_transcript_ref": "<path-to-independent-review-transcript>",
                    "review_transcript_sha256": (
                        "<sha256-of-independent-review-transcript>"
                    ),
                    "disproof_attempt_ref": "<path-to-disproof-attempt>",
                    "disproof_attempt_sha256": "<sha256-of-disproof-attempt>",
                    "acceptance_status": "external_review_pending",
                    "reviewed_at": "<iso-8601-timestamp>",
                    "independent": True,
                    "no_self_review": True,
                },
                "claimability_guardrails": {
                    "official_bhs_score": 0,
                    "claimable_100": False,
                    "claimable_bhs_100": False,
                    "production_or_live_bhs_claimed": False,
                    "phase18_bhs_100_claimed": False,
                    "production_completion_claimed": False,
                    "helper_authenticates_reviewed_runtime_evidence": False,
                    "helper_verifies_artifact_existence": False,
                    "template_is_evidence": False,
                    "local_shape_validation_only": True,
                    "local_shape_validation_can_raise_official_bhs": False,
                    "real_reviewed_runtime_closure_complete": False,
                    "official_score_authority_attached": False,
                },
                "remaining_blockers": list(BHS_100_BLOCKERS),
            }
        )
    )


def phase18_strimzi_keda_runtime_closure_acceptance_packet_blockers() -> list[str]:
    """Return the blockers that still prevent PHASE-18 BHS 100."""

    return list(BHS_100_BLOCKERS)


def load_phase18_strimzi_keda_runtime_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-18 runtime closure template JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase18_strimzi_keda_runtime_closure_acceptance_packet_template(
        payload
    )


def validate_phase18_strimzi_keda_runtime_closure_acceptance_packet_template(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a checked-in non-evidence runtime closure template shape."""

    return _validate(payload, mode="template")


def validate_phase18_strimzi_keda_runtime_closure_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-18 runtime closure packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase18_strimzi_keda_runtime_closure_acceptance_packet_summary(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a runtime closure packet."""

    result = validate_phase18_strimzi_keda_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase_id": PHASE_ID,
        "status": (
            "runtime_closure_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "runtime_closure_refs_incomplete"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "supplied_runtime_closure_refs_complete": result[
            "supplied_runtime_closure_refs_complete"
        ],
        "validated_evidence_families": result["validated_evidence_families"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "production_completion_claimed": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "runtime_closure_packet_validation": result,
    }


def _validate(
    payload: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            {},
            mode=mode,
            missing=[],
            rejected=["runtime closure acceptance packet must be a JSON object"],
        )

    _validate_top_level(payload, mode, missing, rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    sections = {
        "review_subject": _mapping(payload.get("review_subject")),
        "production_runtime_identity": _mapping(
            payload.get("production_runtime_identity")
        ),
        "strimzi_topic_runtime": _mapping(payload.get("strimzi_topic_runtime")),
        "kafka_lag_runtime": _mapping(payload.get("kafka_lag_runtime")),
        "keda_scaledobject_runtime": _mapping(
            payload.get("keda_scaledobject_runtime")
        ),
        "scale_cycle_runtime": _mapping(payload.get("scale_cycle_runtime")),
        "dlq_runtime_binding": _mapping(payload.get("dlq_runtime_binding")),
        "runtime_correlation": _mapping(payload.get("runtime_correlation")),
        "production_closure_refs": _mapping(payload.get("production_closure_refs")),
        "command_transcripts_digests": _mapping(
            payload.get("command_transcripts_digests")
        ),
        "redaction_scan_refs": _mapping(payload.get("redaction_scan_refs")),
        "independent_review_refs": _mapping(payload.get("independent_review_refs")),
        "claimability_guardrails": _mapping(payload.get("claimability_guardrails")),
    }
    required_by_section = {
        "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
        "production_runtime_identity": REQUIRED_IDENTITY_FIELDS,
        "strimzi_topic_runtime": REQUIRED_STRIMZI_TOPIC_FIELDS,
        "kafka_lag_runtime": REQUIRED_LAG_FIELDS,
        "keda_scaledobject_runtime": REQUIRED_KEDA_FIELDS,
        "scale_cycle_runtime": REQUIRED_SCALE_FIELDS,
        "dlq_runtime_binding": REQUIRED_DLQ_FIELDS,
        "runtime_correlation": REQUIRED_CORRELATION_FIELDS,
        "production_closure_refs": REQUIRED_CLOSURE_FIELDS,
        "command_transcripts_digests": REQUIRED_COMMAND_SECTION_FIELDS,
        "redaction_scan_refs": REQUIRED_REDACTION_FIELDS,
        "independent_review_refs": REQUIRED_REVIEW_FIELDS,
        "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
    }
    for section_name, required_fields in required_by_section.items():
        _require_fields(sections[section_name], required_fields, section_name, missing)

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected, path="")
        _reject_disallowed_refs(payload, rejected, path="")
        _reject_recursive_overclaims(payload, rejected=rejected)
        _reject_secret_like_fields_and_values(payload, rejected=rejected)

    _validate_review_subject(
        sections["review_subject"],
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_identity(sections["production_runtime_identity"], mode, rejected)
    _validate_strimzi_topics(sections["strimzi_topic_runtime"], mode, missing, rejected)
    _validate_lag(sections["kafka_lag_runtime"], mode, rejected)
    _validate_keda(sections["keda_scaledobject_runtime"], mode, rejected)
    _validate_scale_cycle(
        sections["scale_cycle_runtime"],
        sections["keda_scaledobject_runtime"],
        mode,
        rejected,
    )
    _validate_dlq(sections["dlq_runtime_binding"], mode, rejected)
    _validate_correlation(
        identity=sections["production_runtime_identity"],
        strimzi=sections["strimzi_topic_runtime"],
        lag=sections["kafka_lag_runtime"],
        keda=sections["keda_scaledobject_runtime"],
        scale=sections["scale_cycle_runtime"],
        dlq=sections["dlq_runtime_binding"],
        correlation=sections["runtime_correlation"],
        mode=mode,
        rejected=rejected,
    )
    _validate_closure_refs(sections["production_closure_refs"], mode, rejected)
    _validate_commands(
        sections["command_transcripts_digests"],
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_redaction(sections["redaction_scan_refs"], mode, rejected)
    _validate_independent_review(
        sections["independent_review_refs"],
        mode=mode,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_guardrails(sections["claimability_guardrails"], rejected)
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)

    completed_families: list[str] = []
    section_for_family = {
        "production_runtime_identity": "production_runtime_identity",
        "strimzi_topic_runtime": "strimzi_topic_runtime",
        "kafka_lag_runtime": "kafka_lag_runtime",
        "keda_scaledobject_runtime": "keda_scaledobject_runtime",
        "scale_cycle_runtime": "scale_cycle_runtime",
        "dlq_runtime_binding": "dlq_runtime_binding",
        "runtime_correlation": "runtime_correlation",
        "production_closure_refs": "production_closure_refs",
        "command_transcripts_digests": "command_transcripts_digests",
        "redaction_scan_refs": "redaction_scan_refs",
        "independent_review_refs": "independent_review_refs",
    }
    for family, section_name in section_for_family.items():
        prefix = f"{section_name}."
        if section_name not in missing and not any(item.startswith(prefix) for item in missing):
            completed_families.append(family)
        else:
            missing.append(f"evidence_family.{family}")

    return _result(
        payload,
        mode=mode,
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        validated_evidence_families=completed_families,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
    expected_type = TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    expected_template = mode == "template"
    expected_status = (
        TEMPLATE_EVIDENCE_STATUS if mode == "template" else PACKET_EVIDENCE_STATUS
    )

    if payload.get("artifact_type") != expected_type:
        rejected.append(f"artifact_type must be {expected_type}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template:
        rejected.append(f"template_only must be {str(expected_template).lower()}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")
    if mode == "packet" and payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "Strimzi/KEDA runtime closure template must not be used as evidence"
        )


def _validate_bhk(
    kit: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(kit, ("name", "version"), "brutal_honesty_kit", missing)
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name is not recognized")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    _validate_timestamp("review_subject.generated_at", section.get("generated_at"), rejected)
    commit_sha = str(section.get("current_commit_sha", ""))
    commit_range = str(section.get("reviewed_commit_range", ""))
    if not _is_full_sha(commit_sha):
        rejected.append("review_subject.current_commit_sha must be a 40-character SHA")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.current_commit_sha does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(
            "review_subject.reviewed_commit_range does not match reviewed range"
        )
    if ".." not in commit_range:
        rejected.append("review_subject.reviewed_commit_range must be base..head")
    elif commit_sha and _range_head(commit_range) != commit_sha:
        rejected.append(
            "review_subject.reviewed_commit_range must end at current_commit_sha"
        )


def _validate_identity(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("production_runtime_identity", section, mode, rejected)
    _validate_section_digests("production_runtime_identity", section, rejected)
    if mode == "template":
        return
    if section.get("environment_kind") not in APPROVED_ENVIRONMENTS:
        rejected.append(
            "production_runtime_identity.environment_kind must be approved "
            "Strimzi/KEDA staging or production"
        )
    for field in ("cluster_uid", "namespace"):
        if _is_blank(section.get(field)):
            rejected.append(f"production_runtime_identity.{field} must be non-empty")
    for field in ("approved_cluster", "no_cross_environment_refs"):
        if section.get(field) is not True:
            rejected.append(f"production_runtime_identity.{field} must be true")


def _validate_strimzi_topics(
    section: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_ref_fields("strimzi_topic_runtime", section, mode, rejected)
    _validate_section_digests("strimzi_topic_runtime", section, rejected)
    _require_topics("strimzi_topic_runtime.required_topics", section.get("required_topics"), missing)
    _require_topics("strimzi_topic_runtime.observed_topics", section.get("observed_topics"), missing)
    if mode == "template":
        return
    if section.get("scale_topic") != EXPECTED_SCALE_TOPIC:
        rejected.append(f"strimzi_topic_runtime.scale_topic must be {EXPECTED_SCALE_TOPIC}")
    if section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"strimzi_topic_runtime.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    for field in ("kafka_cluster_name", "kafka_cluster_uid"):
        if _is_blank(section.get(field)):
            rejected.append(f"strimzi_topic_runtime.{field} must be non-empty")


def _validate_lag(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("kafka_lag_runtime", section, mode, rejected)
    _validate_section_digests("kafka_lag_runtime", section, rejected)
    if mode == "template":
        return
    if section.get("consumer_group") != EXPECTED_CONSUMER_GROUP:
        rejected.append(f"kafka_lag_runtime.consumer_group must be {EXPECTED_CONSUMER_GROUP}")
    if section.get("scale_topic") != EXPECTED_SCALE_TOPIC:
        rejected.append(f"kafka_lag_runtime.scale_topic must be {EXPECTED_SCALE_TOPIC}")
    before = _int_value(section.get("lag_before"))
    during = _int_value(section.get("lag_during"))
    after = _int_value(section.get("lag_after"))
    threshold = _int_value(section.get("lag_threshold"))
    if threshold is None or threshold <= 0:
        rejected.append("kafka_lag_runtime.lag_threshold must be positive")
    if before is None or before < 0:
        rejected.append("kafka_lag_runtime.lag_before must be zero or positive")
    if during is None or during <= 0:
        rejected.append("kafka_lag_runtime.lag_during must be positive")
    if threshold is not None and during is not None and during < threshold:
        rejected.append("kafka_lag_runtime.lag_during must meet or exceed lag_threshold")
    if before is not None and after is not None and after > before:
        rejected.append("kafka_lag_runtime.lag_after must drain to lag_before or lower")
    if section.get("threshold_crossed") is not True:
        rejected.append("kafka_lag_runtime.threshold_crossed must be true")
    if section.get("lag_drained") is not True:
        rejected.append("kafka_lag_runtime.lag_drained must be true")


def _validate_keda(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("keda_scaledobject_runtime", section, mode, rejected)
    _validate_section_digests("keda_scaledobject_runtime", section, rejected)
    if mode == "template":
        return
    if section.get("trigger_type") != "kafka":
        rejected.append("keda_scaledobject_runtime.trigger_type must be kafka")
    if section.get("trigger_topic") != EXPECTED_SCALE_TOPIC:
        rejected.append(
            f"keda_scaledobject_runtime.trigger_topic must be {EXPECTED_SCALE_TOPIC}"
        )
    if section.get("trigger_consumer_group") != EXPECTED_CONSUMER_GROUP:
        rejected.append(
            "keda_scaledobject_runtime.trigger_consumer_group must be "
            f"{EXPECTED_CONSUMER_GROUP}"
        )
    if section.get("scale_target_kind") != "Deployment":
        rejected.append("keda_scaledobject_runtime.scale_target_kind must be Deployment")
    min_replicas = _int_value(section.get("min_replicas"))
    max_replicas = _int_value(section.get("max_replicas"))
    if min_replicas is None or min_replicas < 0:
        rejected.append("keda_scaledobject_runtime.min_replicas must be zero or positive")
    if max_replicas is None or max_replicas <= 0:
        rejected.append("keda_scaledobject_runtime.max_replicas must be positive")
    if min_replicas is not None and max_replicas is not None and max_replicas <= min_replicas:
        rejected.append("keda_scaledobject_runtime.max_replicas must exceed min_replicas")
    if _int_value(section.get("lag_threshold")) is None:
        rejected.append("keda_scaledobject_runtime.lag_threshold must be numeric")
    if section.get("fallback_or_paused") is not False:
        rejected.append("keda_scaledobject_runtime.fallback_or_paused must be false")


def _validate_scale_cycle(
    section: Mapping[str, Any],
    keda: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("scale_cycle_runtime", section, mode, rejected)
    _validate_section_digests("scale_cycle_runtime", section, rejected)
    if mode == "template":
        return
    min_replicas = _int_value(section.get("min_replicas"))
    max_replicas = _int_value(section.get("max_replicas"))
    before = _int_value(section.get("replicas_before"))
    during = _int_value(section.get("replicas_during"))
    after = _int_value(section.get("replicas_after"))
    if section.get("scale_target_name") != keda.get("scale_target_name"):
        rejected.append("scale_cycle_runtime.scale_target_name must match KEDA target")
    if min_replicas != _int_value(keda.get("min_replicas")):
        rejected.append("scale_cycle_runtime.min_replicas must match KEDA min_replicas")
    if max_replicas != _int_value(keda.get("max_replicas")):
        rejected.append("scale_cycle_runtime.max_replicas must match KEDA max_replicas")
    if min_replicas is not None and max_replicas is not None and max_replicas <= min_replicas:
        rejected.append("scale_cycle_runtime.max_replicas must exceed min_replicas")
    if before is not None and during is not None and during <= before:
        rejected.append("scale_cycle_runtime.replicas_during must exceed replicas_before")
    if before is not None and after is not None and after > before:
        rejected.append("scale_cycle_runtime.replicas_after must return to baseline")
    if section.get("scale_out_observed") is not True:
        rejected.append("scale_cycle_runtime.scale_out_observed must be true")
    if section.get("scale_in_observed") is not True:
        rejected.append("scale_cycle_runtime.scale_in_observed must be true")


def _validate_dlq(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("dlq_runtime_binding", section, mode, rejected)
    _validate_section_digests("dlq_runtime_binding", section, rejected)
    if mode == "template":
        return
    if section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"dlq_runtime_binding.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    if section.get("terminal_message_observed") is not True:
        rejected.append("dlq_runtime_binding.terminal_message_observed must be true")
    if section.get("dlq_binding_verified") is not True:
        rejected.append("dlq_runtime_binding.dlq_binding_verified must be true")
    count = _int_value(section.get("dlq_record_count"))
    if count is None or count <= 0:
        rejected.append("dlq_runtime_binding.dlq_record_count must be positive")


def _validate_correlation(
    *,
    identity: Mapping[str, Any],
    strimzi: Mapping[str, Any],
    lag: Mapping[str, Any],
    keda: Mapping[str, Any],
    scale: Mapping[str, Any],
    dlq: Mapping[str, Any],
    correlation: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("runtime_correlation", correlation, mode, rejected)
    _validate_section_digests("runtime_correlation", correlation, rejected)
    if mode == "template":
        return
    expected_pairs = (
        ("runtime_correlation.cluster_uid", correlation.get("cluster_uid"), identity.get("cluster_uid")),
        (
            "runtime_correlation.kafka_cluster_uid",
            correlation.get("kafka_cluster_uid"),
            strimzi.get("kafka_cluster_uid"),
        ),
        ("runtime_correlation.namespace", correlation.get("namespace"), identity.get("namespace")),
        (
            "runtime_correlation.strimzi_scale_topic",
            correlation.get("strimzi_scale_topic"),
            strimzi.get("scale_topic"),
        ),
        (
            "runtime_correlation.keda_trigger_topic",
            correlation.get("keda_trigger_topic"),
            keda.get("trigger_topic"),
        ),
        (
            "runtime_correlation.keda_trigger_consumer_group",
            correlation.get("keda_trigger_consumer_group"),
            lag.get("consumer_group"),
        ),
        (
            "runtime_correlation.worker_deployment",
            correlation.get("worker_deployment"),
            scale.get("scale_target_name"),
        ),
        ("runtime_correlation.dlq_topic", correlation.get("dlq_topic"), dlq.get("dlq_topic")),
    )
    for path, observed, expected in expected_pairs:
        if observed != expected:
            rejected.append(f"{path} must match the corresponding runtime section")
    for field in (
        "bindings_match_current_cluster",
        "trigger_matches_strimzi_topic",
        "worker_consumes_scale_topic",
        "dlq_binding_matches_runtime",
        "no_cross_environment_refs",
    ):
        if correlation.get(field) is not True:
            rejected.append(f"runtime_correlation.{field} must be true")


def _validate_closure_refs(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("production_closure_refs", section, mode, rejected)
    _validate_section_digests("production_closure_refs", section, rejected)
    if mode == "template":
        return
    if section.get("strimzi_evidence_class") != "strimzi-kafka":
        rejected.append("production_closure_refs.strimzi_evidence_class must be strimzi-kafka")
    if section.get("strimzi_env_var") != EXPECTED_STRIMZI_ENV_VAR:
        rejected.append(
            f"production_closure_refs.strimzi_env_var must be {EXPECTED_STRIMZI_ENV_VAR}"
        )
    if section.get("keda_evidence_class") != "keda-scaling":
        rejected.append("production_closure_refs.keda_evidence_class must be keda-scaling")
    if section.get("keda_env_var") != EXPECTED_KEDA_ENV_VAR:
        rejected.append(f"production_closure_refs.keda_env_var must be {EXPECTED_KEDA_ENV_VAR}")
    if section.get("closure_review_status") not in NONCLAIMING_REVIEW_STATUSES:
        rejected.append("production_closure_refs.closure_review_status must be nonclaiming")
    for field in (
        "production_completion_claimed",
        "closure_decision_claims_official_bhs",
        "closure_decision_claims_claimable_100",
    ):
        if section.get(field) is not False:
            rejected.append(f"production_closure_refs.{field} must be false")


def _validate_commands(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_ref_fields("command_transcripts_digests", section, mode, rejected)
    _validate_section_digests("command_transcripts_digests", section, rejected)
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("command_transcripts_digests.items")
        return
    names: set[str] = set()
    for index, item_value in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        item = _mapping(item_value)
        _require_fields(item, REQUIRED_COMMAND_ITEM_FIELDS, prefix, missing)
        _validate_ref_fields(prefix, item, mode, rejected)
        _validate_section_digests(prefix, item, rejected)
        name = str(item.get("name", ""))
        names.add(name)
        if mode == "template":
            continue
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        if item.get("expected_exit_code") != 0:
            rejected.append(f"{prefix}.expected_exit_code must be 0")
        if item.get("actual_exit_code") != 0:
            rejected.append(f"{prefix}.actual_exit_code must be 0")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
    for required in REQUIRED_COMMAND_NAMES.difference(names):
        missing.append(f"command_transcripts_digests.items.{required}")
    for unknown in names.difference(REQUIRED_COMMAND_NAMES):
        rejected.append(f"command_transcripts_digests.items.{unknown} is not required")
    if mode == "packet" and section.get("all_required_commands_present") is not True:
        rejected.append(
            "command_transcripts_digests.all_required_commands_present must be true"
        )


def _validate_redaction(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("redaction_scan_refs", section, mode, rejected)
    _validate_section_digests("redaction_scan_refs", section, rejected)
    if mode == "template":
        return
    scanned_refs = section.get("scanned_refs")
    if not isinstance(scanned_refs, list) or not scanned_refs:
        rejected.append("redaction_scan_refs.scanned_refs must be a non-empty list")
    if str(section.get("scan_result", "")).strip() not in REDACTION_CLEAN_RESULTS:
        rejected.append("redaction_scan_refs.scan_result must be clean")
    if section.get("no_credentials_or_secret_values") is not True:
        rejected.append(
            "redaction_scan_refs.no_credentials_or_secret_values must be true"
        )


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    _validate_ref_fields("independent_review_refs", section, mode, rejected)
    _validate_section_digests("independent_review_refs", section, rejected)
    if mode == "template":
        return
    _validate_timestamp(
        "independent_review_refs.reviewed_at",
        section.get("reviewed_at"),
        rejected,
    )
    if section.get("acceptance_status") not in NONCLAIMING_REVIEW_STATUSES:
        rejected.append("independent_review_refs.acceptance_status must be nonclaiming")
    if section.get("independent") is not True:
        rejected.append("independent_review_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("independent_review_refs.no_self_review must be true")
    reviewer = str(section.get("reviewer_id", ""))
    candidate = str(section.get("candidate_implementer_id", ""))
    if implementer_id and candidate != implementer_id:
        rejected.append(
            "independent_review_refs.candidate_implementer_id must match implementer"
        )
    if reviewer and candidate and reviewer == candidate:
        rejected.append("independent_review_refs.reviewer_id must differ from candidate")


def _validate_guardrails(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase18_bhs_100_claimed",
        "production_completion_claimed",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "real_reviewed_runtime_closure_complete",
        "official_score_authority_attached",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if section.get("local_shape_validation_only") is not True:
        rejected.append("claimability_guardrails.local_shape_validation_only must be true")


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    if not isinstance(value, list) or not value:
        rejected.append("remaining_blockers must be a non-empty list")


def _require_fields(
    section: Mapping[str, Any],
    required: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in required:
        path = f"{prefix}.{field}" if prefix else field
        if field not in section or _is_blank(section.get(field)):
            missing.append(path)


def _validate_ref_fields(
    prefix: str,
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    for key, value in section.items():
        path = f"{prefix}.{key}"
        if key.endswith("_ref"):
            if mode == "template":
                _require_template_placeholder(path, value, rejected)
            else:
                _require_real_ref(path, value, rejected)
        elif key == "scanned_refs" and isinstance(value, list):
            for index, item in enumerate(value):
                item_path = f"{path}[{index}]"
                if mode == "template":
                    _require_template_placeholder(item_path, item, rejected)
                else:
                    _require_real_ref(item_path, item, rejected)


def _validate_section_digests(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for key, value in section.items():
        if key.endswith("_sha256") and not _is_placeholder(str(value)):
            if not _is_sha256(str(value)):
                rejected.append(f"{prefix}.{key} must be a 64-character hex SHA-256")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> None:
    timestamp = str(value or "")
    try:
        datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        rejected.append(f"{path} must be ISO-8601")


def _require_template_placeholder(path: str, value: Any, rejected: list[str]) -> None:
    if not _is_placeholder(str(value)):
        rejected.append(f"{path} must remain a template placeholder")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if _is_placeholder_or_tbd(text):
        rejected.append(f"{path} must reference a real current artifact")
        return
    if _is_disallowed_ref(text):
        rejected.append(f"{path} must not reference local/mock/dev/test proof")


def _require_topics(path: str, value: Any, missing: list[str]) -> None:
    if not isinstance(value, list):
        missing.append(path)
        return
    observed = {str(item) for item in value}
    for topic in REQUIRED_TOPICS:
        if topic not in observed:
            missing.append(f"{path}.{topic}")


def _reject_supplied_placeholders(
    value: Any,
    rejected: list[str],
    *,
    path: str,
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(child, rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_supplied_placeholders(child, rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder_or_tbd(value):
        rejected.append(f"{path} must not be placeholder or TBD")


def _reject_disallowed_refs(value: Any, rejected: list[str], *, path: str) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_disallowed_refs(child, rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_disallowed_refs(child, rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and path.endswith("_ref") and _is_disallowed_ref(value):
        rejected.append(f"{path} must not reference local/mock/dev/test proof")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lower = value.strip().lower()
        key = path.rsplit(".", 1)[-1].lower()
        if (key.endswith("status") or key.endswith("summary")) and lower in CLAIMING_STATUSES:
            rejected.append(f"{path} must be nonclaiming")
        if any(marker in lower for marker in CLAIM_LANGUAGE_MARKERS):
            rejected.append(f"{path} must not contain BHS 100 or production-complete claims")


def _reject_secret_like_fields_and_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key).lower()
            child_path = f"{path}.{key}" if path else str(key)
            if (
                key_text in FORBIDDEN_SECRET_FIELD_NAMES
                and key_text not in ALLOWED_SECRET_GUARD_KEYS
            ):
                rejected.append(f"{child_path} must not contain secret-like metadata")
            _reject_secret_like_fields_and_values(
                child,
                rejected=rejected,
                path=child_path,
            )
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_fields_and_values(
                child,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.lower()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_evidence_families: list[str] | None = None,
) -> dict[str, Any]:
    template_valid = mode == "template" and not missing and not rejected
    packet_valid = mode == "packet" and not missing and not rejected
    review_subject = _mapping(payload.get("review_subject"))
    identity = _mapping(payload.get("production_runtime_identity"))
    strimzi = _mapping(payload.get("strimzi_topic_runtime"))
    keda = _mapping(payload.get("keda_scaledobject_runtime"))
    scale = _mapping(payload.get("scale_cycle_runtime"))
    dlq = _mapping(payload.get("dlq_runtime_binding"))
    closure = _mapping(payload.get("production_closure_refs"))
    review = _mapping(payload.get("independent_review_refs"))
    result = Phase18StrimziKedaRuntimeClosureAcceptancePacketResult(
        phase_id=PHASE_ID,
        template_shape_valid=template_valid,
        packet_shape_valid=packet_valid,
        supplied_runtime_closure_refs_complete=packet_valid,
        validated_evidence_families=(
            list(REQUIRED_EVIDENCE_FAMILIES)
            if packet_valid
            else list(validated_evidence_families or [])
        ),
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        environment_kind=str(identity.get("environment_kind", "")),
        cluster_uid=str(identity.get("cluster_uid", "")),
        namespace=str(identity.get("namespace", "")),
        kafka_cluster_name=str(strimzi.get("kafka_cluster_name", "")),
        scale_topic=str(strimzi.get("scale_topic", "")),
        keda_scaledobject_ref=str(keda.get("scaledobject_status_ref", "")),
        scale_out_ref=str(scale.get("scale_out_ref", "")),
        scale_in_ref=str(scale.get("scale_in_ref", "")),
        dlq_binding_ref=str(dlq.get("dlq_binding_ref", "")),
        strict_bhs_run_ref=str(closure.get("strict_bhs_run_ref", "")),
        pr_ref=str(closure.get("pr_ref", "")),
        reviewer_id=str(review.get("reviewer_id", "")),
        command_transcript_names=_command_names(
            _mapping(payload.get("command_transcripts_digests")).get("items")
        ),
        missing=list(missing),
        rejected=list(rejected),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        production_completion_claimed=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    )
    return asdict(result)




def _command_names(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(_mapping(item).get("name", "")) for item in value]


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _range_head(value: str) -> str:
    return value.rsplit("..", 1)[-1]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def _is_full_sha(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{40}", value))


def _is_sha256(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-fA-F]{64}", value))


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    return text.startswith("<") and text.endswith(">")


def _is_placeholder_or_tbd(value: str) -> bool:
    text = value.strip().lower()
    return _is_placeholder(value) or text in {"tbd", "todo", "replace-me"}


def _is_disallowed_ref(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in DISALLOWED_REF_MARKERS)
