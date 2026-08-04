"""PHASE-24 GPU runtime operator acceptance packet validation.

This module validates a local-only PHASE-24 operator acceptance packet shape.
It does not query Kubernetes, inspect GPU hardware, dereference evidence refs,
authenticate reviewers, update ledgers, or make PHASE-24 claimable.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Literal, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-24"
TEMPLATE_ARTIFACT_TYPE = (
    "phase24_gpu_runtime_operator_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase24_gpu_runtime_operator_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase24.gpu_runtime_operator_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase24.gpu_runtime_operator_acceptance_packet.v1"
TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_operator_acceptance_shape_only"

ACCEPTED_SOURCE_ENVIRONMENTS = frozenset(
    {"approved_staging_cluster", "production_cluster"}
)
REVIEW_STATUSES = frozenset(
    {"pending_external_validation", "shape_only_reviewed"}
)
TEMPLATE_REVIEW_STATUSES = frozenset(
    {"pending_independent_review", "pending_operator_review"}
)

RUNTIME_FAMILIES = (
    "approved_worker_pod",
    "gpu_operator",
    "device_plugin",
    "node_allocatable_gpu",
    "non_mock_runtime_smoke",
    "model_gpu_provenance",
)

COMMON_RUNTIME_FIELDS = (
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
RUNTIME_FAMILY_FIELDS = {
    "approved_worker_pod": COMMON_RUNTIME_FIELDS
    + (
        "namespace",
        "pod_name",
        "pod_uid",
        "service_account",
        "node_name",
        "scheduler_name",
        "gpu_limit_count",
        "gpu_request_count",
        "approved_worker_pod_scheduled",
    ),
    "gpu_operator": COMMON_RUNTIME_FIELDS
    + (
        "operator_name",
        "operator_namespace",
        "operator_version",
        "operator_ready",
    ),
    "device_plugin": COMMON_RUNTIME_FIELDS
    + (
        "daemonset_name",
        "device_plugin_ready",
        "plugin_pod_count",
        "ready_plugin_pod_count",
    ),
    "node_allocatable_gpu": COMMON_RUNTIME_FIELDS
    + (
        "node_name",
        "allocatable_resource",
        "allocatable_gpu_count",
        "capacity_gpu_count",
        "gpu_vendor",
    ),
    "non_mock_runtime_smoke": COMMON_RUNTIME_FIELDS
    + (
        "runtime_endpoint_ref",
        "runtime_endpoint_sha256",
        "model_id",
        "smoke_result_ref",
        "smoke_result_sha256",
        "non_mock_runtime",
        "no_mock_provider",
        "gpu_execution_observed",
        "response_bound_to_model",
    ),
    "model_gpu_provenance": COMMON_RUNTIME_FIELDS
    + (
        "model_id",
        "model_provenance_ref",
        "model_provenance_sha256",
        "model_digest_ref",
        "model_digest_sha256",
        "gpu_driver_version_ref",
        "gpu_driver_version_sha256",
        "cuda_runtime_ref",
        "cuda_runtime_sha256",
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
    "runtime_evidence_families",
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
    "operator_acceptance_scope",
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
    "phase24_ledger_entry_ref",
    "phase24_ledger_entry_sha256",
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
    "operator_acceptance_review_ref",
    "operator_acceptance_review_sha256",
    "review_notes_ref",
    "review_notes_sha256",
    "reviewed_at",
    "review_status",
    "independent_reviewer",
    "reviewer_not_author",
)
REQUIRED_ACCEPTANCE_RULE_FIELDS = (
    "requires_scheduled_approved_worker_pod",
    "requires_gpu_operator_status",
    "requires_device_plugin_status",
    "requires_node_allocatable_gpu_proof",
    "requires_non_mock_runtime_smoke",
    "requires_model_gpu_provenance",
    "requires_command_transcripts_and_digests",
    "requires_current_commit_binding",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_independent_review_artifacts",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "phase24_claimable_100",
    "production_or_live_bhs_claimed",
    "helper_verifies_artifact_existence",
    "references_verified_by_helper",
    "local_shape_only",
    "synthetic_packet_is_evidence",
    "requires_real_operator_acceptance",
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
    "local-only",
    "local_only",
    "fixture",
    "synthetic",
    "example.com",
    "dev-runtime",
    "dev-cluster",
    "development",
)
MOCK_MODEL_IDS = frozenset({"edc-local-smoke", "fixture-model", "mock-model"})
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
    "A real scheduled approved worker pod must be reviewed from an approved cluster.",
    "GPU operator and NVIDIA device plugin status must be reviewed from live cluster output.",
    "Node allocatable GPU proof must show nvidia.com/gpu capacity on the scheduled node.",
    "A non-mock runtime smoke must prove GPU execution with model and GPU provenance.",
    "Command transcripts, digests, current commit, aggregate/ledger, PR/check, and independent review artifacts must be attached.",
    "Official BHS score remains 0 and claimable_100 remains false until reviewed runtime operator evidence exists.",
)

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_GIT_SHA_RE = re.compile(r"^[0-9a-fA-F]{40}$")


@dataclass(frozen=True)
class GpuRuntimeOperatorAcceptanceValidation:
    """Structured result for PHASE-24 operator acceptance packet validation."""

    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_operator_acceptance_shape_valid: bool
    mode: Literal["template", "packet", "invalid"]
    phase_id: str
    artifact_type: str
    schema_version: str
    evidence_status: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    missing_runtime_families: list[str]
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_verifies_artifact_existence: bool
    runtime_operator_acceptance_verified: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase24_gpu_runtime_operator_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-24 local operator acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase24_gpu_runtime_operator_acceptance_shape_validation",
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "runtime_operator_acceptance_verified": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "required_runtime_families": list(RUNTIME_FAMILIES),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_FIELDS.items()
        },
        "required_runtime_family_fields": {
            family: list(fields) for family, fields in RUNTIME_FAMILY_FIELDS.items()
        },
        "accepted_source_environments": sorted(ACCEPTED_SOURCE_ENVIRONMENTS),
        "rejects_templates_as_evidence": True,
        "rejects_score_100_overclaims": True,
        "rejects_local_mock_dev_proof": True,
        "rejects_missing_runtime_families": True,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def gpu_runtime_operator_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-24 operator acceptance template."""

    return {
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": True,
        "evidence_status": TEMPLATE_EVIDENCE_STATUS,
        "generated_at": "<capture-timestamp>",
        "template_notice": (
            "This file is a template only. It is not GPU operator proof, "
            "runtime smoke proof, independent review proof, or claimable BHS "
            "100 evidence."
        ),
        "brutal_honesty_kit": {
            "name": BRUTAL_HONESTY_KIT_NAME,
            "version": BRUTAL_HONESTY_KIT_VERSION,
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": PHASE_ID,
            "packet_scope": "local_shape_only",
            "operator_acceptance_scope": "requires_real_runtime_operator_artifacts",
        },
        "runtime_evidence_families": _template_runtime_families(),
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
            "phase24_ledger_entry_ref": "<reviewed-phase24-ledger-entry-ref>",
            "phase24_ledger_entry_sha256": (
                "<sha256-of-phase24-ledger-entry-ref>"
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
            "operator_acceptance_review_ref": (
                "<reviewed-operator-acceptance-review-ref>"
            ),
            "operator_acceptance_review_sha256": (
                "<sha256-of-operator-acceptance-review-ref>"
            ),
            "review_notes_ref": "<reviewed-review-notes-ref>",
            "review_notes_sha256": "<sha256-of-review-notes-ref>",
            "reviewed_at": "<review-timestamp>",
            "review_status": "pending_independent_review",
            "independent_reviewer": "<true-after-review>",
            "reviewer_not_author": "<true-after-review>",
        },
        "acceptance_rules": {
            field: True for field in REQUIRED_ACCEPTANCE_RULE_FIELDS
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase24_claimable_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "synthetic_packet_is_evidence": False,
            "requires_real_operator_acceptance": True,
        },
        "remaining_blockers": list(BHS_100_BLOCKERS),
    }


