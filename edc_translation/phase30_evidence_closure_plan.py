"""PHASE-30 evidence closure plan validators.

This module validates a typed, local closure plan for the PHASE-30 strict
production/live BHS gate. It sequences the exact real actions needed before
BHS 100 can be claimed, but it does not run BHS, inspect live systems,
authenticate reviewers, read credentials, or raise the official score.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-30"
TEMPLATE_ARTIFACT_TYPE = "phase30_evidence_closure_plan_template"
PLAN_ARTIFACT_TYPE = "phase30_evidence_closure_plan"
TEMPLATE_SCHEMA_VERSION = "phase30.evidence_closure_plan_template.v1"
PLAN_SCHEMA_VERSION = "phase30.evidence_closure_plan.v1"

CLOSURE_ACTIONS = (
    "strict_bhs_run",
    "production_live_artifacts",
    "manual_review_artifact",
    "ledger_aggregate_refs",
    "pr_checks",
    "retention_source_tier_refs",
)

ACTION_SPECS: dict[str, dict[str, Any]] = {
    "strict_bhs_run": {
        "action_type": "strict_bhs_run",
        "evidence_source_kind": "strict_bhs_run",
        "required_ref_kinds": [
            "bhs_run_manifest",
            "bhs_run_command_transcript",
            "bhs_run_review_record",
        ],
    },
    "production_live_artifacts": {
        "action_type": "production_live_artifacts",
        "evidence_source_kind": "production_live",
        "required_ref_kinds": [
            "production_live_bundle",
            "production_live_review_record",
            "production_live_validation_transcript",
        ],
    },
    "manual_review_artifact": {
        "action_type": "manual_review_artifact",
        "evidence_source_kind": "manual_review",
        "required_ref_kinds": [
            "manual_review_score_artifact",
            "manual_review_record",
            "manual_review_validation_transcript",
        ],
    },
    "ledger_aggregate_refs": {
        "action_type": "ledger_aggregate_refs",
        "evidence_source_kind": "ledger_aggregate",
        "required_ref_kinds": [
            "aggregate_breakdown_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
        ],
    },
    "pr_checks": {
        "action_type": "pr_checks",
        "evidence_source_kind": "pr_checks",
        "required_ref_kinds": [
            "hosted_ci_check_ref",
            "pr_body_validation_ref",
            "strict_bhk_gate_check_ref",
        ],
    },
    "retention_source_tier_refs": {
        "action_type": "retention_source_tier_refs",
        "evidence_source_kind": "retention_source_tier",
        "required_ref_kinds": [
            "retention_policy_ref",
            "source_tier_ref",
            "research_source_ref",
        ],
    },
}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "closure_actions",
    "claimability_guardrails",
    "remaining_blockers",
)

REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "generated_at",
    "binding_status",
)

REQUIRED_ACTION_FIELDS = (
    "action_id",
    "action_type",
    "sequence",
    "depends_on",
    "evidence_source_kind",
    "status",
    "artifact_ref",
    "command_ref",
    "review_ref",
    "required_ref_kinds",
    "required_real_artifacts",
    "acceptance_checks",
    "blockers",
)

REQUIRED_GUARDRAILS = (
    "claimable_100",
    "current_repo_claimable",
    "official_bhs_score",
    "local_score_claimed",
    "product_e2e_score_claimed",
    "production_live_score_claimed",
    "strict_bhs_run_claimed",
    "production_or_live_evidence_claimed",
    "manual_review_claimed",
    "requires_real_current_evidence",
    "reject_template_as_evidence",
    "reject_fake_current_claimability",
    "reject_score_100_overclaims",
    "local_shape_validation_can_raise_official_bhs",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}

REAL_SHAPE_STATUSES = {
    "external_review_pending",
    "planned_real_action",
    "real_action_refs_supplied",
}

CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "claimable_100",
    "complete",
    "current",
    "passed",
    "production_validated",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "validated",
}

FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "authorization",
    "bearer",
    "credential",
    "credentials",
    "password",
    "secret",
    "token",
}

BHS_100_BLOCKERS = (
    "Strict bhs-run must be generated from the current revision after real "
    "evidence is attached.",
    "Every production/live class must have a reviewed real artifact and "
    "validation transcript.",
    "Independent manual reviewed score artifact must validate for current "
    "HEAD and reviewed range.",
    "Aggregate breakdown and BHS ledger refs must bind to the same current "
    "revision and evidence set.",
    "Current PR checks, PR-body validation, and strict BHK gate checks must "
    "be retained.",
    "Retention, source-tier, and research-source refs must be reviewed and "
    "current.",
    "Local closure-plan validation is shape-only and cannot raise official "
    "BHS or claim BHS 100.",
)


@dataclass(frozen=True)
class Phase30EvidenceClosurePlanResult:
    """Structured result for PHASE-30 closure plan validation."""

    phase: str
    scope: str
    template_artifact_type: str
    plan_artifact_type: str
    template_shape_valid: bool
    plan_shape_valid: bool
    supplied_action_shape_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    validated_actions: list[str]
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_manual_review: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_evidence_closure_plan_contract() -> dict[str, Any]:
    """Return the PHASE-30 closure plan/template contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "plan_artifact_type": PLAN_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "plan_schema_version": PLAN_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "strict_production_live_bhs_gate_closure_plan",
        "required_closure_actions": list(CLOSURE_ACTIONS),
        "required_action_fields": list(REQUIRED_ACTION_FIELDS),
        "action_ref_requirements": {
            action_id: list(spec["required_ref_kinds"])
            for action_id, spec in ACTION_SPECS.items()
        },
        "required_production_live_inputs": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_fake_current_claimability": True,
        "rejects_score_100_overclaims": True,
        "rejects_secret_like_keys": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_current_evidence": 0,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "real_shape_statuses": sorted(REAL_SHAPE_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase30_evidence_closure_plan_blockers(),
    }


