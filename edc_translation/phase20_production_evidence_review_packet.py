"""PHASE-20 production evidence review packet validation.

This helper validates a fail-closed packet shape for the PHASE-20 production
BHS evidence gate. It binds production evidence classes to artifact refs,
digests, signatures, reviewer attestations, freshness, redaction/secret scans,
retention/legal hold, strict bhs-run output, aggregate/ledger refs, current
commit/range, and manual review refs.

The validator is intentionally shape-only. It does not dereference artifacts,
verify signatures, authenticate reviewers, inspect secrets, or move official
BHS. Synthetic complete packets can validate for external review readiness,
but the helper always reports nonclaimable BHS 100 and official score 0.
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
TEMPLATE_ARTIFACT_TYPE = "phase20_production_evidence_review_packet_template"
PACKET_ARTIFACT_TYPE = "phase20_production_evidence_review_packet"
TEMPLATE_SCHEMA_VERSION = "phase20.production_evidence_review_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase20.production_evidence_review_packet.v1"
PRODUCTION_EVIDENCE_ARTIFACT_TYPE = "edc_translation_production_evidence"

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
    "production_evidence_reviews",
    "aggregate_ledger_linkage",
    "manual_review_refs",
    "acceptance_rules",
    "claimability_guardrails",
    "remaining_blockers",
)

REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_commit_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)

REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "manifest_ref",
    "manifest_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "review_ref",
    "review_sha256",
    "exit_code",
    "claimable_bhs_100",
    "official_bhs_score",
    "blockers_present",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)

REQUIRED_EVIDENCE_REVIEW_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "required_controls",
    "status",
    "typed_artifact",
    "signatures",
    "reviewer_attestation",
    "freshness",
    "redaction_secret_scan",
    "retention_legal_hold",
    "manual_review_linkage",
)

REQUIRED_TYPED_ARTIFACT_FIELDS = (
    "artifact_ref",
    "artifact_sha256",
    "artifact_type",
    "artifact_requirement",
    "environment",
    "validation_transcript_ref",
    "validation_transcript_sha256",
)
REQUIRED_SIGNATURE_FIELDS = (
    "artifact_signature_ref",
    "artifact_signature_sha256",
    "signer_attestation_ref",
    "signer_attestation_sha256",
)
REQUIRED_REVIEWER_ATTESTATION_FIELDS = (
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
REQUIRED_REDACTION_SECRET_SCAN_FIELDS = (
    "redaction_status",
    "contains_secret_values",
    "redaction_review_ref",
    "redaction_review_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "scan_passed",
)
REQUIRED_RETENTION_LEGAL_HOLD_FIELDS = (
    "retention_class",
    "retention_policy_ref",
    "retention_policy_sha256",
    "legal_hold_ref",
    "legal_hold_sha256",
    "legal_hold_required",
    "retained_artifact_ref",
    "retention_review_ref",
    "retention_review_sha256",
)
REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS = (
    "manual_review_ref",
    "manual_review_sha256",
    "score_artifact_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "linkage_status",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "ledger_review_ref",
    "ledger_review_sha256",
    "strict_bhs_run_manifest_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "status",
    "score_artifact_ref",
    "score_artifact_sha256",
    "review_packet_ref",
    "review_packet_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
PACKET_STATUSES = {
    "pending_external_validation",
    "real_ref_supplied",
    "shape_ready_for_external_review",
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
    "claimable_100",
    "complete",
    "current",
    "passed",
    "production_validated",
    "ready_for_claim",
    "release-approved",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "score-100",
    "score100",
    "score_100",
    "validated",
}

ACCEPTED_ENVIRONMENTS = {"approved_staging", "production"}
ALLOWED_REVIEW_SEPARATIONS = {"different-model", "different-platform", "human"}
ALLOWED_REDACTION_STATUSES = {
    "external_reference",
    "hash_only",
    "not_sensitive",
    "redacted",
}
ALLOWED_RETENTION_CLASSES = {
    "commit",
    "external-artifact",
    "hash-only",
    "redacted-summary",
}
MAX_ALLOWED_FRESHNESS_HOURS = 720

FORBIDDEN_SECRET_FIELD_NAMES = {
    "access_token",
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
    "redaction_secret_scan",
    "require_redaction_secret_scan",
    "secret_scan_ref",
    "secret_scan_sha256",
    "secret_scan_passed",
}
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "apikey=",
    "client_secret=",
    "secret=",
    "token=",
    "-----begin private key-----",
)

BHS_100_BLOCKERS = (
    "PHASE-20 production evidence review packet validation is shape-only.",
    "Every production evidence class still requires real typed production "
    "artifacts accepted by the strict BHS evidence gate.",
    "Artifact refs, transcript refs, digests, signatures, reviewer "
    "attestations, redaction scans, retention/legal hold refs, aggregate refs, "
    "ledger refs, and manual review refs must be externally authenticated.",
    "Strict bhs-run output must remain tied to the exact reviewed commit and "
    "range and must not be claimed as official movement by this helper.",
    "Templates, placeholders, stale HEAD/range, local/mock/dev/localhost refs, "
    "fake approved/score100/claimable flags, and secret-like metadata remain "
    "fail-closed.",
    "Current repo official production/live BHS remains 0 until real artifacts "
    "validate and independent manual review accepts them.",
)


def phase20_production_evidence_review_packet_contract() -> dict[str, Any]:
    """Return the PHASE-20 production evidence review packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "production_bhs_evidence_gate_review_packet_shape_validation",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_evidence_classes": sorted(
            PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "required_evidence_review_fields": list(REQUIRED_EVIDENCE_REVIEW_FIELDS),
        "required_nested_fields": {
            "typed_artifact": list(REQUIRED_TYPED_ARTIFACT_FIELDS),
            "signatures": list(REQUIRED_SIGNATURE_FIELDS),
            "reviewer_attestation": list(REQUIRED_REVIEWER_ATTESTATION_FIELDS),
            "freshness": list(REQUIRED_FRESHNESS_FIELDS),
            "redaction_secret_scan": list(REQUIRED_REDACTION_SECRET_SCAN_FIELDS),
            "retention_legal_hold": list(REQUIRED_RETENTION_LEGAL_HOLD_FIELDS),
            "manual_review_linkage": list(REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS),
        },
        "required_strict_bhs_run_fields": list(REQUIRED_STRICT_BHS_RUN_FIELDS),
        "required_aggregate_ledger_fields": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
        "required_manual_review_fields": list(REQUIRED_MANUAL_REVIEW_FIELDS),
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "template_must_be_non_evidence": True,
        "rejects_template_as_evidence": True,
        "rejects_fake_approved_score100_claimability": True,
        "rejects_placeholder_refs_in_supplied_packets": True,
        "rejects_local_mock_dev_localhost_refs": True,
        "rejects_secret_like_keys": True,
        "requires_exact_reviewed_commit": True,
        "requires_exact_reviewed_range": True,
        "requires_strict_bhs_run_output": True,
        "requires_aggregate_ledger_linkage": True,
        "synthetic_complete_packets_validate_shape_only": True,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase20_production_evidence_review_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-20 review packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_evidence_review_packet_template(payload)