def validate_gpu_runtime_operator_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_packet: bool = False,
) -> dict[str, Any]:
    """Validate a template or supplied PHASE-24 operator acceptance shape."""

    missing: list[str] = []
    rejected: list[str] = []
    missing_runtime_families: list[str] = []
    mode: Literal["template", "packet", "invalid"] = "invalid"

    if not isinstance(payload, Mapping):
        return _result(
            mode=mode,
            payload={},
            missing=[],
            missing_runtime_families=[],
            rejected=["GPU runtime operator acceptance packet must be a JSON object"],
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
        "runtime_evidence_families",
        missing=missing,
        rejected=rejected,
    )
    if families is not None:
        _validate_runtime_families(
            families,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            missing_runtime_families=missing_runtime_families,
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
        missing_runtime_families=missing_runtime_families,
        rejected=rejected,
    )


def _template_runtime_families() -> dict[str, dict[str, Any]]:
    families: dict[str, dict[str, Any]] = {}
    for family, fields in RUNTIME_FAMILY_FIELDS.items():
        item: dict[str, Any] = {}
        for field in fields:
            item[field] = _template_value(family, field)
        families[family] = item
    return families


def _template_value(family: str, field: str) -> Any:
    if field == "family":
        return family
    if field == "status":
        return "template_required"
    if field == "source_environment":
        return "<approved-staging-or-production-cluster>"
    if field in {
        "approved_worker_pod_scheduled",
        "operator_ready",
        "device_plugin_ready",
        "non_mock_runtime",
        "no_mock_provider",
        "gpu_execution_observed",
        "response_bound_to_model",
    }:
        return "<true-after-real-review>"
    if field in {"gpu_limit_count", "gpu_request_count"}:
        return "<integer-greater-than-or-equal-to-1>"
    if field in {
        "plugin_pod_count",
        "ready_plugin_pod_count",
        "allocatable_gpu_count",
        "capacity_gpu_count",
    }:
        return "<integer-greater-than-or-equal-to-1>"
    if field.endswith("_sha256"):
        return f"<sha256-of-{family}-{field[:-7]}>"
    return f"<reviewed-{family}-{field}>"


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    require_supplied_packet: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact", missing=missing)

    if require_supplied_packet and mode == "template":
        rejected.append(
            "GPU runtime operator acceptance template must not be used as evidence"
        )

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
        rejected.append("remaining_blockers must list blockers before PHASE-24 closure")


