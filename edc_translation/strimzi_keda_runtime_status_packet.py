"""PHASE-18 Strimzi/KEDA runtime status packet validation.

This module validates a local, typed runtime status packet shape for PHASE-18.
It requires refs for live Strimzi topics, Kafka/KafkaTopic status, consumer
lag, KEDA status/events, scale out/in, DLQ binding, current commit/range,
cluster identity, PR/checks, aggregate/ledger, command transcripts, redaction
scan, and independent review.

Validation is shape-only and fail-closed. It does not contact Kubernetes,
Kafka, KEDA, GitHub, or reviewers; it also cannot raise official BHS or make
``claimable_100`` true.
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


PHASE_ID = "PHASE-18"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 72
TEMPLATE_ARTIFACT_TYPE = "phase18_strimzi_keda_runtime_status_packet_template"
PACKET_ARTIFACT_TYPE = "phase18_strimzi_keda_runtime_status_packet"
TEMPLATE_SCHEMA_VERSION = "phase18.strimzi_keda_runtime_status_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase18.strimzi_keda_runtime_status_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_runtime_status_packet_shape_only"

EXPECTED_CONSUMER_GROUP = "edc-translation-workers"
EXPECTED_DLQ_TOPIC = "translation-dlq"
REQUIRED_TOPICS = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)
REQUIRED_EVIDENCE_FAMILIES = (
    "live_topic_creation",
    "strimzi_kafka_status",
    "consumer_group_lag",
    "keda_scaledobject_status_events",
    "scale_out",
    "scale_in",
    "dlq_topic_binding",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "topic_creation",
        "strimzi_status",
        "consumer_group_lag",
        "keda_status_events",
        "scale_out",
        "scale_in",
        "dlq_binding",
        "cluster_identity",
        "current_commit_range_binding",
        "pr_checks",
        "aggregate_ledger_binding",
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
    "brutal_honesty_kit",
    "runtime_subject",
    "cluster_identity_refs",
    "current_commit_range_refs",
    "live_topic_creation_refs",
    "strimzi_status_refs",
    "consumer_group_lag_refs",
    "keda_status_event_refs",
    "scale_evidence_refs",
    "dlq_topic_binding_refs",
    "pr_check_refs",
    "aggregate_ledger_refs",
    "command_transcripts_digests",
    "redaction_scan_refs",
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
REQUIRED_CLUSTER_IDENTITY_FIELDS = (
    "status",
    "cluster_context_ref",
    "cluster_uid_ref",
    "namespace_ref",
    "strimzi_operator_ref",
    "keda_operator_ref",
    "identity_artifact_sha256",
    "captured_at",
)
REQUIRED_LIVE_TOPIC_FIELDS = (
    "status",
    "topic_creation_command_ref",
    "topic_creation_transcript_ref",
    "topic_creation_transcript_sha256",
    "topic_list_ref",
    "topic_list_sha256",
    "kafkatopic_manifest_ref",
    "kafkatopic_manifest_sha256",
    "required_topics",
    "observed_topics",
    "captured_at",
)
REQUIRED_STRIMZI_STATUS_FIELDS = (
    "status",
    "kafka_status_ref",
    "kafka_status_sha256",
    "kafkatopic_status_ref",
    "kafkatopic_status_sha256",
    "operator_log_ref",
    "operator_log_sha256",
    "observed_kafka_cluster",
    "observed_kafkatopics",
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
    "observed_topics",
    "captured_at",
)
REQUIRED_KEDA_FIELDS = (
    "status",
    "scaledobject_name",
    "trigger_type",
    "scaledobject_status_ref",
    "scaledobject_status_sha256",
    "scaledobject_events_ref",
    "scaledobject_events_sha256",
    "scaler_metrics_ref",
    "scaler_metrics_sha256",
    "captured_at",
)
REQUIRED_SCALE_FIELDS = (
    "status",
    "scale_target_ref",
    "scale_out_ref",
    "scale_out_sha256",
    "scale_in_ref",
    "scale_in_sha256",
    "replica_history_ref",
    "replica_history_sha256",
    "deployment_ref",
    "deployment_sha256",
    "captured_at",
)
REQUIRED_DLQ_FIELDS = (
    "status",
    "dlq_topic",
    "dlq_topic_ref",
    "dlq_topic_sha256",
    "dlq_binding_ref",
    "dlq_binding_sha256",
    "dlq_consume_ref",
    "dlq_consume_sha256",
    "dead_letter_event_ref",
    "dead_letter_event_sha256",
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
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "scanned_refs",
    "scan_result",
    "no_secret_like_keys_found",
    "scanner_version",
    "scanned_at",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_independence_ref",
    "reviewer_separation_ref",
    "review_artifact_ref",
    "review_artifact_sha256",
    "review_transcript_ref",
    "review_transcript_sha256",
    "disproof_attempt_ref",
    "reviewed_at",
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
    "require_independent_review",
)

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "cluster_refs_supplied",
        "digest_refs_supplied",
        "external_review_pending",
        "real_ref_supplied",
        "redaction_refs_supplied",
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
REDACTION_CLEAN_RESULTS = frozenset({"clean", "no-secrets-found", "reviewed-clean"})
LOCAL_DEV_ENVIRONMENTS = frozenset(
    {"dev", "development", "kind", "local", "localhost", "mock", "test"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {
        "candidate",
        "codex-worker-phase18",
        "implementer",
        "self",
        "self-audit",
        "self-review",
        "same-agent",
        "tbd",
        "todo",
    }
)
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset({"no_secret_like_keys_found"})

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
    "Local PHASE-18 runtime status packet validation is shape-only and cannot "
    "raise official BHS.",
    "Live topic creation refs must be captured from the target Strimzi cluster "
    "for all required translation topics.",
    "Strimzi Kafka and KafkaTopic status refs must be reviewed and bound to "
    "the current commit/range.",
    "Consumer group lag refs must prove backlog, threshold crossing, and drain "
    "for edc-translation-workers.",
    "KEDA ScaledObject status and event refs must prove Kafka-triggered scale "
    "activity.",
    "Scale-out and scale-in refs must prove worker replica movement under KEDA.",
    "DLQ topic binding refs must prove terminal failed messages reach "
    "translation-dlq through the deployed runtime path.",
    "Cluster identity, PR/check, aggregate/ledger, command transcript, digest, "
    "redaction, and independent reviewer refs must be externally reviewed.",
    "Official BHS and claimability remain blocked until real reviewed "
    "Strimzi/KEDA runtime evidence exists.",
)


@dataclass(frozen=True)
class Phase18StrimziKedaRuntimeStatusPacketResult:
    """Structured result for PHASE-18 runtime status packet validation."""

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
    cluster_context_ref: str
    topic_creation_ref: str
    strimzi_kafka_status_ref: str
    strimzi_kafkatopic_status_ref: str
    consumer_group_lag_ref: str
    keda_scaledobject_status_ref: str
    keda_scaledobject_events_ref: str
    scale_out_ref: str
    scale_in_ref: str
    dlq_binding_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    redaction_scan_ref: str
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


def phase18_strimzi_keda_runtime_status_packet_contract() -> dict[str, Any]:
    """Return the PHASE-18 runtime status packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "scope": "strimzi_keda_runtime_status_packet_shape_validation",
        "shells_out": False,
        "runs_kubectl_or_kafka": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_dlq_topic": EXPECTED_DLQ_TOPIC,
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "requires_live_topic_creation_refs": True,
        "requires_strimzi_kafka_status_refs": True,
        "requires_consumer_group_lag_refs": True,
        "requires_keda_scaledobject_status_events_refs": True,
        "requires_scale_out_scale_in_refs": True,
        "requires_dlq_topic_binding_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_cluster_identity_refs": True,
        "requires_pr_check_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_command_transcripts_digests": True,
        "requires_redaction_scan_refs": True,
        "requires_independent_reviewer_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_ready_healthy_passed_score100_claimable_language": True,
        "rejects_local_mock_dev_refs_as_final_cluster_proof": True,
        "rejects_missing_topic_lag_keda_scale_dlq_families": True,
        "rejects_invalid_digests": True,
        "rejects_stale_commit_or_range": True,
        "rejects_secret_like_keys": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_reviewed_runtime_evidence": 0,
        "claimable_100_without_real_reviewed_runtime_evidence": False,
        "remaining_blockers_for_bhs_100": (
            phase18_strimzi_keda_runtime_status_packet_blockers()
        ),
    }


