"""PHASE-16 Kafka fanout runtime acceptance packet validation.

This module validates a local, typed acceptance packet shape for PHASE-16. It
requires refs for real broker runtime evidence, topic describe/list evidence,
retention config, consumer-group lag, retry-to-DLQ, result fanout/reassembly,
current commit binding, aggregate/ledger refs, PR/check refs, command
transcripts with digests, and independent reviewer acceptance.

Validation is local and shape-only. It does not contact Kafka, Strimzi, GitHub,
or reviewers, and it cannot raise official BHS or make ``claimable_100`` true.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-16"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 74
TEMPLATE_ARTIFACT_TYPE = "phase16_kafka_fanout_runtime_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase16_kafka_fanout_runtime_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase16.kafka_fanout_runtime_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase16.kafka_fanout_runtime_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_kafka_fanout_runtime_acceptance_packet_shape_only"

EXPECTED_CONSUMER_GROUP = "edc-translation-workers"
EXPECTED_FANOUT_TOPIC = "translation-segments"
EXPECTED_RESULT_TOPIC = "translation-results"
EXPECTED_DLQ_TOPIC = "translation-dlq"
REQUIRED_TOPICS = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)
REQUIRED_EVIDENCE_FAMILIES = (
    "real_broker_runtime",
    "topic_describe_list",
    "retention_config",
    "consumer_group_lag",
    "retry_to_dlq",
    "result_fanout_reassembly",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "broker_runtime",
        "topic_describe_list",
        "retention_config",
        "consumer_group_lag",
        "retry_to_dlq",
        "result_fanout_reassembly",
        "current_commit_range_binding",
        "pr_checks",
        "aggregate_ledger_binding",
        "independent_review",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "runtime_subject",
    "broker_runtime_refs",
    "topic_describe_list_refs",
    "retention_config_refs",
    "consumer_group_lag_refs",
    "retry_to_dlq_refs",
    "result_fanout_reassembly_refs",
    "current_commit_range_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "command_transcripts_digests",
    "independent_reviewer_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_RUNTIME_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "environment",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_BROKER_RUNTIME_FIELDS = (
    "status",
    "broker_cluster_ref",
    "broker_cluster_sha256",
    "broker_bootstrap_ref",
    "broker_bootstrap_sha256",
    "broker_runtime_transcript_ref",
    "broker_runtime_transcript_sha256",
    "observed_broker_type",
    "observed_bootstrap_service",
    "captured_at",
)
REQUIRED_TOPIC_DESCRIBE_FIELDS = (
    "status",
    "topic_list_ref",
    "topic_list_sha256",
    "topic_describe_ref",
    "topic_describe_sha256",
    "required_topics",
    "observed_topics",
    "observed_partitions",
    "captured_at",
)
REQUIRED_RETENTION_FIELDS = (
    "status",
    "retention_config_ref",
    "retention_config_sha256",
    "observed_topic_configs",
    "captured_at",
)
REQUIRED_LAG_FIELDS = (
    "status",
    "consumer_group",
    "scale_topic",
    "lag_before_ref",
    "lag_before_sha256",
    "lag_during_ref",
    "lag_during_sha256",
    "lag_after_ref",
    "lag_after_sha256",
    "lag_summary_ref",
    "lag_summary_sha256",
    "lag_before",
    "lag_during",
    "lag_after",
    "captured_at",
)
REQUIRED_RETRY_DLQ_FIELDS = (
    "status",
    "source_topic",
    "dlq_topic",
    "retry_transcript_ref",
    "retry_transcript_sha256",
    "dlq_consume_ref",
    "dlq_consume_sha256",
    "dead_letter_event_ref",
    "dead_letter_event_sha256",
    "retry_attempts",
    "max_retries",
    "dlq_record_count",
    "terminal_event_type",
    "captured_at",
)
REQUIRED_FANOUT_REASSEMBLY_FIELDS = (
    "status",
    "fanout_topic",
    "result_topic",
    "fanout_transcript_ref",
    "fanout_transcript_sha256",
    "result_consume_ref",
    "result_consume_sha256",
    "reassembly_artifact_ref",
    "reassembly_artifact_sha256",
    "expected_segments",
    "produced_segments",
    "consumed_results",
    "reassembled_segments",
    "captured_at",
)
REQUIRED_COMMIT_RANGE_FIELDS = (
    "status",
    "current_head_sha",
    "current_commit_range",
    "repository_remote_ref",
    "git_status_ref",
    "git_status_sha256",
    "evidence_bundle_ref",
    "evidence_bundle_sha256",
    "range_review_ref",
    "captured_at",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "phase_scorecard_ref",
    "strict_bhs_run_ref",
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
    "captured_at",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "pr_body_validation_ref",
    "strict_bhk_gate_check_ref",
    "review_ref",
    "captured_at",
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
    "captured_at",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_independence_ref",
    "reviewer_separation_ref",
    "acceptance_artifact_ref",
    "acceptance_artifact_sha256",
    "acceptance_transcript_ref",
    "acceptance_transcript_sha256",
    "disproof_attempt_ref",
    "accepted_at",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_evidence_claimed",
    "helper_authenticates_reviewed_runtime_evidence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_not_evidence",
    "reject_template_as_evidence",
    "reject_placeholders_as_evidence",
    "reject_local_mock_dev_refs",
    "require_independent_reviewer_acceptance",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "aggregate_refs_supplied",
        "broker_refs_supplied",
        "pr_refs_supplied",
        "real_ref_supplied",
        "reviewer_refs_supplied",
        "runtime_refs_supplied",
        "shape_only_refs_supplied",
        "transcript_digest_refs_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "complete",
        "healthy",
        "passed",
        "ready",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "success",
        "validated",
    }
)
LOCAL_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "kind", "local", "localhost", "mock", "test"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase16",
        "implementer",
        "self",
        "self-audit",
        "self-review",
        "same-agent",
        "tbd",
        "todo",
    }
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)
CLAIMING_TEXT_PATTERN = re.compile(
    r"\b(ready|healthy|passed|score[-_ ]?100|bhs[-_ ]?100|claimable)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "Local PHASE-16 Kafka fanout runtime acceptance packet validation is "
    "shape-only and cannot raise official BHS.",
    "Real broker runtime evidence must prove the target Kafka or Strimzi "
    "broker accepted produce and consume traffic for the fanout path.",
    "Kafka topic describe/list evidence must prove all required topics exist "
    "with real partitions on the target runtime.",
    "Retention config evidence must prove reviewed retention settings for "
    "translation-jobs, translation-segments, translation-results, and "
    "translation-dlq.",
    "Consumer group lag evidence must prove edc-translation-workers lag before "
    "backlog, during backlog, and after drain.",
    "Retry-to-DLQ evidence must prove terminal failed segment routing into "
    "translation-dlq after the configured retry limit.",
    "Result fanout/reassembly evidence must prove produced segments, consumed "
    "results, and reassembled segments match for the same job.",
    "Current commit, aggregate/ledger, PR/check, command transcript/digest, "
    "and independent reviewer acceptance refs must be externally reviewed.",
)


@dataclass(frozen=True)
class Phase16KafkaFanoutRuntimeAcceptancePacketResult:
    """Structured result for PHASE-16 Kafka acceptance packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_runtime_refs_complete: bool
    validated_evidence_families: list[str]
    missing: list[str]
    rejected: list[str]
    current_commit_sha: str
    current_commit_range: str
    broker_cluster_ref: str
    topic_list_ref: str
    topic_describe_ref: str
    retention_config_ref: str
    consumer_group_lag_ref: str
    retry_to_dlq_ref: str
    result_fanout_reassembly_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    independent_reviewer_ref: str
    command_transcript_names: list[str]
    helper_claims_production_or_live_evidence: bool
    helper_authenticates_reviewed_runtime_evidence: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase16_kafka_fanout_runtime_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-16 Kafka fanout acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "scope": "kafka_fanout_runtime_acceptance_packet_shape_validation",
        "shells_out": False,
        "runs_kafka_or_kubectl": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_fanout_topic": EXPECTED_FANOUT_TOPIC,
        "expected_result_topic": EXPECTED_RESULT_TOPIC,
        "expected_dlq_topic": EXPECTED_DLQ_TOPIC,
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "requires_real_broker_runtime_refs": True,
        "requires_topic_describe_list_refs": True,
        "requires_retention_config_refs": True,
        "requires_consumer_group_lag_refs": True,
        "requires_retry_to_dlq_refs": True,
        "requires_result_fanout_reassembly_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_command_transcripts_digests": True,
        "requires_independent_reviewer_acceptance": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_ready_healthy_passed_score100_claimable_language": True,
        "rejects_local_mock_dev_refs_as_final_runtime_proof": True,
        "rejects_invalid_lag_retention_dlq_records": True,
        "rejects_stale_commit_or_range": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_reviewed_runtime_evidence": 0,
        "claimable_100_without_real_reviewed_runtime_evidence": False,
        "remaining_blockers_for_bhs_100": (
            phase16_kafka_fanout_runtime_acceptance_packet_blockers()
        ),
    }


