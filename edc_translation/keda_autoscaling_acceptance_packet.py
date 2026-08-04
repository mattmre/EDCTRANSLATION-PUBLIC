"""PHASE-36 KEDA autoscaling acceptance packet validation.

This module validates a local-only PHASE-36 KEDA autoscaling acceptance packet
shape. It does not query Kubernetes, KEDA, Kafka, Prometheus, GitHub, or any
artifact store. Passing validation means the supplied packet has the expected
shape only; it does not make PHASE-36 complete or claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-36"
TEMPLATE_ARTIFACT_TYPE = "phase36_keda_autoscaling_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase36_keda_autoscaling_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase36.keda_autoscaling_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase36.keda_autoscaling_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_keda_autoscaling_acceptance_shape_only"

ACCEPTED_SOURCE_ENVIRONMENTS = frozenset(
    {"approved_staging_cluster", "production_cluster"}
)
REVIEW_STATUSES = frozenset(
    {"pending_external_validation", "shape_only_reviewed"}
)
TEMPLATE_REVIEW_STATUSES = frozenset(
    {"pending_independent_review", "pending_operator_review"}
)

AUTOSCALING_EVIDENCE_FAMILIES = (
    "applied_scaledobject",
    "lag_metric_threshold_drain",
    "scale_out_event",
    "scale_in_event",
    "keda_operator_status",
)

COMMON_EVENT_FIELDS = (
    "family",
    "status",
    "source_environment",
    "proof_ref",
    "proof_sha256",
    "review_ref",
    "review_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "observed_at",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
EVENT_FAMILY_FIELDS = {
    "applied_scaledobject": COMMON_EVENT_FIELDS
    + (
        "cluster_context",
        "namespace",
        "scaled_object_name",
        "scale_target_ref",
        "trigger_types",
        "observed_generation",
        "ready_condition",
        "min_replica_count",
        "max_replica_count",
        "polling_interval_seconds",
        "cooldown_period_seconds",
    ),
    "lag_metric_threshold_drain": COMMON_EVENT_FIELDS
    + (
        "metric_source",
        "topic",
        "consumer_group",
        "lag_threshold",
        "lag_before_backlog",
        "lag_during_backlog",
        "lag_after_drain",
        "threshold_crossed",
        "drain_observed",
    ),
    "scale_out_event": COMMON_EVENT_FIELDS
    + (
        "deployment_name",
        "replicas_before",
        "replicas_after",
        "event_reason",
        "trigger_lag",
        "scaling_activity_ref",
        "scale_out_observed",
    ),
    "scale_in_event": COMMON_EVENT_FIELDS
    + (
        "deployment_name",
        "replicas_before",
        "replicas_after",
        "cooldown_period_seconds",
        "lag_after_drain",
        "event_reason",
        "scaling_activity_ref",
        "scale_in_observed",
    ),
    "keda_operator_status": COMMON_EVENT_FIELDS
    + (
        "operator_namespace",
        "operator_version",
        "operator_ready",
        "metrics_api_ready",
        "scaled_object_ready_condition",
        "observed_scaled_objects_count",
    ),
}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "template_notice",
    "brutal_honesty_kit",
    "subject",
    "autoscaling_evidence_families",
    "current_commit_binding",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_review_artifacts",
    "acceptance_rules",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_SUBJECT_FIELDS = (
    "repository",
    "phase_id",
    "packet_scope",
    "autoscaling_acceptance_scope",
)
REQUIRED_COMMIT_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "git_status_ref",
    "git_status_sha256",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "phase36_ledger_entry_ref",
    "phase36_ledger_entry_sha256",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_head_sha",
    "required_checks_ref",
    "required_checks_sha256",
    "hosted_checks_ref",
    "hosted_checks_sha256",
    "focused_test_result_ref",
    "focused_test_result_sha256",
)
REQUIRED_REVIEW_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "autoscaling_acceptance_review_ref",
    "autoscaling_acceptance_review_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
    "accepted_for_shape_only",
)
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_applied_scaledobject",
    "requires_lag_metric_threshold_drain_proof",
    "requires_scale_out_event",
    "requires_scale_in_event",
    "requires_keda_operator_status",
    "requires_command_transcripts_and_digests",
    "requires_current_commit_binding",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_review_acceptance",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase36_claimable_100",
    "production_or_live_bhs_claimed",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "local_shape_only",
    "synthetic_packet_is_evidence",
    "requires_real_keda_autoscaling_acceptance",
)

SECTION_FIELDS = {
    "subject": REQUIRED_SUBJECT_FIELDS,
    "current_commit_binding": REQUIRED_COMMIT_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "independent_review_artifacts": REQUIRED_REVIEW_FIELDS,
    "acceptance_rules": REQUIRED_ACCEPTANCE_RULE_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "autoscaling_validated",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "ready",
        "ready_for_claim",
        "satisfied",
        "score100",
        "score_100",
        "validated",
    }
)
LOCAL_MOCK_DEV_TOKENS = (
    "localhost",
    "127.0.0.1",
    "::1",
    "local-only",
    "local_only",
    "fixture",
    "synthetic",
    "example.com",
    "dev-cluster",
    "development",
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "authorization",
        "bearer_token",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "token",
    }
)

BHS_100_BLOCKERS = (
    "Local packet validation is shape-only and does not verify referenced artifacts.",
    "A real applied KEDA ScaledObject must be reviewed from an approved cluster.",
    "Lag metric evidence must prove threshold crossing and drain for the worker queue.",
    "Scale-out and scale-in events must be reviewed from real KEDA activity.",
    "KEDA operator and metrics API status must be reviewed from live cluster output.",
    "Command transcripts, digests, current commit, aggregate/ledger, PR/check, and independent review artifacts must be attached.",
    "Official BHS score remains 0 and claimable_100 remains false until reviewed KEDA autoscaling acceptance evidence exists.",
)

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


@dataclass(frozen=True)
class KedaAutoscalingAcceptanceValidation:
    """Structured result for PHASE-36 KEDA acceptance packet validation."""

    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_keda_autoscaling_acceptance_shape_valid: bool
    mode: Literal["template", "packet", "invalid"]
    phase_id: str
    artifact_type: str
    schema_version: str
    evidence_status: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    missing_event_families: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    keda_autoscaling_acceptance_verified: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase36_keda_autoscaling_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-36 local KEDA autoscaling packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase36_keda_autoscaling_acceptance_shape_validation",
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "keda_autoscaling_acceptance_verified": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "required_autoscaling_evidence_families": list(
            AUTOSCALING_EVIDENCE_FAMILIES
        ),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_FIELDS.items()
        },
        "required_event_family_fields": {
            family: list(fields) for family, fields in EVENT_FAMILY_FIELDS.items()
        },
        "accepted_source_environments": sorted(ACCEPTED_SOURCE_ENVIRONMENTS),
        "rejects_templates_as_evidence": True,
        "rejects_score_100_overclaims": True,
        "rejects_local_mock_dev_proof": True,
        "rejects_missing_event_families": True,
        "rejects_invalid_replica_and_lag_values": True,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def keda_autoscaling_acceptance_packet_contract() -> dict[str, Any]:
    """Alias for non-phase-prefixed callers."""

    return phase36_keda_autoscaling_acceptance_packet_contract()


def keda_autoscaling_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-36 KEDA acceptance template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not KEDA autoscaling proof, "
            "operator proof, independent review proof, or claimable BHS 100 "
            "evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": PHASE_ID,
            "packet_scope": "local_shape_only",
            "autoscaling_acceptance_scope": (
                "requires_real_keda_runtime_artifacts"
            ),
        },
        "autoscaling_evidence_families": _template_event_families(),
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "<reviewed-branch>",
            "commit_sha": "<current-commit-sha>",
            "commit_range": "<base-sha>..<current-commit-sha>",
            "git_status_ref": "<reviewed-git-status-ref>",
            "git_status_sha256": "<sha256-of-git-status-ref>",
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "<reviewed-aggregate-breakdown-ref>",
            "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown-ref>",
            "bhs_ledger_ref": "<reviewed-bhs-ledger-ref>",
            "bhs_ledger_sha256": "<sha256-of-bhs-ledger-ref>",
            "phase36_ledger_entry_ref": "<reviewed-phase36-ledger-entry-ref>",
            "phase36_ledger_entry_sha256": (
                "<sha256-of-phase36-ledger-entry-ref>"
            ),
            "refs_bind_current_commit": "<true-after-review>",
        },
        "pr_check_refs": {
            "pr_ref": "<reviewed-pr-ref>",
            "pr_head_sha": "<reviewed-pr-head-sha>",
            "required_checks_ref": "<reviewed-required-checks-ref>",
            "required_checks_sha256": "<sha256-of-required-checks-ref>",
            "hosted_checks_ref": "<reviewed-hosted-checks-ref>",
            "hosted_checks_sha256": "<sha256-of-hosted-checks-ref>",
            "focused_test_result_ref": "<reviewed-focused-test-result-ref>",
            "focused_test_result_sha256": "<sha256-of-focused-test-result-ref>",
        },
        "independent_review_artifacts": {
            "reviewer_id": "<independent-reviewer-id>",
            "reviewer_identity_ref": "<reviewed-reviewer-identity-ref>",
            "reviewer_identity_sha256": "<sha256-of-reviewer-identity-ref>",
            "autoscaling_acceptance_review_ref": (
                "<reviewed-keda-acceptance-review-ref>"
            ),
            "autoscaling_acceptance_review_sha256": (
                "<sha256-of-keda-acceptance-review-ref>"
            ),
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes-ref>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent_reviewer": "<true-after-review>",
            "reviewer_not_author": "<true-after-review>",
            "accepted_for_shape_only": "<true-after-review>",
        },
        "acceptance_rules": {
            field: True for field in REQUIRED_ACCEPTANCE_RULE_FIELDS
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase36_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "synthetic_packet_is_evidence": False,
            "requires_real_keda_autoscaling_acceptance": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def phase36_keda_autoscaling_acceptance_packet_template() -> dict[str, Any]:
    """Alias for phase-prefixed callers."""

    return keda_autoscaling_acceptance_packet_template()


def phase36_keda_autoscaling_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain before PHASE-36 can claim BHS 100."""

    return list(BHS_100_BLOCKERS)