def _validate_runtime_families(
    families: Mapping[str, Any],
    *,
    mode: Literal["template", "packet", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    missing_runtime_families: list[str],
    rejected: list[str],
) -> None:
    for family in RUNTIME_FAMILIES:
        item = families.get(family)
        if not isinstance(item, Mapping):
            missing.append(f"runtime_evidence_families.{family}")
            missing_runtime_families.append(family)
            continue
        _require_fields(
            item,
            RUNTIME_FAMILY_FIELDS[family],
            f"runtime_evidence_families.{family}",
            missing=missing,
        )
        _validate_template_placeholders(
            item,
            mode=mode,
            path=f"runtime_evidence_families.{family}",
            rejected=rejected,
        )
        if mode != "packet":
            continue
        _validate_runtime_family_common(
            family,
            item,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
        _validate_runtime_family_specifics(family, item, rejected=rejected)


def _validate_runtime_family_common(
    family: str,
    item: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    prefix = f"runtime_evidence_families.{family}"
    if item.get("family") != family:
        rejected.append(f"{prefix}.family must be {family}")
    if item.get("source_environment") not in ACCEPTED_SOURCE_ENVIRONMENTS:
        rejected.append(
            f"{prefix}.source_environment must be approved_staging_cluster or production_cluster"
        )
    status = str(item.get("status", "")).strip()
    if status in CLAIMING_STATUS_VALUES:
        rejected.append(f"{prefix}.status must not claim acceptance")
    for field in COMMON_RUNTIME_FIELDS:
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


def _validate_runtime_family_specifics(
    family: str,
    item: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    prefix = f"runtime_evidence_families.{family}"
    if family == "approved_worker_pod":
        if item.get("approved_worker_pod_scheduled") is not True:
            rejected.append(f"{prefix}.approved_worker_pod_scheduled must be true")
        _require_int_at_least(item, "gpu_limit_count", 1, prefix, rejected=rejected)
        _require_int_at_least(item, "gpu_request_count", 1, prefix, rejected=rejected)
    elif family == "gpu_operator":
        if item.get("operator_ready") is not True:
            rejected.append(f"{prefix}.operator_ready must be true")
    elif family == "device_plugin":
        if item.get("device_plugin_ready") is not True:
            rejected.append(f"{prefix}.device_plugin_ready must be true")
        _require_int_at_least(item, "plugin_pod_count", 1, prefix, rejected=rejected)
        _require_int_at_least(
            item,
            "ready_plugin_pod_count",
            1,
            prefix,
            rejected=rejected,
        )
    elif family == "node_allocatable_gpu":
        if item.get("allocatable_resource") != "nvidia.com/gpu":
            rejected.append(
                f"{prefix}.allocatable_resource must be nvidia.com/gpu"
            )
        _require_int_at_least(
            item,
            "allocatable_gpu_count",
            1,
            prefix,
            rejected=rejected,
        )
        _require_int_at_least(
            item,
            "capacity_gpu_count",
            1,
            prefix,
            rejected=rejected,
        )
        allocatable = item.get("allocatable_gpu_count")
        capacity = item.get("capacity_gpu_count")
        if isinstance(allocatable, int) and isinstance(capacity, int):
            if capacity < allocatable:
                rejected.append(
                    f"{prefix}.capacity_gpu_count must be >= allocatable_gpu_count"
                )
    elif family == "non_mock_runtime_smoke":
        for field in (
            "non_mock_runtime",
            "no_mock_provider",
            "gpu_execution_observed",
            "response_bound_to_model",
        ):
            if item.get(field) is not True:
                rejected.append(f"{prefix}.{field} must be true")
        model_id = str(item.get("model_id", "")).strip().casefold()
        if model_id in MOCK_MODEL_IDS or _looks_local_mock_dev(model_id):
            rejected.append(f"{prefix}.model_id must not be mock/fake/local/dev")
    elif family == "model_gpu_provenance":
        model_id = str(item.get("model_id", "")).strip().casefold()
        if model_id in MOCK_MODEL_IDS or _looks_local_mock_dev(model_id):
            rejected.append(f"{prefix}.model_id must not be mock/fake/local/dev")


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
    if review.get("independent_reviewer") is not True:
        rejected.append("independent_review_artifacts.independent_reviewer must be true")
    if review.get("reviewer_not_author") is not True:
        rejected.append("independent_review_artifacts.reviewer_not_author must be true")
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
        "phase24_claimable_100",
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
    if guardrails.get("requires_real_operator_acceptance") is not True:
        rejected.append(
            "claimability_guardrails.requires_real_operator_acceptance must be true"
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
            missing.append(f"{path}.{field}")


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
    missing_runtime_families: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    commit = _mapping(payload.get("current_commit_binding"))
    valid = not missing and not missing_runtime_families and not rejected
    return GpuRuntimeOperatorAcceptanceValidation(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_operator_acceptance_shape_valid=mode == "packet" and valid,
        mode=mode,
        phase_id=str(payload.get("phase_id", "")),
        artifact_type=str(payload.get("artifact_type", "")),
        schema_version=str(payload.get("schema_version", "")),
        evidence_status=str(payload.get("evidence_status", "")),
        reviewed_commit_sha=str(commit.get("commit_sha", "")),
        reviewed_commit_range=str(commit.get("commit_range", "")),
        missing_runtime_families=missing_runtime_families,
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_verifies_artifact_existence=False,
        runtime_operator_acceptance_verified=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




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
        or "model_id" in lowered
        or "endpoint" in lowered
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