def load_phase16_kafka_fanout_runtime_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-16 Kafka packet template as non-evidence."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase16_kafka_fanout_runtime_acceptance_packet_template(payload)


def validate_phase16_kafka_fanout_runtime_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-16 Kafka packet template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase16_kafka_fanout_runtime_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Validate a supplied PHASE-16 Kafka acceptance packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase16_kafka_fanout_runtime_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-16 Kafka packet."""

    result = validate_phase16_kafka_fanout_runtime_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "runtime_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "supplied_runtime_refs_complete": result["supplied_runtime_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "runtime_acceptance_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase16_kafka_fanout_runtime_acceptance_packet_blockers()
        ),
    }


def phase16_kafka_fanout_runtime_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed runtime evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_families: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_runtime_refs_complete=False,
            payload={},
            missing=[],
            rejected=[
                "PHASE-16 Kafka fanout runtime acceptance packet must be a JSON object"
            ],
            validated_evidence_families=[],
            scope=f"phase16_kafka_fanout_runtime_acceptance_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    _validate_runtime_subject(
        _mapping(payload.get("runtime_subject")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    broker_complete = _validate_broker_runtime_refs(
        _mapping(payload.get("broker_runtime_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    topic_complete = _validate_topic_describe_list_refs(
        _mapping(payload.get("topic_describe_list_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    retention_complete = _validate_retention_config_refs(
        _mapping(payload.get("retention_config_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    lag_complete = _validate_consumer_group_lag_refs(
        _mapping(payload.get("consumer_group_lag_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    dlq_complete = _validate_retry_to_dlq_refs(
        _mapping(payload.get("retry_to_dlq_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    fanout_complete = _validate_result_fanout_reassembly_refs(
        _mapping(payload.get("result_fanout_reassembly_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    commit_complete = _validate_current_commit_range_refs(
        _mapping(payload.get("current_commit_range_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    commands_complete = _validate_command_transcripts(
        _mapping(payload.get("command_transcripts_digests")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    reviewer_complete = _validate_independent_reviewer_refs(
        _mapping(payload.get("independent_reviewer_refs")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    family_completeness = {
        "real_broker_runtime": broker_complete,
        "topic_describe_list": topic_complete,
        "retention_config": retention_complete,
        "consumer_group_lag": lag_complete,
        "retry_to_dlq": dlq_complete,
        "result_fanout_reassembly": fanout_complete,
    }
    for family, complete in family_completeness.items():
        if complete:
            validated_families.append(family)
        else:
            missing.append(f"evidence_family.{family}")

    if mode == "packet":
        _reject_recursive_overclaims(payload, real_packet_mode=True, rejected=rejected)

    shared_complete = (
        commit_complete
        and aggregate_complete
        and pr_complete
        and commands_complete
        and reviewer_complete
    )
    runtime_complete = all(family_completeness.values()) and shared_complete
    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and runtime_complete and not missing and not rejected

    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=runtime_complete and not missing and not rejected,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_evidence_families=validated_families,
        scope=f"phase16_kafka_fanout_runtime_acceptance_packet_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-16")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for the template")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE or payload.get(
        "template_only"
    ):
        rejected.append(
            "Kafka fanout runtime acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for a packet")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")


def _validate_bhk(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_runtime_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_RUNTIME_SUBJECT_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"runtime_subject.{field}")

    if mode == "template":
        return

    environment = str(section.get("environment", "")).strip().casefold()
    if environment in LOCAL_DEV_ENVIRONMENTS:
        rejected.append("runtime_subject.environment must not be local, dev, mock, or test")
    if not _parse_timestamp(str(section.get("generated_at", ""))):
        rejected.append("runtime_subject.generated_at must be ISO-8601")
    _validate_commit_binding_fields(
        "runtime_subject",
        str(section.get("current_head_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_broker_runtime_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "broker_runtime_refs",
        section,
        REQUIRED_BROKER_RUNTIME_FIELDS,
        (
            "broker_cluster_ref",
            "broker_bootstrap_ref",
            "broker_runtime_transcript_ref",
        ),
        (
            "broker_cluster_sha256",
            "broker_bootstrap_sha256",
            "broker_runtime_transcript_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_topic_describe_list_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "topic_describe_list_refs",
        section,
        REQUIRED_TOPIC_DESCRIBE_FIELDS,
        ("topic_list_ref", "topic_describe_ref"),
        ("topic_list_sha256", "topic_describe_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if not _require_topics(
        "topic_describe_list_refs.required_topics",
        section.get("required_topics"),
        missing=missing,
    ):
        complete = False
    if not _require_topics(
        "topic_describe_list_refs.observed_topics",
        section.get("observed_topics"),
        missing=missing,
    ):
        complete = False

    partitions = section.get("observed_partitions")
    if not isinstance(partitions, Mapping):
        missing.append("topic_describe_list_refs.observed_partitions")
        return False
    for topic in REQUIRED_TOPICS:
        partition_count = _int_value(partitions.get(topic))
        if partition_count is None or partition_count < 1:
            rejected.append(
                "topic_describe_list_refs.observed_partitions."
                f"{topic} must be a positive integer"
            )
    return complete


def _validate_retention_config_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "retention_config_refs",
        section,
        REQUIRED_RETENTION_FIELDS,
        ("retention_config_ref",),
        ("retention_config_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    configs = section.get("observed_topic_configs")
    if not isinstance(configs, list):
        missing.append("retention_config_refs.observed_topic_configs")
        return False

    by_topic = {
        str(item.get("topic", "")): item
        for item in configs
        if isinstance(item, Mapping)
    }
    for topic in REQUIRED_TOPICS:
        config = by_topic.get(topic)
        if not config:
            missing.append(f"retention_config_refs.observed_topic_configs.{topic}")
            complete = False
            continue
        retention_ms = _int_value(config.get("retention_ms"))
        if retention_ms is None or retention_ms <= 0:
            rejected.append(
                "retention_config_refs.observed_topic_configs."
                f"{topic}.retention_ms must be a positive integer"
            )
        cleanup_policy = str(config.get("cleanup_policy", "")).strip()
        if cleanup_policy not in {"delete", "compact", "delete,compact", "compact,delete"}:
            rejected.append(
                "retention_config_refs.observed_topic_configs."
                f"{topic}.cleanup_policy must be a reviewed Kafka cleanup policy"
            )
        min_isr = _int_value(config.get("min_insync_replicas"))
        if min_isr is None or min_isr < 1:
            rejected.append(
                "retention_config_refs.observed_topic_configs."
                f"{topic}.min_insync_replicas must be a positive integer"
            )
    return complete


def _validate_consumer_group_lag_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "consumer_group_lag_refs",
        section,
        REQUIRED_LAG_FIELDS,
        ("lag_before_ref", "lag_during_ref", "lag_after_ref", "lag_summary_ref"),
        (
            "lag_before_sha256",
            "lag_during_sha256",
            "lag_after_sha256",
            "lag_summary_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("consumer_group") != EXPECTED_CONSUMER_GROUP:
        rejected.append(
            f"consumer_group_lag_refs.consumer_group must be {EXPECTED_CONSUMER_GROUP}"
        )
    if section.get("scale_topic") != EXPECTED_FANOUT_TOPIC:
        rejected.append(
            f"consumer_group_lag_refs.scale_topic must be {EXPECTED_FANOUT_TOPIC}"
        )
    lag_before = _int_value(section.get("lag_before"))
    lag_during = _int_value(section.get("lag_during"))
    lag_after = _int_value(section.get("lag_after"))
    if lag_before is None or lag_before < 0:
        rejected.append("consumer_group_lag_refs.lag_before must be zero or positive")
    if lag_during is None or lag_during <= 0:
        rejected.append("consumer_group_lag_refs.lag_during must be positive")
    if lag_after is None or lag_after < 0:
        rejected.append("consumer_group_lag_refs.lag_after must be zero or positive")
    if lag_before is not None and lag_during is not None and lag_during <= lag_before:
        rejected.append("consumer_group_lag_refs.lag_during must exceed lag_before")
    if lag_before is not None and lag_after is not None and lag_after > lag_before:
        rejected.append("consumer_group_lag_refs.lag_after must drain to lag_before or lower")
    return complete


def _validate_retry_to_dlq_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "retry_to_dlq_refs",
        section,
        REQUIRED_RETRY_DLQ_FIELDS,
        ("retry_transcript_ref", "dlq_consume_ref", "dead_letter_event_ref"),
        (
            "retry_transcript_sha256",
            "dlq_consume_sha256",
            "dead_letter_event_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("source_topic") != EXPECTED_FANOUT_TOPIC:
        rejected.append(f"retry_to_dlq_refs.source_topic must be {EXPECTED_FANOUT_TOPIC}")
    if section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"retry_to_dlq_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    max_retries = _int_value(section.get("max_retries"))
    retry_attempts = _int_value(section.get("retry_attempts"))
    dlq_records = _int_value(section.get("dlq_record_count"))
    if max_retries is None or max_retries < 1:
        rejected.append("retry_to_dlq_refs.max_retries must be a positive integer")
    if retry_attempts is None or retry_attempts < 1:
        rejected.append("retry_to_dlq_refs.retry_attempts must be a positive integer")
    if (
        retry_attempts is not None
        and max_retries is not None
        and retry_attempts < max_retries
    ):
        rejected.append("retry_to_dlq_refs.retry_attempts must meet or exceed max_retries")
    if dlq_records is None or dlq_records < 1:
        rejected.append("retry_to_dlq_refs.dlq_record_count must be positive")
    if section.get("terminal_event_type") != "translation.dead_letter.recorded":
        rejected.append(
            "retry_to_dlq_refs.terminal_event_type must be "
            "translation.dead_letter.recorded"
        )
    return complete


def _validate_result_fanout_reassembly_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "result_fanout_reassembly_refs",
        section,
        REQUIRED_FANOUT_REASSEMBLY_FIELDS,
        ("fanout_transcript_ref", "result_consume_ref", "reassembly_artifact_ref"),
        (
            "fanout_transcript_sha256",
            "result_consume_sha256",
            "reassembly_artifact_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("fanout_topic") != EXPECTED_FANOUT_TOPIC:
        rejected.append(
            f"result_fanout_reassembly_refs.fanout_topic must be {EXPECTED_FANOUT_TOPIC}"
        )
    if section.get("result_topic") != EXPECTED_RESULT_TOPIC:
        rejected.append(
            f"result_fanout_reassembly_refs.result_topic must be {EXPECTED_RESULT_TOPIC}"
        )
    expected_segments = _int_value(section.get("expected_segments"))
    produced_segments = _int_value(section.get("produced_segments"))
    consumed_results = _int_value(section.get("consumed_results"))
    reassembled_segments = _string_list(section.get("reassembled_segments"))
    if expected_segments is None or expected_segments < 1:
        rejected.append(
            "result_fanout_reassembly_refs.expected_segments must be positive"
        )
    if produced_segments != expected_segments:
        rejected.append(
            "result_fanout_reassembly_refs.produced_segments must match expected_segments"
        )
    if consumed_results != expected_segments:
        rejected.append(
            "result_fanout_reassembly_refs.consumed_results must match expected_segments"
        )
    if expected_segments is not None and len(reassembled_segments) != expected_segments:
        rejected.append(
            "result_fanout_reassembly_refs.reassembled_segments length must match "
            "expected_segments"
        )
    return complete


def _validate_current_commit_range_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "current_commit_range_refs",
        section,
        REQUIRED_COMMIT_RANGE_FIELDS,
        (
            "repository_remote_ref",
            "git_status_ref",
            "evidence_bundle_ref",
            "range_review_ref",
        ),
        ("git_status_sha256", "evidence_bundle_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete
    _validate_commit_binding_fields(
        "current_commit_range_refs",
        str(section.get("current_head_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "aggregate_ledger_refs",
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        (
            "aggregate_breakdown_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "phase_scorecard_ref",
            "strict_bhs_run_ref",
        ),
        (
            "aggregate_breakdown_sha256",
            "bhs_ledger_sha256",
            "ledger_integrity_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if section.get("aggregate_claims_official_bhs") is not False:
            rejected.append("aggregate_ledger_refs.aggregate_claims_official_bhs must be false")
        if section.get("aggregate_claims_claimable_100") is not False:
            rejected.append(
                "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false"
            )
    return complete


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "pr_check_refs",
        section,
        REQUIRED_PR_CHECK_FIELDS,
        (
            "pr_ref",
            "hosted_ci_check_ref",
            "pr_body_validation_ref",
            "strict_bhk_gate_check_ref",
            "review_ref",
        ),
        ("hosted_ci_check_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_command_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    _validate_status(
        "command_transcripts_digests",
        section.get("status"),
        mode=mode,
        rejected=rejected,
    )
    items = section.get("items")
    if not isinstance(items, list):
        missing.append("command_transcripts_digests.items")
        return False

    observed_names: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be an object")
            complete = False
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if _is_blank(item.get(field)):
                missing.append(f"{prefix}.{field}")
                complete = False
        name = str(item.get("name", "")).strip()
        if name:
            observed_names.add(name)
        if not _validate_ref(
            prefix,
            "command_ref",
            item.get("command_ref"),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
        if not _validate_ref(
            prefix,
            "transcript_ref",
            item.get("transcript_ref"),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
        for field in ("command_sha256", "transcript_sha256"):
            if not _validate_digest(
                prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        if mode == "packet":
            if item.get("digest_algorithm") != "sha256":
                rejected.append(f"{prefix}.digest_algorithm must be sha256")
            if item.get("expected_exit_code") != item.get("actual_exit_code"):
                rejected.append(
                    f"{prefix}.actual_exit_code must match expected_exit_code"
                )
            if item.get("redacted") is not True:
                rejected.append(f"{prefix}.redacted must be true")
            if not _parse_timestamp(str(item.get("captured_at", ""))):
                rejected.append(f"{prefix}.captured_at must be ISO-8601")

    for required_name in REQUIRED_COMMAND_NAMES - observed_names:
        missing.append(f"command_transcripts_digests.required_command.{required_name}")
        complete = False
    return complete


def _validate_independent_reviewer_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "independent_reviewer_refs",
        section,
        REQUIRED_REVIEWER_FIELDS,
        (
            "reviewer_identity_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "acceptance_artifact_ref",
            "acceptance_transcript_ref",
            "disproof_attempt_ref",
        ),
        ("acceptance_artifact_sha256", "acceptance_transcript_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if _is_placeholder_or_tbd(reviewer_id):
        rejected.append("independent_reviewer_refs.reviewer_id must identify a reviewer")
    if _is_placeholder_or_tbd(candidate_id):
        rejected.append(
            "independent_reviewer_refs.candidate_implementer_id must identify the candidate"
        )
    if reviewer_id.casefold() in BLOCKED_REVIEWER_IDS:
        rejected.append("independent_reviewer_refs.reviewer_id must not be self-review")
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append("independent_reviewer_refs.reviewer_id must not match implementer_id")
    if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
        rejected.append(
            "independent_reviewer_refs.reviewer_id must not match candidate_implementer_id"
        )
    if not _parse_timestamp(str(section.get("accepted_at", ""))):
        rejected.append("independent_reviewer_refs.accepted_at must be ISO-8601")
    return complete


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    ref_fields: tuple[str, ...],
    digest_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    separately_validated_fields = set(ref_fields) | set(digest_fields)
    for field in required_fields:
        if field not in separately_validated_fields and _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
            complete = False

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in ref_fields:
        if not _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
    for field in digest_fields:
        if not _validate_digest(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            complete = False
    if mode == "packet":
        for field in required_fields:
            if field.endswith("_at") and not _parse_timestamp(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must be ISO-8601")
    return complete


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    _validate_status_like_text(f"{prefix}.status", status, rejected=rejected)


def _validate_status_like_text(path: str, value: Any, *, rejected: list[str]) -> None:
    if _is_claiming_status(value):
        rejected.append(
            f"{path} must not claim ready, healthy, passed, score100, or claimability"
        )


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    ref = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not ref:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder_or_tbd(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template as evidence")
        return False
    if _is_local_or_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, fixture, "
            "sample, or fake evidence"
        )
        return False
    return True


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    digest = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not digest:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not _is_sha256(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")
        return False
    return True


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "helper_authenticates_reviewed_runtime_evidence",
        "local_shape_validation_can_raise_official_bhs",
    )
    true_fields = (
        "local_shape_validation_only",
        "template_is_not_evidence",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_mock_dev_refs",
        "require_independent_reviewer_acceptance",
    )
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in true_fields:
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_commit_binding_fields(
    prefix: str,
    commit_sha: str,
    commit_range: str,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_sha = commit_sha.strip()
    commit_range = commit_range.strip()
    if not _is_full_sha(commit_sha):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match current range")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range must bind current_head_sha")


def _require_topics(path: str, value: Any, *, missing: list[str]) -> bool:
    observed = set(_string_list(value))
    complete = True
    for topic in REQUIRED_TOPICS:
        if topic not in observed:
            missing.append(f"{path}.{topic}")
            complete = False
    return complete


def _reject_recursive_overclaims(
    value: Any,
    *,
    real_packet_mode: bool,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (lowered.endswith("status") or lowered.endswith("result")) and (
                _is_claiming_status(nested)
            ):
                rejected.append(
                    f"{nested_path} must not claim ready, healthy, passed, "
                    "score100, or claimability"
                )
            if isinstance(nested, str):
                if real_packet_mode and _is_placeholder_or_tbd(nested):
                    rejected.append(f"{nested_path} must not be a placeholder")
                if real_packet_mode and _is_template_ref(nested):
                    rejected.append(f"{nested_path} must not reference template evidence")
                if real_packet_mode and _should_scan_claim_language(lowered):
                    if CLAIMING_TEXT_PATTERN.search(nested):
                        rejected.append(
                            f"{nested_path} must not contain fake ready, healthy, "
                            "passed, score100, BHS 100, or claimable language"
                        )
            _reject_recursive_overclaims(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                real_packet_mode=real_packet_mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_runtime_refs_complete: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
    validated_evidence_families: list[str],
    scope: str,
) -> dict[str, Any]:
    broker = _mapping(payload.get("broker_runtime_refs"))
    topics = _mapping(payload.get("topic_describe_list_refs"))
    retention = _mapping(payload.get("retention_config_refs"))
    lag = _mapping(payload.get("consumer_group_lag_refs"))
    dlq = _mapping(payload.get("retry_to_dlq_refs"))
    fanout = _mapping(payload.get("result_fanout_reassembly_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_check = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("independent_reviewer_refs"))
    commit = _mapping(payload.get("current_commit_range_refs"))
    runtime_subject = _mapping(payload.get("runtime_subject"))
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": (
            "local shape validation only; real reviewed Kafka fanout runtime "
            "evidence is still required"
        ),
    }
    return Phase16KafkaFanoutRuntimeAcceptancePacketResult(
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
        supplied_runtime_refs_complete=supplied_runtime_refs_complete,
        validated_evidence_families=validated_evidence_families,
        missing=missing,
        rejected=rejected,
        current_commit_sha=str(
            commit.get("current_head_sha")
            or runtime_subject.get("current_head_sha", "")
        ),
        current_commit_range=str(
            commit.get("current_commit_range")
            or runtime_subject.get("reviewed_commit_range", "")
        ),
        broker_cluster_ref=str(broker.get("broker_cluster_ref", "")),
        topic_list_ref=str(topics.get("topic_list_ref", "")),
        topic_describe_ref=str(topics.get("topic_describe_ref", "")),
        retention_config_ref=str(retention.get("retention_config_ref", "")),
        consumer_group_lag_ref=str(lag.get("lag_summary_ref", "")),
        retry_to_dlq_ref=str(dlq.get("retry_transcript_ref", "")),
        result_fanout_reassembly_ref=str(fanout.get("reassembly_artifact_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_check.get("pr_ref", "")),
        independent_reviewer_ref=str(reviewer.get("acceptance_artifact_ref", "")),
        command_transcript_names=_command_names(
            payload.get("command_transcripts_digests")
        ),
        helper_claims_production_or_live_evidence=False,
        helper_authenticates_reviewed_runtime_evidence=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _command_names(value: Any) -> list[str]:
    section = _mapping(value)
    items = section.get("items")
    if not isinstance(items, list):
        return []
    names = []
    for item in items:
        if isinstance(item, Mapping):
            name = str(item.get("name", "")).strip()
            if name:
                names.append(name)
    return names


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return not value
    if isinstance(value, list | tuple | set):
        return not value
    return False


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if text.startswith("<") and text.endswith(">"):
        return True
    return any(marker in lowered for marker in ("placeholder", "path-to-", "todo", "tbd"))


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {"", "tbd", "todo", "unknown"}


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template.json" in lowered
        or ".template." in lowered
        or "docs/evidence-templates" in lowered
        or lowered.startswith("template://")
        or lowered in {"template_non_evidence", "template_placeholder"}
    )


def _is_local_or_mock_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if lowered.startswith(("dev://", "local://", "mock://", "file://")):
        return True
    if LOCAL_DEV_REF_PATTERN.search(text):
        return True
    parsed = urlparse(text)
    if parsed.scheme in {"http", "https"}:
        host = (parsed.hostname or "").casefold()
        return host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or host.endswith(
            ".local"
        )
    return False


def _is_sha256(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    if len(stripped) != 64:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 40:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True


def _parse_timestamp(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _should_scan_claim_language(key: str) -> bool:
    return any(
        marker in key
        for marker in (
            "claim_language",
            "health",
            "readiness",
            "review_statement",
            "statement",
            "summary",
        )
    )


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claims_claimable_100",
        "aggregate_claims_official_bhs",
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_claims_production_or_live_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "production_or_live_evidence_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "phase16_score_claimed",
        "production_live_score",
    }