def load_keda_autoscaling_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Load and validate a PHASE-36 KEDA acceptance packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_keda_autoscaling_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_packet=require_supplied_packet,
    )


def validate_phase36_keda_autoscaling_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Alias for the PHASE-36 KEDA autoscaling acceptance validator."""

    return validate_keda_autoscaling_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_packet=require_supplied_packet,
    )


def validate_keda_autoscaling_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Validate a template or supplied PHASE-36 KEDA acceptance packet shape."""

    missing: list[str] = []
    rejected: list[str] = []
    missing_event_families: list[str] = []
    mode: Literal["template", "packet", "invalid"] = "invalid"

    if not isinstance(payload, Mapping):
        return _result(
            mode=mode,
            payload={},
            missing=[],
            missing_event_families=[],
            rejected=["KEDA autoscaling acceptance packet must be a JSON object"],
        )

    if payload.get("template_only") is True:
        mode = "template"
    elif payload.get("template_only") is False:
        mode = "packet"

    _validate_top_level(
        payload,
        mode=mode,
        require_supplied_packet=require_supplied_packet,
        missing=missing,
        rejected=rejected,
    )

    for section_name, fields in SECTION_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        _require_fields(section, fields, section_name, missing=missing)
        _validate_template_placeholders(
            section,
            mode=mode,
            path=section_name,
            rejected=rejected,
        )

    families = _section(
        payload,
        "autoscaling_evidence_families",
        missing=missing,
        rejected=rejected,
    )
    if families is not None:
        _validate_event_families(
            families,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            missing_event_families=missing_event_families,
            rejected=rejected,
        )

    _validate_commit_binding(
        _mapping(payload.get("current_commit_binding")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        rejected=rejected,
    )
    _validate_independent_review(
        _mapping(payload.get("independent_review_artifacts")),
        mode=mode,
        rejected=rejected,
    )
    _validate_acceptance_rules(
        _mapping(payload.get("acceptance_rules")),
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        rejected=rejected,
    )

    if mode == "packet":
        _reject_local_mock_dev_refs(payload, rejected=rejected)
    _reject_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return _result(
        mode=mode,
        payload=payload,
        missing=missing,
        missing_event_families=missing_event_families,
        rejected=rejected,
    )


def summarize_keda_autoscaling_acceptance_packet(
    payload: Mapping[str, Any],
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
) -> dict[str, Any]:
    """Return the nonclaiming validation summary for a supplied packet."""

    result = validate_keda_autoscaling_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    return {
        "phase": PHASE_ID,
        "packet_shape_valid": result["packet_shape_valid"],
        "template_shape_valid": result["template_shape_valid"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "missing": result["missing"],
        "rejected": result["rejected"],
    }


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    require_supplied_packet: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "", missing=missing)

    if require_supplied_packet and mode != "packet":
        rejected.append("a supplied PHASE-36 KEDA acceptance packet is required")

    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "packet":
        if payload.get("artifact_type") != PACKET_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {PACKET_ARTIFACT_TYPE}")
        if payload.get("schema_version") != PACKET_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
        if payload.get("evidence_status") != PACKET_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {PACKET_EVIDENCE_STATUS}")
    else:
        rejected.append(
            "template_only must be true for templates or false for supplied packets"
        )

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") not in (True, False):
        rejected.append("template_only must be a boolean")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )

    blockers = payload.get("remaining_blockers")
    if not _string_list(blockers):
        rejected.append("remaining_blockers must list blockers before PHASE-36 closure")


