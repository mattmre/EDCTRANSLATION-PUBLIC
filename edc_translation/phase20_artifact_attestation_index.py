"""PHASE-20 production artifact attestation index validation.

This module validates a typed attestation index shape for production BHS
evidence artifacts. It does not fetch refs, authenticate signatures, inspect
credentials, or award production/live BHS credit.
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
TEMPLATE_ARTIFACT_TYPE = "phase20_production_artifact_attestation_index_template"
INDEX_ARTIFACT_TYPE = "phase20_production_artifact_attestation_index"
TEMPLATE_SCHEMA_VERSION = "phase20.production_artifact_attestation_index_template.v1"
INDEX_SCHEMA_VERSION = "phase20.production_artifact_attestation_index.v1"

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "brutal_honesty_kit",
    "current_revision",
    "production_artifact_attestations",
    "acceptance_rules",
    "claimability_guardrails",
    "required_before_phase20_close",
)

REQUIRED_ATTESTATION_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "required_controls",
    "status",
    "artifact_ref",
    "artifact_sha256",
    "signer_ref",
    "reviewer_ref",
    "command_transcript_ref",
    "command_transcript_sha256",
    "freshness",
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "retention_binding",
    "manual_review_linkage",
)
REQUIRED_FRESHNESS_FIELDS = (
    "fresh_as_of",
    "max_age_hours",
    "expires_at",
)
REQUIRED_RETENTION_BINDING_FIELDS = (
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

TEMPLATE_ATTESTATION_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
SUPPLIED_ATTESTATION_STATUSES = {
    "attested_shape_only",
    "pending_external_validation",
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
    "production-attested",
    "production_validated",
    "ready_for_claim",
    "release-approved",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "score100",
    "validated",
}
ALLOWED_RETENTION_CLASSES = {
    "commit",
    "external-artifact",
    "hash-only",
    "redacted-summary",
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
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "client_secret=",
    "secret=",
    "token=",
    "-----begin private key-----",
)

BHS_100_BLOCKERS = (
    "PHASE-20 artifact attestation index is shape validation only.",
    "Every production evidence class must be backed by real production artifacts.",
    "Every artifact digest, signer ref, reviewer ref, transcript ref, "
    "redaction scan ref, retention binding, and manual review ref must be "
    "authentic.",
    "Dev/local refs, templates, placeholders, stale timestamps, weak digests, "
    "and secret-like metadata remain rejected.",
    "Strict bhs-run plus an independent manual reviewed score artifact are "
    "still required before claimable BHS 100.",
    "Current repo official production/live BHS remains 0 until real artifacts "
    "validate.",
)


def phase20_artifact_attestation_index_contract() -> dict[str, Any]:
    """Return the PHASE-20 production artifact attestation index contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "index_artifact_type": INDEX_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "index_schema_version": INDEX_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "production_artifact_attestation_index_shape_validation",
        "required_production_evidence_classes": sorted(
            PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "required_attestation_fields": list(REQUIRED_ATTESTATION_FIELDS),
        "required_nested_fields": {
            "freshness": list(REQUIRED_FRESHNESS_FIELDS),
            "retention_binding": list(REQUIRED_RETENTION_BINDING_FIELDS),
            "manual_review_linkage": list(REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS),
        },
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "reject_dev_or_local_artifact_refs": True,
        "template_must_be_non_evidence": True,
        "synthetic_supplied_shape_can_validate": True,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase20_artifact_attestation_index_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-20 attestation index template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_artifact_attestation_index_template(payload)


def load_phase20_artifact_attestation_index(
    path: str | Path,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-20 attestation index shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_artifact_attestation_index(payload, now=now)


def validate_phase20_artifact_attestation_index_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence attestation template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            supplied_index_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=[
                "PHASE-20 artifact attestation index template must be a JSON object"
            ],
            validated_classes=[],
            scope="production_artifact_attestation_template_validation",
        )

    _validate_template_top_level(payload, missing=missing, rejected=rejected)
    _validate_revision(
        _mapping(payload.get("current_revision")),
        template=True,
        missing=missing,
        rejected=rejected,
    )
    _validate_attestations(
        payload.get("production_artifact_attestations"),
        template=True,
        now=None,
        current_commit_sha=None,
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
        supplied_shape_complete=False,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
        scope="production_artifact_attestation_template_validation",
    )


def validate_phase20_artifact_attestation_index(
    payload: Any,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-20 attestation index shape.

    A valid supplied shape is still non-claimable. This helper cannot prove
    that refs are authentic, artifacts exist, signatures verify, or production
    controls passed.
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
            rejected=["PHASE-20 artifact attestation index must be a JSON object"],
            validated_classes=[],
            scope="production_artifact_attestation_index_shape_validation",
        )

    _validate_index_top_level(
        payload,
        now=validation_time,
        missing=missing,
        rejected=rejected,
    )
    current_revision = _mapping(payload.get("current_revision"))
    _validate_revision(
        current_revision,
        template=False,
        missing=missing,
        rejected=rejected,
    )
    supplied_shape_complete = _validate_attestations(
        payload.get("production_artifact_attestations"),
        template=False,
        now=validation_time,
        current_commit_sha=str(current_revision.get("commit_sha", "")),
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
        scope="production_artifact_attestation_index_shape_validation",
    )


def phase20_artifact_attestation_index_blockers() -> list[str]:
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
    _validate_timestamp(
        "generated_at",
        str(payload.get("generated_at", "")),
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


def _validate_attestations(
    value: Any,
    *,
    template: bool,
    now: datetime | None,
    current_commit_sha: str | None,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_artifact_attestations must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_artifact_attestations[{index}] must be an object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_artifact_attestations[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production evidence class: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_artifact_attestations.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")

    supplied_count = 0
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
        validated_classes.append(evidence_class)
        _validate_attestation(
            evidence_class,
            spec,
            item,
            template=template,
            now=now,
            current_commit_sha=current_commit_sha,
            missing=missing,
            rejected=rejected,
        )
        if not template and _attestation_has_supplied_refs(item):
            supplied_count += 1

    return supplied_count == len(expected)


def _validate_attestation(
    evidence_class: str,
    spec: Mapping[str, Any],
    item: Mapping[str, Any],
    *,
    template: bool,
    now: datetime | None,
    current_commit_sha: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_artifact_attestations.{evidence_class}"
    for field in REQUIRED_ATTESTATION_FIELDS:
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
    allowed_statuses = (
        TEMPLATE_ATTESTATION_STATUSES if template else SUPPLIED_ATTESTATION_STATUSES
    )
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim current production evidence")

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
        "retention_binding",
        REQUIRED_RETENTION_BINDING_FIELDS,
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

    freshness = _mapping(item.get("freshness"))
    retention = _mapping(item.get("retention_binding"))
    linkage = _mapping(item.get("manual_review_linkage"))

    if template:
        _validate_template_attestation_refs(
            prefix,
            item,
            freshness=freshness,
            retention=retention,
            linkage=linkage,
            rejected=rejected,
        )
    else:
        _validate_supplied_attestation_refs(
            prefix,
            item,
            freshness=freshness,
            retention=retention,
            linkage=linkage,
            now=now,
            current_commit_sha=current_commit_sha,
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


def _validate_template_attestation_refs(
    prefix: str,
    item: Mapping[str, Any],
    *,
    freshness: Mapping[str, Any],
    retention: Mapping[str, Any],
    linkage: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in (
        "artifact_ref",
        "artifact_sha256",
        "signer_ref",
        "reviewer_ref",
        "command_transcript_ref",
        "command_transcript_sha256",
        "redaction_scan_ref",
        "redaction_scan_sha256",
    ):
        if not _is_placeholder(str(item.get(field, ""))):
            rejected.append(f"{prefix}.{field} must remain a placeholder")

    for field in ("fresh_as_of", "expires_at"):
        if not _is_placeholder(str(freshness.get(field, ""))):
            rejected.append(f"{prefix}.freshness.{field} must remain a placeholder")
    if not isinstance(freshness.get("max_age_hours"), int):
        rejected.append(f"{prefix}.freshness.max_age_hours must be an integer")

    for field in REQUIRED_RETENTION_BINDING_FIELDS:
        if not _is_placeholder(str(retention.get(field, ""))):
            rejected.append(f"{prefix}.retention_binding.{field} must remain a placeholder")

    for field in (
        "manual_review_ref",
        "manual_review_sha256",
        "score_artifact_ref",
        "reviewed_commit_sha",
        "reviewed_commit_range",
    ):
        if not _is_placeholder(str(linkage.get(field, ""))):
            rejected.append(
                f"{prefix}.manual_review_linkage.{field} must remain a placeholder"
            )
    if linkage.get("linkage_status") != "missing_real_review":
        rejected.append(
            f"{prefix}.manual_review_linkage.linkage_status must be "
            "missing_real_review"
        )


def _validate_supplied_attestation_refs(
    prefix: str,
    item: Mapping[str, Any],
    *,
    freshness: Mapping[str, Any],
    retention: Mapping[str, Any],
    linkage: Mapping[str, Any],
    now: datetime | None,
    current_commit_sha: str | None,
    rejected: list[str],
) -> None:
    if now is None:
        raise AssertionError("now is required for supplied attestation validation")

    _require_real_ref(f"{prefix}.artifact_ref", item.get("artifact_ref"), rejected)
    _require_sha256(f"{prefix}.artifact_sha256", item.get("artifact_sha256"), rejected)
    _require_real_ref(f"{prefix}.signer_ref", item.get("signer_ref"), rejected)
    _require_real_ref(f"{prefix}.reviewer_ref", item.get("reviewer_ref"), rejected)
    if str(item.get("signer_ref", "")).strip() == str(
        item.get("reviewer_ref", "")
    ).strip():
        rejected.append(f"{prefix}.signer_ref and reviewer_ref must be distinct")

    _require_real_ref(
        f"{prefix}.command_transcript_ref",
        item.get("command_transcript_ref"),
        rejected,
    )
    _require_sha256(
        f"{prefix}.command_transcript_sha256",
        item.get("command_transcript_sha256"),
        rejected,
    )
    _require_real_ref(
        f"{prefix}.redaction_scan_ref",
        item.get("redaction_scan_ref"),
        rejected,
    )
    _require_sha256(
        f"{prefix}.redaction_scan_sha256",
        item.get("redaction_scan_sha256"),
        rejected,
    )

    max_age_hours = _validate_max_age_hours(prefix, freshness, rejected)
    if max_age_hours is not None:
        _validate_timestamp(
            f"{prefix}.freshness.fresh_as_of",
            str(freshness.get("fresh_as_of", "")),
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

    if retention.get("retention_class") not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            f"{prefix}.retention_binding.retention_class must be one of "
            f"{sorted(ALLOWED_RETENTION_CLASSES)}"
        )
    _require_real_ref(
        f"{prefix}.retention_binding.retention_policy_ref",
        retention.get("retention_policy_ref"),
        rejected,
        reject_dev_local=False,
    )
    _require_real_ref(
        f"{prefix}.retention_binding.retained_artifact_ref",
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
    reviewed_commit_sha = str(linkage.get("reviewed_commit_sha", ""))
    if not _is_full_sha(reviewed_commit_sha):
        rejected.append(
            f"{prefix}.manual_review_linkage.reviewed_commit_sha must be a "
            "40-character hex SHA"
        )
    elif current_commit_sha and _is_full_sha(current_commit_sha):
        if reviewed_commit_sha != current_commit_sha:
            rejected.append(
                f"{prefix}.manual_review_linkage.reviewed_commit_sha must match "
                "current_revision.commit_sha"
            )
    commit_range = str(linkage.get("reviewed_commit_range", ""))
    if ".." not in commit_range or _is_placeholder(commit_range):
        rejected.append(
            f"{prefix}.manual_review_linkage.reviewed_commit_range must identify "
            "the reviewed range"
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
        "require_artifact_ref",
        "require_sha256_digest",
        "require_signer_ref",
        "require_reviewer_ref",
        "require_command_transcript_ref",
        "require_freshness_window",
        "require_redaction_scan_ref",
        "require_retention_binding",
        "require_manual_review_linkage",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_dev_or_local_artifact_refs",
        "no_credentials_or_secret_values",
    )
    for field in required_true:
        if field not in rules:
            missing.append(f"acceptance_rules.{field}")
        elif rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")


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


def _attestation_has_supplied_refs(item: Mapping[str, Any]) -> bool:
    freshness = _mapping(item.get("freshness"))
    retention = _mapping(item.get("retention_binding"))
    linkage = _mapping(item.get("manual_review_linkage"))
    required_values = (
        item.get("artifact_ref"),
        item.get("artifact_sha256"),
        item.get("signer_ref"),
        item.get("reviewer_ref"),
        item.get("command_transcript_ref"),
        item.get("command_transcript_sha256"),
        freshness.get("fresh_as_of"),
        freshness.get("expires_at"),
        item.get("redaction_scan_ref"),
        item.get("redaction_scan_sha256"),
        retention.get("retention_policy_ref"),
        retention.get("retained_artifact_ref"),
        linkage.get("manual_review_ref"),
        linkage.get("manual_review_sha256"),
        linkage.get("score_artifact_ref"),
        linkage.get("reviewed_commit_sha"),
        linkage.get("reviewed_commit_range"),
    )
    return all(_has_real_value(value) for value in required_values)


def _require_real_ref(
    path: str,
    value: Any,
    rejected: list[str],
    *,
    reject_dev_local: bool = True,
) -> None:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must reference a real artifact")
        return
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
    if reject_dev_local and _is_dev_or_local_ref(ref):
        rejected.append(f"{path} must not reference dev/local artifacts")


def _require_sha256(path: str, value: Any, rejected: list[str]) -> None:
    digest = str(value or "").strip()
    if not digest or _is_placeholder(digest):
        rejected.append(f"{path} must be a real SHA-256 digest")
        return
    if not _is_sha256_ref(digest):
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
            normalized = lowered.replace("-", "_")
            if normalized in {
                "approved",
                "bhs100",
                "bhs_100",
                "claimable",
                "claimable_100",
                "claimable_bhs_100",
                "complete",
                "current_repo_claimable",
                "final_claimable",
                "score100",
                "score_100",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if normalized in {
                "official_bhs_score",
                "official_score",
                "production_live_score",
                "score100",
                "score_100",
            } and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if normalized == "status" and _is_claiming_status(nested):
                rejected.append(f"{nested_path} must not claim current evidence")
            if (
                not template
                and normalized == "artifact_type"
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
            normalized = key_text.casefold().replace("-", "_")
            if normalized in FORBIDDEN_SECRET_FIELD_NAMES:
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


def _has_real_value(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text) and not _is_placeholder(text)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/")
    name = lowered.rsplit("/", 1)[-1]
    return "docs/evidence-templates/" in lowered or name.endswith(".template.json")


def _is_dev_or_local_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    localhost_prefixes = (
        "http://127.0.0.1",
        "https://127.0.0.1",
        "http://[::1]",
        "https://[::1]",
        "http://localhost",
        "https://localhost",
    )
    if lowered.startswith(("file://", "./", "../", "~/", "c:/", "d:/")):
        return True
    if lowered.startswith(localhost_prefixes):
        return True
    if lowered.startswith(("out/", "tmp/", "tests/", "docs/evidence-templates/")):
        return True
    segments = [segment for segment in lowered.split("/") if segment]
    return any(
        segment in {
            ".local-stack",
            "__pycache__",
            "dev",
            "fixtures",
            "local",
            "localhost",
            "temp",
            "tmp",
        }
        for segment in segments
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


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    if stripped == "0" * 64:
        return False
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


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES
