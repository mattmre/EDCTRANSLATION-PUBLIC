"""PHASE-30 current-HEAD review packet validators.

This module validates a local packet that binds the exact current HEAD and
reviewed range to the strict BHS run, production/live refs, manual review refs,
aggregate/ledger refs, PR/check refs, and retention/source-tier refs needed for
PHASE-30. It is intentionally shape-only: it does not inspect live systems,
authenticate reviewers, read credentials, or raise official BHS.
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
TEMPLATE_ARTIFACT_TYPE = "phase30_current_head_review_packet_template"
PACKET_ARTIFACT_TYPE = "phase30_current_head_review_packet"
TEMPLATE_SCHEMA_VERSION = "phase30.current_head_review_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase30.current_head_review_packet.v1"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "strict_bhs_run",
    "production_live_artifact_refs",
    "manual_review_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "retention_source_tier_refs",
    "blocker_acknowledgements",
    "claimability_guardrails",
    "remaining_blockers",
)

REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)

REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "manifest_ref",
    "command_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_PRODUCTION_LIVE_REF_FIELDS = (
    "evidence_class",
    "status",
    "artifact_ref",
    "review_ref",
    "validation_ref",
    "blocker_acknowledgements",
)

REQUIRED_MANUAL_REVIEW_FIELDS = (
    "status",
    "artifact_ref",
    "review_record_ref",
    "validation_ref",
    "reviewer_independence_ref",
    "blocker_acknowledgements",
)

REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_review_ref",
    "bhs_ledger_ref",
    "ledger_integrity_ref",
    "ledger_review_ref",
    "recompute_ref",
    "blocker_acknowledgements",
)

REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "pr_body_validation_ref",
    "strict_bhk_gate_check_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_RETENTION_SOURCE_TIER_FIELDS = (
    "status",
    "retention_policy_ref",
    "retention_mapping_ref",
    "source_tier_ref",
    "research_source_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_GUARDRAILS = (
    "claimable_bhs_100",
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

PACKET_STATUSES = {
    "blockers_acknowledged",
    "external_review_pending",
    "real_ref_supplied",
    "shape_ready_for_external_review",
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
    "score-100",
    "score100",
    "score_100",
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
    "Local PHASE-30 current-HEAD packet validation is shape-only and cannot "
    "raise official BHS.",
    "A real strict bhs-run manifest generated from the exact current HEAD is "
    "still required.",
    "Every production/live class still needs a reviewed real artifact ref.",
    "A valid independent manual reviewed score artifact must bind to the same "
    "HEAD and reviewed range.",
    "Aggregate breakdown and BHS ledger refs must be current, retained, and "
    "externally reviewable.",
    "Current PR/check refs and strict BHK gate refs must be retained.",
    "Retention, source-tier, and research-source refs must be reviewed and "
    "current.",
    "Blocker acknowledgements do not close blockers without real external "
    "evidence review.",
)


@dataclass(frozen=True)
class Phase30CurrentHeadReviewPacketResult:
    """Structured result for PHASE-30 current-HEAD packet validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    production_live_artifact_refs: list[str]
    manual_review_artifact_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_check_refs: dict[str, str]
    retention_source_tier_refs: dict[str, str]
    validated_production_live_classes: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_strict_bhs_run: bool
    helper_claims_production_or_live_evidence: bool
    helper_claims_manual_review: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_current_head_review_packet_contract() -> dict[str, Any]:
    """Return the PHASE-30 current-HEAD review packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "strict_production_live_bhs_gate_current_head_review_packet",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_fake_current_approved_score100_claimability": True,
        "rejects_placeholder_refs_in_supplied_packets": True,
        "rejects_secret_like_keys": True,
        "requires_exact_reviewed_commit": True,
        "requires_exact_reviewed_range": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_bhs_without_real_current_evidence": 0,
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "packet_shape_statuses": sorted(PACKET_STATUSES),
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase30_current_head_review_packet_blockers()
        ),
    }


def load_phase30_current_head_review_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-30 current-HEAD packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase30_current_head_review_packet_template(payload)


def validate_phase30_current_head_review_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in PHASE-30 current-HEAD packet template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
    )


def validate_phase30_current_head_review_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 current-HEAD review packet shape.

    A valid packet means the supplied refs are complete enough for external
    review. This helper still returns ``official_bhs_score=0`` and
    ``claimable_bhs_100=false`` because it does not authenticate the evidence.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def phase30_current_head_review_packet_blockers() -> list[str]:
    """Return blockers that remain after local current-HEAD packet validation."""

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
    validated_production_live_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_refs_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing=[],
            rejected=["PHASE-30 current-HEAD review packet must be a JSON object"],
            package={},
            scope=f"phase30_current_head_review_packet_{mode}_validation",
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
    strict_complete = _validate_strict_bhs_run(
        _mapping(payload.get("strict_bhs_run")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    production_complete = _validate_production_live_artifacts(
        payload.get("production_live_artifact_refs"),
        mode=mode,
        missing=missing,
        rejected=rejected,
        validated_production_live_classes=validated_production_live_classes,
    )
    manual_complete = _validate_manual_review_refs(
        _mapping(payload.get("manual_review_refs")),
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
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    retention_complete = _validate_retention_source_tier_refs(
        _mapping(payload.get("retention_source_tier_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_blocker_acknowledgements(
        "blocker_acknowledgements",
        payload.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "template":
        _reject_recursive_overclaims(
            payload,
            rejected=rejected,
            message_suffix="in a PHASE-30 current-HEAD packet template",
        )
    else:
        _reject_recursive_overclaims(
            payload,
            rejected=rejected,
            message_suffix="in a PHASE-30 current-HEAD packet",
        )
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_refs_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and production_complete
        and manual_complete
        and aggregate_complete
        and pr_complete
        and retention_complete
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_refs_complete=supplied_refs_complete,
        reviewed_commit_sha=str(review_subject.get("reviewed_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        package=payload,
        scope=f"phase30_current_head_review_packet_{mode}_validation",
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

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"
    expected_status = "template_non_evidence" if mode == "template" else "shape_only_not_official"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append("current-HEAD review packet template must not be used as evidence")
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
    binding = str(review_subject.get("binding_status", "")).strip()
    if binding != expected_binding:
        rejected.append(f"review_subject.binding_status must be {expected_binding}")

    if mode == "template":
        for field in ("branch", "reviewed_commit_sha", "reviewed_commit_range", "generated_at"):
            value = str(review_subject.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template review_subject.{field} must remain a placeholder")
        return

    reviewed_sha = str(review_subject.get("reviewed_commit_sha", "")).strip()
    reviewed_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    if reviewed_sha and not _is_full_sha(reviewed_sha):
        rejected.append("review_subject.reviewed_commit_sha must be a 40-character hex SHA")
    if reviewed_sha and reviewed_sha != current_commit_sha:
        rejected.append("review_subject.reviewed_commit_sha does not match current HEAD")
    if reviewed_range and reviewed_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if reviewed_range and ".." not in reviewed_range:
        rejected.append("review_subject.reviewed_commit_range must contain '..'")
    if reviewed_range and reviewed_sha and _range_head(reviewed_range) != reviewed_sha:
        rejected.append("review_subject.reviewed_commit_range must end at reviewed_commit_sha")
    generated_at = str(review_subject.get("generated_at", "")).strip()
    if generated_at and not _parse_timestamp(generated_at):
        rejected.append("review_subject.generated_at must be an ISO-8601 timestamp")


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("manifest_ref", "command_ref", "review_ref"):
        if not _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_production_live_artifacts(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
    validated_production_live_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_live_artifact_refs must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_live_artifact_refs[{index}] must be a JSON object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_live_artifact_refs[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production/live artifact ref: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_live_artifact_refs.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production/live artifact ref: {evidence_class}")

    refs_complete = len(expected) == len(observed & expected)
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        validated_production_live_classes.append(evidence_class)
        if not _validate_production_live_artifact_ref(
            evidence_class,
            item,
            mode=mode,
            missing=missing,
            rejected=rejected,
        ):
            refs_complete = False
    return refs_complete


def _validate_production_live_artifact_ref(
    evidence_class: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = f"production_live_artifact_refs.{evidence_class}"
    for field in REQUIRED_PRODUCTION_LIVE_REF_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, item.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("artifact_ref", "review_ref", "validation_ref"):
        if not _validate_ref(prefix, field, item.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        item.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_manual_review_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_section(
        "manual_review_refs",
        section,
        REQUIRED_MANUAL_REVIEW_FIELDS,
        ("artifact_ref", "review_record_ref", "validation_ref", "reviewer_independence_ref"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_section(
        "aggregate_ledger_refs",
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        (
            "aggregate_breakdown_ref",
            "aggregate_review_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
            "recompute_ref",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_section(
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
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_retention_source_tier_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    return _validate_ref_section(
        "retention_source_tier_refs",
        section,
        REQUIRED_RETENTION_SOURCE_TIER_FIELDS,
        (
            "retention_policy_ref",
            "retention_mapping_ref",
            "source_tier_ref",
            "research_source_ref",
            "review_ref",
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_ref_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    ref_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in required_fields:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ref_fields:
        if not _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected):
            refs_complete = False
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value).strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    if _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim current approval or BHS 100")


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
    if _is_placeholder(ref):
        rejected.append(f"{path} must reference a real current artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    return True


def _validate_blocker_acknowledgements(
    prefix: str,
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if value is None:
        missing.append(prefix)
        return
    if not isinstance(value, list) or not _string_list(value):
        rejected.append(f"{prefix} must be a non-empty list")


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
        "claimable_bhs_100",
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
                    f"{nested_path} must not claim current approval or BHS 100 "
                    f"{message_suffix}"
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
                rejected.append(f"{nested_path} must not appear in review packet metadata")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_refs_complete: bool,
    reviewed_commit_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    package: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(package.get("strict_bhs_run"))
    manual = _mapping(package.get("manual_review_refs"))
    aggregate = _mapping(package.get("aggregate_ledger_refs"))
    pr_checks = _mapping(package.get("pr_check_refs"))
    retention = _mapping(package.get("retention_source_tier_refs"))
    blockers = [*missing, *rejected]
    return Phase30CurrentHeadReviewPacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_refs_complete=supplied_refs_complete,
        reviewed_commit_sha=reviewed_commit_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        production_live_artifact_refs=_production_artifact_refs(
            package.get("production_live_artifact_refs")
        ),
        manual_review_artifact_ref=str(manual.get("artifact_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_check_refs=_section_ref_map(
            pr_checks,
            (
                "pr_ref",
                "hosted_ci_check_ref",
                "pr_body_validation_ref",
                "strict_bhk_gate_check_ref",
                "review_ref",
            ),
        ),
        retention_source_tier_refs=_section_ref_map(
            retention,
            (
                "retention_policy_ref",
                "retention_mapping_ref",
                "source_tier_ref",
                "research_source_ref",
                "review_ref",
            ),
        ),
        validated_production_live_classes=validated_production_live_classes,
        missing=missing,
        rejected=rejected,
        blockers=blockers,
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


def _production_artifact_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = str(item.get("artifact_ref", "")).strip()
            if ref:
                refs.append(ref)
    return refs


def _section_ref_map(
    section: Mapping[str, Any],
    fields: tuple[str, ...],
) -> dict[str, str]:
    return {field: str(section.get(field, "")) for field in fields}


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return not value
    if isinstance(value, (list, tuple, set)):
        return not value
    return False


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "todo", "tbd", "example")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return ".template." in lowered or "/templates/" in lowered or "\\templates\\" in lowered


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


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
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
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