def _validate_event_families(
    families: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    missing_event_families: list[str],
    rejected: list[str],
) -> None:
    for family in AUTOSCALING_EVIDENCE_FAMILIES:
        item = families.get(family)
        if not isinstance(item, Mapping):
            missing.append(f"autoscaling_evidence_families.{family}")
            missing_event_families.append(family)
            continue
        _require_fields(
            item,
            EVENT_FAMILY_FIELDS[family],
            f"autoscaling_evidence_families.{family}",
            missing=missing,
        )
        _validate_template_placeholders(
            item,
            mode=mode,
            path=f"autoscaling_evidence_families.{family}",
            rejected=rejected,
        )
        if mode != "packet":
            continue
        _validate_event_family_common(
            family,
            item,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_event_family_specifics(family, item, rejected=rejected)


def _validate_event_family_common(
    family: str,
    item: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = f"autoscaling_evidence_families.{family}"
    if item.get("family") != family:
        rejected.append(f"{prefix}.family must be {family}")
    if item.get("source_environment") not in ACCEPTED_SOURCE_ENVIRONMENTS:
        rejected.append(
            f"{prefix}.source_environment must be approved_staging_cluster or production_cluster"
        )
    status = str(item.get("status", "")).strip()
    if status in CLAIMING_STATUS_VALUES:
        rejected.append(f"{prefix}.status must not claim acceptance")
    for field in COMMON_EVENT_FIELDS:
        if _is_blank(item.get(field)):
            rejected.append(f"{prefix}.{field} must be non-empty")
    for field, value in item.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"{prefix}.{field} must be SHA-256")
    _validate_reviewed_commit(
        item,
        path=prefix,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_event_family_specifics(
    family: str,
    item: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = f"autoscaling_evidence_families.{family}"
    if family == "applied_scaledobject":
        _require_true(prefix, item, "ready_condition", rejected=rejected)
        _require_int_at_least(item, "observed_generation", 1, prefix, rejected=rejected)
        _require_int_at_least(item, "min_replica_count", 0, prefix, rejected=rejected)
        _require_int_at_least(item, "max_replica_count", 1, prefix, rejected=rejected)
        _require_int_at_least(
            item,
            "polling_interval_seconds",
            1,
            prefix,
            rejected=rejected,
        )
        _require_int_at_least(
            item,
            "cooldown_period_seconds",
            1,
            prefix,
            rejected=rejected,
        )
        min_replicas = item.get("min_replica_count")
        max_replicas = item.get("max_replica_count")
        if isinstance(min_replicas, int) and isinstance(max_replicas, int):
            if max_replicas <= min_replicas:
                rejected.append(
                    f"{prefix}.max_replica_count must be greater than min_replica_count"
                )
        trigger_types = item.get("trigger_types")
        if not isinstance(trigger_types, list) or "kafka" not in trigger_types:
            rejected.append(f"{prefix}.trigger_types must include kafka")
    elif family == "lag_metric_threshold_drain":
        _require_int_at_least(item, "lag_threshold", 1, prefix, rejected=rejected)
        _require_int_at_least(item, "lag_before_backlog", 0, prefix, rejected=rejected)
        _require_int_at_least(item, "lag_during_backlog", 0, prefix, rejected=rejected)
        _require_int_at_least(item, "lag_after_drain", 0, prefix, rejected=rejected)
        _require_true(prefix, item, "threshold_crossed", rejected=rejected)
        _require_true(prefix, item, "drain_observed", rejected=rejected)
        threshold = item.get("lag_threshold")
        during = item.get("lag_during_backlog")
        after = item.get("lag_after_drain")
        if isinstance(threshold, int) and isinstance(during, int):
            if during <= threshold:
                rejected.append(
                    f"{prefix}.lag_during_backlog must exceed lag_threshold"
                )
        if isinstance(threshold, int) and isinstance(after, int):
            if after >= threshold:
                rejected.append(f"{prefix}.lag_after_drain must be below lag_threshold")
    elif family == "scale_out_event":
        _require_int_at_least(item, "replicas_before", 0, prefix, rejected=rejected)
        _require_int_at_least(item, "replicas_after", 1, prefix, rejected=rejected)
        _require_int_at_least(item, "trigger_lag", 1, prefix, rejected=rejected)
        _require_true(prefix, item, "scale_out_observed", rejected=rejected)
        before = item.get("replicas_before")
        after = item.get("replicas_after")
        if isinstance(before, int) and isinstance(after, int) and after <= before:
            rejected.append(f"{prefix}.replicas_after must be greater than replicas_before")
    elif family == "scale_in_event":
        _require_int_at_least(item, "replicas_before", 1, prefix, rejected=rejected)
        _require_int_at_least(item, "replicas_after", 0, prefix, rejected=rejected)
        _require_int_at_least(
            item,
            "cooldown_period_seconds",
            1,
            prefix,
            rejected=rejected,
        )
        _require_int_at_least(item, "lag_after_drain", 0, prefix, rejected=rejected)
        _require_true(prefix, item, "scale_in_observed", rejected=rejected)
        before = item.get("replicas_before")
        after = item.get("replicas_after")
        if isinstance(before, int) and isinstance(after, int) and after >= before:
            rejected.append(f"{prefix}.replicas_after must be less than replicas_before")
    elif family == "keda_operator_status":
        for field in (
            "operator_ready",
            "metrics_api_ready",
            "scaled_object_ready_condition",
        ):
            _require_true(prefix, item, field, rejected=rejected)
        _require_int_at_least(
            item,
            "observed_scaled_objects_count",
            1,
            prefix,
            rejected=rejected,
        )


def _validate_commit_binding(
    commit: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    _validate_reviewed_commit(
        commit,
        path="current_commit_binding",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
        sha_field="commit_sha",
        range_field="commit_range",
    )
    for field, value in commit.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"current_commit_binding.{field} must be SHA-256")


def _validate_aggregate_ledger_refs(
    refs: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(refs.get(field)):
            rejected.append(f"aggregate_ledger_refs.{field} must be non-empty")
    if refs.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    for field, value in refs.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"aggregate_ledger_refs.{field} must be SHA-256")


def _validate_pr_check_refs(
    refs: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(refs.get(field)):
            rejected.append(f"pr_check_refs.{field} must be non-empty")
    if current_commit_sha and refs.get("pr_head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.pr_head_sha does not match current revision")
    for field, value in refs.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"pr_check_refs.{field} must be SHA-256")


def _validate_independent_review(
    review: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    rejected: list[str],
) -> None:
    status = str(review.get("review_status", "")).strip()
    if mode == "template":
        if status not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                "independent_review_artifacts.review_status must be pending_operator_review or pending_independent_review"
            )
        return
    if mode != "packet":
        return
    if status not in REVIEW_STATUSES:
        rejected.append(
            "independent_review_artifacts.review_status must be shape_only_reviewed or pending_external_validation"
        )
    for field in (
        "independent_reviewer",
        "reviewer_not_author",
        "accepted_for_shape_only",
    ):
        if review.get(field) is not True:
            rejected.append(f"independent_review_artifacts.{field} must be true")
    for field in REQUIRED_REVIEW_FIELDS:
        if _is_blank(review.get(field)):
            rejected.append(f"independent_review_artifacts.{field} must be non-empty")
    for field, value in review.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"independent_review_artifacts.{field} must be SHA-256")


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in REQUIRED_ACCEPTANCE_RULE_FIELDS:
        if rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    false_fields = (
        "claimable_100",
        "phase36_claimable_100",
        "production_or_live_bhs_claimed",
        "helper_verifies_artifact_existence",
        "references_verified_by_helper",
        "synthetic_packet_is_evidence",
    )
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in false_fields:
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("local_shape_only") is not True:
        rejected.append("claimability_guardrails.local_shape_only must be true")
    if guardrails.get("requires_real_keda_autoscaling_acceptance") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_keda_autoscaling_acceptance must be true"
        )


