"""PHASE-17 outbox/reassembly/DLQ acceptance packet validation.

This module validates a local JSON shape for PHASE-17 outbox publisher,
Postgres outbox claim/publish/failure, result reassembly, idempotency,
retry-to-DLQ, and result sink evidence. It is deliberately fail-closed:
validation only proves that required references are present for external
review. It does not dereference artifacts, contact Postgres or Kafka,
authenticate reviewers, raise official BHS, or make ``claimable_100`` true.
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


PHASE_ID = "PHASE-17"
CURRENT_LOCAL_BHS_SCORE_CONTEXT = 80
TEMPLATE_ARTIFACT_TYPE = (
    "phase17_outbox_reassembly_dlq_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase17_outbox_reassembly_dlq_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase17.outbox_reassembly_dlq_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase17.outbox_reassembly_dlq_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_outbox_reassembly_dlq_acceptance_shape_only"

EXPECTED_OUTBOX_TABLE = "translation_outbox"
EXPECTED_DLQ_TABLE = "translation_dead_letters"
EXPECTED_RESULT_SINK = "translation_results"
EXPECTED_PUBLISHER_DAEMON = "edc-translation-outbox-publisher"
EXPECTED_SEGMENT_TOPIC = "translation-segments"
EXPECTED_RESULT_TOPIC = "translation-results"
EXPECTED_DLQ_TOPIC = "translation-dlq"
REQUIRED_TOPICS = (
    EXPECTED_SEGMENT_TOPIC,
    EXPECTED_RESULT_TOPIC,
    EXPECTED_DLQ_TOPIC,
)
REQUIRED_EVIDENCE_FAMILIES = (
    "outbox_publisher_daemon",
    "postgres_outbox_claim_publish_failure",
    "persisted_reassembly",
    "idempotency_keys",
    "retry_to_dlq",
    "result_sink",
    "topic_refs",
    "current_commit_range",
    "aggregate_ledger",
    "pr_checks",
    "command_transcripts_digests",
    "independent_review",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "outbox_publisher_daemon",
        "postgres_outbox_claim_publish_failure",
        "persisted_reassembly",
        "idempotency_keys",
        "retry_to_dlq",
        "result_sink",
        "topic_refs",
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
    "outbox_publisher_daemon_refs",
    "postgres_outbox_refs",
    "persisted_reassembly_refs",
    "idempotency_key_refs",
    "retry_to_dlq_refs",
    "result_sink_refs",
    "topic_refs",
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
    "environment",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "acceptance_scope",
)
REQUIRED_OUTBOX_DAEMON_FIELDS = (
    "status",
    "daemon_name",
    "daemon_deployment_ref",
    "daemon_deployment_sha256",
    "daemon_health_ref",
    "daemon_health_sha256",
    "claim_loop_transcript_ref",
    "claim_loop_transcript_sha256",
    "graceful_shutdown_ref",
    "graceful_shutdown_sha256",
    "outbox_table",
    "captured_at",
)
REQUIRED_POSTGRES_OUTBOX_FIELDS = (
    "status",
    "outbox_table",
    "claim_sql_ref",
    "claim_sql_sha256",
    "publish_sql_ref",
    "publish_sql_sha256",
    "failure_sql_ref",
    "failure_sql_sha256",
    "claim_transcript_ref",
    "claim_transcript_sha256",
    "publish_transcript_ref",
    "publish_transcript_sha256",
    "failure_transcript_ref",
    "failure_transcript_sha256",
    "claimed_rows",
    "published_rows",
    "failed_rows",
    "retryable_failed_rows",
    "captured_at",
)
REQUIRED_REASSEMBLY_FIELDS = (
    "status",
    "reassembly_store_ref",
    "reassembly_store_sha256",
    "reassembly_write_transcript_ref",
    "reassembly_write_transcript_sha256",
    "expected_segments",
    "received_results",
    "persisted_segments",
    "persisted_result_ref",
    "persisted_result_sha256",
    "duplicate_result_count",
    "missing_segment_count",
    "failed_segment_count",
    "captured_at",
)
REQUIRED_IDEMPOTENCY_FIELDS = (
    "status",
    "idempotency_key_scheme_ref",
    "idempotency_key_scheme_sha256",
    "dedupe_transcript_ref",
    "dedupe_transcript_sha256",
    "idempotency_collision_ref",
    "idempotency_collision_sha256",
    "idempotency_key_count",
    "unique_idempotency_key_count",
    "duplicate_attempt_count",
    "duplicate_publish_count",
    "captured_at",
)
REQUIRED_RETRY_DLQ_FIELDS = (
    "status",
    "dlq_table_ref",
    "dlq_table_sha256",
    "retry_policy_ref",
    "retry_policy_sha256",
    "retry_transcript_ref",
    "retry_transcript_sha256",
    "dlq_record_ref",
    "dlq_record_sha256",
    "source_topic",
    "dlq_topic",
    "attempts_observed",
    "max_retries",
    "dlq_record_count",
    "terminal_failure_recorded",
    "captured_at",
)
REQUIRED_RESULT_SINK_FIELDS = (
    "status",
    "result_sink_name",
    "result_sink_ref",
    "result_sink_sha256",
    "result_publish_transcript_ref",
    "result_publish_transcript_sha256",
    "result_sink_query_ref",
    "result_sink_query_sha256",
    "expected_results",
    "published_results",
    "sinked_results",
    "reassembled_result_count",
    "captured_at",
)
REQUIRED_TOPIC_FIELDS = (
    "status",
    "topics_applicable",
    "topic_contract_ref",
    "topic_contract_sha256",
    "topic_describe_ref",
    "topic_describe_sha256",
    "required_topics",
    "observed_topics",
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
    "range_review_sha256",
    "refs_bind_current_commit",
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
    "aggregate_claims_official_bhs",
    "aggregate_claims_claimable_100",
    "refs_bind_current_commit",
    "captured_at",
)
REQUIRED_PR_FIELDS = (
    "status",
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
REQUIRED_REVIEW_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "approval_artifact_ref",
    "approval_artifact_sha256",
    "approval_transcript_ref",
    "approval_transcript_sha256",
    "disproof_attempt_ref",
    "disproof_attempt_sha256",
    "approval_status",
    "reviewed_at",
    "independent",
    "no_self_review",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_or_live_evidence_claimed",
    "phase17_bhs_100_claimed",
    "helper_authenticates_reviewed_runtime_evidence",
    "helper_verifies_artifact_existence",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "real_reviewed_runtime_evidence_complete",
    "official_score_authority_attached",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "outbox_publisher_daemon_refs": REQUIRED_OUTBOX_DAEMON_FIELDS,
    "postgres_outbox_refs": REQUIRED_POSTGRES_OUTBOX_FIELDS,
    "persisted_reassembly_refs": REQUIRED_REASSEMBLY_FIELDS,
    "idempotency_key_refs": REQUIRED_IDEMPOTENCY_FIELDS,
    "retry_to_dlq_refs": REQUIRED_RETRY_DLQ_FIELDS,
    "result_sink_refs": REQUIRED_RESULT_SINK_FIELDS,
    "topic_refs": REQUIRED_TOPIC_FIELDS,
    "current_commit_range_refs": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_FIELDS,
    "pr_check_refs": REQUIRED_PR_FIELDS,
    "command_transcripts_digests": ("items",),
    "independent_review_refs": REQUIRED_REVIEW_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "evidence-templates"
    / "outbox-reassembly-dlq-acceptance-packet.template.json"
)

BHS_100_BLOCKERS = (
    "PHASE-17 outbox/reassembly/DLQ packet validation is local shape-only.",
    "A reviewed outbox publisher daemon run must prove claim-loop, health, "
    "and graceful shutdown behavior against the target runtime.",
    "Reviewed Postgres outbox claim, publish, and failure transcripts must "
    "prove durable transactional behavior.",
    "Persisted reassembly evidence must prove every segment result is written "
    "to the durable result store for the same job.",
    "Idempotency evidence must prove duplicate attempts do not duplicate "
    "published outbox messages or result writes.",
    "Retry-to-DLQ evidence must prove terminal failures land in durable DLQ "
    "storage and the configured DLQ topic when Kafka topics are applicable.",
    "Result sink evidence must prove published results and persisted results "
    "match the expected result count.",
    "Current HEAD/range, aggregate/ledger, PR/check, command transcript, "
    "digest, and independent reviewer artifacts still require external review.",
)
NONCLAIMING_REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_local_shape_only",
        "reviewed_with_blockers",
    }
)
SHA256_RE = re.compile(r"^(sha256:)?[0-9a-fA-F]{64}$")
FULL_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


@dataclass(frozen=True)
class Phase17OutboxReassemblyDlqAcceptancePacketResult:
    """Structured result for PHASE-17 acceptance packet validation."""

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
    reviewed_commit_sha: str
    reviewed_commit_range: str
    outbox_publisher_daemon_ref: str
    postgres_outbox_claim_ref: str
    persisted_reassembly_ref: str
    idempotency_key_ref: str
    retry_to_dlq_ref: str
    result_sink_ref: str
    topic_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    command_transcript_names: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    helper_claims_production_or_live_evidence: bool
    helper_authenticates_reviewed_runtime_evidence: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase17_outbox_reassembly_dlq_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-17 outbox/reassembly/DLQ packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_name": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "current_local_bhs_score_context": CURRENT_LOCAL_BHS_SCORE_CONTEXT,
        "required_topics": list(REQUIRED_TOPICS),
        "expected_outbox_table": EXPECTED_OUTBOX_TABLE,
        "expected_dlq_table": EXPECTED_DLQ_TABLE,
        "expected_result_sink": EXPECTED_RESULT_SINK,
        "expected_publisher_daemon": EXPECTED_PUBLISHER_DAEMON,
        "required_evidence_families": list(REQUIRED_EVIDENCE_FAMILIES),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            key: list(fields) for key, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "requires_outbox_publisher_daemon_refs": True,
        "requires_postgres_outbox_claim_publish_failure_refs": True,
        "requires_persisted_reassembly_refs": True,
        "requires_idempotency_key_refs": True,
        "requires_retry_to_dlq_refs": True,
        "requires_result_sink_refs": True,
        "requires_topic_refs_when_applicable": True,
        "requires_command_transcripts_digests": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_head_range_refs": True,
        "requires_independent_reviewer_approval": True,
        "rejects_template_as_evidence": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_missing_digests": True,
        "rejects_stale_commit_or_range": True,
        "rejects_invalid_segment_result_counts": True,
        "rejects_self_review": True,
        "rejects_secret_like_values": True,
        "rejects_official_bhs_overclaims": True,
        "rejects_claimable_100_overclaims": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase17_outbox_reassembly_dlq_acceptance_packet_blockers()
        ),
    }


def phase17_outbox_reassembly_dlq_acceptance_packet_template() -> dict[str, Any]:
    """Return the checked-in non-evidence PHASE-17 packet template."""

    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def load_phase17_outbox_reassembly_dlq_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-17 template as non-evidence."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase17_outbox_reassembly_dlq_acceptance_packet_template(payload)


def load_phase17_outbox_reassembly_dlq_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase17",
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-17 packet shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase17_outbox_reassembly_dlq_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_phase17_outbox_reassembly_dlq_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in PHASE-17 template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase17_outbox_reassembly_dlq_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase17",
) -> dict[str, Any]:
    """Validate a supplied PHASE-17 outbox/reassembly/DLQ packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase17_outbox_reassembly_dlq_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase17",
) -> dict[str, Any]:
    """Return a compact fail-closed summary for a supplied PHASE-17 packet."""

    result = validate_phase17_outbox_reassembly_dlq_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "outbox_reassembly_dlq_refs_supplied_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "supplied_runtime_refs_complete": result[
            "supplied_runtime_refs_complete"
        ],
        "validated_evidence_families": result["validated_evidence_families"],
        "reviewed_commit_sha": result["reviewed_commit_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase17_outbox_reassembly_dlq_acceptance_packet_blockers()
        ),
    }