def load_phase18_strimzi_keda_runtime_status_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-18 runtime packet template as non-evidence."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase18_strimzi_keda_runtime_status_packet_template(payload)


def validate_phase18_strimzi_keda_runtime_status_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-18 runtime packet template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase18_strimzi_keda_runtime_status_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase18",
) -> dict[str, Any]:
    """Validate a supplied PHASE-18 runtime packet shape.

    A valid packet only means the required refs and digests are present for
    external review. This helper still returns ``official_bhs_score=0`` and
    ``claimable_100=false``.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase18_strimzi_keda_runtime_status_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase18",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-18 runtime packet."""

    result = validate_phase18_strimzi_keda_runtime_status_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "runtime_refs_supplied_for_external_review"
        if result["packet_shape_valid"]
        else "blocked",
        "supplied_runtime_refs_complete": result["supplied_runtime_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "runtime_status_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase18_strimzi_keda_runtime_status_packet_blockers()
        ),
    }


def phase18_strimzi_keda_runtime_status_packet_blockers() -> list[str]:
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
            rejected=["PHASE-18 Strimzi/KEDA runtime status packet must be a JSON object"],
            validated_evidence_families=[],
            scope=f"phase18_strimzi_keda_runtime_status_packet_{mode}_validation",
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

    cluster_complete = _validate_ref_digest_section(
        "cluster_identity_refs",
        _mapping(payload.get("cluster_identity_refs")),
        REQUIRED_CLUSTER_IDENTITY_FIELDS,
        (
            "cluster_context_ref",
            "cluster_uid_ref",
            "namespace_ref",
            "strimzi_operator_ref",
            "keda_operator_ref",
        ),
        ("identity_artifact_sha256",),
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
    topic_complete = _validate_live_topic_creation_refs(
        _mapping(payload.get("live_topic_creation_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    strimzi_complete = _validate_strimzi_status_refs(
        _mapping(payload.get("strimzi_status_refs")),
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
    keda_complete = _validate_keda_status_event_refs(
        _mapping(payload.get("keda_status_event_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    scale_complete = _validate_scale_evidence_refs(
        _mapping(payload.get("scale_evidence_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    dlq_complete = _validate_dlq_topic_binding_refs(
        _mapping(payload.get("dlq_topic_binding_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_ref_digest_section(
        "pr_check_refs",
        _mapping(payload.get("pr_check_refs")),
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
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    commands_complete = _validate_command_transcripts_digests(
        _mapping(payload.get("command_transcripts_digests")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_scan_refs(
        _mapping(payload.get("redaction_scan_refs")),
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

    if topic_complete:
        validated_families.append("live_topic_creation")
    if strimzi_complete:
        validated_families.append("strimzi_kafka_status")
    if lag_complete:
        validated_families.append("consumer_group_lag")
    if keda_complete:
        validated_families.append("keda_scaledobject_status_events")
    if scale_complete:
        validated_families.extend(["scale_out", "scale_in"])
    if dlq_complete:
        validated_families.append("dlq_topic_binding")

    if mode == "packet":
        for family in REQUIRED_EVIDENCE_FAMILIES:
            if family not in validated_families:
                missing.append(f"evidence_family.{family}")

    _reject_recursive_overclaims(
        payload,
        real_packet_mode=mode == "packet",
        rejected=rejected,
    )
    _reject_secret_like_keys(payload, rejected=rejected)

    supplied_runtime_refs_complete = all(
        (
            cluster_complete,
            commit_complete,
            topic_complete,
            strimzi_complete,
            lag_complete,
            keda_complete,
            scale_complete,
            dlq_complete,
            pr_complete,
            aggregate_complete,
            commands_complete,
            redaction_complete,
            reviewer_complete,
        )
    )

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=supplied_runtime_refs_complete
        and packet_shape_valid,
        payload=payload,
        missing=missing,
        rejected=rejected,
        validated_evidence_families=validated_families,
        scope=f"phase18_strimzi_keda_runtime_status_packet_{mode}_validation",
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

    template_only = payload.get("template_only") is True
    packet_mode = payload.get("template_only") is False

    if mode == "template":
        if not template_only:
            rejected.append("template_only must be true for the template")
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
        if _is_blank(payload.get("template_notice")):
            missing.append("template_notice")
    else:
        if template_only or payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
            rejected.append(
                "Strimzi/KEDA runtime status packet template must not be used as evidence"
            )
        if not packet_mode:
            rejected.append("template_only must be false for supplied runtime packets")
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
        if "template_notice" in payload:
            rejected.append("template_notice is not allowed in supplied runtime packets")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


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

    _validate_status_like_text(
        "runtime_subject.binding_status",
        section.get("binding_status"),
        rejected=rejected,
    )

    if mode == "template":
        return

    environment = str(section.get("environment", "")).strip().casefold()
    if environment in LOCAL_DEV_ENVIRONMENTS:
        rejected.append("runtime_subject.environment must not be local, dev, mock, or test")
    _validate_commit_binding_fields(
        "runtime_subject",
        str(section.get("current_head_sha", "")),
        str(section.get("reviewed_commit_range", "")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if not _parse_timestamp(str(section.get("generated_at", ""))):
        rejected.append("runtime_subject.generated_at must be ISO-8601")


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
    if mode == "packet":
        _validate_commit_binding_fields(
            "current_commit_range_refs",
            str(section.get("current_head_sha", "")),
            str(section.get("current_commit_range", "")),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return complete


def _validate_live_topic_creation_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "live_topic_creation_refs",
        section,
        REQUIRED_LIVE_TOPIC_FIELDS,
        (
            "topic_creation_command_ref",
            "topic_creation_transcript_ref",
            "topic_list_ref",
            "kafkatopic_manifest_ref",
        ),
        (
            "topic_creation_transcript_sha256",
            "topic_list_sha256",
            "kafkatopic_manifest_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _require_topics(
            "live_topic_creation_refs.required_topics",
            section.get("required_topics"),
            missing=missing,
        )
        _require_topics(
            "live_topic_creation_refs.observed_topics",
            section.get("observed_topics"),
            missing=missing,
        )
    return complete


def _validate_strimzi_status_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "strimzi_status_refs",
        section,
        REQUIRED_STRIMZI_STATUS_FIELDS,
        ("kafka_status_ref", "kafkatopic_status_ref", "operator_log_ref"),
        ("kafka_status_sha256", "kafkatopic_status_sha256", "operator_log_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _require_topics(
            "strimzi_status_refs.observed_kafkatopics",
            section.get("observed_kafkatopics"),
            missing=missing,
        )
        cluster = str(section.get("observed_kafka_cluster", "")).strip()
        if _is_placeholder_or_tbd(cluster):
            rejected.append("strimzi_status_refs.observed_kafka_cluster must be real")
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
    if mode == "packet":
        if section.get("consumer_group") != EXPECTED_CONSUMER_GROUP:
            rejected.append(
                f"consumer_group_lag_refs.consumer_group must be {EXPECTED_CONSUMER_GROUP}"
            )
        _require_topics(
            "consumer_group_lag_refs.observed_topics",
            section.get("observed_topics"),
            missing=missing,
        )
    return complete


def _validate_keda_status_event_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "keda_status_event_refs",
        section,
        REQUIRED_KEDA_FIELDS,
        ("scaledobject_status_ref", "scaledobject_events_ref", "scaler_metrics_ref"),
        (
            "scaledobject_status_sha256",
            "scaledobject_events_sha256",
            "scaler_metrics_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        if str(section.get("trigger_type", "")).strip().casefold() != "kafka":
            rejected.append("keda_status_event_refs.trigger_type must be kafka")
        if _is_placeholder_or_tbd(str(section.get("scaledobject_name", ""))):
            rejected.append("keda_status_event_refs.scaledobject_name must be real")
    return complete


def _validate_scale_evidence_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_digest_section(
        "scale_evidence_refs",
        section,
        REQUIRED_SCALE_FIELDS,
        ("scale_target_ref", "scale_out_ref", "scale_in_ref", "replica_history_ref", "deployment_ref"),
        (
            "scale_out_sha256",
            "scale_in_sha256",
            "replica_history_sha256",
            "deployment_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_dlq_topic_binding_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "dlq_topic_binding_refs",
        section,
        REQUIRED_DLQ_FIELDS,
        (
            "dlq_topic_ref",
            "dlq_binding_ref",
            "dlq_consume_ref",
            "dead_letter_event_ref",
        ),
        (
            "dlq_topic_sha256",
            "dlq_binding_sha256",
            "dlq_consume_sha256",
            "dead_letter_event_sha256",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet" and section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"dlq_topic_binding_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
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
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_official_bhs must be false")
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_claimable_100 must be false")
    return complete


def _validate_command_transcripts_digests(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    if _is_blank(section.get("status")):
        missing.append("command_transcripts_digests.status")
    _validate_status(
        "command_transcripts_digests",
        section.get("status"),
        mode=mode,
        rejected=rejected,
    )
    items = section.get("items")
    if not isinstance(items, list) or not items:
        rejected.append("command_transcripts_digests.items must be a non-empty list")
        return False

    complete = True
    seen: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            complete = False
            continue
        for field in REQUIRED_COMMAND_ITEM_FIELDS:
            if field not in item or (
                field not in {"expected_exit_code", "actual_exit_code"}
                and _is_blank(item.get(field))
            ):
                missing.append(f"{prefix}.{field}")
                complete = False
        name = str(item.get("name", "")).strip()
        if name:
            seen.add(name)
        for ref_field in ("command_ref", "transcript_ref"):
            if not _validate_ref(
                prefix,
                ref_field,
                item.get(ref_field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        for digest_field in ("command_sha256", "transcript_sha256"):
            if not _validate_digest(
                prefix,
                digest_field,
                item.get(digest_field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ):
                complete = False
        if mode == "packet":
            if name not in REQUIRED_COMMAND_NAMES:
                rejected.append(f"{prefix}.name is not a required command transcript")
            if str(item.get("digest_algorithm", "")).strip().casefold() != "sha256":
                rejected.append(f"{prefix}.digest_algorithm must be sha256")
            expected = _int_value(item.get("expected_exit_code"))
            actual = _int_value(item.get("actual_exit_code"))
            if expected is None:
                rejected.append(f"{prefix}.expected_exit_code must be an integer")
            if actual is None:
                rejected.append(f"{prefix}.actual_exit_code must be an integer")
            if expected is not None and actual is not None and expected != actual:
                rejected.append(f"{prefix}.actual_exit_code must equal expected_exit_code")
            if item.get("redacted") is not True:
                rejected.append(f"{prefix}.redacted must be true")
            if not _parse_timestamp(str(item.get("captured_at", ""))):
                rejected.append(f"{prefix}.captured_at must be ISO-8601")

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"command_transcripts_digests.items.{required_name}")
        complete = False
    return complete


def _validate_redaction_scan_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = _validate_ref_digest_section(
        "redaction_scan_refs",
        section,
        REQUIRED_REDACTION_SCAN_FIELDS,
        ("redaction_scan_ref",),
        ("redaction_scan_sha256",),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        scanned_refs = section.get("scanned_refs")
        if not isinstance(scanned_refs, list) or not scanned_refs:
            rejected.append("redaction_scan_refs.scanned_refs must be a non-empty list")
        else:
            for index, ref in enumerate(scanned_refs):
                if not _validate_ref(
                    "redaction_scan_refs",
                    f"scanned_refs[{index}]",
                    ref,
                    mode=mode,
                    missing=missing,
                    rejected=rejected,
                ):
                    complete = False
        if str(section.get("scan_result", "")).strip() not in REDACTION_CLEAN_RESULTS:
            rejected.append("redaction_scan_refs.scan_result must be clean")
        if section.get("no_secret_like_keys_found") is not True:
            rejected.append("redaction_scan_refs.no_secret_like_keys_found must be true")
        if not _parse_timestamp(str(section.get("scanned_at", ""))):
            rejected.append("redaction_scan_refs.scanned_at must be ISO-8601")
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
            "review_artifact_ref",
            "review_transcript_ref",
            "disproof_attempt_ref",
        ),
        ("review_artifact_sha256", "review_transcript_sha256"),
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
    if not _parse_timestamp(str(section.get("reviewed_at", ""))):
        rejected.append("independent_reviewer_refs.reviewed_at must be ISO-8601")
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
        "require_independent_review",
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


def _require_topics(path: str, value: Any, *, missing: list[str]) -> None:
    observed = set(_string_list(value))
    for topic in REQUIRED_TOPICS:
        if topic not in observed:
            missing.append(f"{path}.{topic}")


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


def _reject_secret_like_keys(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered not in SECRET_SAFE_KEYS and any(
                token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS
            ):
                rejected.append(f"{nested_path} must not contain secret-like metadata")
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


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
    cluster = _mapping(payload.get("cluster_identity_refs"))
    topics = _mapping(payload.get("live_topic_creation_refs"))
    strimzi = _mapping(payload.get("strimzi_status_refs"))
    lag = _mapping(payload.get("consumer_group_lag_refs"))
    keda = _mapping(payload.get("keda_status_event_refs"))
    scale = _mapping(payload.get("scale_evidence_refs"))
    dlq = _mapping(payload.get("dlq_topic_binding_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    redaction = _mapping(payload.get("redaction_scan_refs"))
    reviewer = _mapping(payload.get("independent_reviewer_refs"))
    commit = _mapping(payload.get("current_commit_range_refs"))
    runtime_subject = _mapping(payload.get("runtime_subject"))
    summary = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "reason": (
            "local shape validation only; real reviewed Strimzi/KEDA runtime "
            "evidence is still required"
        ),
    }
    return Phase18StrimziKedaRuntimeStatusPacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=(
            TEMPLATE_ARTIFACT_TYPE
        ),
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
        cluster_context_ref=str(cluster.get("cluster_context_ref", "")),
        topic_creation_ref=str(topics.get("topic_list_ref", "")),
        strimzi_kafka_status_ref=str(strimzi.get("kafka_status_ref", "")),
        strimzi_kafkatopic_status_ref=str(strimzi.get("kafkatopic_status_ref", "")),
        consumer_group_lag_ref=str(lag.get("lag_summary_ref", "")),
        keda_scaledobject_status_ref=str(keda.get("scaledobject_status_ref", "")),
        keda_scaledobject_events_ref=str(keda.get("scaledobject_events_ref", "")),
        scale_out_ref=str(scale.get("scale_out_ref", "")),
        scale_in_ref=str(scale.get("scale_in_ref", "")),
        dlq_binding_ref=str(dlq.get("dlq_binding_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        redaction_scan_ref=str(redaction.get("redaction_scan_ref", "")),
        independent_reviewer_ref=str(reviewer.get("review_artifact_ref", "")),
        command_transcript_names=_command_names(payload.get("command_transcripts_digests")),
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
        "phase18_score_claimed",
        "production_live_score",
    }