def load_phase30_evidence_closure_plan_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-30 closure plan template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_evidence_closure_plan_template(payload)


def validate_phase30_evidence_closure_plan_template(payload: Any) -> dict[str, Any]:
    """Validate the checked-in PHASE-30 closure plan template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
    )


def validate_phase30_evidence_closure_plan(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 closure plan shape.

    A valid plan result only means the supplied real-action refs are complete
    enough for external review. This helper always returns
    ``official_bhs_score=0`` and ``claimable_bhs_100=false``.
    """

    return _validate(
        payload,
        mode="plan",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def phase30_evidence_closure_plan_blockers() -> list[str]:
    """Return blockers that remain after local closure-plan validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_actions: list[str] = []
    validated_production_live_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            plan_shape_valid=False,
            supplied_action_shape_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_actions=[],
            validated_production_live_classes=[],
            missing=[],
            rejected=["PHASE-30 evidence closure plan must be a JSON object"],
            scope=f"phase30_evidence_closure_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    actions_complete = _validate_actions(
        payload.get("closure_actions"),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_actions=validated_actions,
        validated_production_live_classes=validated_production_live_classes,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "template":
        _reject_recursive_template_overclaims(payload, rejected=rejected)
    else:
        _reject_recursive_plan_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=mode == "template" and valid,
        plan_shape_valid=mode == "plan" and valid,
        supplied_action_shape_complete=mode == "plan" and valid and actions_complete,
        reviewed_commit_sha=str(review_subject.get("commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("commit_range", "")),
        validated_actions=validated_actions,
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        scope=f"phase30_evidence_closure_{mode}_validation",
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

    expected_artifact = TEMPLATE_ARTIFACT_TYPE if mode == "template" else PLAN_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if mode == "template" else PLAN_SCHEMA_VERSION
    expected_template_only = mode == "template"
    expected_status = "template_non_evidence" if mode == "template" else "shape_only_not_official"

    if mode == "plan" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append("closure plan template must not be used as evidence")
    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_bhk(
    kit: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(kit.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    review_subject: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(review_subject.get(field)):
            missing.append(f"review_subject.{field}")

    expected_binding = (
        "template_placeholder" if mode == "template" else "current_revision_recorded"
    )
    binding_status = str(review_subject.get("binding_status", "")).strip()
    if binding_status != expected_binding:
        rejected.append(f"review_subject.binding_status must be {expected_binding}")

    if mode == "template":
        for field in ("branch", "commit_sha", "commit_range", "generated_at"):
            value = str(review_subject.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template review_subject.{field} must remain a placeholder")
        return

    commit_sha = str(review_subject.get("commit_sha", "")).strip()
    commit_range = str(review_subject.get("commit_range", "")).strip()
    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("review_subject.commit_sha must be a 40-character hex SHA")
    if commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.commit_sha does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.commit_range does not match reviewed range")
    if commit_range and ".." not in commit_range:
        rejected.append("review_subject.commit_range must contain '..'")
    generated_at = str(review_subject.get("generated_at", "")).strip()
    if generated_at and not _parse_timestamp(generated_at):
        rejected.append("review_subject.generated_at must be an ISO-8601 timestamp")


def _validate_actions(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_actions: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("closure_actions must be a list")
        return False

    if len(value) != len(CLOSURE_ACTIONS):
        rejected.append("closure_actions must contain exactly the PHASE-30 closure sequence")

    action_refs_complete = True
    observed_actions: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"closure_actions[{index}] must be a JSON object")
            action_refs_complete = False
            continue
        action_id = str(item.get("action_id", "")).strip()
        observed_actions.append(action_id)
        if action_id in ACTION_SPECS:
            validated_actions.append(action_id)
        if index >= len(CLOSURE_ACTIONS):
            rejected.append(f"unexpected closure action at index {index}: {action_id}")
            action_refs_complete = False
            continue

        expected_id = CLOSURE_ACTIONS[index]
        if action_id != expected_id:
            rejected.append(f"closure_actions[{index}].action_id must be {expected_id}")
            action_refs_complete = False
        if not _validate_action(
            index,
            expected_id,
            item,
            mode=mode,
            missing=missing,
            rejected=rejected,
            validated_production_live_classes=validated_production_live_classes,
        ):
            action_refs_complete = False

    if observed_actions != list(CLOSURE_ACTIONS):
        rejected.append("closure_actions must follow the exact PHASE-30 closure order")
        action_refs_complete = False
    return action_refs_complete


def _validate_action(
    index: int,
    expected_id: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    prefix = f"closure_actions.{expected_id}"
    for field in REQUIRED_ACTION_FIELDS:
        if field in {"depends_on", "blockers"}:
            if field not in item:
                missing.append(f"{prefix}.{field}")
        elif _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    spec = ACTION_SPECS[expected_id]
    if item.get("action_type") != spec["action_type"]:
        rejected.append(f"{prefix}.action_type must be {spec['action_type']}")
    if item.get("evidence_source_kind") != spec["evidence_source_kind"]:
        rejected.append(
            f"{prefix}.evidence_source_kind must be {spec['evidence_source_kind']}"
        )
    if _int_value(item.get("sequence")) != index + 1:
        rejected.append(f"{prefix}.sequence must be {index + 1}")

    expected_dependencies = list(CLOSURE_ACTIONS[:index])
    if _string_list(item.get("depends_on")) != expected_dependencies:
        rejected.append(
            f"{prefix}.depends_on must be {expected_dependencies}"
        )

    required_ref_kinds = _string_list(item.get("required_ref_kinds"))
    if required_ref_kinds != spec["required_ref_kinds"]:
        rejected.append(
            f"{prefix}.required_ref_kinds must be {spec['required_ref_kinds']}"
        )

    _validate_action_status_and_refs(prefix, item, mode=mode, missing=missing, rejected=rejected)
    _validate_action_lists(prefix, item, rejected=rejected)

    if expected_id == "production_live_artifacts":
        production_classes = _string_list(item.get("production_live_evidence_classes"))
        if "production_live_evidence_classes" not in item:
            missing.append(f"{prefix}.production_live_evidence_classes")
        expected_classes = sorted(PRODUCTION_EVIDENCE_REQUIREMENTS)
        if production_classes != expected_classes:
            rejected.append(
                f"{prefix}.production_live_evidence_classes must enumerate every "
                "current production/live requirement"
            )
        validated_production_live_classes.extend(production_classes)

    return _has_real_action_refs(item) if mode == "plan" else True


def _validate_action_status_and_refs(
    prefix: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    status = str(item.get("status", "")).strip()
    allowed_statuses = TEMPLATE_STATUSES if mode == "template" else REAL_SHAPE_STATUSES
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim completion or approval")

    for field in ("artifact_ref", "command_ref", "review_ref"):
        ref = str(item.get(field, "")).strip()
        if not ref:
            missing.append(f"{prefix}.{field}")
            continue
        if mode == "template" and not _is_placeholder(ref):
            rejected.append(f"{prefix}.{field} must be a placeholder in the template")
        if mode == "plan" and _is_placeholder(ref):
            rejected.append(f"{prefix}.{field} must reference a real current artifact")


def _validate_action_lists(
    prefix: str,
    item: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("required_real_artifacts", "acceptance_checks"):
        if not _string_list(item.get(field)):
            rejected.append(f"{prefix}.{field} must be a non-empty list")
    blockers = item.get("blockers")
    if not isinstance(blockers, list) or not _string_list(blockers):
        rejected.append(f"{prefix}.blockers must be a non-empty list until externally closed")


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_GUARDRAILS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "current_repo_claimable",
        "strict_bhs_run_claimed",
        "production_or_live_evidence_claimed",
        "manual_review_claimed",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")

    for field in (
        "official_bhs_score",
        "local_score_claimed",
        "product_e2e_score_claimed",
        "production_live_score_claimed",
    ):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")

    for field in (
        "requires_real_current_evidence",
        "reject_template_as_evidence",
        "reject_fake_current_claimability",
        "reject_score_100_overclaims",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _reject_recursive_template_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    _reject_recursive_overclaims(
        value,
        rejected=rejected,
        path=path,
        message_suffix="in a PHASE-30 closure template",
    )


def _reject_recursive_plan_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    _reject_recursive_overclaims(
        value,
        rejected=rejected,
        path=path,
        message_suffix="in a PHASE-30 closure plan",
    )


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    message_suffix: str,
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true {message_suffix}")
            if lowered in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100 {message_suffix}")
            if lowered in _status_claim_keys() and _is_claiming_status(nested):
                rejected.append(
                    f"{nested_path} must not claim current evidence {message_suffix}"
                )
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                message_suffix=message_suffix,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(f"{nested_path} must not appear in closure metadata")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    plan_shape_valid: bool,
    supplied_action_shape_complete: bool,
    reviewed_commit_sha: str,
    reviewed_commit_range: str,
    validated_actions: list[str],
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    scope: str,
) -> dict[str, Any]:
    return Phase30EvidenceClosurePlanResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        plan_artifact_type=PLAN_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        plan_shape_valid=plan_shape_valid,
        supplied_action_shape_complete=supplied_action_shape_complete,
        reviewed_commit_sha=reviewed_commit_sha,
        reviewed_commit_range=reviewed_commit_range,
        validated_actions=validated_actions,
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        helper_claims_strict_bhs_run=False,
        helper_claims_production_or_live_evidence=False,
        helper_claims_manual_review=False,
        official_bhs_score=0,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _has_real_action_refs(item: Mapping[str, Any]) -> bool:
    return all(
        str(item.get(field, "")).strip()
        and not _is_placeholder(str(item.get(field, "")).strip())
        for field in ("artifact_ref", "command_ref", "review_ref")
    )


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
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "current_repo_claimable",
        "final_claimable",
        "manual_review_claimed",
        "official_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "score_100_claimed",
        "strict_bhs_run_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "local_score",
        "local_score_claimed",
        "product_e2e_score",
        "product_e2e_score_claimed",
        "production_live_score",
        "production_live_score_claimed",
    }


def _status_claim_keys() -> set[str]:
    return {"binding_status", "evidence_status", "review_status", "status"}