def _validate_reviewed_commit(
    item: Mapping[str, Any],
    *,
    path: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
    sha_field: str = "reviewed_commit_sha",
    range_field: str = "reviewed_commit_range",
) -> None:
    commit_sha = str(item.get(sha_field, "")).strip()
    commit_range = str(item.get(range_field, "")).strip()
    if not _is_git_sha(commit_sha):
        rejected.append(f"{path}.{sha_field} must be a 40-character hex SHA")
    if ".." not in commit_range:
        rejected.append(f"{path}.{range_field} must contain '..'")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append(f"{path}.{range_field} must include {sha_field}")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append(f"{path}.{sha_field} does not match current revision")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append(f"{path}.{range_field} does not match reviewed range")


def _require_int_at_least(
    item: Mapping[str, Any],
    field: str,
    minimum: int,
    path: str,
    *,
    rejected: list[str],
) -> None:
    value = item.get(field)
    if not isinstance(value, int) or value < minimum:
        rejected.append(f"{path}.{field} must be an integer >= {minimum}")


def _require_true(
    prefix: str,
    item: Mapping[str, Any],
    field: str,
    *,
    rejected: list[str],
) -> None:
    if item.get(field) is not True:
        rejected.append(f"{prefix}.{field} must be true")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    value = payload.get(name)
    if value is None:
        missing.append(name)
        return None
    if not isinstance(value, Mapping):
        rejected.append(f"{name} must be an object")
        return None
    return value


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    path: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{path}.{field}" if path else field)