def phase17_outbox_reassembly_dlq_acceptance_packet_blockers() -> list[str]:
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

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase17_outbox_reassembly_dlq_acceptance_packet_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_runtime_refs_complete=False,
            validated_evidence_families=[],
            missing=[],
            rejected=[
                "PHASE-17 outbox/reassembly/DLQ acceptance packet must be a JSON object"
            ],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing, rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, fields, section_name, missing)

    _validate_review_subject(
        sections.get("review_subject", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_outbox_daemon(
        sections.get("outbox_publisher_daemon_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_postgres_outbox(
        sections.get("postgres_outbox_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_reassembly(
        sections.get("persisted_reassembly_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_idempotency(
        sections.get("idempotency_key_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_retry_dlq(
        sections.get("retry_to_dlq_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_result_sink(
        sections.get("result_sink_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_topics(
        sections.get("topic_refs", {}),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_commit_section(
        "current_commit_range_refs",
        sections.get("current_commit_range_refs", {}),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate(
        sections.get("aggregate_ledger_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_pr_checks(
        sections.get("pr_check_refs", {}),
        mode=mode,
        rejected=rejected,
    )
    _validate_commands(
        sections.get("command_transcripts_digests", {}),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_independent_review(
        sections.get("independent_review_refs", {}),
        mode=mode,
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_guardrails(
        sections.get("claimability_guardrails", {}),
        rejected=rejected,
    )

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_disallowed_refs(payload, rejected=rejected)
        _reject_recursive_overclaims(payload, rejected=rejected)
        _reject_secret_like_fields_and_values(payload, rejected=rejected)
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)

    family_sections = {
        "outbox_publisher_daemon": "outbox_publisher_daemon_refs",
        "postgres_outbox_claim_publish_failure": "postgres_outbox_refs",
        "persisted_reassembly": "persisted_reassembly_refs",
        "idempotency_keys": "idempotency_key_refs",
        "retry_to_dlq": "retry_to_dlq_refs",
        "result_sink": "result_sink_refs",
        "topic_refs": "topic_refs",
        "current_commit_range": "current_commit_range_refs",
        "aggregate_ledger": "aggregate_ledger_refs",
        "pr_checks": "pr_check_refs",
        "command_transcripts_digests": "command_transcripts_digests",
        "independent_review": "independent_review_refs",
    }
    validated_families = [
        family
        for family, section_name in family_sections.items()
        if section_name in sections
        and not any(
            item == section_name or item.startswith(f"{section_name}.")
            for item in missing
        )
    ]
    for family, section_name in family_sections.items():
        if section_name not in sections or any(
            item == section_name or item.startswith(f"{section_name}.")
            for item in missing
        ):
            missing.append(f"evidence_family.{family}")

    missing = list(dict.fromkeys(missing))
    rejected = list(dict.fromkeys(rejected))
    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase17_outbox_reassembly_dlq_acceptance_packet_{mode}_validation",
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=packet_shape_valid,
        validated_evidence_families=(
            validated_families if packet_shape_valid else []
        ),
        missing=missing,
        rejected=rejected,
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
        rejected.append("phase_id must be PHASE-17")
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append("artifact_type must be the PHASE-17 template type")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append("schema_version must be the PHASE-17 template schema")
        if payload.get("template_only") is not True:
            rejected.append("template_only must be true for the template")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append("evidence_status must be template_non_evidence")
        return

    if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
        rejected.append("artifact_type must be the PHASE-17 packet type")
    if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
        rejected.append("schema_version must be the PHASE-17 packet schema")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
        rejected.append(
            "evidence_status must be local_outbox_reassembly_dlq_acceptance_shape_only"
        )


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
    if mode != "packet":
        return
    if _looks_local_environment(section.get("environment")):
        rejected.append("review_subject.environment must not be local, dev, mock, or test")
    _validate_commit_binding(
        "review_subject",
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_outbox_daemon(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("outbox_publisher_daemon_refs", section, rejected)
    _validate_ref_fields("outbox_publisher_daemon_refs", section, mode, rejected)
    _validate_digest_fields("outbox_publisher_daemon_refs", section, mode, rejected)
    _validate_timestamp(
        "outbox_publisher_daemon_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    if mode != "packet":
        return
    if section.get("daemon_name") != EXPECTED_PUBLISHER_DAEMON:
        rejected.append(
            "outbox_publisher_daemon_refs.daemon_name must be "
            f"{EXPECTED_PUBLISHER_DAEMON}"
        )
    if section.get("outbox_table") != EXPECTED_OUTBOX_TABLE:
        rejected.append(
            f"outbox_publisher_daemon_refs.outbox_table must be {EXPECTED_OUTBOX_TABLE}"
        )


def _validate_postgres_outbox(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("postgres_outbox_refs", section, rejected)
    _validate_ref_fields("postgres_outbox_refs", section, mode, rejected)
    _validate_digest_fields("postgres_outbox_refs", section, mode, rejected)
    _validate_timestamp("postgres_outbox_refs.captured_at", section.get("captured_at"), rejected)
    if mode != "packet":
        return
    if section.get("outbox_table") != EXPECTED_OUTBOX_TABLE:
        rejected.append(f"postgres_outbox_refs.outbox_table must be {EXPECTED_OUTBOX_TABLE}")
    if not _positive_int(section.get("claimed_rows")):
        rejected.append("postgres_outbox_refs.claimed_rows must be positive")
    if not _positive_int(section.get("published_rows")):
        rejected.append("postgres_outbox_refs.published_rows must be positive")
    if not _positive_int(section.get("failed_rows")):
        rejected.append("postgres_outbox_refs.failed_rows must be positive")
    retryable_failed_rows = _int_value(section.get("retryable_failed_rows"))
    if retryable_failed_rows is None or retryable_failed_rows < 0:
        rejected.append(
            "postgres_outbox_refs.retryable_failed_rows must be zero or positive"
        )
    failed_rows = _int_value(section.get("failed_rows"))
    if (
        retryable_failed_rows is not None
        and failed_rows is not None
        and retryable_failed_rows > failed_rows
    ):
        rejected.append(
            "postgres_outbox_refs.retryable_failed_rows must not exceed failed_rows"
        )


def _validate_reassembly(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("persisted_reassembly_refs", section, rejected)
    _validate_ref_fields("persisted_reassembly_refs", section, mode, rejected)
    _validate_digest_fields("persisted_reassembly_refs", section, mode, rejected)
    _validate_timestamp(
        "persisted_reassembly_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    if mode != "packet":
        return
    expected = _int_value(section.get("expected_segments"))
    received = _int_value(section.get("received_results"))
    persisted = _int_value(section.get("persisted_segments"))
    if not _positive_int(expected):
        rejected.append("persisted_reassembly_refs.expected_segments must be positive")
    if expected is not None and received != expected:
        rejected.append(
            "persisted_reassembly_refs.received_results must match expected_segments"
        )
    if expected is not None and persisted != expected:
        rejected.append(
            "persisted_reassembly_refs.persisted_segments must match expected_segments"
        )
    if section.get("duplicate_result_count") != 0:
        rejected.append("persisted_reassembly_refs.duplicate_result_count must be 0")
    if section.get("missing_segment_count") != 0:
        rejected.append("persisted_reassembly_refs.missing_segment_count must be 0")
    if section.get("failed_segment_count") != 0:
        rejected.append("persisted_reassembly_refs.failed_segment_count must be 0")


def _validate_idempotency(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("idempotency_key_refs", section, rejected)
    _validate_ref_fields("idempotency_key_refs", section, mode, rejected)
    _validate_digest_fields("idempotency_key_refs", section, mode, rejected)
    _validate_timestamp("idempotency_key_refs.captured_at", section.get("captured_at"), rejected)
    if mode != "packet":
        return
    key_count = _int_value(section.get("idempotency_key_count"))
    unique_count = _int_value(section.get("unique_idempotency_key_count"))
    if not _positive_int(key_count):
        rejected.append("idempotency_key_refs.idempotency_key_count must be positive")
    if key_count is not None and unique_count != key_count:
        rejected.append(
            "idempotency_key_refs.unique_idempotency_key_count must match idempotency_key_count"
        )
    if not _positive_int(section.get("duplicate_attempt_count")):
        rejected.append("idempotency_key_refs.duplicate_attempt_count must be positive")
    if section.get("duplicate_publish_count") != 0:
        rejected.append("idempotency_key_refs.duplicate_publish_count must be 0")


def _validate_retry_dlq(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("retry_to_dlq_refs", section, rejected)
    _validate_ref_fields("retry_to_dlq_refs", section, mode, rejected)
    _validate_digest_fields("retry_to_dlq_refs", section, mode, rejected)
    _validate_timestamp("retry_to_dlq_refs.captured_at", section.get("captured_at"), rejected)
    if mode != "packet":
        return
    if section.get("source_topic") != EXPECTED_SEGMENT_TOPIC:
        rejected.append(f"retry_to_dlq_refs.source_topic must be {EXPECTED_SEGMENT_TOPIC}")
    if section.get("dlq_topic") != EXPECTED_DLQ_TOPIC:
        rejected.append(f"retry_to_dlq_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}")
    attempts = _int_value(section.get("attempts_observed"))
    max_retries = _int_value(section.get("max_retries"))
    if not _positive_int(max_retries):
        rejected.append("retry_to_dlq_refs.max_retries must be positive")
    if attempts is None or attempts < (max_retries or 0):
        rejected.append("retry_to_dlq_refs.attempts_observed must meet max_retries")
    if not _positive_int(section.get("dlq_record_count")):
        rejected.append("retry_to_dlq_refs.dlq_record_count must be positive")
    if section.get("terminal_failure_recorded") is not True:
        rejected.append("retry_to_dlq_refs.terminal_failure_recorded must be true")


def _validate_result_sink(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("result_sink_refs", section, rejected)
    _validate_ref_fields("result_sink_refs", section, mode, rejected)
    _validate_digest_fields("result_sink_refs", section, mode, rejected)
    _validate_timestamp("result_sink_refs.captured_at", section.get("captured_at"), rejected)
    if mode != "packet":
        return
    if section.get("result_sink_name") != EXPECTED_RESULT_SINK:
        rejected.append(f"result_sink_refs.result_sink_name must be {EXPECTED_RESULT_SINK}")
    expected = _int_value(section.get("expected_results"))
    published = _int_value(section.get("published_results"))
    sinked = _int_value(section.get("sinked_results"))
    if not _positive_int(expected):
        rejected.append("result_sink_refs.expected_results must be positive")
    if expected is not None and published != expected:
        rejected.append("result_sink_refs.published_results must match expected_results")
    if expected is not None and sinked != expected:
        rejected.append("result_sink_refs.sinked_results must match expected_results")
    if not _positive_int(section.get("reassembled_result_count")):
        rejected.append("result_sink_refs.reassembled_result_count must be positive")


def _validate_topics(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_status("topic_refs", section, rejected)
    _validate_ref_fields("topic_refs", section, mode, rejected)
    _validate_digest_fields("topic_refs", section, mode, rejected)
    _validate_timestamp("topic_refs.captured_at", section.get("captured_at"), rejected)
    if mode != "packet":
        return
    if section.get("topics_applicable") is not True:
        rejected.append("topic_refs.topics_applicable must be true")
    _require_topics("topic_refs.required_topics", section.get("required_topics"), missing)
    _require_topics("topic_refs.observed_topics", section.get("observed_topics"), missing)


def _validate_commit_section(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _validate_status(prefix, section, rejected)
    _validate_ref_fields(prefix, section, mode, rejected)
    _validate_digest_fields(prefix, section, mode, rejected)
    _validate_timestamp(f"{prefix}.captured_at", section.get("captured_at"), rejected)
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


def _validate_aggregate(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("aggregate_ledger_refs", section, rejected)
    _validate_ref_fields("aggregate_ledger_refs", section, mode, rejected)
    _validate_digest_fields("aggregate_ledger_refs", section, mode, rejected)
    _validate_timestamp(
        "aggregate_ledger_refs.captured_at",
        section.get("captured_at"),
        rejected,
    )
    if section.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    if section.get("aggregate_claims_official_bhs") is not False:
        rejected.append(
            "aggregate_ledger_refs.aggregate_claims_official_bhs must be false"
        )
    if section.get("aggregate_claims_claimable_100") is not False:
        rejected.append(
            "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false"
        )


def _validate_pr_checks(
    section: Mapping[str, Any],
    *,
    mode: str,
    rejected: list[str],
) -> None:
    _validate_status("pr_check_refs", section, rejected)
    _validate_ref_fields("pr_check_refs", section, mode, rejected)
    _validate_digest_fields("pr_check_refs", section, mode, rejected)
    _validate_timestamp("pr_check_refs.captured_at", section.get("captured_at"), rejected)
    if section.get("checks_bind_current_commit") is not True:
        rejected.append("pr_check_refs.checks_bind_current_commit must be true")


def _validate_commands(
    section: Mapping[str, Any],
    *,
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
        _validate_digest_fields(prefix, item, mode, rejected)
        _validate_timestamp(f"{prefix}.captured_at", item.get("captured_at"), rejected)
        if item.get("digest_algorithm") != "sha256":
            rejected.append(f"{prefix}.digest_algorithm must be sha256")
        if item.get("expected_exit_code") != item.get("actual_exit_code"):
            rejected.append(f"{prefix}.actual_exit_code must match expected_exit_code")
        if mode == "packet" and item.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
    for name in REQUIRED_COMMAND_NAMES - observed_names:
        missing.append(f"command_transcripts_digests.required_command.{name}")


def _validate_independent_review(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    rejected: list[str],
) -> None:
    _validate_status("independent_review_refs", section, rejected)
    _validate_ref_fields("independent_review_refs", section, mode, rejected)
    _validate_digest_fields("independent_review_refs", section, mode, rejected)
    _validate_timestamp("independent_review_refs.reviewed_at", section.get("reviewed_at"), rejected)
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if mode == "packet":
        if not reviewer_id or _is_placeholder(reviewer_id) or _looks_mock(reviewer_id):
            rejected.append(
                "independent_review_refs.reviewer_id must identify an independent reviewer"
            )
        if reviewer_id and candidate_id and reviewer_id.casefold() == candidate_id.casefold():
            rejected.append(
                "independent_review_refs.reviewer_id must not match candidate_implementer_id"
            )
        if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
            rejected.append(
                "independent_review_refs.reviewer_id must not match implementer_id"
            )
    if section.get("approval_status") not in NONCLAIMING_REVIEW_STATUSES:
        rejected.append("independent_review_refs.approval_status must be nonclaiming")
    if section.get("independent") is not True:
        rejected.append("independent_review_refs.independent must be true")
    if section.get("no_self_review") is not True:
        rejected.append("independent_review_refs.no_self_review must be true")


def _validate_guardrails(section: Mapping[str, Any], *, rejected: list[str]) -> None:
    expected_false = (
        "claimable_100",
        "claimable_bhs_100",
        "production_or_live_evidence_claimed",
        "phase17_bhs_100_claimed",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_verifies_artifact_existence",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "real_reviewed_runtime_evidence_complete",
        "official_score_authority_attached",
    )
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in expected_false:
        if section.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")


def _validate_status(prefix: str, section: Mapping[str, Any], rejected: list[str]) -> None:
    status = str(section.get("status", "")).strip()
    if _is_claiming_status(status):
        rejected.append(
            f"{prefix}.status must not claim ready, healthy, passed, score100, or claimable"
        )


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


def _validate_digest_fields(
    prefix: str,
    section: Mapping[str, Any],
    mode: str,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if not field.endswith("_sha256"):
            continue
        path = f"{prefix}.{field}"
        text = str(value or "").strip()
        if mode == "template" and _is_placeholder(text):
            continue
        if not _is_sha256(text):
            rejected.append(f"{path} must be SHA-256")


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
        rejected.append(f"{prefix}.current_head_sha must be a 40-character SHA")
    elif current_commit_sha and commit_text != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in range_text:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    elif current_commit_range and range_text != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match current range")
    if _range_head(range_text) and _range_head(range_text) != commit_text:
        rejected.append(f"{prefix}.reviewed_commit_range head must match current_head_sha")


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
        path = f"{prefix}.{field}" if prefix else field
        if field not in payload or _is_blank(payload.get(field)):
            missing.append(path)


def _require_template_placeholder(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not _is_placeholder(text):
        rejected.append(f"{path} must be a placeholder in the template")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    text = str(value or "").strip()
    if not text or _is_placeholder(text):
        rejected.append(f"{path} must reference a real current artifact")
        return
    if _is_template_ref(text):
        rejected.append(f"{path} must not reference a template as evidence")
        return
    if _is_disallowed_ref(text):
        rejected.append(f"{path} must not reference local, mock, dev, or fixture proof")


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
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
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
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if key_text.endswith("_ref") or key_text.endswith("_refs"):
                _reject_disallowed_refs(
                    nested,
                    rejected=rejected,
                    path=nested_path,
                )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_disallowed_refs(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and (_is_template_ref(value) or _is_disallowed_ref(value)):
        rejected.append(f"{path} must not reference template/local/mock/dev proof")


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
            if normalized in _score_claim_keys() and _int_value(nested) == 100:
                rejected.append(f"{nested_path} must not be 100")
            if (
                normalized.endswith("status")
                or normalized.endswith("result")
                or normalized.endswith("summary")
            ) and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim ready, healthy, passed, "
                    "score100, or claimable"
                )
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _string_claims_bhs_100(value):
        rejected.append(f"{path} must not contain BHS 100 or claimable wording")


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
            if _secret_like_key(normalized):
                rejected.append(f"{nested_path} must not contain secret-like keys")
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
    elif isinstance(value, str) and _secret_like_value(value):
        rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_runtime_refs_complete: bool,
    validated_evidence_families: list[str],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    daemon = _mapping(payload.get("outbox_publisher_daemon_refs"))
    postgres = _mapping(payload.get("postgres_outbox_refs"))
    reassembly = _mapping(payload.get("persisted_reassembly_refs"))
    idempotency = _mapping(payload.get("idempotency_key_refs"))
    retry_dlq = _mapping(payload.get("retry_to_dlq_refs"))
    result_sink = _mapping(payload.get("result_sink_refs"))
    topic_refs = _mapping(payload.get("topic_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_check = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("independent_review_refs"))
    return Phase17OutboxReassemblyDlqAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        **{
            "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "packet_artifact_type": PACKET_ARTIFACT_TYPE,
            "template_schema_version": TEMPLATE_SCHEMA_VERSION,
            "packet_schema_version": PACKET_SCHEMA_VERSION,
        },
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_runtime_refs_complete=supplied_runtime_refs_complete,
        validated_evidence_families=validated_evidence_families,
        reviewed_commit_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        outbox_publisher_daemon_ref=str(daemon.get("daemon_deployment_ref", "")),
        postgres_outbox_claim_ref=str(postgres.get("claim_transcript_ref", "")),
        persisted_reassembly_ref=str(reassembly.get("persisted_result_ref", "")),
        idempotency_key_ref=str(idempotency.get("idempotency_key_scheme_ref", "")),
        retry_to_dlq_ref=str(retry_dlq.get("retry_transcript_ref", "")),
        result_sink_ref=str(result_sink.get("result_sink_ref", "")),
        topic_ref=str(topic_refs.get("topic_contract_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_check.get("pr_ref", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        command_transcript_names=_command_names(
            payload.get("command_transcripts_digests")
        ),
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        helper_claims_production_or_live_evidence=False,
        helper_authenticates_reviewed_runtime_evidence=False,
        missing=missing,
        rejected=rejected,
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
    names: list[str] = []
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
    return value if isinstance(value, int) else None


def _positive_int(value: Any) -> bool:
    int_value = _int_value(value)
    return int_value is not None and int_value > 0


def _range_head(value: str) -> str:
    if ".." not in value:
        return ""
    return value.rsplit("..", 1)[1].strip()


def _is_sha256(value: str) -> bool:
    return bool(SHA256_RE.fullmatch(value.strip()))


def _is_placeholder(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        not lowered
        or lowered.startswith("<")
        or lowered.endswith(">")
        or any(
            marker in lowered
            for marker in ("placeholder", "path-to-", "replace-me", "tbd", "todo")
        )
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template.json" in lowered
        or ".template." in lowered
        or "docs/evidence-templates" in lowered
        or lowered.startswith("template://")
        or lowered in {"template_non_evidence", "template_placeholder"}
    )


def _is_disallowed_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    if lowered.startswith(("dev://", "development://", "local://", "mock://")):
        return True
    parsed = urlparse(lowered)
    if parsed.scheme == "file":
        return True
    host = parsed.hostname or ""
    if host in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or host.endswith(".local"):
        return True
    text = parsed.path or lowered
    segments = [
        segment
        for segment in re.split(r"[/\\_.:@-]+", text.casefold())
        if segment
    ]
    disallowed = {
        "dev",
        "development",
        "fake",
        "fixture",
        "fixtures",
        "local",
        "localhost",
        "mock",
        "mocks",
        "sample",
        "samples",
        "tmp",
    }
    return bool(set(segments) & disallowed)


def _looks_local_environment(value: Any) -> bool:
    lowered = str(value or "").strip().casefold()
    return lowered in {"dev", "development", "kind", "local", "mock", "test"}


def _looks_mock(value: str) -> bool:
    tokens = {token for token in re.split(r"[\W_]+", value.casefold()) if token}
    return bool(tokens & {"fake", "fixture", "mock", "sample", "todo"})


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in {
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
        "score100",
        "score_100",
        "success",
        "validated",
    }


def _boolean_claim_keys() -> set[str]:
    return {
        "aggregate_claims_claimable_100",
        "aggregate_claims_official_bhs",
        "claimable_100",
        "claimable_bhs_100",
        "helper_authenticates_reviewed_runtime_evidence",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "official_score_authority_attached",
        "phase17_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "real_reviewed_runtime_evidence_complete",
        "template_is_evidence",
    }


def _score_claim_keys() -> set[str]:
    return {"bhs_score", "official_bhs_score", "phase17_score_claimed", "score"}


def _string_claims_bhs_100(value: str) -> bool:
    lowered = value.casefold()
    return any(
        marker in lowered
        for marker in (
            "100/100",
            "bhs100",
            "bhs 100",
            "claimable bhs 100",
            "claimable_100: true",
            "claimable_100=true",
            "official_bhs_score: 100",
            "score100",
        )
    )


def _secret_like_key(normalized_key: str) -> bool:
    return any(
        token in normalized_key
        for token in (
            "api_key",
            "apikey",
            "authorization",
            "bearer",
            "password",
            "private_key",
            "secret",
            "token",
        )
    ) and normalized_key not in {
        "dlq_topic",
        "source_topic",
        "topic_contract_ref",
        "topic_contract_sha256",
        "topic_describe_ref",
        "topic_describe_sha256",
        "topic_refs",
        "topics_applicable",
        "required_topics",
        "observed_topics",
    }


def _secret_like_value(value: str) -> bool:
    lowered = value.casefold()
    return bool(
        re.search(
            r"(password\s*=|api[_-]?key\s*=|private[_-]?key|bearer\s+[a-z0-9])",
            lowered,
        )
        or re.search(r"\b(ghp|github_pat|sk)-[a-z0-9_]{12,}", lowered)
        or re.search(r"\bAKIA[0-9A-Z]{16}\b", value)
    )
