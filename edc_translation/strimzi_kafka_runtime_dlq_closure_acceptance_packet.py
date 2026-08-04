"""PHASE-35 Strimzi/Kafka runtime DLQ closure packet validation.

This module adds a local, fail-closed PHASE-35 acceptance lane for reviewed
Strimzi/Kafka fanout and DLQ runtime refs. It requires live Strimzi cluster
status, Kafka topic describe/list proof, consumer-group lag proof,
retry-to-DLQ proof, result consume proof, command transcript/digest refs,
aggregate/ledger refs, PR/check refs, and manual reviewer acceptance.

Validation is shape-only. It never contacts Kubernetes, Kafka, GitHub, ledgers,
CI, or reviewers. A valid supplied packet means the referenced artifacts are
ready for external review; it does not authenticate the refs, does not raise
official BHS, and never makes ``claimable_100`` true.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.strimzi_kafka_evidence import (
    EXPECTED_CONSUMER_GROUP,
    REQUIRED_TOPICS,
)


PHASE_ID = "PHASE-35"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 82
TEMPLATE_ARTIFACT_TYPE = (
    "phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase35.strimzi_kafka_runtime_dlq_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase35.strimzi_kafka_runtime_dlq_closure_acceptance_packet.v1"
)
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = (
    "local_strimzi_kafka_runtime_dlq_closure_acceptance_shape_only"
)
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "strimzi-kafka-runtime-dlq-closure-acceptance-packet.template.json"
)

EXPECTED_STRIMZI_RUNTIME_TYPE = "strimzi-kafka"
EXPECTED_FANOUT_TOPIC = "translation-segments"
EXPECTED_RESULT_TOPIC = "translation-results"
EXPECTED_DLQ_TOPIC = "translation-dlq"
EXPECTED_DEAD_LETTER_EVENT_TYPE = "translation.dead_letter.recorded"
EXPECTED_RESULT_EVENT_PREFIX = "translation.result."
MAX_RUNTIME_EVIDENCE_AGE = timedelta(hours=24)

APPROVED_ENVIRONMENTS = frozenset(
    {
        "approved_staging_strimzi_kafka",
        "approved_production_strimzi_kafka",
    }
)
REQUIRED_EVIDENCE_FAMILIES = (
    "live_strimzi_cluster_status",
    "topic_describe_list",
    "consumer_group_lag",
    "retry_to_dlq",
    "result_consume",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "manual_review_acceptance",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "kubectl_strimzi_cluster_status",
        "kafka_topic_list_describe",
        "kafka_consumer_group_lag",
        "retry_to_dlq",
        "result_consume",
        "current_commit_range_binding",
        "aggregate_ledger_binding",
        "pr_checks",
        "manual_review_acceptance",
        "redaction_scan",
    }
)
REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "freshness_checked_at",
    "official_bhs_score",
    "claimable_100",
    "brutal_honesty_kit",
    "reviewed_runtime_subject",
    "live_strimzi_cluster_status_refs",
    "topic_describe_list_refs",
    "consumer_group_lag_refs",
    "retry_to_dlq_proof_refs",
    "result_consume_proof_refs",
    "current_commit_range_refs",
    "command_transcripts_digests",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "manual_review_acceptance_refs",
    "redaction_scan_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "environment_kind",
    "namespace",
    "strimzi_cluster_name",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "acceptance_scope",
)
REQUIRED_STRIMZI_STATUS_FIELDS = (
    "status",
    "cluster_status_ref",
    "cluster_status_sha256",
    "kafka_resource_ref",
    "kafka_resource_sha256",
    "bootstrap_service_ref",
    "bootstrap_service_sha256",
    "operator_status_ref",
    "operator_status_sha256",
    "observed_runtime_type",
    "observed_cluster_name",
    "observed_namespace",
    "observed_bootstrap_service",
    "ready_condition_status",
    "kafka_status_observed_generation",
    "kafka_status_replicas",
    "captured_at",
)
REQUIRED_TOPIC_FIELDS = (
    "status",
    "topic_list_ref",
    "topic_list_sha256",
    "topic_describe_ref",
    "topic_describe_sha256",
    "kafkatopic_status_ref",
    "kafkatopic_status_sha256",
    "required_topics",
    "observed_topics",
    "observed_partitions",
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
    "retry_policy_ref",
    "retry_policy_sha256",
    "retry_transcript_ref",
    "retry_transcript_sha256",
    "dlq_consume_ref",
    "dlq_consume_sha256",
    "dead_letter_event_ref",
    "dead_letter_event_sha256",
    "max_retries",
    "attempts_observed",
    "dlq_record_count",
    "terminal_event_type",
    "terminal_failure_observed",
    "captured_at",
)
REQUIRED_RESULT_FIELDS = (
    "status",
    "fanout_topic",
    "result_topic",
    "produce_transcript_ref",
    "produce_transcript_sha256",
    "result_consume_ref",
    "result_consume_sha256",
    "result_event_ref",
    "result_event_sha256",
    "job_correlation_ref",
    "job_correlation_sha256",
    "produced_segments",
    "consumed_results",
    "result_event_type_prefix",
    "result_consume_verified",
    "captured_at",
)
REQUIRED_COMMIT_FIELDS = (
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
REQUIRED_COMMAND_SECTION_FIELDS = (
    "status",
    "coverage_manifest_ref",
    "coverage_manifest_sha256",
    "all_required_commands_present",
    "items",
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
REQUIRED_AGGREGATE_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "phase_scorecard_ref",
    "strict_bhs_run_ref",
    "strict_bhs_run_sha256",
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
    "captured_at",
)
REQUIRED_PR_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "pr_body_validation_ref",
    "strict_bhk_gate_check_ref",
    "review_ref",
    "captured_at",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "acceptance_artifact_ref",
    "acceptance_artifact_sha256",
    "acceptance_transcript_ref",
    "acceptance_transcript_sha256",
    "disproof_attempt_ref",
    "disproof_attempt_sha256",
    "reviewer_accepts_runtime_refs",
    "independent",
    "no_self_review",
    "reviewed_at",
)
REQUIRED_REDACTION_FIELDS = (
    "status",
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "scanned_refs",
    "scan_result",
    "no_credentials_or_secret_values",
    "reviewed_redaction",
    "captured_at",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "phase35_bhs_100_claimed",
    "production_or_live_evidence_claimed",
    "helper_authenticates_reviewed_runtime_evidence",
    "helper_verifies_artifact_existence",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_evidence",
    "reject_template_as_evidence",
    "reject_placeholders_as_evidence",
    "reject_mock_non_runtime_evidence",
    "require_manual_reviewer_acceptance",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "aggregate_refs_supplied",
        "current_head_refs_supplied",
        "lag_refs_supplied",
        "manual_review_acceptance_refs_supplied",
        "pr_refs_supplied",
        "redaction_scan_refs_supplied",
        "result_consume_refs_supplied",
        "retry_dlq_refs_supplied",
        "runtime_refs_supplied",
        "strimzi_status_refs_supplied",
        "topic_refs_supplied",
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
        "ok",
        "pass",
        "passed",
        "production_complete",
        "production_validated",
        "ready",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "success",
        "validated",
    }
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase35",
        "implementer",
        "same-agent",
        "self",
        "self-audit",
        "self-review",
        "tbd",
        "todo",
    }
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake|"
    r"minikube|kind-dev|test-only)($|[/\\_.:@-])",
    re.IGNORECASE,
)
NON_RUNTIME_REF_MARKERS = (
    "non-runtime",
    "source-inspection",
    "static-analysis",
    "template",
    "fixture",
    "sample",
    "mock",
    "fake",
)
RUNTIME_REF_SECTIONS = (
    "live_strimzi_cluster_status_refs",
    "topic_describe_list_refs",
    "consumer_group_lag_refs",
    "retry_to_dlq_proof_refs",
    "result_consume_proof_refs",
)
CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(ready for claim|score[-_ ]?100|bhs[-_ ]?100|claimable|"
    r"official_bhs_score\s*[:=]\s*100|production complete|"
    r"production[_ -]?validated)\b",
    re.IGNORECASE,
)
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
FORBIDDEN_SECRET_FIELD_NAMES = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "authorization",
        "bearer_token",
        "client_secret",
        "cookie",
        "credential",
        "credentials",
        "password",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_value",
        "session_key",
        "token",
    }
)
ALLOWED_SECRET_FIELD_NAMES = frozenset(
    {
        "no_credentials_or_secret_values",
        "redaction_scan_ref",
        "redaction_scan_refs",
        "redaction_scan_sha256",
    }
)

BHS_100_BLOCKERS = (
    "PHASE-35 Strimzi/Kafka runtime DLQ closure validation is local "
    "shape-only and cannot raise official BHS.",
    "Live Strimzi Kafka cluster status and bootstrap service refs must be "
    "reviewed against the current approved runtime namespace.",
    "Kafka topic describe/list refs must prove translation-jobs, "
    "translation-segments, translation-results, and translation-dlq exist on "
    "the reviewed Strimzi cluster.",
    "Consumer-group lag refs must prove edc-translation-workers before "
    "backlog, during fanout, and after drain.",
    "Retry-to-DLQ refs must prove a failed segment exhausts retries and lands "
    "in translation-dlq.",
    "Result consume refs must prove translation-results contains consumed "
    "result events for the same reviewed fanout run.",
    "Command transcripts, SHA-256 digests, aggregate/ledger refs, PR/check "
    "refs, and manual reviewer acceptance still require external "
    "authentication before any score movement is official.",
    "This helper rejects stale timestamps, placeholders, templates, mock or "
    "non-runtime refs, overclaim language, invalid digests, and self-review.",
    "official_bhs_score remains 0 and claimable_100 remains false.",
)


@dataclass(frozen=True)
class Phase35StrimziKafkaRuntimeDlqClosureAcceptancePacketResult:
    """Structured result for PHASE-35 Strimzi/Kafka runtime closure validation."""

    phase_id: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_runtime_dlq_closure_refs_complete: bool
    validated_evidence_families: list[str]
    missing: list[str]
    rejected: list[str]
    freshness_checked_at: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    environment_kind: str
    namespace: str
    strimzi_cluster_name: str
    strimzi_cluster_status_ref: str
    topic_list_ref: str
    topic_describe_ref: str
    consumer_group_lag_ref: str
    retry_to_dlq_ref: str
    result_consume_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    manual_reviewer_acceptance_ref: str
    reviewer_id: str
    command_transcript_names: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_claims_production_or_live_evidence: bool
    helper_authenticates_reviewed_runtime_evidence: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]


def phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the nonclaiming PHASE-35 runtime/DLQ closure contract."""

    return {
        "phase_id": PHASE_ID,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_runtime_type": EXPECTED_STRIMZI_RUNTIME_TYPE,
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_fanout_topic": EXPECTED_FANOUT_TOPIC,
        "expected_result_topic": EXPECTED_RESULT_TOPIC,
        "expected_dlq_topic": EXPECTED_DLQ_TOPIC,
        "max_runtime_evidence_age_seconds": int(
            MAX_RUNTIME_EVIDENCE_AGE.total_seconds()
        ),
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "requires_live_strimzi_cluster_status_refs": True,
        "requires_topic_describe_list_refs": True,
        "requires_consumer_group_lag_refs": True,
        "requires_retry_to_dlq_proof_refs": True,
        "requires_result_consume_proof_refs": True,
        "requires_command_transcripts_digests": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_manual_review_acceptance": True,
        "requires_freshness_checked_at": True,
        "rejects_stale_data": True,
        "rejects_placeholders_tbd": True,
        "rejects_template_as_evidence": True,
        "rejects_mock_non_runtime_evidence": True,
        "rejects_overclaims": True,
        "rejects_self_review": True,
        "shells_out": False,
        "runs_kafka_or_kubectl": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers()
        ),
    }


def phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return the checked-in non-evidence PHASE-35 packet template."""

    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-35 runtime/DLQ closure packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template(
        payload
    )


def load_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase35",
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-35 runtime/DLQ closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase35",
) -> dict[str, Any]:
    """Validate a supplied PHASE-35 runtime/DLQ closure packet shape.

    The function validates local structure only. It does not dereference refs,
    authenticate reviewers, query Strimzi, query Kafka, check PR status, or
    raise official BHS.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase35",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-35 runtime/DLQ packet."""

    result = validate_phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase_id": PHASE_ID,
        "status": (
            "runtime_dlq_closure_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "supplied_runtime_dlq_closure_refs_complete": result[
            "supplied_runtime_dlq_closure_refs_complete"
        ],
        "validated_evidence_families": result["validated_evidence_families"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "runtime_dlq_closure_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers()
        ),
    }


def phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until external review authenticates refs."""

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
            payload={},
            mode=mode,
            missing=[],
            rejected=[
                "PHASE-35 Strimzi/Kafka runtime DLQ closure packet must be a JSON object"
            ],
            validated_evidence_families=[],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    freshness_checked_at = _validate_freshness(
        payload.get("freshness_checked_at"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    subject = _mapping(payload.get("reviewed_runtime_subject"))
    _validate_subject(
        subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    strimzi_complete = _validate_strimzi_status(
        _mapping(payload.get("live_strimzi_cluster_status_refs")),
        subject=subject,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    topic_complete = _validate_topics(
        _mapping(payload.get("topic_describe_list_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    lag_complete = _validate_lag(
        _mapping(payload.get("consumer_group_lag_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    retry_complete = _validate_retry_to_dlq(
        _mapping(payload.get("retry_to_dlq_proof_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    result_complete = _validate_result_consume(
        _mapping(payload.get("result_consume_proof_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_commit_refs(
        _mapping(payload.get("current_commit_range_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    commands_complete = _validate_commands(
        _mapping(payload.get("command_transcripts_digests")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    review_complete = _validate_manual_review(
        _mapping(payload.get("manual_review_acceptance_refs")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_redaction_refs(
        _mapping(payload.get("redaction_scan_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "packet":
        if freshness_checked_at is not None:
            _reject_stale_runtime_timestamps(
                payload,
                checked_at=freshness_checked_at,
                rejected=rejected,
            )
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_disallowed_refs(payload, rejected=rejected)
        _reject_mock_non_runtime_refs(payload, rejected=rejected)
        _reject_recursive_overclaims(payload, rejected=rejected)
        _reject_secret_like_fields_and_values(payload, rejected=rejected)

    family_checks = {
        "live_strimzi_cluster_status": strimzi_complete,
        "topic_describe_list": topic_complete,
        "consumer_group_lag": lag_complete,
        "retry_to_dlq": retry_complete,
        "result_consume": result_complete,
        "command_transcripts_digests": commands_complete,
        "aggregate_ledger_refs": aggregate_complete,
        "pr_check_refs": pr_complete,
        "manual_review_acceptance": review_complete,
    }
    validated_families = [
        family
        for family, complete in family_checks.items()
        if complete and family in REQUIRED_EVIDENCE_FAMILIES
    ]
    return _result(
        payload=payload,
        mode=mode,
        missing=_dedupe(missing),
        rejected=_dedupe(rejected),
        validated_evidence_families=validated_families,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
            missing.append(field)

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for the template")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    else:
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("template_only") is not False:
            rejected.append("template must not be used as evidence")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("official_bhs_score") != 0:
        rejected.append("official_bhs_score must be 0")
    if payload.get("claimable_100") is not False:
        rejected.append("claimable_100 must be false")


def _validate_freshness(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> datetime | None:
    if _is_blank(value):
        missing.append("freshness_checked_at")
        return None
    text = str(value)
    if mode == "template":
        if not _is_placeholder(text):
            rejected.append("freshness_checked_at must be a placeholder in the template")
        return None
    parsed = _parse_timestamp(text)
    if parsed is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return None
    return _as_utc(parsed)


def _validate_bhk(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, REQUIRED_SUBJECT_FIELDS, "reviewed_runtime_subject", missing)
    if mode == "template":
        return

    environment = str(section.get("environment_kind", "")).strip()
    if environment not in APPROVED_ENVIRONMENTS:
        rejected.append(
            "reviewed_runtime_subject.environment_kind must be an approved "
            "Strimzi/Kafka runtime environment"
        )
    _validate_commit_binding(
        "reviewed_runtime_subject",
        str(section.get("current_head_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_timestamp(
        "reviewed_runtime_subject.generated_at",
        section.get("generated_at"),
        rejected,
    )


def _validate_strimzi_status(
    section: Mapping[str, Any],
    *,
    subject: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "live_strimzi_cluster_status_refs",
        section,
        REQUIRED_STRIMZI_STATUS_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("observed_runtime_type") != EXPECTED_STRIMZI_RUNTIME_TYPE:
        rejected.append(
            "live_strimzi_cluster_status_refs.observed_runtime_type must be "
            f"{EXPECTED_STRIMZI_RUNTIME_TYPE}"
        )
    if section.get("observed_cluster_name") != subject.get("strimzi_cluster_name"):
        rejected.append(
            "live_strimzi_cluster_status_refs.observed_cluster_name must match "
            "reviewed_runtime_subject.strimzi_cluster_name"
        )
    if section.get("observed_namespace") != subject.get("namespace"):
        rejected.append(
            "live_strimzi_cluster_status_refs.observed_namespace must match "
            "reviewed_runtime_subject.namespace"
        )
    if "kafka-bootstrap" not in str(section.get("observed_bootstrap_service", "")):
        rejected.append(
            "live_strimzi_cluster_status_refs.observed_bootstrap_service must "
            "reference the Strimzi kafka-bootstrap service"
        )
    if section.get("ready_condition_status") is not True:
        rejected.append(
            "live_strimzi_cluster_status_refs.ready_condition_status must be true"
        )
    if _int_value(section.get("kafka_status_observed_generation")) is None:
        rejected.append(
            "live_strimzi_cluster_status_refs.kafka_status_observed_generation "
            "must be an integer"
        )
    replicas = _int_value(section.get("kafka_status_replicas"))
    if replicas is None or replicas <= 0:
        rejected.append(
            "live_strimzi_cluster_status_refs.kafka_status_replicas must be positive"
        )
    _validate_timestamp(
        "live_strimzi_cluster_status_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_topics(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "topic_describe_list_refs",
        section,
        REQUIRED_TOPIC_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if not _require_topics("topic_describe_list_refs.observed_topics", section.get("observed_topics"), missing):
        complete = False
    if mode == "template":
        return complete

    if list(section.get("required_topics", [])) != list(REQUIRED_TOPICS):
        rejected.append("topic_describe_list_refs.required_topics must match PHASE-35")
    partitions = section.get("observed_partitions")
    if not isinstance(partitions, Mapping):
        rejected.append("topic_describe_list_refs.observed_partitions must be an object")
    else:
        for topic in REQUIRED_TOPICS:
            value = _int_value(partitions.get(topic))
            if value is None or value <= 0:
                rejected.append(
                    f"topic_describe_list_refs.observed_partitions.{topic} "
                    "must be positive"
                )
    _validate_timestamp(
        "topic_describe_list_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_lag(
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
    before = _int_value(section.get("lag_before"))
    during = _int_value(section.get("lag_during"))
    after = _int_value(section.get("lag_after"))
    if before is None or before < 0:
        rejected.append("consumer_group_lag_refs.lag_before must be zero or positive")
    if during is None or during <= 0:
        rejected.append("consumer_group_lag_refs.lag_during must be positive")
    if before is not None and during is not None and during <= before:
        rejected.append("consumer_group_lag_refs.lag_during must exceed lag_before")
    if after is None or after < 0:
        rejected.append("consumer_group_lag_refs.lag_after must be zero or positive")
    if before is not None and after is not None and after > before:
        rejected.append("consumer_group_lag_refs.lag_after must drain to lag_before")
    _validate_timestamp(
        "consumer_group_lag_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_retry_to_dlq(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "retry_to_dlq_proof_refs",
        section,
        REQUIRED_RETRY_DLQ_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("source_topic") != EXPECTED_FANOUT_TOPIC:
        rejected.append(f"retry_to_dlq_proof_refs.source_topic must be {EXPECTED_FANOUT_TOPIC}")
    if section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"retry_to_dlq_proof_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    max_retries = _int_value(section.get("max_retries"))
    attempts = _int_value(section.get("attempts_observed"))
    if max_retries is None or max_retries <= 0:
        rejected.append("retry_to_dlq_proof_refs.max_retries must be positive")
    if attempts is None or attempts <= 0:
        rejected.append("retry_to_dlq_proof_refs.attempts_observed must be positive")
    if attempts is not None and max_retries is not None and attempts < max_retries:
        rejected.append(
            "retry_to_dlq_proof_refs.attempts_observed must meet max_retries"
        )
    count = _int_value(section.get("dlq_record_count"))
    if count is None or count <= 0:
        rejected.append("retry_to_dlq_proof_refs.dlq_record_count must be positive")
    if section.get("terminal_event_type") != EXPECTED_DEAD_LETTER_EVENT_TYPE:
        rejected.append(
            "retry_to_dlq_proof_refs.terminal_event_type must be "
            f"{EXPECTED_DEAD_LETTER_EVENT_TYPE}"
        )
    if section.get("terminal_failure_observed") is not True:
        rejected.append(
            "retry_to_dlq_proof_refs.terminal_failure_observed must be true"
        )
    _validate_timestamp(
        "retry_to_dlq_proof_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_result_consume(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "result_consume_proof_refs",
        section,
        REQUIRED_RESULT_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    if section.get("fanout_topic") != EXPECTED_FANOUT_TOPIC:
        rejected.append(
            f"result_consume_proof_refs.fanout_topic must be {EXPECTED_FANOUT_TOPIC}"
        )
    if section.get("result_topic") != EXPECTED_RESULT_TOPIC:
        rejected.append(
            f"result_consume_proof_refs.result_topic must be {EXPECTED_RESULT_TOPIC}"
        )
    produced = _int_value(section.get("produced_segments"))
    consumed = _int_value(section.get("consumed_results"))
    if produced is None or produced <= 0:
        rejected.append("result_consume_proof_refs.produced_segments must be positive")
    if consumed is None or consumed <= 0:
        rejected.append("result_consume_proof_refs.consumed_results must be positive")
    if produced is not None and consumed is not None and consumed < produced:
        rejected.append(
            "result_consume_proof_refs.consumed_results must cover produced_segments"
        )
    if section.get("result_event_type_prefix") != EXPECTED_RESULT_EVENT_PREFIX:
        rejected.append(
            "result_consume_proof_refs.result_event_type_prefix must be "
            f"{EXPECTED_RESULT_EVENT_PREFIX}"
        )
    if section.get("result_consume_verified") is not True:
        rejected.append(
            "result_consume_proof_refs.result_consume_verified must be true"
        )
    _validate_timestamp(
        "result_consume_proof_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_commit_refs(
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
        REQUIRED_COMMIT_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete
    _validate_commit_binding(
        "current_commit_range_refs",
        str(section.get("current_head_sha", "")),
        str(section.get("current_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_timestamp(
        "current_commit_range_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_commands(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "command_transcripts_digests",
        section,
        REQUIRED_COMMAND_SECTION_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("command_transcripts_digests.items")
        return False
    names: set[str] = set()
    for index, item_value in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        item = _mapping(item_value)
        _require_fields(item, REQUIRED_COMMAND_ITEM_FIELDS, prefix, missing)
        _validate_status_like_text(f"{prefix}.name", item.get("name"), rejected)
        _validate_ref_fields(prefix, item, mode=mode, missing=missing, rejected=rejected)
        _validate_digest_fields(prefix, item, mode=mode, missing=missing, rejected=rejected)
        name = str(item.get("name", "")).strip()
        if name:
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
        _validate_timestamp(f"{prefix}.captured_at", item.get("captured_at"), rejected)

    for required in REQUIRED_COMMAND_NAMES.difference(names):
        missing.append(f"command_transcripts_digests.items.{required}")
        complete = False
    for unknown in names.difference(REQUIRED_COMMAND_NAMES):
        rejected.append(f"command_transcripts_digests.items.{unknown} is not required")
    if mode == "packet" and section.get("all_required_commands_present") is not True:
        rejected.append(
            "command_transcripts_digests.all_required_commands_present must be true"
        )
    return complete


def _validate_aggregate_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "aggregate_ledger_refs",
        section,
        REQUIRED_AGGREGATE_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_official_bhs must be false")
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_claimable_100 must be false")
    _validate_timestamp(
        "aggregate_ledger_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    return complete


def _validate_pr_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "pr_check_refs",
        section,
        REQUIRED_PR_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _validate_timestamp("pr_check_refs.captured_at", section.get("captured_at"), rejected)
    return complete


def _validate_manual_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "manual_review_acceptance_refs",
        section,
        REQUIRED_MANUAL_REVIEW_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return complete

    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if _is_placeholder_or_tbd(reviewer_id):
        rejected.append(
            "manual_review_acceptance_refs.reviewer_id must identify a reviewer"
        )
    if reviewer_id.casefold() in BLOCKED_REVIEWER_IDS:
        rejected.append(
            "manual_review_acceptance_refs.reviewer_id must not be self-review"
        )
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append(
            "manual_review_acceptance_refs.reviewer_id must not match implementer_id"
        )
    if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
        rejected.append(
            "manual_review_acceptance_refs.reviewer_id must not match "
            "candidate_implementer_id"
        )
    if section.get("reviewer_accepts_runtime_refs") is not True:
        rejected.append(
            "manual_review_acceptance_refs.reviewer_accepts_runtime_refs must be true"
        )
    if section.get("independent") is not True:
        rejected.append("manual_review_acceptance_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("manual_review_acceptance_refs.no_self_review must be true")
    _validate_timestamp(
        "manual_review_acceptance_refs.reviewed_at",
        section.get("reviewed_at"),
        rejected,
    )
    return complete


def _validate_redaction_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "redaction_scan_refs",
        section,
        REQUIRED_REDACTION_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    scanned_refs = section.get("scanned_refs")
    if not isinstance(scanned_refs, list) or not scanned_refs:
        missing.append("redaction_scan_refs.scanned_refs")
        complete = False
    elif mode == "template":
        for index, item in enumerate(scanned_refs):
            if not _is_placeholder(str(item)):
                rejected.append(
                    f"redaction_scan_refs.scanned_refs[{index}] must be a "
                    "placeholder in the template"
                )
    else:
        for index, item in enumerate(scanned_refs):
            _validate_ref_value(
                f"redaction_scan_refs.scanned_refs[{index}]",
                item,
                mode=mode,
                missing=missing,
                rejected=rejected,
            )
        if section.get("scan_result") not in {"clean", "passed_no_secrets"}:
            rejected.append("redaction_scan_refs.scan_result must be clean")
        if section.get("no_credentials_or_secret_values") is not True:
            rejected.append(
                "redaction_scan_refs.no_credentials_or_secret_values must be true"
            )
        if section.get("reviewed_redaction") is not True:
            rejected.append("redaction_scan_refs.reviewed_redaction must be true")
        _validate_timestamp(
            "redaction_scan_refs.captured_at",
            section.get("captured_at"),
            rejected,
        )
    return complete


def _validate_guardrails(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(section, REQUIRED_GUARDRAIL_FIELDS, "claimability_guardrails", missing)
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "phase35_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
    )
    true_fields = (
        "local_shape_validation_only",
        "reject_template_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_mock_non_runtime_evidence",
        "require_manual_reviewer_acceptance",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not [item for item in value if str(item).strip()]:
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    _require_fields(section, required_fields, prefix, missing)
    if not _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected):
        complete = False
    if not _validate_ref_fields(prefix, section, mode=mode, missing=missing, rejected=rejected):
        complete = False
    if not _validate_digest_fields(prefix, section, mode=mode, missing=missing, rejected=rejected):
        complete = False
    return complete


def _validate_ref_fields(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    for key, value in section.items():
        if key.endswith("_ref"):
            path = f"{prefix}.{key}"
            if not _validate_ref_value(
                path,
                value,
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
    return complete


def _validate_ref_value(
    path: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    text = str(value or "").strip()
    if not text:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(text):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder_or_tbd(text):
        rejected.append(f"{path} must reference a real current runtime artifact")
        return False
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template as evidence")
        return False
    if _is_local_or_mock_ref(text):
        rejected.append(f"{path} must not reference local/mock/dev/test evidence")
        return False
    if _is_non_runtime_ref(path, text):
        rejected.append(f"{path} must reference runtime evidence")
        return False
    return True


def _validate_digest_fields(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    for key, value in section.items():
        if not key.endswith("_sha256"):
            continue
        path = f"{prefix}.{key}"
        text = str(value or "").strip()
        if not text:
            missing.append(path)
            complete = False
        elif mode == "template":
            if not _is_placeholder(text):
                rejected.append(f"{path} must be a placeholder in the template")
                complete = False
        elif not _is_sha256(text):
            rejected.append(f"{path} must be a 64-character hex SHA-256")
            complete = False
    return complete


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> bool:
    status = str(value or "").strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    valid = True
    if status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
        valid = False
    _validate_status_like_text(f"{prefix}.status", status, rejected)
    return valid


def _validate_status_like_text(path: str, value: Any, rejected: list[str]) -> None:
    if _is_claiming_status(value):
        rejected.append(f"{path} must be nonclaiming")


def _validate_commit_binding(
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


def _require_topics(path: str, value: Any, missing: list[str]) -> bool:
    observed = set(_string_list(value))
    complete = True
    for topic in REQUIRED_TOPICS:
        if topic not in observed:
            missing.append(f"{path}.{topic}")
            complete = False
    return complete


def _require_fields(
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in required_fields:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}" if prefix else field)


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> None:
    if _parse_timestamp(str(value or "")) is None:
        rejected.append(f"{path} must be ISO-8601")


def _reject_stale_runtime_timestamps(
    value: Any,
    *,
    checked_at: datetime,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered != "freshness_checked_at" and (
                lowered.endswith("_at") or lowered == "generated_at"
            ):
                timestamp = _parse_timestamp(str(nested))
                if timestamp is None:
                    rejected.append(f"{nested_path} must be ISO-8601 for freshness")
                else:
                    _reject_stale_timestamp(
                        nested_path,
                        timestamp,
                        checked_at=checked_at,
                        rejected=rejected,
                    )
            _reject_stale_runtime_timestamps(
                nested,
                checked_at=checked_at,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_stale_runtime_timestamps(
                nested,
                checked_at=checked_at,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_stale_timestamp(
    path: str,
    timestamp: datetime,
    *,
    checked_at: datetime,
    rejected: list[str],
) -> None:
    observed = _as_utc(timestamp)
    if observed > checked_at:
        rejected.append(f"{path} must not be later than freshness_checked_at")
    elif checked_at - observed > MAX_RUNTIME_EVIDENCE_AGE:
        rejected.append(f"{path} is stale for PHASE-35 runtime DLQ closure packet")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if path == "remaining_blockers" or path.startswith("remaining_blockers["):
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder_or_tbd(value):
        rejected.append(f"{path} must not be placeholder or TBD")


def _reject_disallowed_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_disallowed_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_disallowed_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and path.endswith("_ref"):
        if _is_local_or_mock_ref(value) or _is_template_ref(value):
            rejected.append(f"{path} must not reference local/mock/template evidence")


def _reject_mock_non_runtime_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_mock_non_runtime_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_mock_non_runtime_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and path.endswith("_ref") and _is_non_runtime_ref(path, value):
        rejected.append(f"{path} must reference runtime evidence")


def _reject_recursive_overclaims(
    value: Any,
    *,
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
            if lowered in _score_claim_keys() and _int_value(nested) not in (None, 0):
                rejected.append(f"{nested_path} must be 0")
            if (lowered.endswith("status") or lowered.endswith("result")) and (
                _is_claiming_status(nested)
            ):
                rejected.append(f"{nested_path} must be nonclaiming")
            if isinstance(nested, str) and _should_scan_claim_language(lowered):
                if CLAIM_LANGUAGE_PATTERN.search(nested):
                    rejected.append(
                        f"{nested_path} must not contain BHS 100, claimable, "
                        "or production-complete language"
                    )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_fields_and_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key).casefold()
            nested_path = f"{path}.{key}" if path else str(key)
            if (
                key_text in FORBIDDEN_SECRET_FIELD_NAMES
                and key_text not in ALLOWED_SECRET_FIELD_NAMES
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_fields_and_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_fields_and_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    payload: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_evidence_families: list[str],
) -> dict[str, Any]:
    no_findings = not missing and not rejected
    packet_valid = mode == "packet" and no_findings
    template_valid = mode == "template" and no_findings
    if packet_valid:
        validated_evidence_families = list(REQUIRED_EVIDENCE_FAMILIES)

    subject = _mapping(payload.get("reviewed_runtime_subject"))
    strimzi = _mapping(payload.get("live_strimzi_cluster_status_refs"))
    topics = _mapping(payload.get("topic_describe_list_refs"))
    lag = _mapping(payload.get("consumer_group_lag_refs"))
    retry = _mapping(payload.get("retry_to_dlq_proof_refs"))
    result = _mapping(payload.get("result_consume_proof_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr = _mapping(payload.get("pr_check_refs"))
    review = _mapping(payload.get("manual_review_acceptance_refs"))
    commit = _mapping(payload.get("current_commit_range_refs"))
    return asdict(
        Phase35StrimziKafkaRuntimeDlqClosureAcceptancePacketResult(
            phase_id=PHASE_ID,
            template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
            packet_artifact_type=PACKET_ARTIFACT_TYPE,
            template_schema_version=(TEMPLATE_SCHEMA_VERSION),
            packet_schema_version=(PACKET_SCHEMA_VERSION),
            template_shape_valid=template_valid,
            packet_shape_valid=packet_valid,
            supplied_runtime_dlq_closure_refs_complete=packet_valid,
            validated_evidence_families=list(validated_evidence_families),
            missing=list(missing),
            rejected=list(rejected),
            freshness_checked_at=str(payload.get("freshness_checked_at", "")),
            reviewed_commit_sha=str(
                commit.get("current_head_sha") or subject.get("current_head_sha", "")
            ),
            reviewed_commit_range=str(
                commit.get("current_commit_range")
                or subject.get("reviewed_commit_range", "")
            ),
            environment_kind=str(subject.get("environment_kind", "")),
            namespace=str(subject.get("namespace", "")),
            strimzi_cluster_name=str(subject.get("strimzi_cluster_name", "")),
            strimzi_cluster_status_ref=str(strimzi.get("cluster_status_ref", "")),
            topic_list_ref=str(topics.get("topic_list_ref", "")),
            topic_describe_ref=str(topics.get("topic_describe_ref", "")),
            consumer_group_lag_ref=str(lag.get("lag_summary_ref", "")),
            retry_to_dlq_ref=str(retry.get("retry_transcript_ref", "")),
            result_consume_ref=str(result.get("result_consume_ref", "")),
            aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
            bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
            pr_ref=str(pr.get("pr_ref", "")),
            manual_reviewer_acceptance_ref=str(
                review.get("acceptance_artifact_ref", "")
            ),
            reviewer_id=str(review.get("reviewer_id", "")),
            command_transcript_names=_command_names(
                _mapping(payload.get("command_transcripts_digests")).get("items")
            ),
            official_bhs_score=0,
            claimable_100=False,
            claimable_bhs_100=False,
            helper_claims_production_or_live_evidence=False,
            helper_authenticates_reviewed_runtime_evidence=False,
            local_shape_validation_can_raise_official_bhs=False,
            remaining_blockers_for_bhs_100=(
                phase35_strimzi_kafka_runtime_dlq_closure_acceptance_packet_blockers()
            ),
        )
    )




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _command_names(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    names: list[str] = []
    for item in value:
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
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _is_placeholder(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    if text.startswith("<") and text.endswith(">"):
        return True
    return any(marker in lowered for marker in ("placeholder", "path-to-", "todo", "tbd"))


def _is_placeholder_or_tbd(value: str) -> bool:
    lowered = value.strip().casefold()
    return _is_placeholder(value) or lowered in {"", "replace-me", "tbd", "todo", "unknown"}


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


def _is_non_runtime_ref(path: str, value: str) -> bool:
    prefix = path.split(".", 1)[0]
    if prefix not in RUNTIME_REF_SECTIONS:
        return False
    lowered = value.casefold()
    return any(marker in lowered for marker in NON_RUNTIME_REF_MARKERS)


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


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _should_scan_claim_language(key: str) -> bool:
    return any(
        marker in key
        for marker in (
            "claim_language",
            "decision",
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
        "phase35_bhs_100_claimed",
        "production_or_live_evidence_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "phase35_score_claimed",
        "production_live_score",
        "score",
    }


def _dedupe(values: list[Any]) -> list[str]:
    deduped: list[str] = []
    for value in values:
        text = str(value)
        if text not in deduped:
            deduped.append(text)
    return deduped