def _validate_template_placeholders(
    value: Any,
    *,
    mode: Literal["template", "packet", "invalid"],
    path: str,
    rejected: list[str],
) -> None:
    if mode != "packet":
        return
    if isinstance(value, Mapping):
        for key, nested in value.items():
            _validate_template_placeholders(
                nested,
                mode=mode,
                path=f"{path}.{key}",
                rejected=rejected,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_template_placeholders(
                nested,
                mode=mode,
                path=f"{path}[{index}]",
                rejected=rejected,
            )
        return
    if isinstance(value, str):
        normalized = value.strip().casefold()
        if (
            normalized.startswith("<")
            or "replace-me" in normalized
            or "todo" in normalized
            or "tbd" in normalized
        ):
            rejected.append(f"{path} must not contain template placeholders")


def _reject_local_mock_dev_refs(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            _reject_local_mock_dev_refs(nested, rejected=rejected, path=child)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_local_mock_dev_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if not isinstance(value, str):
        return
    if not _proof_sensitive_path(path):
        return
    if _looks_local_mock_dev(value):
        rejected.append(f"{path} must not reference local/mock/dev proof")


def _reject_overclaims(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            if key in {"score100", "score_100", "claimable_bhs_100"} and nested:
                rejected.append(f"{child} must not claim BHS 100")
            _reject_overclaims(nested, rejected=rejected, path=child)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")
        return
    if isinstance(value, str):
        normalized = value.strip().casefold().replace("-", "_")
        if normalized in CLAIMING_STATUS_VALUES:
            rejected.append(f"{path} must not claim {normalized}")
        if any(term in normalized for term in ("score100", "score_100", "bhs100")):
            rejected.append(f"{path} must not claim BHS 100")


def _reject_secret_like_keys(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            child = f"{path}.{key}" if path else str(key)
            lowered = str(key).casefold()
            if lowered in FORBIDDEN_SECRET_KEYS:
                rejected.append(f"{child} must not contain secret-like keys")
            _reject_secret_like_keys(nested, rejected=rejected, path=child)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    mode: Literal["template", "packet", "invalid"],
    payload: Mapping[str, Any],
    missing: list[str],
    missing_event_families: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    commit = _mapping(payload.get("current_commit_binding"))
    valid = not missing and not missing_event_families and not rejected
    return KedaAutoscalingAcceptanceValidation(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_keda_autoscaling_acceptance_shape_valid=mode == "packet" and valid,
        mode=mode,
        phase_id=str(payload.get("phase_id", "")),
        artifact_type=str(payload.get("artifact_type", "")),
        schema_version=str(payload.get("schema_version", "")),
        evidence_status=str(payload.get("evidence_status", "")),
        reviewed_commit_sha=str(commit.get("commit_sha", "")),
        reviewed_commit_range=str(commit.get("commit_range", "")),
        missing_event_families=missing_event_families,
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        keda_autoscaling_acceptance_verified=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _template_event_families() -> dict[str, dict[str, Any]]:
    return {
        "applied_scaledobject": _template_family(
            "applied_scaledobject",
            cluster_context="<approved-cluster-context>",
            namespace="<approved-namespace>",
            scaled_object_name="<reviewed-scaledobject-name>",
            scale_target_ref="<reviewed-scale-target-ref>",
            trigger_types=["<kafka>"],
            observed_generation="<observed-generation>",
            ready_condition="<true-after-review>",
            min_replica_count="<min-replica-count>",
            max_replica_count="<max-replica-count>",
            polling_interval_seconds="<polling-interval-seconds>",
            cooldown_period_seconds="<cooldown-period-seconds>",
        ),
        "lag_metric_threshold_drain": _template_family(
            "lag_metric_threshold_drain",
            metric_source="<reviewed-lag-metric-source>",
            topic="<reviewed-topic>",
            consumer_group="<reviewed-consumer-group>",
            lag_threshold="<lag-threshold>",
            lag_before_backlog="<lag-before-backlog>",
            lag_during_backlog="<lag-during-backlog>",
            lag_after_drain="<lag-after-drain>",
            threshold_crossed="<true-after-review>",
            drain_observed="<true-after-review>",
        ),
        "scale_out_event": _template_family(
            "scale_out_event",
            deployment_name="<reviewed-worker-deployment>",
            replicas_before="<replicas-before>",
            replicas_after="<replicas-after>",
            event_reason="<reviewed-scale-out-event-reason>",
            trigger_lag="<trigger-lag>",
            scaling_activity_ref="<reviewed-scale-out-activity-ref>",
            scale_out_observed="<true-after-review>",
        ),
        "scale_in_event": _template_family(
            "scale_in_event",
            deployment_name="<reviewed-worker-deployment>",
            replicas_before="<replicas-before>",
            replicas_after="<replicas-after>",
            cooldown_period_seconds="<cooldown-period-seconds>",
            lag_after_drain="<lag-after-drain>",
            event_reason="<reviewed-scale-in-event-reason>",
            scaling_activity_ref="<reviewed-scale-in-activity-ref>",
            scale_in_observed="<true-after-review>",
        ),
        "keda_operator_status": _template_family(
            "keda_operator_status",
            operator_namespace="<reviewed-keda-operator-namespace>",
            operator_version="<reviewed-keda-operator-version>",
            operator_ready="<true-after-review>",
            metrics_api_ready="<true-after-review>",
            scaled_object_ready_condition="<true-after-review>",
            observed_scaled_objects_count="<observed-scaledobjects-count>",
        ),
    }


def _template_family(family: str, **extra: Any) -> dict[str, Any]:
    item = {
        "family": family,
        "status": "template_required",
        "source_environment": "<approved-staging-or-production-cluster>",
        "proof_ref": f"<reviewed-phase36-{family}-proof-ref>",
        "proof_sha256": f"<sha256-of-phase36-{family}-proof>",
        "review_ref": f"<reviewed-phase36-{family}-review-ref>",
        "review_sha256": f"<sha256-of-phase36-{family}-review>",
        "command_transcript_ref": f"<reviewed-phase36-{family}-command-transcript>",
        "command_transcript_sha256": (
            f"<sha256-of-phase36-{family}-command-transcript>"
        ),
        "observed_at": "<iso-8601-observed-at>",
        "reviewed_commit_sha": "<current-commit-sha>",
        "reviewed_commit_range": "<base-sha>..<current-commit-sha>",
    }
    item.update(extra)
    return item




def _string_list(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value))


def _is_git_sha(value: Any) -> bool:
    return isinstance(value, str) and bool(_GIT_SHA_RE.fullmatch(value))


def _proof_sensitive_path(path: str) -> bool:
    lowered = path.casefold()
    return (
        lowered.endswith("_ref")
        or "proof_ref" in lowered
        or "source_environment" in lowered
        or "cluster_context" in lowered
        or "metric_source" in lowered
    )


def _looks_local_mock_dev(value: str) -> bool:
    normalized = value.casefold()
    if any(token in normalized for token in LOCAL_MOCK_DEV_TOKENS):
        return True
    mock_or_fake = re.search(
        r"(?:^|[:/_.-])(?<!non[_-])(mock|fake)(?:[:/_.-]|$)",
        normalized,
    )
    return mock_or_fake is not None
