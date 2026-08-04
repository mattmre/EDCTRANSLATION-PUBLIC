"""PHASE-18 Strimzi/KEDA live readiness acceptance packet validation.

This module validates a local JSON shape for PHASE-18 live readiness evidence.
It is deliberately fail-closed: a valid packet only means all required refs are
present for external review. It does not contact Kubernetes, Kafka, KEDA,
GitHub, or reviewers, and it cannot raise official BHS or make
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
TEMPLATE_ARTIFACT_TYPE = "phase18_strimzi_keda_live_readiness_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase18_strimzi_keda_live_readiness_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase18.strimzi_keda_live_readiness_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase18.strimzi_keda_live_readiness_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_live_readiness_acceptance_shape_only"

EXPECTED_CONSUMER_GROUP = "edc-translation-workers"
EXPECTED_SCALE_TOPIC = "translation-segments"
EXPECTED_DLQ_TOPIC = "translation-dlq"
REQUIRED_TOPICS = (
    "translation-jobs",
    "translation-segments",
    "translation-results",
    "translation-dlq",
)
REQUIRED_EVIDENCE_FAMILIES = (
    "live_topic_creation",
    "consumer_group_lag",
    "keda_scaledobject_status_events",
    "scale_out_scale_in",
    "dlq_topic_binding",
    "cluster_identity",
    "current_commit_range",
    "aggregate_ledger",
    "pr_checks",
    "command_transcripts_digests",
    "independent_review",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "cluster_identity",
        "live_topic_creation",
        "consumer_group_lag",
        "keda_scaledobject_status_events",
        "scale_out",
        "scale_in",
        "dlq_topic_binding",
        "current_commit_range_binding",
        "aggregate_ledger_binding",
        "pr_checks",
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
    "cluster_identity_refs",
    "live_topic_creation_refs",
    "consumer_group_lag_refs",
    "keda_scaledobject_refs",
    "scale_activity_refs",
    "dlq_topic_binding_refs",
    "current_commit_range_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "command_transcripts_digests",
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
REQUIRED_CLUSTER_FIELDS = (
    "environment_kind",
    "cluster_context_ref",
    "cluster_context_sha256",
    "cluster_uid_ref",
    "cluster_uid_sha256",
    "namespace_ref",
    "namespace_sha256",
    "strimzi_operator_ref",
    "strimzi_operator_sha256",
    "keda_operator_ref",
    "keda_operator_sha256",
    "approved_cluster",
)
REQUIRED_TOPIC_FIELDS = (
    "topic_creation_command_ref",
    "topic_creation_transcript_ref",
    "topic_creation_transcript_sha256",
    "topic_list_ref",
    "topic_list_sha256",
    "kafkatopic_manifest_ref",
    "kafkatopic_manifest_sha256",
    "topic_creation_review_ref",
    "topic_creation_review_sha256",
    "required_topics",
    "observed_topics",
    "real_live_topic_creation_observed",
)
REQUIRED_LAG_FIELDS = (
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
    "threshold_crossed",
    "lag_drained",
)
REQUIRED_KEDA_FIELDS = (
    "scaledobject_name",
    "trigger_type",
    "scaledobject_status_ref",
    "scaledobject_status_sha256",
    "scaledobject_events_ref",
    "scaledobject_events_sha256",
    "scaler_metrics_ref",
    "scaler_metrics_sha256",
    "keda_operator_version_ref",
    "keda_operator_version_sha256",
    "kafka_trigger_confirmed",
)
REQUIRED_SCALE_FIELDS = (
    "scale_target_ref",
    "scale_out_ref",
    "scale_out_sha256",
    "scale_in_ref",
    "scale_in_sha256",
    "replica_history_ref",
    "replica_history_sha256",
    "min_replicas",
    "max_replicas",
    "replicas_before",
    "replicas_during",
    "replicas_after",
    "scale_out_observed",
    "scale_in_observed",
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
)
REQUIRED_COMMIT_FIELDS = (
    "current_head_sha",
    "current_commit_range",
    "git_status_ref",
    "git_status_sha256",
    "evidence_bundle_ref",
    "evidence_bundle_sha256",
    "range_review_ref",
    "range_review_sha256",
    "refs_bind_current_commit",
)
REQUIRED_AGGREGATE_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "phase_scorecard_ref",
    "strict_bhs_run_ref",
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
    "refs_bind_current_commit",
)
REQUIRED_PR_FIELDS = (
    "pr_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "pr_body_validation_ref",
    "pr_body_validation_sha256",
    "strict_bhk_gate_check_ref",
    "strict_bhk_gate_check_sha256",
    "review_ref",
    "review_sha256",
    "checks_bind_current_commit",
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
    "helper_authenticates_reviewed_live_readiness",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "real_reviewed_live_readiness_complete",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "cluster_identity_refs": REQUIRED_CLUSTER_FIELDS,
    "live_topic_creation_refs": REQUIRED_TOPIC_FIELDS,
    "consumer_group_lag_refs": REQUIRED_LAG_FIELDS,
    "keda_scaledobject_refs": REQUIRED_KEDA_FIELDS,
    "scale_activity_refs": REQUIRED_SCALE_FIELDS,
    "dlq_topic_binding_refs": REQUIRED_DLQ_FIELDS,
    "current_commit_range_refs": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_FIELDS,
    "pr_check_refs": REQUIRED_PR_FIELDS,
    "command_transcripts_digests": ("items",),
    "independent_review_refs": REQUIRED_REVIEW_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

BHS_100_BLOCKERS = (
    "local PHASE-18 live-readiness packet validation is shape-only",
    "real reviewed live Strimzi topic creation evidence must be attached",
    "real reviewed consumer lag threshold and drain evidence must be attached",
    "real reviewed KEDA ScaledObject status, events, and metrics must be attached",
    "real reviewed scale-out and scale-in evidence must be attached",
    "real reviewed DLQ topic binding and terminal message evidence must be attached",
    "cluster identity, current commit/range, aggregate/ledger, PR/check, command transcript, digest, and independent review artifacts must be externally reviewed",
)
ACCEPTED_CLUSTER_KINDS = frozenset(
    {"approved_staging_strimzi_keda", "approved_production_strimzi_keda"}
)
REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_shape_only",
        "reviewed_with_blockers",
    }
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class StrimziKedaLiveReadinessAcceptanceResult:
    """Structured result for PHASE-18 live-readiness packet validation."""

    phase: str
    scope: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_live_readiness_refs_complete: bool
    validated_evidence_families: list[str]
    reviewed_commit_sha: str
    reviewed_commit_range: str
    cluster_context_ref: str
    topic_creation_ref: str
    consumer_group_lag_ref: str
    keda_scaledobject_status_ref: str
    keda_scaledobject_events_ref: str
    scale_out_ref: str
    scale_in_ref: str
    dlq_binding_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]


def strimzi_keda_live_readiness_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-18 live-readiness packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_consumer_group": EXPECTED_CONSUMER_GROUP,
        "expected_scale_topic": EXPECTED_SCALE_TOPIC,
        "expected_dlq_topic": EXPECTED_DLQ_TOPIC,
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            key: list(fields) for key, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "requires_real_reviewed_live_topic_creation": True,
        "requires_real_reviewed_consumer_lag": True,
        "requires_real_reviewed_keda_scaledobject_status_events": True,
        "requires_real_reviewed_scale_out_scale_in": True,
        "requires_real_reviewed_dlq_topic_binding": True,
        "requires_cluster_identity": True,
        "requires_command_transcripts_digests": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_independent_review_artifacts": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_local_mock_dev_refs_as_final_proof": True,
        "rejects_invalid_topic_dlq_lag_scale_fields": True,
        "rejects_score_100_overclaims": True,
        "rejects_stale_commit_or_range": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase18_strimzi_keda_live_readiness_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local live-readiness shape validation."""

    return list(BHS_100_BLOCKERS)


