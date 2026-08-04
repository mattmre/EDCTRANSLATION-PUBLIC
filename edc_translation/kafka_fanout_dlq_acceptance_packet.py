"""PHASE-16 Kafka fanout DLQ acceptance packet validation.

This helper validates the local JSON shape for PHASE-16 broker/topic,
retention, consumer-lag, retry-to-DLQ, and result fanout/reassembly evidence.
It is deliberately local and nonclaiming. It delegates the common PHASE-16
Kafka structural checks to the runtime packet validator, then exposes a
DLQ-focused artifact/schema contract for this remediation slice.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

from edc_translation.kafka_fanout_runtime_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_CONSUMER_GROUP,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_FANOUT_TOPIC,
    EXPECTED_RESULT_TOPIC,
    PACKET_ARTIFACT_TYPE as _RUNTIME_PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS as _RUNTIME_PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION as _RUNTIME_PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    REQUIRED_TOP_LEVEL_FIELDS,
    TEMPLATE_ARTIFACT_TYPE as _RUNTIME_TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_EVIDENCE_STATUS,
    TEMPLATE_SCHEMA_VERSION as _RUNTIME_TEMPLATE_SCHEMA_VERSION,
    phase16_kafka_fanout_runtime_acceptance_packet_contract,
    validate_phase16_kafka_fanout_runtime_acceptance_packet,
    validate_phase16_kafka_fanout_runtime_acceptance_packet_template,
)


PHASE_ID = "PHASE-16"
TEMPLATE_ARTIFACT_TYPE = "phase16_kafka_fanout_dlq_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase16_kafka_fanout_dlq_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase16.kafka_fanout_dlq_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase16.kafka_fanout_dlq_acceptance_packet.v1"
PACKET_EVIDENCE_STATUS = "local_kafka_fanout_dlq_acceptance_packet_shape_only"
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "kafka-fanout-dlq-acceptance-packet.template.json"
)

__all__ = [
    "CURRENT_LOCAL_BHS_SCORE_CONTEXT",
    "EXPECTED_CONSUMER_GROUP",
    "EXPECTED_DLQ_TOPIC",
    "EXPECTED_FANOUT_TOPIC",
    "EXPECTED_RESULT_TOPIC",
    "PACKET_ARTIFACT_TYPE",
    "PACKET_EVIDENCE_STATUS",
    "PACKET_SCHEMA_VERSION",
    "PHASE_ID",
    "REQUIRED_COMMAND_NAMES",
    "REQUIRED_EVIDENCE_FAMILIES",
    "REQUIRED_TOPICS",
    "REQUIRED_TOP_LEVEL_FIELDS",
    "TEMPLATE_ARTIFACT_TYPE",
    "TEMPLATE_EVIDENCE_STATUS",
    "TEMPLATE_SCHEMA_VERSION",
    "load_phase16_kafka_fanout_dlq_acceptance_packet",
    "load_phase16_kafka_fanout_dlq_acceptance_packet_template",
    "phase16_kafka_fanout_dlq_acceptance_packet_blockers",
    "phase16_kafka_fanout_dlq_acceptance_packet_contract",
    "phase16_kafka_fanout_dlq_acceptance_packet_summary",
    "phase16_kafka_fanout_dlq_acceptance_packet_template",
    "validate_phase16_kafka_fanout_dlq_acceptance_packet",
    "validate_phase16_kafka_fanout_dlq_acceptance_packet_template",
]

BHS_100_BLOCKERS = (
    "PHASE-16 Kafka fanout DLQ acceptance packet validation is local "
    "shape-only and cannot raise official BHS.",
    "Real broker runtime proof must show the reviewed Kafka or Strimzi cluster "
    "accepted produce and consume traffic for the fanout path.",
    "Topic list and describe proof must show translation-jobs, "
    "translation-segments, translation-results, and translation-dlq on the "
    "reviewed broker.",
    "Retention proof must show reviewed retention and cleanup policy for every "
    "required topic.",
    "Consumer lag proof must show edc-translation-workers before backlog, "
    "during backlog, and after drain.",
    "Retry-to-DLQ proof must show a failed segment exhausting retries and "
    "landing in translation-dlq.",
    "Result fanout/reassembly proof must show produced segments, consumed "
    "results, and reassembled segments match for the same job.",
    "Current HEAD/range, aggregate/ledger, PR/check, command transcript/digest, "
    "cluster identity, and independent reviewer refs still need external "
    "review before BHS 100 is claimable.",
)

_VALUE_REPLACEMENTS = {
    _RUNTIME_TEMPLATE_ARTIFACT_TYPE: TEMPLATE_ARTIFACT_TYPE,
    _RUNTIME_PACKET_ARTIFACT_TYPE: PACKET_ARTIFACT_TYPE,
    _RUNTIME_TEMPLATE_SCHEMA_VERSION: TEMPLATE_SCHEMA_VERSION,
    _RUNTIME_PACKET_SCHEMA_VERSION: PACKET_SCHEMA_VERSION,
    _RUNTIME_PACKET_EVIDENCE_STATUS: PACKET_EVIDENCE_STATUS,
    "kafka_fanout_runtime_acceptance_packet": "kafka_fanout_dlq_acceptance_packet",
    "Kafka fanout runtime acceptance packet": "Kafka fanout DLQ acceptance packet",
}


def phase16_kafka_fanout_dlq_acceptance_packet_contract() -> dict[str, Any]:
    """Return the nonclaiming PHASE-16 Kafka fanout DLQ packet contract."""

    contract = deepcopy(phase16_kafka_fanout_runtime_acceptance_packet_contract())
    contract.update(
        {
            "phase": PHASE_ID,
            "scope": "kafka_fanout_dlq_acceptance_packet_shape_validation",
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "requires_cluster_identity_refs": True,
            "requires_broker_topic_retention_refs": True,
            "requires_consumer_lag_refs": True,
            "requires_retry_to_dlq_refs": True,
            "requires_result_fanout_reassembly_refs": True,
            "requires_current_head_range_refs": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_command_transcripts_digests": True,
            "requires_independent_reviewer_acceptance": True,
            "rejects_template_as_evidence": True,
            "rejects_production_live_overclaims": True,
            "rejects_official_bhs_overclaims": True,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "remaining_blockers_for_bhs_100": (
                phase16_kafka_fanout_dlq_acceptance_packet_blockers()
            ),
        }
    )
    return contract


def phase16_kafka_fanout_dlq_acceptance_packet_template() -> dict[str, Any]:
    """Return the checked-in non-evidence PHASE-16 DLQ packet template."""

    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def load_phase16_kafka_fanout_dlq_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-16 Kafka fanout DLQ template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase16_kafka_fanout_dlq_acceptance_packet_template(payload)


def load_phase16_kafka_fanout_dlq_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-16 Kafka fanout DLQ packet shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase16_kafka_fanout_dlq_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase16_kafka_fanout_dlq_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    normalized = _normalize_for_runtime_validator(payload)
    result = validate_phase16_kafka_fanout_runtime_acceptance_packet_template(
        normalized
    )
    return _massage_result(result, scope_suffix="template_validation")


def validate_phase16_kafka_fanout_dlq_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Validate a supplied PHASE-16 DLQ acceptance packet shape.

    A valid result means the packet has the required structure for external
    review. This function does not dereference refs, authenticate reviewers,
    run Kafka, run kubectl, or raise official BHS.
    """

    normalized = _normalize_for_runtime_validator(payload)
    result = validate_phase16_kafka_fanout_runtime_acceptance_packet(
        normalized,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return _massage_result(result, scope_suffix="packet_validation")


def phase16_kafka_fanout_dlq_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-16 DLQ packet."""

    result = validate_phase16_kafka_fanout_dlq_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "dlq_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "supplied_runtime_refs_complete": result["supplied_runtime_refs_complete"],
        "validated_evidence_families": result["validated_evidence_families"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "dlq_acceptance_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase16_kafka_fanout_dlq_acceptance_packet_blockers()
        ),
    }


def phase16_kafka_fanout_dlq_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real reviewed Kafka DLQ proof exists."""

    return list(BHS_100_BLOCKERS)


def _normalize_for_runtime_validator(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return payload

    normalized = deepcopy(dict(payload))
    value_map = {
        TEMPLATE_ARTIFACT_TYPE: _RUNTIME_TEMPLATE_ARTIFACT_TYPE,
        PACKET_ARTIFACT_TYPE: _RUNTIME_PACKET_ARTIFACT_TYPE,
        TEMPLATE_SCHEMA_VERSION: _RUNTIME_TEMPLATE_SCHEMA_VERSION,
        PACKET_SCHEMA_VERSION: _RUNTIME_PACKET_SCHEMA_VERSION,
        PACKET_EVIDENCE_STATUS: _RUNTIME_PACKET_EVIDENCE_STATUS,
    }
    for field in ("artifact_type", "schema_version", "evidence_status"):
        value = normalized.get(field)
        if value in value_map:
            normalized[field] = value_map[value]
    return normalized


def _massage_result(result: Mapping[str, Any], *, scope_suffix: str) -> dict[str, Any]:
    massaged = _replace_values(deepcopy(dict(result)))
    massaged.update(
        {
            "scope": f"phase16_kafka_fanout_dlq_acceptance_packet_{scope_suffix}",
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "remaining_blockers_for_bhs_100": (
                phase16_kafka_fanout_dlq_acceptance_packet_blockers()
            ),
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_claims_production_or_live_evidence": False,
            "helper_authenticates_reviewed_runtime_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
        }
    )
    summary = massaged.get("summary")
    if isinstance(summary, dict):
        summary.update(
            {
                "official_bhs_score": 0,
                "claimable_100": False,
                "claimable_bhs_100": False,
                "reason": (
                    "local shape validation only; real reviewed Kafka fanout "
                    "DLQ runtime evidence is still required"
                ),
            }
        )
    return massaged


def _replace_values(value: Any) -> Any:
    if isinstance(value, str):
        replaced = value
        for old, new in _VALUE_REPLACEMENTS.items():
            replaced = replaced.replace(old, new)
        return replaced
    if isinstance(value, list):
        return [_replace_values(item) for item in value]
    if isinstance(value, dict):
        return {key: _replace_values(item) for key, item in value.items()}
    return value