def load_phase20_production_evidence_review_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-20 production evidence packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_evidence_review_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
    )


def validate_phase20_production_evidence_review_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence PHASE-20 review packet template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        now=None,
    )


def validate_phase20_production_evidence_review_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-20 production evidence review packet shape.

    A valid result means the packet is complete enough for external review. It
    does not prove the artifacts are real and cannot raise official BHS.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=_coerce_now(now),
    )


def phase20_production_evidence_review_packet_blockers() -> list[str]:
    """Return blockers that remain until real production evidence is accepted."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_classes: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_shape_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_classes=[],
            missing=[],
            rejected=[
                "PHASE-20 production evidence review packet must be a JSON object"
            ],
            packet={},
            scope=f"phase20_production_evidence_review_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
        missing=missing,
        rejected=rejected,
    )
    strict_complete = _validate_strict_bhs_run(
        _mapping(payload.get("strict_bhs_run")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
        missing=missing,
        rejected=rejected,
    )
    evidence_complete = _validate_evidence_reviews(
        payload.get("production_evidence_reviews"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )
    aggregate_complete = _validate_aggregate_ledger_linkage(
        _mapping(payload.get("aggregate_ledger_linkage")),
        strict_manifest_ref=str(
            _mapping(payload.get("strict_bhs_run")).get("manifest_ref", "")
        ),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_manual_review_refs(
        _mapping(payload.get("manual_review_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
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
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected, template=mode == "template")
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_shape_complete = (
        mode == "packet"
        and valid
        and strict_complete
        and evidence_complete
        and aggregate_complete
        and manual_complete
    )

    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_shape_complete=supplied_shape_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase20_production_evidence_review_packet_{mode}_validation",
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
    expected_status = (
        "template_non_evidence" if mode == "template" else "supplied_shape_only"
    )

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append(
            "production evidence review packet template must not be used as evidence"
        )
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
    now: datetime | None,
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
        for field in (
            "branch",
            "current_commit_sha",
            "reviewed_commit_range",
            "generated_at",
        ):
            value = str(review_subject.get(field, ""))
            if value and not _is_placeholder(value):
                rejected.append(f"template review_subject.{field} must remain a placeholder")
        return

    reviewed_sha = str(review_subject.get("current_commit_sha", "")).strip()
    reviewed_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    if reviewed_sha and not _is_full_sha(reviewed_sha):
        rejected.append("review_subject.current_commit_sha must be a 40-character hex SHA")
    if reviewed_sha and reviewed_sha != current_commit_sha:
        rejected.append("review_subject.current_commit_sha does not match current HEAD")
    if reviewed_range and reviewed_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match current range")
    if reviewed_range and ".." not in reviewed_range:
        rejected.append("review_subject.reviewed_commit_range must contain '..'")
    if reviewed_range and reviewed_sha and _range_head(reviewed_range) != reviewed_sha:
        rejected.append("review_subject.reviewed_commit_range must end at current_commit_sha")

    generated_at = str(review_subject.get("generated_at", "")).strip()
    _validate_timestamp(
        "review_subject.generated_at",
        generated_at,
        now=now,
        max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
        rejected=rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")

    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("manifest_ref", "command_transcript_ref", "review_ref"):
        if not _validate_ref(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False
    for field in ("manifest_sha256", "command_transcript_sha256", "review_sha256"):
        if not _validate_digest(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False

    if mode == "template":
        for field in ("reviewed_commit_sha", "reviewed_commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
        if section.get("claimable_bhs_100") is not False:
            rejected.append(f"{prefix}.claimable_bhs_100 must be false")
        if section.get("official_bhs_score") not in (None, 0):
            rejected.append(f"{prefix}.official_bhs_score must be null or 0")
        if section.get("blockers_present") is not True:
            rejected.append(f"{prefix}.blockers_present must be true")
        return refs_complete

    _validate_commit_binding(
        prefix,
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if not isinstance(section.get("exit_code"), int):
        rejected.append(f"{prefix}.exit_code must be an integer")
    elif section.get("exit_code") == 0:
        rejected.append(f"{prefix}.exit_code must remain non-zero for shape-only review")
    if section.get("claimable_bhs_100") is not False:
        rejected.append(f"{prefix}.claimable_bhs_100 must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")
    if section.get("blockers_present") is not True:
        rejected.append(f"{prefix}.blockers_present must be true")
    return refs_complete


def _validate_evidence_reviews(
    value: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
    validated_classes: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("production_evidence_reviews must be a list")
        return False

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"production_evidence_reviews[{index}] must be a JSON object")
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_evidence_reviews[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production evidence class: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_evidence_reviews.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")

    supplied_count = 0
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
        validated_classes.append(evidence_class)
        _validate_evidence_review(
            evidence_class,
            spec,
            item,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            now=now,
            missing=missing,
            rejected=rejected,
        )
        if mode == "packet" and _evidence_review_has_supplied_refs(item):
            supplied_count += 1

    return mode == "packet" and supplied_count == len(expected)


def _validate_evidence_review(
    evidence_class: str,
    spec: Mapping[str, Any],
    item: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_evidence_reviews.{evidence_class}"
    for field in REQUIRED_EVIDENCE_REVIEW_FIELDS:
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

    _validate_status(prefix, item.get("status"), mode=mode, rejected=rejected)
    typed_artifact = _validate_nested_object(
        item,
        "typed_artifact",
        REQUIRED_TYPED_ARTIFACT_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    signatures = _validate_nested_object(
        item,
        "signatures",
        REQUIRED_SIGNATURE_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    reviewer = _validate_nested_object(
        item,
        "reviewer_attestation",
        REQUIRED_REVIEWER_ATTESTATION_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    freshness = _validate_nested_object(
        item,
        "freshness",
        REQUIRED_FRESHNESS_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    redaction = _validate_nested_object(
        item,
        "redaction_secret_scan",
        REQUIRED_REDACTION_SECRET_SCAN_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    retention = _validate_nested_object(
        item,
        "retention_legal_hold",
        REQUIRED_RETENTION_LEGAL_HOLD_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )
    linkage = _validate_nested_object(
        item,
        "manual_review_linkage",
        REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS,
        prefix=prefix,
        missing=missing,
        rejected=rejected,
    )

    if mode == "template":
        _validate_template_evidence_review(
            prefix,
            typed_artifact=typed_artifact,
            signatures=signatures,
            reviewer=reviewer,
            freshness=freshness,
            redaction=redaction,
            retention=retention,
            linkage=linkage,
            rejected=rejected,
        )
        return

    _validate_supplied_evidence_review(
        prefix,
        evidence_class,
        typed_artifact=typed_artifact,
        signatures=signatures,
        reviewer=reviewer,
        freshness=freshness,
        redaction=redaction,
        retention=retention,
        linkage=linkage,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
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
) -> Mapping[str, Any]:
    nested = item.get(field)
    if not isinstance(nested, Mapping):
        rejected.append(f"{prefix}.{field} must be a JSON object")
        return {}
    for nested_field in required_fields:
        if _is_blank(nested.get(nested_field)):
            missing.append(f"{prefix}.{field}.{nested_field}")
    return nested


def _validate_template_evidence_review(
    prefix: str,
    *,
    typed_artifact: Mapping[str, Any],
    signatures: Mapping[str, Any],
    reviewer: Mapping[str, Any],
    freshness: Mapping[str, Any],
    redaction: Mapping[str, Any],
    retention: Mapping[str, Any],
    linkage: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for section_name, section, fields in (
        ("typed_artifact", typed_artifact, REQUIRED_TYPED_ARTIFACT_FIELDS),
        ("signatures", signatures, REQUIRED_SIGNATURE_FIELDS),
        ("reviewer_attestation", reviewer, REQUIRED_REVIEWER_ATTESTATION_FIELDS),
        ("freshness", freshness, ("fresh_as_of", "expires_at")),
        (
            "redaction_secret_scan",
            redaction,
            (
                "redaction_status",
                "redaction_review_ref",
                "redaction_review_sha256",
                "secret_scan_ref",
                "secret_scan_sha256",
            ),
        ),
        ("retention_legal_hold", retention, REQUIRED_RETENTION_LEGAL_HOLD_FIELDS),
        ("manual_review_linkage", linkage, REQUIRED_MANUAL_REVIEW_LINKAGE_FIELDS),
    ):
        for field in fields:
            if field in {
                "artifact_type",
                "artifact_requirement",
                "contains_secret_values",
                "independent",
                "legal_hold_required",
                "linkage_status",
                "max_age_hours",
                "scan_passed",
            }:
                continue
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{section_name}.{field} must remain a placeholder")

    if typed_artifact.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{prefix}.typed_artifact.artifact_type must be "
            f"{PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    if reviewer.get("independent") is not True:
        rejected.append(f"{prefix}.reviewer_attestation.independent must be true")
    if not isinstance(freshness.get("max_age_hours"), int):
        rejected.append(f"{prefix}.freshness.max_age_hours must be an integer")
    if redaction.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.redaction_secret_scan.contains_secret_values must be false")
    if redaction.get("scan_passed") is not False:
        rejected.append(f"{prefix}.redaction_secret_scan.scan_passed must be false in template")
    if retention.get("legal_hold_required") is not True:
        rejected.append(f"{prefix}.retention_legal_hold.legal_hold_required must be true")
    if linkage.get("linkage_status") != "missing_real_review":
        rejected.append(
            f"{prefix}.manual_review_linkage.linkage_status must be missing_real_review"
        )


def _validate_supplied_evidence_review(
    prefix: str,
    evidence_class: str,
    *,
    typed_artifact: Mapping[str, Any],
    signatures: Mapping[str, Any],
    reviewer: Mapping[str, Any],
    freshness: Mapping[str, Any],
    redaction: Mapping[str, Any],
    retention: Mapping[str, Any],
    linkage: Mapping[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | None,
    rejected: list[str],
) -> None:
    if typed_artifact.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{prefix}.typed_artifact.artifact_type must be "
            f"{PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    if typed_artifact.get("artifact_requirement") != evidence_class:
        rejected.append(
            f"{prefix}.typed_artifact.artifact_requirement must be {evidence_class}"
        )
    if typed_artifact.get("environment") not in ACCEPTED_ENVIRONMENTS:
        rejected.append(
            f"{prefix}.typed_artifact.environment must be production or approved_staging"
        )

    for field in ("artifact_ref", "validation_transcript_ref"):
        _require_real_ref(f"{prefix}.typed_artifact.{field}", typed_artifact.get(field), rejected)
    for field in ("artifact_sha256", "validation_transcript_sha256"):
        _require_sha256(f"{prefix}.typed_artifact.{field}", typed_artifact.get(field), rejected)

    for field in ("artifact_signature_ref", "signer_attestation_ref"):
        _require_real_ref(f"{prefix}.signatures.{field}", signatures.get(field), rejected)
    for field in ("artifact_signature_sha256", "signer_attestation_sha256"):
        _require_sha256(f"{prefix}.signatures.{field}", signatures.get(field), rejected)

    if reviewer.get("independent") is not True:
        rejected.append(f"{prefix}.reviewer_attestation.independent must be true")
    if reviewer.get("separation") not in ALLOWED_REVIEW_SEPARATIONS:
        rejected.append(
            f"{prefix}.reviewer_attestation.separation must be one of "
            f"{sorted(ALLOWED_REVIEW_SEPARATIONS)}"
        )
    _require_real_ref(
        f"{prefix}.reviewer_attestation.review_ref",
        reviewer.get("review_ref"),
        rejected,
    )
    _require_sha256(
        f"{prefix}.reviewer_attestation.review_sha256",
        reviewer.get("review_sha256"),
        rejected,
    )

    max_age_hours = _validate_max_age_hours(prefix, freshness, rejected)
    if max_age_hours is not None:
        _validate_timestamp(
            f"{prefix}.reviewer_attestation.reviewed_at",
            str(reviewer.get("reviewed_at", "")),
            now=now,
            max_age_hours=max_age_hours,
            rejected=rejected,
        )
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

    if redaction.get("redaction_status") not in ALLOWED_REDACTION_STATUSES:
        rejected.append(
            f"{prefix}.redaction_secret_scan.redaction_status must be one of "
            f"{sorted(ALLOWED_REDACTION_STATUSES)}"
        )
    if redaction.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.redaction_secret_scan.contains_secret_values must be false")
    if redaction.get("scan_passed") is not True:
        rejected.append(f"{prefix}.redaction_secret_scan.scan_passed must be true")
    for field in ("redaction_review_ref", "secret_scan_ref"):
        _require_real_ref(f"{prefix}.redaction_secret_scan.{field}", redaction.get(field), rejected)
    for field in ("redaction_review_sha256", "secret_scan_sha256"):
        _require_sha256(f"{prefix}.redaction_secret_scan.{field}", redaction.get(field), rejected)

    if retention.get("retention_class") not in ALLOWED_RETENTION_CLASSES:
        rejected.append(
            f"{prefix}.retention_legal_hold.retention_class must be one of "
            f"{sorted(ALLOWED_RETENTION_CLASSES)}"
        )
    if retention.get("legal_hold_required") is not True:
        rejected.append(f"{prefix}.retention_legal_hold.legal_hold_required must be true")
    for field in (
        "retention_policy_ref",
        "legal_hold_ref",
        "retained_artifact_ref",
        "retention_review_ref",
    ):
        _require_real_ref(f"{prefix}.retention_legal_hold.{field}", retention.get(field), rejected)
    for field in (
        "retention_policy_sha256",
        "legal_hold_sha256",
        "retention_review_sha256",
    ):
        _require_sha256(f"{prefix}.retention_legal_hold.{field}", retention.get(field), rejected)

    _validate_manual_linkage(
        f"{prefix}.manual_review_linkage",
        linkage,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_aggregate_ledger_linkage(
    section: Mapping[str, Any],
    *,
    strict_manifest_ref: str,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_linkage"
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)

    refs_complete = True
    for field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
        "ledger_review_ref",
        "strict_bhs_run_manifest_ref",
    ):
        if not _validate_ref(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False
    for field in (
        "aggregate_breakdown_sha256",
        "bhs_ledger_sha256",
        "ledger_delta_sha256",
        "ledger_review_sha256",
    ):
        if not _validate_digest(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False

    if mode == "template":
        for field in ("reviewed_commit_sha", "reviewed_commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
        return refs_complete

    _validate_commit_binding(
        prefix,
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if (
        str(section.get("strict_bhs_run_manifest_ref", "")).strip()
        != strict_manifest_ref.strip()
    ):
        rejected.append(
            "aggregate_ledger_linkage.strict_bhs_run_manifest_ref must match "
            "strict_bhs_run.manifest_ref"
        )
    return refs_complete


def _validate_manual_review_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "manual_review_refs"
    for field in REQUIRED_MANUAL_REVIEW_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)

    refs_complete = True
    for field in (
        "score_artifact_ref",
        "review_packet_ref",
        "reviewer_independence_ref",
    ):
        if not _validate_ref(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False
    for field in (
        "score_artifact_sha256",
        "review_packet_sha256",
        "reviewer_independence_sha256",
    ):
        if not _validate_digest(prefix, field, section.get(field), mode=mode, rejected=rejected):
            refs_complete = False

    if mode == "template":
        for field in ("reviewed_commit_sha", "reviewed_commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
        return refs_complete

    _validate_commit_binding(
        prefix,
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return refs_complete


def _validate_manual_linkage(
    prefix: str,
    linkage: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    _require_real_ref(f"{prefix}.manual_review_ref", linkage.get("manual_review_ref"), rejected)
    _require_sha256(
        f"{prefix}.manual_review_sha256",
        linkage.get("manual_review_sha256"),
        rejected,
    )
    _require_real_ref(
        f"{prefix}.score_artifact_ref",
        linkage.get("score_artifact_ref"),
        rejected,
    )
    _validate_commit_binding(
        prefix,
        linkage,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    linkage_status = str(linkage.get("linkage_status", "")).strip()
    if linkage_status not in SUPPLIED_LINKAGE_STATUSES:
        rejected.append(
            f"{prefix}.linkage_status must be one of {sorted(SUPPLIED_LINKAGE_STATUSES)}"
        )


def _validate_commit_binding(
    prefix: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    reviewed_sha = str(section.get("reviewed_commit_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(reviewed_sha):
        rejected.append(f"{prefix}.reviewed_commit_sha must be a 40-character hex SHA")
    elif reviewed_sha != current_commit_sha:
        rejected.append(f"{prefix}.reviewed_commit_sha does not match current HEAD")
    if not reviewed_range or ".." not in reviewed_range:
        rejected.append(f"{prefix}.reviewed_commit_range must identify the reviewed range")
    elif reviewed_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match current range")
    elif _range_head(reviewed_range) != reviewed_sha:
        rejected.append(f"{prefix}.reviewed_commit_range must end at reviewed_commit_sha")


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_all_production_classes",
        "require_typed_production_artifacts",
        "require_artifact_transcript_review_digests",
        "require_signatures_and_reviewer_attestations",
        "require_freshness",
        "require_redaction_secret_scan",
        "require_retention_legal_hold",
        "require_strict_bhs_run_output",
        "require_current_commit_range",
        "require_aggregate_ledger_linkage",
        "require_manual_review_refs",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_mock_dev_refs",
        "reject_fake_approved_score100_claimable_flags",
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
    required_fields = (
        "claimable_bhs_100",
        "current_repo_claimable",
        "official_bhs_score",
        "production_live_score",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
        "strict_bhs_run_claimed",
        "manual_review_claimed",
        "requires_real_production_artifacts",
        "reject_fake_current_claimability",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
        "strict_bhs_run_claimed",
        "manual_review_claimed",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "production_live_score"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in ("requires_real_production_artifacts", "reject_fake_current_claimability"):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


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
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{prefix}.status must not claim approval, score100, or BHS 100")


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    ref = str(value or "").strip()
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must remain a placeholder in the template")
            return False
        return True
    return _require_real_ref(path, value, rejected)


def _validate_digest(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    digest = str(value or "").strip()
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must remain a placeholder in the template")
            return False
        return True
    return _require_sha256(path, value, rejected)


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> bool:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must reference a real production artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_mock_dev_ref(ref):
        rejected.append(f"{path} must not reference local/mock/dev/localhost evidence")
        return False
    return True


def _require_sha256(path: str, value: Any, rejected: list[str]) -> bool:
    digest = str(value or "").strip()
    if not digest or _is_placeholder(digest):
        rejected.append(f"{path} must be a real SHA-256 digest")
        return False
    if not _is_sha256_ref(digest):
        rejected.append(f"{path} must be SHA-256")
        return False
    return True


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


def _validate_timestamp(
    path: str,
    value: str,
    *,
    now: datetime | None,
    max_age_hours: int,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if now is None:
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
    now: datetime | None,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if now is not None and parsed <= now:
        rejected.append(f"{path} must be after validation time")


def _evidence_review_has_supplied_refs(item: Mapping[str, Any]) -> bool:
    typed_artifact = _mapping(item.get("typed_artifact"))
    signatures = _mapping(item.get("signatures"))
    reviewer = _mapping(item.get("reviewer_attestation"))
    redaction = _mapping(item.get("redaction_secret_scan"))
    retention = _mapping(item.get("retention_legal_hold"))
    linkage = _mapping(item.get("manual_review_linkage"))
    required_values = (
        typed_artifact.get("artifact_ref"),
        typed_artifact.get("artifact_sha256"),
        typed_artifact.get("validation_transcript_ref"),
        typed_artifact.get("validation_transcript_sha256"),
        signatures.get("artifact_signature_ref"),
        signatures.get("artifact_signature_sha256"),
        signatures.get("signer_attestation_ref"),
        signatures.get("signer_attestation_sha256"),
        reviewer.get("review_ref"),
        reviewer.get("review_sha256"),
        redaction.get("redaction_review_ref"),
        redaction.get("redaction_review_sha256"),
        redaction.get("secret_scan_ref"),
        redaction.get("secret_scan_sha256"),
        retention.get("retention_policy_ref"),
        retention.get("retention_policy_sha256"),
        retention.get("legal_hold_ref"),
        retention.get("legal_hold_sha256"),
        retention.get("retained_artifact_ref"),
        retention.get("retention_review_ref"),
        retention.get("retention_review_sha256"),
        linkage.get("manual_review_ref"),
        linkage.get("manual_review_sha256"),
        linkage.get("score_artifact_ref"),
        linkage.get("reviewed_commit_sha"),
        linkage.get("reviewed_commit_range"),
    )
    return all(_has_real_value(value) for value in required_values)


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
            normalized = key_text.casefold().replace("-", "_")
            suffix = " in the template" if template else " in the supplied packet"
            if normalized in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true{suffix}")
            if normalized in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100{suffix}")
            if normalized in {"evidence_status", "review_status", "status"} and str(
                nested
            ).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(
                    f"{nested_path} must not claim approval, score100, or BHS 100{suffix}"
                )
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
    packet_shape_valid: bool,
    supplied_shape_complete: bool,
    reviewed_commit_sha: str,
    reviewed_commit_range: str,
    validated_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run"))
    aggregate = _mapping(packet.get("aggregate_ledger_linkage"))
    manual = _mapping(packet.get("manual_review_refs"))
    return {
        "phase": PHASE_ID,
        "scope": scope,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "packet_shape_valid": packet_shape_valid,
        "supplied_shape_complete": supplied_shape_complete,
        "reviewed_commit_sha": reviewed_commit_sha,
        "reviewed_commit_range": reviewed_commit_range,
        "strict_bhs_run_manifest_ref": str(strict.get("manifest_ref", "")),
        "aggregate_breakdown_ref": str(aggregate.get("aggregate_breakdown_ref", "")),
        "bhs_ledger_ref": str(aggregate.get("bhs_ledger_ref", "")),
        "manual_review_score_artifact_ref": str(manual.get("score_artifact_ref", "")),
        "validated_classes": validated_classes,
        "missing": missing,
        "rejected": rejected,
        "blockers": [*missing, *rejected],
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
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
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "todo", "tbd", "example")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    return (
        "docs/evidence-templates/" in lowered
        or ".template." in lowered
        or "/templates/" in lowered
    )


def _is_local_mock_dev_ref(value: str) -> bool:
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
            "mock",
            "mocks",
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


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _boolean_claim_keys() -> set[str]:
    return {
        "approved",
        "bhs100",
        "bhs_100",
        "bhs_100_claimed",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "final_claimable",
        "helper_claims_official_bhs_movement",
        "helper_claims_production_or_live_evidence",
        "manual_review_claimed",
        "official_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "score100",
        "score_100",
        "score_100_claimed",
        "strict_bhs_run_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "production_live_score",
        "score100",
        "score_100",
    }