def load_strimzi_keda_live_readiness_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_strimzi_keda_live_readiness_acceptance_packet_template(payload)


def validate_strimzi_keda_live_readiness_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a non-evidence PHASE-18 template."""

    return _validate(payload, mode="template")


def validate_strimzi_keda_live_readiness_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase18",
) -> dict[str, Any]:
    """Validate a supplied PHASE-18 live-readiness packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def strimzi_keda_live_readiness_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase18",
) -> dict[str, Any]:
    """Return a compact fail-closed summary for a supplied packet."""

    result = validate_strimzi_keda_live_readiness_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_live_readiness_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "supplied_live_readiness_refs_complete": result[
            "supplied_live_readiness_refs_complete"
        ],
        "validated_evidence_families": result["validated_evidence_families"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase18_strimzi_keda_live_readiness_acceptance_packet_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_live_readiness_refs_complete=False,
            validated_evidence_families=[],
            missing=[],
            rejected=[
                "PHASE-18 Strimzi/KEDA live-readiness acceptance packet must be a JSON object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing, rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing)

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_cluster_identity(sections.get("cluster_identity_refs", {}), mode, rejected)
    _validate_live_topics(sections.get("live_topic_creation_refs", {}), mode, missing, rejected)
    _validate_consumer_lag(sections.get("consumer_group_lag_refs", {}), mode, rejected)
    _validate_keda(sections.get("keda_scaledobject_refs", {}), mode, rejected)
    _validate_scale_activity(sections.get("scale_activity_refs", {}), mode, rejected)
    _validate_dlq(sections.get("dlq_topic_binding_refs", {}), mode, rejected)
    _validate_commit_bound_section(
        "current_commit_range_refs",
        sections.get("current_commit_range_refs", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate(sections.get("aggregate_ledger_refs", {}), mode, rejected)
    _validate_pr_checks(sections.get("pr_check_refs", {}), mode, rejected)
    _validate_commands(sections.get("command_transcripts_digests", {}), mode, missing, rejected)
    _validate_independent_review(
        sections.get("independent_review_refs", {}),
        mode,
        implementer_id,
        rejected,
    )
    _validate_guardrails(sections.get("claimability_guardrails", {}), rejected)

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_disallowed_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)

    family_map = {
        "live_topic_creation": "live_topic_creation_refs",
        "consumer_group_lag": "consumer_group_lag_refs",
        "keda_scaledobject_status_events": "keda_scaledobject_refs",
        "scale_out_scale_in": "scale_activity_refs",
        "dlq_topic_binding": "dlq_topic_binding_refs",
        "cluster_identity": "cluster_identity_refs",
        "current_commit_range": "current_commit_range_refs",
        "aggregate_ledger": "aggregate_ledger_refs",
        "pr_checks": "pr_check_refs",
        "command_transcripts_digests": "command_transcripts_digests",
        "independent_review": "independent_review_refs",
    }
    validated_families = [
        family
        for family, section_name in family_map.items()
        if section_name in sections
        and not any(item.startswith(f"{section_name}.") or item == section_name for item in missing)
    ]
    for family, section_name in family_map.items():
        if section_name not in sections or any(
            item.startswith(f"{section_name}.") or item == section_name
            for item in missing
        ):
            missing.append(f"evidence_family.{family}")

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase18_strimzi_keda_live_readiness_acceptance_packet_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_live_readiness_refs_complete=packet_shape_valid,
        validated_evidence_families=validated_families if packet_shape_valid else [],
        missing=list(dict.fromkeys(missing)),
        rejected=list(dict.fromkeys(rejected)),
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing)
    if payload.get("phase_id") != PHASE_ID:
        rejected.append("phase_id must be PHASE-18")
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("artifact_type must be the PHASE-18 live-readiness template")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("schema_version must be the PHASE-18 live-readiness template schema")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for templates")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append("evidence_status must be template_non_evidence")
        return

    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("Strimzi/KEDA live-readiness template must not be used as evidence")
    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the PHASE-18 live-readiness packet")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("schema_version must be the PHASE-18 live-readiness packet schema")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append("evidence_status must be local_live_readiness_acceptance_shape_only")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    if not section:
        missing.append("brutal_honesty_kit")
        return
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_timestamp("review_subject.generated_at", section.get("generated_at"), rejected)
    if mode == "packet":
        _validate_commit_binding(
            "review_subject",
            section.get("current_commit_sha"),
            section.get("reviewed_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_cluster_identity(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("cluster_identity_refs", section, mode, rejected)
    _validate_section_digests("cluster_identity_refs", section, rejected)
    if mode == "packet" and section.get("environment_kind") not in ACCEPTED_CLUSTER_KINDS:
        rejected.append("cluster_identity_refs.environment_kind must be approved Strimzi/KEDA staging or production")
    if section.get("approved_cluster") is not True:
        rejected.append("cluster_identity_refs.approved_cluster must be true")


def _validate_live_topics(
    section: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_ref_fields("live_topic_creation_refs", section, mode, rejected)
    _validate_section_digests("live_topic_creation_refs", section, rejected)
    _require_topics("live_topic_creation_refs.required_topics", section.get("required_topics"), missing)
    _require_topics("live_topic_creation_refs.observed_topics", section.get("observed_topics"), missing)
    if section.get("real_live_topic_creation_observed") is not True:
        rejected.append("live_topic_creation_refs.real_live_topic_creation_observed must be true")


def _validate_consumer_lag(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("consumer_group_lag_refs", section, mode, rejected)
    _validate_section_digests("consumer_group_lag_refs", section, rejected)
    if mode == "packet":
        if section.get("consumer_group") != EXPECTED_CONSUMER_GROUP:
            rejected.append(f"consumer_group_lag_refs.consumer_group must be {EXPECTED_CONSUMER_GROUP}")
        if section.get("scale_topic") != EXPECTED_SCALE_TOPIC:
            rejected.append(f"consumer_group_lag_refs.scale_topic must be {EXPECTED_SCALE_TOPIC}")
    before = _int_value(section.get("lag_before"))
    during = _int_value(section.get("lag_during"))
    after = _int_value(section.get("lag_after"))
    if before is None or before < 0:
        rejected.append("consumer_group_lag_refs.lag_before must be non-negative")
    if during is None or during <= 0:
        rejected.append("consumer_group_lag_refs.lag_during must be positive")
    if after is None or after < 0:
        rejected.append("consumer_group_lag_refs.lag_after must be non-negative")
    if before is not None and after is not None and after > before:
        rejected.append("consumer_group_lag_refs.lag_after must drain to lag_before or lower")
    if section.get("threshold_crossed") is not True:
        rejected.append("consumer_group_lag_refs.threshold_crossed must be true")
    if section.get("lag_drained") is not True:
        rejected.append("consumer_group_lag_refs.lag_drained must be true")


def _validate_keda(section: Mapping[str, Any], mode: str, rejected: list[str]) -> None:
    _validate_ref_fields("keda_scaledobject_refs", section, mode, rejected)
    _validate_section_digests("keda_scaledobject_refs", section, rejected)
    if mode == "packet":
        if not str(section.get("scaledobject_name", "")).strip():
            rejected.append("keda_scaledobject_refs.scaledobject_name must be real")
        if section.get("trigger_type") != "kafka":
            rejected.append("keda_scaledobject_refs.trigger_type must be kafka")
    if section.get("kafka_trigger_confirmed") is not True:
        rejected.append("keda_scaledobject_refs.kafka_trigger_confirmed must be true")


def _validate_scale_activity(
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("scale_activity_refs", section, mode, rejected)
    _validate_section_digests("scale_activity_refs", section, rejected)
    min_replicas = _int_value(section.get("min_replicas"))
    max_replicas = _int_value(section.get("max_replicas"))
    before = _int_value(section.get("replicas_before"))
    during = _int_value(section.get("replicas_during"))
    after = _int_value(section.get("replicas_after"))
    if min_replicas is None or min_replicas < 0:
        rejected.append("scale_activity_refs.min_replicas must be non-negative")
    if max_replicas is None or max_replicas < 1:
        rejected.append("scale_activity_refs.max_replicas must be positive")
    if (
        min_replicas is not None
        and max_replicas is not None
        and max_replicas <= min_replicas
    ):
        rejected.append("scale_activity_refs.max_replicas must exceed min_replicas")
    if before is None or during is None or after is None:
        rejected.append("scale_activity_refs.replica counts must be integers")
    elif during <= before:
        rejected.append("scale_activity_refs.replicas_during must exceed replicas_before")
    elif after > during:
        rejected.append("scale_activity_refs.replicas_after must be at or below replicas_during")
    if section.get("scale_out_observed") is not True:
        rejected.append("scale_activity_refs.scale_out_observed must be true")
    if section.get("scale_in_observed") is not True:
        rejected.append("scale_activity_refs.scale_in_observed must be true")


def _validate_dlq(section: Mapping[str, Any], mode: str, rejected: list[str]) -> None:
    _validate_ref_fields("dlq_topic_binding_refs", section, mode, rejected)
    _validate_section_digests("dlq_topic_binding_refs", section, rejected)
    if mode == "packet" and section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"dlq_topic_binding_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    if section.get("terminal_message_observed") is not True:
        rejected.append("dlq_topic_binding_refs.terminal_message_observed must be true")
    if not isinstance(section.get("dlq_record_count"), int) or section.get("dlq_record_count", 0) < 1:
        rejected.append("dlq_topic_binding_refs.dlq_record_count must be positive")


def _validate_commit_bound_section(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields(prefix, section, mode, rejected)
    _validate_section_digests(prefix, section, rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append(f"{prefix}.refs_bind_current_commit must be true")
    if mode == "packet":
        _validate_commit_binding(
            prefix,
            section.get("current_head_sha"),
            section.get("current_commit_range"),
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )


def _validate_aggregate(section: Mapping[str, Any], mode: str, rejected: list[str]) -> None:
    _validate_ref_fields("aggregate_ledger_refs", section, mode, rejected)
    _validate_section_digests("aggregate_ledger_refs", section, rejected)
    if section.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_official_bhs must be false")
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append("aggregate_ledger_refs.aggregate_claims_claimable_100 must be false")


def _validate_pr_checks(section: Mapping[str, Any], mode: str, rejected: list[str]) -> None:
    _validate_ref_fields("pr_check_refs", section, mode, rejected)
    _validate_section_digests("pr_check_refs", section, rejected)
    if section.get("checks_bind_current_commit") is not True:
        rejected.append("pr_check_refs.checks_bind_current_commit must be true")


def _validate_commands(
    section: Mapping[str, Any],
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    items = section.get("items")
    if not isinstance(items, list) or not items:
        missing.append("command_transcripts_digests.items")
        return

    observed_names: set[str] = set()
    for index, item in enumerate(items):
        prefix = f"command_transcripts_digests.items[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        _require_fields(item, REQUIRED_COMMAND_ITEM_FIELDS, prefix, missing)
        name = str(item.get("name", "")).strip()
        if name:
            observed_names.add(name)
        if mode == "packet" and name not in REQUIRED_COMMAND_NAMES:
            rejected.append(f"{prefix}.name must be a required command name")
        _validate_ref_fields(prefix, item, mode, rejected)
        _validate_section_digests(prefix, item, rejected)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        if item.get("expected_exit_code") != item.get("actual_exit_code"):
            rejected.append(f"{prefix}.actual_exit_code must match expected_exit_code")
        if item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
    for command_name in REQUIRED_COMMAND_NAMES - observed_names:
        missing.append(f"command_transcripts_digests.required_command.{command_name}")


def _validate_independent_review(
    section: Mapping[str, Any],
    mode: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    _validate_ref_fields("independent_review_refs", section, mode, rejected)
    _validate_section_digests("independent_review_refs", section, rejected)
    _validate_timestamp("independent_review_refs.reviewed_at", section.get("reviewed_at"), rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if mode == "packet":
        if not reviewer_id or _is_placeholder(reviewer_id) or _looks_mock(reviewer_id):
            rejected.append("independent_review_refs.reviewer_id must be a real independent reviewer")
        if reviewer_id and candidate_id and reviewer_id == candidate_id:
            rejected.append("independent_review_refs.reviewer_id must differ from candidate_implementer_id")
        if implementer_id and reviewer_id == implementer_id:
            rejected.append("independent_review_refs.reviewer_id must differ from implementer_id")
    if section.get("acceptance_status") not in REVIEW_STATUSES:
        rejected.append("independent_review_refs.acceptance_status must be nonclaiming")
    if section.get("independent") is not True:
        rejected.append("independent_review_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("independent_review_refs.no_self_review must be true")


def _validate_guardrails(section: Mapping[str, Any], rejected: list[str]) -> None:
    expected_false = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase18_bhs_100_claimed",
        "helper_authenticates_reviewed_live_readiness",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "real_reviewed_live_readiness_complete",
        "official_score_authority_attached",
    )
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in expected_false:
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    if not isinstance(value, list) or not [str(item).strip() for item in value]:
        rejected.append("remaining_blockers must be a non-empty list")


def _section(
    payload: Mapping[str, Any],
    section_name: str,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    value = payload.get(section_name)
    if value is None:
        missing.append(section_name)
        return None
    if not isinstance(value, Mapping):
        rejected.append(f"{section_name} must be a JSON object")
        return None
    return value


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}" if prefix else field)


def _validate_ref_fields(
    prefix: str,
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_ref"):
            path = f"{prefix}.{field}"
            if mode == "template":
                _require_template_placeholder(path, value, rejected)
            else:
                _require_real_ref(path, value, rejected)


def _validate_section_digests(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256"):
            if _is_placeholder(str(value or "")):
                continue
            if not _is_sha256(str(value)):
                rejected.append(f"{prefix}.{field} must be SHA-256")


def _validate_commit_binding(
    prefix: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    commit_text = str(commit_sha or "").strip()
    range_text = str(commit_range or "").strip()
    if not FULL_SHA_RE.fullmatch(commit_text):
        rejected.append(f"{prefix}.current_commit_sha must be a 40-character SHA")
    elif commit_text != current_commit_sha:
        rejected.append(f"{prefix}.current_commit_sha does not match current HEAD")
    if range_text != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match reviewed range")
    if _range_head(range_text) and _range_head(range_text) != commit_text:
        rejected.append(f"{prefix}.reviewed_commit_range head must match current_commit_sha")


def _validate_timestamp(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if _is_placeholder(text):
        return
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        datetime.fromisoformat(normalized)
    except ValueError:
        rejected.append(f"{path} must be an ISO-8601 timestamp")


def _require_template_placeholder(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or not _is_placeholder(text):
        rejected.append(f"{path} must be a placeholder in the template")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must reference a real current artifact")
        return
    if _is_disallowed_ref(text):
        rejected.append(f"{path} must not reference placeholder/local/mock/dev proof")


def _require_topics(path: str, value: Any, missing: list[str]) -> None:
    observed = set(_string_list(value))
    for topic in REQUIRED_TOPICS:
        if topic not in observed:
            missing.append(f"{path}.{topic}")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packets")


def _reject_disallowed_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            if str(key).endswith("_ref") or str(key).endswith("_refs"):
                _reject_disallowed_refs(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_disallowed_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_disallowed_ref(value):
        rejected.append(f"{path} must not reference placeholder/local/mock/dev proof")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = key_text.casefold().replace("-", "_")
            if normalized in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if normalized in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                normalized.endswith("status")
                or normalized.endswith("result")
                or normalized.endswith("summary")
            ) and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim ready, healthy, passed, score100, or claimable"
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(
            marker in lowered
            for marker in (
                "100/100",
                "bhs100",
                "claimable bhs 100",
                "claimable_100: true",
                "claimable_100=true",
                "official_bhs_score: 100",
                "score100",
                "live readiness complete",
                "scale test passed",
            )
        ):
            rejected.append(f"{path} must not contain readiness-success, score100, or claimable wording")


def _reject_secret_like_fields_and_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = key_text.casefold().replace("-", "_")
            if any(
                token in normalized
                for token in ("api_key", "apikey", "password", "private_key", "token")
            ) and normalized not in {"dlq_topic", "scale_topic", "required_topics", "observed_topics"}:
                rejected.append(f"{nested_path} must not contain secret-like keys")
            _reject_secret_like_fields_and_values(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_fields_and_values(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_live_readiness_refs_complete: bool,
    validated_evidence_families: list[str],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    cluster = _mapping(payload.get("cluster_identity_refs"))
    topics = _mapping(payload.get("live_topic_creation_refs"))
    lag = _mapping(payload.get("consumer_group_lag_refs"))
    keda = _mapping(payload.get("keda_scaledobject_refs"))
    scale = _mapping(payload.get("scale_activity_refs"))
    dlq = _mapping(payload.get("dlq_topic_binding_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_check = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("independent_review_refs"))
    return asdict(
        StrimziKedaLiveReadinessAcceptanceResult(
            phase=PHASE_ID,
            scope=scope,
            template_shape_valid=template_shape_valid,
            packet_shape_valid=packet_shape_valid,
            supplied_live_readiness_refs_complete=supplied_live_readiness_refs_complete,
            validated_evidence_families=validated_evidence_families,
            reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
            reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
            cluster_context_ref=str(cluster.get("cluster_context_ref", "")),
            topic_creation_ref=str(topics.get("topic_creation_transcript_ref", "")),
            consumer_group_lag_ref=str(lag.get("lag_summary_ref", "")),
            keda_scaledobject_status_ref=str(keda.get("scaledobject_status_ref", "")),
            keda_scaledobject_events_ref=str(keda.get("scaledobject_events_ref", "")),
            scale_out_ref=str(scale.get("scale_out_ref", "")),
            scale_in_ref=str(scale.get("scale_in_ref", "")),
            dlq_binding_ref=str(dlq.get("dlq_binding_ref", "")),
            aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
            bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
            pr_ref=str(pr_check.get("pr_ref", "")),
            reviewer_id=str(reviewer.get("reviewer_id", "")),
            official_bhs_score=0,
            claimable_100=False,
            claimable_bhs_100=False,
            local_shape_validation_can_raise_official_bhs=False,
            missing=missing,
            rejected=rejected,
            remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
        )
    )




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    return value if isinstance(value, int) else None


def _range_head(value: str) -> str:
    if ".." not in value:
        return ""
    return value.rsplit("..", 1)[1].strip()


def _is_sha256(value: str) -> bool:
    lowered = value.strip().lower()
    return bool(SHA256_RE.fullmatch(lowered)) and len(set(lowered)) > 1


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        not lowered
        or lowered.startswith("<")
        or lowered.endswith(">")
        or any(marker in lowered for marker in ("placeholder", "path-to-", "replace-me", "tbd", "todo"))
    )


def _is_disallowed_ref(value: str) -> bool:
    lowered = value.casefold()
    if _is_placeholder(lowered):
        return True
    parsed = urlparse(lowered)
    if parsed.scheme in {"dev", "development", "fixture", "local", "mock", "sample"}:
        return True
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith(".local"):
        return True
    segments = [
        segment for segment in re.split(r"[\\/]+", parsed.path or lowered) if segment
    ]
    disallowed_exact = {
        "dev",
        "development",
        "fixture",
        "fixtures",
        "localhost",
        "mock",
        "mocks",
        "sample",
        "samples",
        "tmp",
    }
    return any(
        segment in disallowed_exact
        or segment.startswith(("dev-", "dev_", "mock-", "mock_", "fixture-", "fixture_"))
        or segment.endswith(("-dev", "_dev"))
        for segment in segments
    )


def _looks_mock(value: str) -> bool:
    lowered = value.strip().casefold()
    tokens = {token for token in re.split(r"[\W_]+", lowered) if token}
    return bool(tokens & {"fake", "fixture", "mock", "sample", "todo"})


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "healthy",
        "passed",
        "ready",
        "ready_for_claim",
        "score100",
        "score_100",
        "validated",
    }


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claims_claimable_100",
        "aggregate_claims_official_bhs",
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewed_live_readiness",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "phase18_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "real_reviewed_live_readiness_complete",
        "template_is_evidence",
        "official_score_authority_attached",
    }


def _score_claim_keys() -> set[str]:
    return {"official_bhs_score", "bhs_score", "phase_score", "score"}
