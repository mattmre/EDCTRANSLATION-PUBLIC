"""PHASE-16 Kafka fanout current-HEAD runtime closure packet validation.

This helper adds a disjoint PHASE-16 acceptance lane for Kafka fanout runtime
closure at the current HEAD. It delegates the common broker/topic/retention/
lag/DLQ/reassembly checks to the existing runtime packet validator, then adds
freshness and redaction checks for stale data and secret-like values.

Validation is local and shape-only. It does not contact Kafka, Strimzi,
GitHub, CI, or reviewers, and it cannot raise official BHS or make
``claimable_100`` true.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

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
TEMPLATE_ARTIFACT_TYPE = (
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase16.kafka_fanout_current_head_runtime_closure_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase16.kafka_fanout_current_head_runtime_closure_acceptance_packet.v1"
)
PACKET_EVIDENCE_STATUS = (
    "local_kafka_fanout_current_head_runtime_closure_acceptance_packet_shape_only"
)
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "kafka-fanout-current-head-runtime-closure-acceptance-packet.template.json"
)

MAX_RUNTIME_EVIDENCE_AGE = timedelta(hours=24)
REQUIRED_CLOSURE_TOP_LEVEL_FIELDS = ("freshness_checked_at", "redaction_scan")
REQUIRED_CLOSURE_CONTROLS = (
    "freshness_checked_at",
    "stale_runtime_timestamp_rejection",
    "redaction_scan_refs",
    "secret_like_value_rejection",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "contains_sensitive_values",
    "reviewed_redaction",
    "captured_at",
)
TEMPLATE_REDACTION_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_REDACTION_STATUSES = frozenset(
    {
        "redaction_scan_refs_supplied",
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
FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "secret",
        "token",
    }
)
SECRET_VALUE_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\b(password|passwd|pwd)\s*[:=]\s*\S+",
        r"\b(api[_-]?key|secret|token)\s*[:=]\s*[A-Za-z0-9_./+=-]{8,}",
        r"\bauthorization\s*[:=]\s*bearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bbearer\s+[A-Za-z0-9._~+/=-]{16,}",
        r"\bsk-[A-Za-z0-9]{20,}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"REDACTED_TEST_MARKER",
    )
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|local|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-16 Kafka fanout current-HEAD runtime closure packet validation is "
    "local shape-only and cannot raise official BHS.",
    "Real broker runtime proof must show the reviewed Kafka or Strimzi cluster "
    "accepted produce and consume traffic for the fanout path at the current "
    "HEAD.",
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
    "Command transcripts, SHA-256 digests, aggregate/ledger refs, PR/check "
    "refs, current HEAD/range binding, freshness, redaction scan, and "
    "independent reviewer acceptance still need external review before BHS "
    "100 is claimable.",
)
_VALUE_REPLACEMENTS = {
    _RUNTIME_TEMPLATE_ARTIFACT_TYPE: TEMPLATE_ARTIFACT_TYPE,
    _RUNTIME_PACKET_ARTIFACT_TYPE: PACKET_ARTIFACT_TYPE,
    _RUNTIME_TEMPLATE_SCHEMA_VERSION: TEMPLATE_SCHEMA_VERSION,
    _RUNTIME_PACKET_SCHEMA_VERSION: PACKET_SCHEMA_VERSION,
    _RUNTIME_PACKET_EVIDENCE_STATUS: PACKET_EVIDENCE_STATUS,
    "kafka_fanout_runtime_acceptance_packet": (
        "kafka_fanout_current_head_runtime_closure_acceptance_packet"
    ),
    "Kafka fanout runtime acceptance packet": (
        "Kafka fanout current-HEAD runtime closure acceptance packet"
    ),
}

__all__ = [
    "CURRENT_LOCAL_BHS_SCORE_CONTEXT",
    "EXPECTED_CONSUMER_GROUP",
    "EXPECTED_DLQ_TOPIC",
    "EXPECTED_FANOUT_TOPIC",
    "EXPECTED_RESULT_TOPIC",
    "MAX_RUNTIME_EVIDENCE_AGE",
    "PACKET_ARTIFACT_TYPE",
    "PACKET_EVIDENCE_STATUS",
    "PACKET_SCHEMA_VERSION",
    "PHASE_ID",
    "REQUIRED_CLOSURE_CONTROLS",
    "REQUIRED_COMMAND_NAMES",
    "REQUIRED_EVIDENCE_FAMILIES",
    "REQUIRED_TOPICS",
    "REQUIRED_TOP_LEVEL_FIELDS",
    "TEMPLATE_ARTIFACT_TYPE",
    "TEMPLATE_EVIDENCE_STATUS",
    "TEMPLATE_SCHEMA_VERSION",
    "load_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet",
    "load_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template",
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_blockers",
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_contract",
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_summary",
    "phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template",
    "validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet",
    "validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template",
]


def phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_contract() -> (
    dict[str, Any]
):
    """Return the nonclaiming PHASE-16 current-HEAD closure contract."""

    contract = deepcopy(phase16_kafka_fanout_runtime_acceptance_packet_contract())
    contract.update(
        {
            "phase": PHASE_ID,
            "scope": (
                "kafka_fanout_current_head_runtime_closure_acceptance_packet_"
                "shape_validation"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "requires_current_head_runtime_closure_refs": True,
            "requires_real_broker_runtime_refs": True,
            "requires_topic_describe_list_refs": True,
            "requires_retention_config_refs": True,
            "requires_consumer_group_lag_refs": True,
            "requires_retry_to_dlq_refs": True,
            "requires_result_fanout_reassembly_refs": True,
            "requires_command_transcripts_digests": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_reviewer_acceptance": True,
            "requires_freshness_checked_at": True,
            "requires_redaction_scan_refs": True,
            "required_closure_controls": list(REQUIRED_CLOSURE_CONTROLS),
            "rejects_stale_runtime_timestamps": True,
            "rejects_stale_commit_or_range": True,
            "rejects_placeholders_tbd": True,
            "rejects_template_as_evidence": True,
            "rejects_local_mock_dev_refs_as_final_runtime_proof": True,
            "rejects_secret_like_keys_or_values": True,
            "rejects_production_live_overclaims": True,
            "rejects_official_bhs_overclaims": True,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "remaining_blockers_for_bhs_100": (
                phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_blockers()
            ),
        }
    )
    return contract


def phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template() -> (
    dict[str, Any]
):
    """Return the checked-in non-evidence PHASE-16 closure packet template."""

    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def load_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-16 current-HEAD closure packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template(
            payload
        )
    )


def load_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-16 current-HEAD closure packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    normalized = _normalize_for_runtime_validator(payload)
    result = validate_phase16_kafka_fanout_runtime_acceptance_packet_template(
        normalized
    )
    closure_missing: list[str] = []
    closure_rejected: list[str] = []
    _validate_closure_additions(
        payload,
        mode="template",
        missing=closure_missing,
        rejected=closure_rejected,
    )
    return _finalize_result(
        result,
        payload,
        scope_suffix="template_validation",
        closure_missing=closure_missing,
        closure_rejected=closure_rejected,
    )


def validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Validate a supplied PHASE-16 current-HEAD runtime closure packet.

    A valid result means the packet has the required local structure for
    external review. This function does not dereference refs, run Kafka, run
    kubectl, authenticate reviewers, inspect PR checks, or raise official BHS.
    """

    normalized = _normalize_for_runtime_validator(payload)
    result = validate_phase16_kafka_fanout_runtime_acceptance_packet(
        normalized,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    closure_missing: list[str] = []
    closure_rejected: list[str] = []
    _validate_closure_additions(
        payload,
        mode="packet",
        missing=closure_missing,
        rejected=closure_rejected,
    )
    return _finalize_result(
        result,
        payload,
        scope_suffix="packet_validation",
        closure_missing=closure_missing,
        closure_rejected=closure_rejected,
    )


def phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase16",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-16 closure packet."""

    result = validate_phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_runtime_closure_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "supplied_runtime_refs_complete": result["supplied_runtime_refs_complete"],
        "validated_evidence_families": result["validated_evidence_families"],
        "validated_closure_controls": result["validated_closure_controls"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "current_head_runtime_closure_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_blockers()
        ),
    }


def phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_blockers() -> (
    list[str]
):
    """Return blockers that remain until real reviewed runtime closure exists."""

    return list(BHS_100_BLOCKERS)


def _normalize_for_runtime_validator(payload: Any) -> Any:
    if not isinstance(payload, Mapping):
        return payload

    normalized = dict(deepcopy(payload))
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


def _validate_closure_additions(
    payload: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(payload, Mapping):
        return

    for field in REQUIRED_CLOSURE_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    _validate_freshness(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_redaction_scan(
        _mapping(payload.get("redaction_scan")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        _reject_secret_like_content(payload, rejected=rejected)


def _validate_freshness(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    value = payload.get("freshness_checked_at")
    if _is_blank(value):
        missing.append("freshness_checked_at")
        return

    if mode == "template":
        if not _is_placeholder(str(value)):
            rejected.append("freshness_checked_at must be a placeholder in the template")
        return

    freshness_checked_at = _parse_timestamp(str(value))
    if freshness_checked_at is None:
        rejected.append("freshness_checked_at must be ISO-8601")
        return
    _reject_stale_runtime_timestamps(
        payload,
        checked_at=freshness_checked_at,
        rejected=rejected,
    )


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    complete = True
    for field in REQUIRED_REDACTION_SCAN_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"redaction_scan.{field}")
            complete = False

    status = str(section.get("status", "")).strip()
    allowed = TEMPLATE_REDACTION_STATUSES if mode == "template" else PACKET_REDACTION_STATUSES
    if status and status not in allowed:
        rejected.append(f"redaction_scan.status must be one of {sorted(allowed)}")
    if _is_claiming_status(status):
        rejected.append(
            "redaction_scan.status must not claim ready, healthy, passed, "
            "score100, or claimability"
        )

    if not _validate_ref(
        "redaction_scan",
        "scan_ref",
        section.get("scan_ref"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ):
        complete = False
    if not _validate_digest(
        "redaction_scan",
        "scan_sha256",
        section.get("scan_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ):
        complete = False

    if mode == "template":
        return complete

    if section.get("contains_sensitive_values") is not False:
        rejected.append("redaction_scan.contains_sensitive_values must be false")
    if section.get("reviewed_redaction") is not True:
        rejected.append("redaction_scan.reviewed_redaction must be true")
    if not _parse_timestamp(str(section.get("captured_at", ""))):
        rejected.append("redaction_scan.captured_at must be ISO-8601")
    return complete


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
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered != "freshness_checked_at" and lowered.endswith("_at"):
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
    checked = _as_utc(checked_at)
    if observed > checked:
        rejected.append(f"{path} must not be later than freshness_checked_at")
    elif checked - observed > MAX_RUNTIME_EVIDENCE_AGE:
        rejected.append(
            f"{path} is stale for PHASE-16 current-HEAD runtime closure packet"
        )


def _reject_secret_like_content(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS):
                _add_unique(
                    rejected,
                    f"{nested_path} must not appear in acceptance packet data",
                )
            _reject_secret_like_content(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_content(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                _add_unique(
                    rejected,
                    f"{path} must not contain raw credentials or secret-looking values",
                )
                break


def _finalize_result(
    result: Mapping[str, Any],
    payload: Any,
    *,
    scope_suffix: str,
    closure_missing: list[str],
    closure_rejected: list[str],
) -> dict[str, Any]:
    massaged = _massage_result(result, scope_suffix=scope_suffix)
    missing = _dedupe([*massaged.get("missing", []), *closure_missing])
    rejected = _dedupe([*massaged.get("rejected", []), *closure_rejected])
    no_findings = not missing and not rejected
    closure_controls_valid = not closure_missing and not closure_rejected

    if scope_suffix == "template_validation":
        massaged["template_shape_valid"] = (
            bool(massaged.get("template_shape_valid")) and no_findings
        )
        massaged["packet_shape_valid"] = False
    else:
        packet_shape_valid = bool(massaged.get("packet_shape_valid")) and no_findings
        massaged["packet_shape_valid"] = packet_shape_valid
        massaged["template_shape_valid"] = False
        massaged["supplied_runtime_refs_complete"] = (
            bool(massaged.get("supplied_runtime_refs_complete")) and no_findings
        )

    redaction_scan = _mapping(payload.get("redaction_scan")) if isinstance(payload, Mapping) else {}
    massaged.update(
        {
            "missing": missing,
            "rejected": rejected,
            "current_head_runtime_closure_controls_valid": closure_controls_valid,
            "validated_closure_controls": (
                list(REQUIRED_CLOSURE_CONTROLS) if closure_controls_valid else []
            ),
            "freshness_checked_at": (
                str(payload.get("freshness_checked_at", ""))
                if isinstance(payload, Mapping)
                else ""
            ),
            "redaction_scan_ref": str(redaction_scan.get("scan_ref", "")),
            "remaining_blockers_for_bhs_100": (
                phase16_kafka_fanout_current_head_runtime_closure_acceptance_packet_blockers()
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
                    "current-HEAD runtime closure evidence is still required"
                ),
            }
        )
    return massaged


def _massage_result(result: Mapping[str, Any], *, scope_suffix: str) -> dict[str, Any]:
    massaged = _replace_values(deepcopy(dict(result)))
    massaged.update(
        {
            "scope": (
                "phase16_kafka_fanout_current_head_runtime_closure_"
                f"acceptance_packet_{scope_suffix}"
            ),
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "helper_claims_production_or_live_evidence": False,
            "helper_authenticates_reviewed_runtime_evidence": False,
            "local_shape_validation_can_raise_official_bhs": False,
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


def _dedupe(values: list[Any]) -> list[str]:
    deduped: list[str] = []
    for value in values:
        text = str(value)
        if text not in deduped:
            deduped.append(text)
    return deduped


def _add_unique(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)
