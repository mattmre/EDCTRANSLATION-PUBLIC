"""PHASE-20 production evidence index template validation.

This module validates a production evidence index shape only. It maps every
strict production BHS env-backed evidence requirement to immutable refs,
review, freshness, redaction, retention, and manual-review linkage metadata.
It does not authenticate external systems, read credentials, or raise BHS.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-20"
TEMPLATE_ARTIFACT_TYPE = "phase20_production_evidence_index_template"
INDEX_ARTIFACT_TYPE = "phase20_production_evidence_index"
TEMPLATE_SCHEMA_VERSION = "phase20.production_evidence_index_template.v1"
INDEX_SCHEMA_VERSION = "phase20.production_evidence_index.v1"
PRODUCTION_EVIDENCE_ARTIFACT_TYPE = "edc_translation_production_evidence"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "current_revision",
    "generated_at",
    "production_evidence",
    "acceptance_rules",
    "claimability_guardrails",
    "required_before_phase20_close",
)

REQUIRED_ENTRY_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "required_controls",
    "status",
    "artifact",
    "capture",
    "reviewer",
    "freshness",
    "sensitivity",
    "retention",
    "manual_review_linkage",
)

REQUIRED_ARTIFACT_FIELDS = (
    "artifact_ref",
    "artifact_sha256",
    "artifact_type",
    "artifact_requirement",
    "environment",
)
REQUIRED_CAPTURE_FIELDS = (
    "captured_at",
    "command",
    "command_transcript_ref",
    "command_transcript_sha256",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "independent",
    "separation",
    "reviewed_at",
    "review_ref",
    "review_sha256",
)
REQUIRED_FRESHNESS_FIELDS = (
    "fresh_as_of",
    "max_age_hours",
    "expires_at",
)
REQUIRED_SENSITIVITY_FIELDS = (
    "classification",
    "redaction_status",
    "contains_secret_values",
    "redaction_review_ref",
)
REQUIRED_RETENTION_FIELDS = (
    "retention_class",
    "retention_policy_ref",
    "retained_artifact_ref",
)
REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS = (
    "manual_review_ref",
    "manual_review_sha256",
    "score_artifact_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "linkage_status",
)

TEMPLATE_ENTRY_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
SUPPLIED_ENTRY_STATUSES = {
    "pending_external_validation",
    "reviewed_artifact_supplied",
    "supplied_shape_only",
}
SUPPLIED_LINKAGE_STATUSES = {
    "linked_shape_only",
    "pending_manual_review_validation",
}
CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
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
ACCEPTED_ENVIRONMENTS = {"production", "approved_staging"}
ALLOWED_REVIEW_SEPARATIONS = {"different-model", "different-platform", "human"}
ALLOWED_SENSITIVITY_CLASSES = {
    "metadata_only",
    "internal",
    "confidential",
    "regulated",
}
ALLOWED_REDACTION_STATUSES = {
    "not_sensitive",
    "redacted",
    "hash_only",
    "external_reference",
}
ALLOWED_RETENTION_CLASSES = {
    "commit",
    "hash-only",
    "redacted-summary",
    "external-artifact",
}
MAX_ALLOWED_FRESHNESS_HOURS = 720

FORBIDDEN_SECRET_FIELD_NAMES = {
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "bearer_token",
    "client_secret",
    "cookie",
    "credential",
    "credentials",
    "password",
    "passwd",
    "private_key",
    "raw_secret",
    "refresh_token",
    "secret",
    "secret_material",
    "secret_value",
    "session_key",
    "token",
}
ALLOWED_SECRET_GUARD_KEYS = {
    "contains_secret_values",
    "no_credentials_or_secret_values",
}
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "secret=",
    "token=",
    "-----begin private key-----",
)

BHS_100_BLOCKERS = (
    "PHASE-20 production evidence index is shape validation only.",
    "Every production evidence class must be backed by a real typed artifact.",
    "Every artifact ref, transcript ref, review ref, and digest must be authentic.",
    "Freshness, redaction, retention, and manual review linkages must be reviewed.",
    "Strict bhs-run and an independent manual reviewed score artifact are still required.",
    "Current repo official production/live BHS remains 0 until real artifacts validate.",
)


def phase20_production_evidence_index_contract() -> dict[str, Any]:
    """Return the PHASE-20 production evidence index contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "index_artifact_type": INDEX_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "index_schema_version": INDEX_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "production_evidence_index_shape_validation",
        "required_production_evidence_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "required_entry_fields": list(REQUIRED_ENTRY_FIELDS),
        "required_nested_fields": {
            "artifact": list(REQUIRED_ARTIFACT_FIELDS),
            "capture": list(REQUIRED_CAPTURE_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "freshness": list(REQUIRED_FRESHNESS_FIELDS),
            "sensitivity": list(REQUIRED_SENSITIVITY_FIELDS),
            "retention": list(REQUIRED_RETENTION_FIELDS),
            "manual_review_linkage": list(REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS),
        },
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "allowed_retention_classes": sorted(ALLOWED_RETENTION_CLASSES),
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "template_must_be_non_evidence": True,
        "synthetic_supplied_shape_can_validate": True,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase20_production_evidence_index_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-20 production evidence index template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_evidence_index_template(payload)


def load_phase20_production_evidence_index(
    path: str | Path,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-20 production evidence index shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_evidence_index(payload, now=now)


def validate_phase20_production_evidence_index_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence PHASE-20 index template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            supplied_index_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=["PHASE-20 production evidence index template must be a JSON object"],
            validated_classes=[],
            scope="production_evidence_index_template_validation",
        )

    _validate_template_top_level(payload, missing=missing, rejected=rejected)
    _validate_revision(
        _mapping(payload.get("current_revision")),
        template=True,
        missing=missing,
        rejected=rejected,
    )
    supplied_shape_complete = _validate_entries(
        payload.get("production_evidence"),
        template=True,
        now=None,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )
    _validate_acceptance_rules(
        _mapping(payload.get("acceptance_rules")),
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase20_close")):
        rejected.append("required_before_phase20_close must be a non-empty list")
    _reject_recursive_overclaims(payload, rejected=rejected, template=True)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=valid,
        supplied_index_shape_valid=False,
        supplied_shape_complete=False if valid else supplied_shape_complete,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
        scope="production_evidence_index_template_validation",
    )


def validate_phase20_production_evidence_index(
    payload: Any,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-20 production evidence index shape.

    A valid result means the JSON shape is complete and internally consistent.
    It remains non-claimable: this helper does not dereference artifacts, verify
    reviewers, run BHS, or authenticate production systems.
    """

    missing: list[str] = []
    rejected: list[str] = []
    validated_classes: list[str] = []
    validation_time = _coerce_now(now)

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            supplied_index_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=["PHASE-20 production evidence index must be a JSON object"],
            validated_classes=[],
            scope="production_evidence_index_shape_validation",
        )

    _validate_index_top_level(
        payload,
        now=validation_time,
        missing=missing,
        rejected=rejected,
    )
    _validate_revision(
        _mapping(payload.get("current_revision")),
        template=False,
        missing=missing,
        rejected=rejected,
    )
    supplied_shape_complete = _validate_entries(
        payload.get("production_evidence"),
        template=False,
        now=validation_time,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )
    _validate_acceptance_rules(
        _mapping(payload.get("acceptance_rules")),
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase20_close")):
        rejected.append("required_before_phase20_close must be a non-empty list")
    _reject_recursive_overclaims(payload, rejected=rejected, template=False)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=False,
        supplied_index_shape_valid=valid,
        supplied_shape_complete=supplied_shape_complete and valid,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
        scope="production_evidence_index_shape_validation",
    )


def phase20_production_evidence_index_blockers() -> list[str]:
    """Return blockers that remain until real production evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_template_top_level(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_common_top_level_fields(payload, missing=missing)
    if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
    if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true")
    if payload.get("evidence_status") != "template_non_evidence":
        rejected.append("evidence_status must be template_non_evidence")
    if not _is_placeholder(str(payload.get("generated_at", ""))):
        rejected.append("generated_at must remain a placeholder in the template")
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)


def _validate_index_top_level(
    payload: Mapping[str, Any],
    *,
    now: datetime,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_common_top_level_fields(payload, missing=missing)
    if payload.get("artifact_type") != INDEX_ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {INDEX_ARTIFACT_TYPE}")
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must not be supplied as evidence")
    if payload.get("schema_version") != INDEX_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {INDEX_SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for a supplied index")
    if payload.get("evidence_status") != "supplied_shape_only":
        rejected.append("evidence_status must be supplied_shape_only")
    generated_at = str(payload.get("generated_at", ""))
    _validate_timestamp(
        "generated_at",
        generated_at,
        now=now,
        max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
        rejected=rejected,
    )
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)


def _validate_common_top_level_fields(
    payload: Mapping[str, Any],
    *,
    missing: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_revision(
    revision: Mapping[str, Any],
    *,
    template: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("repository", "branch", "commit_sha", "generated_at", "binding_status"):
        if _is_blank(revision.get(field)):
            missing.append(f"current_revision.{field}")
    binding = str(revision.get("binding_status", "")).strip()
    if template:
        if binding != "template_placeholder":
            rejected.append("current_revision.binding_status must be template_placeholder")
        for field in ("branch", "commit_sha", "generated_at"):
            if not _is_placeholder(str(revision.get(field, ""))):
                rejected.append(f"current_revision.{field} must remain a placeholder")
    else:
        if binding != "current_revision_recorded":
            rejected.append("current_revision.binding_status must be current_revision_recorded")
        if not _is_full_sha(str(revision.get("commit_sha", ""))):
            rejected.append("current_revision.commit_sha must be a 40-character hex SHA")
        for field in ("branch", "commit_sha", "generated_at"):
            if _is_placeholder(str(revision.get(field, ""))):
                rejected.append(f"current_revision.{field} must not be a placeholder")


def _validate_entries(
    value: Any,
    *,
    template: bool,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_evidence must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_evidence[{index}] must be an object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_evidence[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production evidence class: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_evidence.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")

    supplied_count = 0
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
        validated_classes.append(evidence_class)
        _validate_entry(
            evidence_class,
            spec,
            item,
            template=template,
            now=now,
            missing=missing,
            rejected=rejected,
        )
        if not template and _entry_has_supplied_refs(item):
            supplied_count += 1

    return supplied_count == len(expected)


def _validate_entry(
    evidence_class: str,
    spec: Mapping[str, Any],
    item: Mapping[str, Any],
    *,
    template: bool,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_evidence.{evidence_class}"
    for field in REQUIRED_ENTRY_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    if item.get("env_var") != spec["env"]:
        rejected.append(f"{prefix}.env_var must be {spec['env']}")
    if item.get("artifact_kind") != spec["kind"]:
        rejected.append(f"{prefix}.artifact_kind must be {spec['kind']}")

    expected_controls = {str(control) for control in spec.get("controls", [])}
    observed_controls = set(_string_list(item.get("required_controls")))
    missing_controls = sorted(expected_controls - observed_controls)
    if missing_controls:
        rejected.append(f"{prefix}.required_controls missing: {', '.join(missing_controls)}")

    status = str(item.get("status", "")).strip()
    allowed_statuses = TEMPLATE_ENTRY_STATUSES if template else SUPPLIED_ENTRY_STATUSES
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim current production evidence")

    _validate_nested_object(
        item,
        "artifact",
        REQUIRED_ARTIFACT_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "capture",
        REQUIRED_CAPTURE_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "reviewer",
        REQUIRED_REVIEWER_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "freshness",
        REQUIRED_FRESHNESS_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "sensitivity",
        REQUIRED_SENSITIVITY_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "retention",
        REQUIRED_RETENTION_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    _validate_nested_object(
        item,
        "manual_review_linkage",
        REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )

    artifact = _mapping(item.get("artifact"))
    capture = _mapping(item.get("capture"))
    reviewer = _mapping(item.get("reviewer"))
    freshness = _mapping(item.get("freshness"))
    sensitivity = _mapping(item.get("sensitivity"))
    retention = _mapping(item.get("retention"))
    linkage = _mapping(item.get("manual_review_linkage"))

    if template:
        _validate_template_entry_refs(prefix, artifact, capture, reviewer, linkage, rejected)
        _validate_template_nested_placeholders(
            prefix,
            freshness=freshness,
            sensitivity=sensitivity,
            retention=retention,
            rejected=rejected,
        )
    else:
        _validate_supplied_entry_metadata(
            prefix,
            evidence_class,
            artifact,
            capture,
            reviewer,
            freshness,
            sensitivity,
            retention,
            linkage,
            now=now,
            rejected=rejected,
        )


def _validate_nested_object(
    item: Mapping[str, Any],
    field: str,
    required_fields: tuple[str, ...],
    *,
    prefix: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    nested = item.get(field)
    if not isinstance(nested, Mapping):
        rejected.append(f"{prefix}.{field} must be a JSON object")
        return
    for nested_field in required_fields:
        if _is_blank(nested.get(nested_field)):
            missing.append(f"{prefix}.{field}.{nested_field}")


def _validate_template_entry_refs(
    prefix: str,
    artifact: Mapping[str, Any],
    capture: Mapping[str, Any],
    reviewer: Mapping[str, Any],
    linkage: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if artifact.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{prefix}.artifact.artifact_type must be {PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    for path in (
        "artifact.artifact_ref",
        "artifact.artifact_sha256",
        "artifact.environment",
        "capture.captured_at",
        "capture.command",
        "capture.command_transcript_ref",
        "capture.command_transcript_sha256",
        "reviewer.reviewer_id",
        "reviewer.separation",
        "reviewer.reviewed_at",
        "reviewer.review_ref",
        "reviewer.review_sha256",
        "manual_review_linkage.manual_review_ref",
        "manual_review_linkage.manual_review_sha256",
        "manual_review_linkage.score_artifact_ref",
        "manual_review_linkage.reviewed_commit_sha",
        "manual_review_linkage.reviewed_commit_range",
    ):
        section, field = path.split(".", 1)
        section_value = {
            "artifact": artifact,
            "capture": capture,
            "reviewer": reviewer,
            "manual_review_linkage": linkage,
        }[section]
        if not _is_placeholder(str(section_value.get(field, ""))):
            rejected.append(f"{prefix}.{path} must remain a placeholder")
    if reviewer.get("independent") is not True:
        rejected.append(f"{prefix}.reviewer.independent must be true")
    if linkage.get("linkage_status") != "missing_real_review":
        rejected.append(
            f"{prefix}.manual_review_linkage.linkage_status must be missing_real_review"
        )


def _validate_template_nested_placeholders(
    prefix: str,
    *,
    freshness: Mapping[str, Any],
    sensitivity: Mapping[str, Any],
    retention: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in ("fresh_as_of", "expires_at"):
        if not _is_placeholder(str(freshness.get(field, ""))):
            rejected.append(f"{prefix}.freshness.{field} must remain a placeholder")
    if not isinstance(freshness.get("max_age_hours"), int):
        rejected.append(f"{prefix}.freshness.max_age_hours must be an integer")
    for field in ("classification", "redaction_status", "redaction_review_ref"):
        if not _is_placeholder(str(sensitivity.get(field, ""))):
            rejected.append(f"{prefix}.sensitivity.{field} must remain a placeholder")
    if sensitivity.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.sensitivity.contains_secret_values must be false")
    for field in ("retention_class", "retention_policy_ref", "retained_artifact_ref"):
        if not _is_placeholder(str(retention.get(field, ""))):
            rejected.append(f"{prefix}.retention.{field} must remain a placeholder")


def _validate_supplied_entry_metadata(
    prefix: str,
    evidence_class: str,
    artifact: Mapping[str, Any],
    capture: Mapping[str, Any],
    reviewer: Mapping[str, Any],
    freshness: Mapping[str, Any],
    sensitivity: Mapping[str, Any],
    retention: Mapping[str, Any],
    linkage: Mapping[str, Any],
    *,
    now: datetime | None,
    rejected: list[str],
) -> None:
    if now is None:
        raise AssertionError("now is required for supplied evidence index validation")
    if artifact.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{prefix}.artifact.artifact_type must be {PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    if artifact.get("artifact_requirement") != evidence_class:
        rejected.append(f"{prefix}.artifact.artifact_requirement must be {evidence_class}")
    if artifact.get("environment") not in ACCEPTED_ENVIRONMENTS:
        rejected.append(
            f"{prefix}.artifact.environment must be production or approved_staging"
        )

    for field in ("artifact_ref",):
        _require_real_ref(f"{prefix}.artifact.{field}", artifact.get(field), rejected)
    _require_sha256(f"{prefix}.artifact.artifact_sha256", artifact.get("artifact_sha256"), rejected)

    if not str(capture.get("command", "")).strip():
        rejected.append(f"{prefix}.capture.command must be non-empty")
    _require_real_ref(
        f"{prefix}.capture.command_transcript_ref",
        capture.get("command_transcript_ref"),
        rejected,
    )
    _require_sha256(
        f"{prefix}.capture.command_transcript_sha256",
        capture.get("command_transcript_sha256"),
        rejected,
    )

    if reviewer.get("independent") is not True:
        rejected.append(f"{prefix}.reviewer.independent must be true")
    if reviewer.get("separation") not in ALLOWED_REVIEW_SEPARATIONS:
        rejected.append(
            f"{prefix}.reviewer.separation must be one of {sorted(ALLOWED_REVIEW_SEPARATIONS)}"
        )
    _require_real_ref(f"{prefix}.reviewer.review_ref", reviewer.get("review_ref"), rejected)
    _require_sha256(f"{prefix}.reviewer.review_sha256", reviewer.get("review_sha256"), rejected)

    max_age_hours = _validate_max_age_hours(prefix, freshness, rejected)
    if max_age_hours is not None:
        for path, value in (
            (f"{prefix}.capture.captured_at", capture.get("captured_at")),
            (f"{prefix}.reviewer.reviewed_at", reviewer.get("reviewed_at")),
            (f"{prefix}.freshness.fresh_as_of", freshness.get("fresh_as_of")),
        ):
            _validate_timestamp(
                path,
                str(value),
                now=now,
                max_age_hours=max_age_hours,
                rejected=rejected,
            )
    _validate_expires_at(
        f"{prefix}.freshness.expires_at",
        str(freshness.get("expires_at", "")),
        now=now,
        rejected=rejected,
    )

    if sensitivity.get("classification") not in ALLOWED_SENSITIVITY_CLASSES:
        rejected.append(
            f"{prefix}.sensitivity.classification must be one of "
            f"{sorted(ALLOWED_SENSITIVITY_CLASSES)}"
        )
    if sensitivity.get("redaction_status") not in ALLOWED_REDACTION_STATUSES:
        rejected.append(
            f"{prefix}.sensitivity.redaction_status must be one of "
            f"{sorted(ALLOWED_REDACTION_STATUSES)}"
        )
    if sensitivity.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.sensitivity.contains_secret_values must be false")
    _require_real_ref(
        f"{prefix}.sensitivity.redaction_review_ref",
        sensitivity.get("redaction_review_ref"),
        rejected,
    )

    if retention.get("retention_class") not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            f"{prefix}.retention.retention_class must be one of "
            f"{sorted(ALLOWED_RETENTION_CLASSES)}"
        )
    _require_real_ref(
        f"{prefix}.retention.retention_policy_ref",
        retention.get("retention_policy_ref"),
        rejected,
    )
    _require_real_ref(
        f"{prefix}.retention.retained_artifact_ref",
        retention.get("retained_artifact_ref"),
        rejected,
    )

    _require_real_ref(
        f"{prefix}.manual_review_linkage.manual_review_ref",
        linkage.get("manual_review_ref"),
        rejected,
    )
    _require_sha256(
        f"{prefix}.manual_review_linkage.manual_review_sha256",
        linkage.get("manual_review_sha256"),
        rejected,
    )
    _require_real_ref(
        f"{prefix}.manual_review_linkage.score_artifact_ref",
        linkage.get("score_artifact_ref"),
        rejected,
    )
    if not _is_full_sha(str(linkage.get("reviewed_commit_sha", ""))):
        rejected.append(
            f"{prefix}.manual_review_linkage.reviewed_commit_sha must be a 40-character hex SHA"
        )
    commit_range = str(linkage.get("reviewed_commit_range", ""))
    if ".." not in commit_range or _is_placeholder(commit_range):
        rejected.append(
            f"{prefix}.manual_review_linkage.reviewed_commit_range must identify the reviewed range"
        )
    linkage_status = str(linkage.get("linkage_status", "")).strip()
    if linkage_status not in SUPPLIED_LINKAGE_STATUSES:
        rejected.append(
            f"{prefix}.manual_review_linkage.linkage_status must be one of "
            f"{sorted(SUPPLIED_LINKAGE_STATUSES)}"
        )


def _validate_max_age_hours(
    prefix: str,
    freshness: Mapping[str, Any],
    rejected: list[str],
) -> int | None:
    value = freshness.get("max_age_hours")
    if isinstance(value, bool) or not isinstance(value, int):
        rejected.append(f"{prefix}.freshness.max_age_hours must be an integer")
        return None
    if value <= 0 or value > MAX_ALLOWED_FRESHNESS_HOURS:
        rejected.append(
            f"{prefix}.freshness.max_age_hours must be between 1 and "
            f"{MAX_ALLOWED_FRESHNESS_HOURS}"
        )
        return None
    return value


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_all_production_classes",
        "require_artifact_digest_and_ref",
        "require_command_transcript",
        "require_reviewer",
        "require_freshness",
        "require_sensitivity_and_redaction",
        "require_retention_class",
        "require_manual_review_linkage",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "no_credentials_or_secret_values",
    )
    for field in required_true:
        if field not in rules:
            missing.append(f"acceptance_rules.{field}")
        elif rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")
    if rules.get("accepted_environments") != ["production", "approved_staging"]:
        rejected.append(
            "acceptance_rules.accepted_environments must be "
            "['production', 'approved_staging']"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "current_repo_claimable",
        "official_bhs_score",
        "production_live_score",
        "helper_claims_production_or_live_evidence",
        "requires_real_production_artifacts",
        "reject_fake_current_claimability",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "production_live_score"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in (
        "requires_real_production_artifacts",
        "reject_fake_current_claimability",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _entry_has_supplied_refs(item: Mapping[str, Any]) -> bool:
    artifact = _mapping(item.get("artifact"))
    capture = _mapping(item.get("capture"))
    reviewer = _mapping(item.get("reviewer"))
    linkage = _mapping(item.get("manual_review_linkage"))
    required_refs = (
        artifact.get("artifact_ref"),
        artifact.get("artifact_sha256"),
        capture.get("command_transcript_ref"),
        capture.get("command_transcript_sha256"),
        reviewer.get("review_ref"),
        reviewer.get("review_sha256"),
        linkage.get("manual_review_ref"),
        linkage.get("manual_review_sha256"),
        linkage.get("score_artifact_ref"),
    )
    return all(str(ref).strip() and not _is_placeholder(str(ref)) for ref in required_refs)


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must reference a real artifact")
        return
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")


def _require_sha256(path: str, value: Any, rejected: list[str]) -> None:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must be a real SHA-256 digest")
        return
    if not _is_sha256_ref(ref):
        rejected.append(f"{path} must be SHA-256")


def _validate_timestamp(
    path: str,
    value: str,
    *,
    now: datetime,
    max_age_hours: int,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if now - parsed > timedelta(hours=max_age_hours):
        rejected.append(f"{path} is stale")


def _validate_expires_at(
    path: str,
    value: str,
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed <= now:
        rejected.append(f"{path} must be after validation time")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    template: bool,
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in {
                "claimable_100",
                "bhs_100_claimed",
                "current_repo_claimable",
                "final_claimable",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "official_bhs_score",
                "official_score",
                "production_live_score",
            } and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            if (
                not template
                and lowered == "artifact_type"
                and nested == TEMPLATE_ARTIFACT_TYPE
            ):
                rejected.append(f"{nested_path} must not be a template artifact type")
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                template=template,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                template=template,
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
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            normalized = lowered.replace("-", "_")
            if (
                normalized in FORBIDDEN_SECRET_FIELD_NAMES
                and normalized not in ALLOWED_SECRET_GUARD_KEYS
            ):
                rejected.append(f"{nested_path} must not appear in evidence metadata")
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
        lowered_value = value.casefold()
        if any(marker in lowered_value for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    template_shape_valid: bool,
    supplied_index_shape_valid: bool,
    supplied_shape_complete: bool,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
    scope: str,
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": scope,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "index_artifact_type": INDEX_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "index_schema_version": INDEX_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "supplied_index_shape_valid": supplied_index_shape_valid,
        "supplied_shape_complete": supplied_shape_complete,
        "validated_classes": validated_classes,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _coerce_now(value: datetime | str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if isinstance(value, str):
        parsed = _parse_timestamp(value)
        if parsed is None:
            raise ValueError("now must be an ISO-8601 timestamp")
        return parsed
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip() or _is_placeholder(value):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/")
    name = lowered.rsplit("/", 1)[-1]
    return "docs/evidence-templates/" in lowered or name.endswith(".template.json")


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


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    if len(stripped) != 40:
        return False
    try:
        int(stripped, 16)
    except ValueError:
        return False
    return True
