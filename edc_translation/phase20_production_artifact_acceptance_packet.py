"""PHASE-20 production artifact acceptance packet validation.

This validator is local, typed, and fail-closed. It requires a complete
acceptance packet shape for every production/live evidence requirement class,
but it does not dereference artifacts, authenticate signatures, approve manual
review, mutate ledgers, or claim official BHS movement.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-20"
TEMPLATE_ARTIFACT_TYPE = "phase20_production_artifact_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase20_production_artifact_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase20.production_artifact_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase20.production_artifact_acceptance_packet.v1"
PRODUCTION_EVIDENCE_ARTIFACT_TYPE = "edc_translation_production_evidence"

ACCEPTED_ENVIRONMENTS = {"approved_staging", "production"}
ALLOWED_REVIEW_SEPARATIONS = {"different-model", "different-platform", "human"}
PRODUCTION_ALLOWED_SOURCE_TIERS = {
    "authoritative-spec",
    "peer-reviewed",
    "vendor-doc",
}
MAX_ALLOWED_FRESHNESS_HOURS = 720

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "production_artifact_acceptance",
    "strict_bhs_run_refs",
    "aggregate_ledger_refs",
    "source_tier_refs",
    "pr_check_refs",
    "manual_review_refs",
    "blocker_inventory_closure_refs",
    "command_transcript_refs",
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
REQUIRED_ARTIFACT_ACCEPTANCE_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "required_controls",
    "status",
    "artifact",
    "authentication",
    "freshness",
    "redaction",
    "retention",
    "source_tier",
    "current_commit",
    "command_transcript",
)
REQUIRED_ARTIFACT_FIELDS = (
    "artifact_ref",
    "artifact_sha256",
    "artifact_type",
    "artifact_requirement",
    "environment",
)
REQUIRED_AUTHENTICATION_FIELDS = (
    "artifact_signature_ref",
    "artifact_signature_sha256",
    "reviewer_attestation_ref",
    "reviewer_attestation_sha256",
    "reviewer_id",
    "independent",
    "separation",
    "reviewed_at",
)
REQUIRED_FRESHNESS_FIELDS = (
    "freshness_ref",
    "freshness_sha256",
    "fresh_as_of",
    "max_age_hours",
    "expires_at",
)
REQUIRED_REDACTION_FIELDS = (
    "redaction_ref",
    "redaction_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "contains_secret_values",
    "scan_passed",
)
REQUIRED_RETENTION_FIELDS = (
    "retention_ref",
    "retention_sha256",
    "retention_policy_ref",
    "retention_policy_sha256",
    "legal_hold_ref",
    "legal_hold_sha256",
)
REQUIRED_SOURCE_TIER_FIELDS = (
    "source_tier",
    "source_tier_ref",
    "source_tier_sha256",
    "source_review_ref",
    "source_review_sha256",
    "production_allowed",
)
REQUIRED_CURRENT_COMMIT_FIELDS = (
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "command_ref",
    "command_sha256",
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
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "claimable_100",
    "official_bhs_score",
    "blockers",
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
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_SOURCE_TIER_REFS_FIELDS = (
    "status",
    "rule_ref",
    "rule_sha256",
    "research_source_ledger_ref",
    "research_source_ledger_sha256",
    "source_tier_check_ref",
    "source_tier_check_sha256",
    "production_allowed_tiers",
    "review_ref",
    "review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "head_sha",
    "commit_range",
    "pr_body_ref",
    "pr_body_sha256",
    "hosted_ci_ref",
    "hosted_ci_sha256",
    "check_run_summary_ref",
    "check_run_summary_sha256",
    "checks",
)
REQUIRED_CHECK_FIELDS = (
    "name",
    "status",
    "check_ref",
    "check_sha256",
    "exit_code",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "status",
    "review_ref",
    "review_sha256",
    "score_artifact_ref",
    "score_artifact_sha256",
    "reviewer_id",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_BLOCKER_CLOSURE_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "blocker_closure_ref",
    "blocker_closure_sha256",
    "closure_review_ref",
    "closure_review_sha256",
    "unresolved_blockers_ref",
    "unresolved_blockers_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "open_blockers",
)
REQUIRED_COMMAND_TRANSCRIPT_REFS_FIELDS = (
    "status",
    "strict_bhs_run_transcript_ref",
    "strict_bhs_run_transcript_sha256",
    "production_artifact_validation_bundle_ref",
    "production_artifact_validation_bundle_sha256",
    "aggregate_recompute_transcript_ref",
    "aggregate_recompute_transcript_sha256",
    "pr_check_transcript_ref",
    "pr_check_transcript_sha256",
    "manual_review_transcript_ref",
    "manual_review_transcript_sha256",
    "blocker_closure_transcript_ref",
    "blocker_closure_transcript_sha256",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
PACKET_STATUSES = {
    "closure_refs_supplied",
    "pending_external_acceptance",
    "real_ref_supplied",
    "recorded_shape_only",
    "shape_ready_for_external_review",
    "supplied_shape_only",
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

FORBIDDEN_SECRET_FIELD_TOKENS = {
    "access_token",
    "api_key",
    "apikey",
    "authorization",
    "bearer",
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
    "reject_secret_like_keys",
    "secret_manager",
    "secret_scan_ref",
    "secret_scan_sha256",
    "token_audit_store",
}
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "api_key=",
    "apikey=",
    "client_secret=",
    "password=",
    "secret=",
    "token=",
    "-----begin private key-----",
)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-20 production artifact acceptance packet validation is shape-only.",
    "Every production/live requirement class still requires real typed "
    "production artifacts, current digests, signatures, reviewer attestations, "
    "freshness, redaction, retention, source-tier backing, and transcripts.",
    "Strict bhs-run, aggregate, ledger, PR/check, manual review, and blocker "
    "closure refs must be externally authenticated before official movement.",
    "Templates, placeholders, stale commit/range bindings, stale freshness, "
    "local/mock/dev refs, fake acceptance language, invalid digests, and "
    "secret-like metadata fail closed.",
    "Current repo official production/live BHS remains 0 and claimable_100 "
    "remains false until real artifacts and manual review are accepted.",
)


def phase20_production_artifact_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-20 production artifact acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "production_artifact_acceptance_packet_shape_validation",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_production_live_classes": sorted(
            PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "requires_typed_production_artifact_refs": True,
        "requires_artifact_digests": True,
        "requires_signatures_or_reviewer_attestations": True,
        "requires_freshness_refs": True,
        "requires_redaction_refs": True,
        "requires_retention_refs": True,
        "requires_source_tier_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_strict_bhs_run_refs": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_manual_review_refs": True,
        "requires_blocker_inventory_closure_refs": True,
        "requires_command_transcript_refs": True,
        "rejects_templates_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_fake_accepted_approved_score100_claimable_language": True,
        "rejects_local_mock_dev_localhost_refs": True,
        "rejects_missing_requirement_classes": True,
        "rejects_missing_signatures_or_reviewer_attestations": True,
        "rejects_stale_freshness": True,
        "rejects_invalid_digests": True,
        "rejects_stale_commit_range": True,
        "rejects_secret_like_keys": True,
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "production_allowed_source_tiers": sorted(PRODUCTION_ALLOWED_SOURCE_TIERS),
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "helper_claims_production_or_live_evidence": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase20_production_artifact_acceptance_packet_blockers(),
    }


def load_phase20_production_artifact_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-20 acceptance packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_artifact_acceptance_packet_template(payload)


def load_phase20_production_artifact_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-20 artifact acceptance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_production_artifact_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
    )


def validate_phase20_production_artifact_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence PHASE-20 acceptance template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        now=None,
    )


def validate_phase20_production_artifact_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied acceptance packet as local shape evidence only."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=_coerce_now(now),
    )


def phase20_production_artifact_acceptance_packet_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming summary for a PHASE-20 acceptance packet."""

    result = validate_phase20_production_artifact_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
    )
    return {
        "phase": PHASE_ID,
        "status": "shape_ready_for_external_review"
        if result["packet_shape_valid"]
        else "blocked",
        "acceptance_packet_validation": result,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "remaining_blockers_for_bhs_100": (
            phase20_production_artifact_acceptance_packet_blockers()
        ),
    }


def phase20_production_artifact_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local acceptance shape validation."""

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
            supplied_acceptance_refs_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_classes=[],
            missing=[],
            rejected=[
                "PHASE-20 production artifact acceptance packet must be a JSON object"
            ],
            packet={},
            scope=f"phase20_production_artifact_acceptance_packet_{mode}_validation",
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
    production_complete = _validate_production_artifact_acceptance(
        payload.get("production_artifact_acceptance"),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
        missing=missing,
        rejected=rejected,
        validated_classes=validated_classes,
    )
    strict_complete = _validate_strict_bhs_run_refs(
        _mapping(payload.get("strict_bhs_run_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    source_tier_complete = _validate_source_tier_refs(
        _mapping(payload.get("source_tier_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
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
    blocker_complete = _validate_blocker_inventory_closure_refs(
        _mapping(payload.get("blocker_inventory_closure_refs")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    command_complete = _validate_command_transcript_refs(
        _mapping(payload.get("command_transcript_refs")),
        mode=mode,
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

    suffix = (
        "in the PHASE-20 production artifact acceptance template"
        if mode == "template"
        else "in the PHASE-20 production artifact acceptance packet"
    )
    _reject_recursive_overclaims(payload, rejected=rejected, message_suffix=suffix)
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)
    if mode == "packet":
        _reject_placeholders(payload, rejected=rejected)
        _reject_bad_ref_values(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_acceptance_refs_complete = (
        mode == "packet"
        and valid
        and production_complete
        and strict_complete
        and aggregate_complete
        and source_tier_complete
        and pr_complete
        and manual_complete
        and blocker_complete
        and command_complete
    )

    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_acceptance_refs_complete=supplied_acceptance_refs_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=f"phase20_production_artifact_acceptance_packet_{mode}_validation",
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
    expected_status = (
        "template_non_evidence" if mode == "template" else "supplied_shape_only"
    )
    expected_template_only = mode == "template"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append(
            "production artifact acceptance packet template must not be used as evidence"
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
        "template_placeholder" if mode == "template" else "current_head_range_bound"
    )
    if review_subject.get("binding_status") != expected_binding:
        rejected.append(f"review_subject.binding_status must be {expected_binding}")

    if mode == "template":
        for field in (
            "branch",
            "current_commit_sha",
            "reviewed_commit_range",
            "generated_at",
        ):
            if not _is_placeholder(str(review_subject.get(field, ""))):
                rejected.append(f"review_subject.{field} must remain a placeholder")
        return

    reviewed_sha = str(review_subject.get("current_commit_sha", "")).strip()
    reviewed_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    _validate_commit_values(
        "review_subject",
        reviewed_sha=reviewed_sha,
        reviewed_range=reviewed_range,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_timestamp(
        "review_subject.generated_at",
        str(review_subject.get("generated_at", "")),
        now=now,
        max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
        rejected=rejected,
    )


def _validate_production_artifact_acceptance(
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
    if not isinstance(value, Mapping):
        rejected.append("production_artifact_acceptance must be an object")
        return False

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = {str(key) for key in value}
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_artifact_acceptance.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production artifact acceptance class: {evidence_class}")

    complete_count = 0
    for evidence_class in sorted(expected & observed):
        item = value.get(evidence_class)
        if not isinstance(item, Mapping):
            rejected.append(f"production_artifact_acceptance.{evidence_class} must be an object")
            continue
        validated_classes.append(evidence_class)
        if _validate_production_artifact_entry(
            evidence_class,
            PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class],
            item,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            now=now,
            missing=missing,
            rejected=rejected,
        ):
            complete_count += 1
    return complete_count == len(expected)


def _validate_production_artifact_entry(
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
) -> bool:
    prefix = f"production_artifact_acceptance.{evidence_class}"
    for field in REQUIRED_ARTIFACT_ACCEPTANCE_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    if item.get("evidence_class") != evidence_class:
        rejected.append(f"{prefix}.evidence_class must be {evidence_class}")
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

    artifact = _mapping(item.get("artifact"))
    authentication = _mapping(item.get("authentication"))
    freshness = _mapping(item.get("freshness"))
    redaction = _mapping(item.get("redaction"))
    retention = _mapping(item.get("retention"))
    source_tier = _mapping(item.get("source_tier"))
    current_commit = _mapping(item.get("current_commit"))
    command_transcript = _mapping(item.get("command_transcript"))

    for field in REQUIRED_ARTIFACT_FIELDS:
        if _is_blank(artifact.get(field)):
            missing.append(f"{prefix}.artifact.{field}")
    for field in REQUIRED_AUTHENTICATION_FIELDS:
        if _is_blank(authentication.get(field)):
            missing.append(f"{prefix}.authentication.{field}")
    for field in REQUIRED_FRESHNESS_FIELDS:
        if _is_blank(freshness.get(field)):
            missing.append(f"{prefix}.freshness.{field}")
    for field in REQUIRED_REDACTION_FIELDS:
        if field not in redaction or _is_blank(redaction.get(field)):
            missing.append(f"{prefix}.redaction.{field}")
    for field in REQUIRED_RETENTION_FIELDS:
        if _is_blank(retention.get(field)):
            missing.append(f"{prefix}.retention.{field}")
    for field in REQUIRED_SOURCE_TIER_FIELDS:
        if field not in source_tier or _is_blank(source_tier.get(field)):
            missing.append(f"{prefix}.source_tier.{field}")
    for field in REQUIRED_CURRENT_COMMIT_FIELDS:
        if _is_blank(current_commit.get(field)):
            missing.append(f"{prefix}.current_commit.{field}")
    for field in REQUIRED_COMMAND_TRANSCRIPT_FIELDS:
        if _is_blank(command_transcript.get(field)):
            missing.append(f"{prefix}.command_transcript.{field}")

    supplied = True
    supplied &= _validate_ref(prefix, "artifact.artifact_ref", artifact.get("artifact_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "artifact.artifact_sha256", artifact.get("artifact_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "authentication.artifact_signature_ref", authentication.get("artifact_signature_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "authentication.artifact_signature_sha256", authentication.get("artifact_signature_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "authentication.reviewer_attestation_ref", authentication.get("reviewer_attestation_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "authentication.reviewer_attestation_sha256", authentication.get("reviewer_attestation_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "freshness.freshness_ref", freshness.get("freshness_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "freshness.freshness_sha256", freshness.get("freshness_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "redaction.redaction_ref", redaction.get("redaction_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "redaction.redaction_sha256", redaction.get("redaction_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "redaction.secret_scan_ref", redaction.get("secret_scan_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "redaction.secret_scan_sha256", redaction.get("secret_scan_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "retention.retention_ref", retention.get("retention_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "retention.retention_sha256", retention.get("retention_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "retention.retention_policy_ref", retention.get("retention_policy_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "retention.retention_policy_sha256", retention.get("retention_policy_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "retention.legal_hold_ref", retention.get("legal_hold_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "retention.legal_hold_sha256", retention.get("legal_hold_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "source_tier.source_tier_ref", source_tier.get("source_tier_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "source_tier.source_tier_sha256", source_tier.get("source_tier_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "source_tier.source_review_ref", source_tier.get("source_review_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "source_tier.source_review_sha256", source_tier.get("source_review_sha256"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_ref(prefix, "command_transcript.command_ref", command_transcript.get("command_ref"), mode=mode, missing=missing, rejected=rejected)
    supplied &= _validate_digest(prefix, "command_transcript.command_sha256", command_transcript.get("command_sha256"), mode=mode, missing=missing, rejected=rejected)

    if mode == "template":
        _validate_template_artifact_entry(
            prefix,
            artifact=artifact,
            authentication=authentication,
            freshness=freshness,
            redaction=redaction,
            retention=retention,
            source_tier=source_tier,
            current_commit=current_commit,
            command_transcript=command_transcript,
            rejected=rejected,
        )
        return supplied

    if artifact.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{prefix}.artifact.artifact_type must be {PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    if artifact.get("artifact_requirement") != evidence_class:
        rejected.append(f"{prefix}.artifact.artifact_requirement must be {evidence_class}")
    if artifact.get("environment") not in ACCEPTED_ENVIRONMENTS:
        rejected.append(f"{prefix}.artifact.environment must be production or approved_staging")

    if authentication.get("independent") is not True:
        rejected.append(f"{prefix}.authentication.independent must be true")
    if authentication.get("separation") not in ALLOWED_REVIEW_SEPARATIONS:
        rejected.append(
            f"{prefix}.authentication.separation must be one of {sorted(ALLOWED_REVIEW_SEPARATIONS)}"
        )

    max_age = _validate_max_age_hours(f"{prefix}.freshness", freshness, rejected)
    if max_age is not None:
        _validate_timestamp(
            f"{prefix}.authentication.reviewed_at",
            str(authentication.get("reviewed_at", "")),
            now=now,
            max_age_hours=max_age,
            rejected=rejected,
        )
        _validate_timestamp(
            f"{prefix}.freshness.fresh_as_of",
            str(freshness.get("fresh_as_of", "")),
            now=now,
            max_age_hours=max_age,
            rejected=rejected,
        )
    _validate_expires_at(
        f"{prefix}.freshness.expires_at",
        str(freshness.get("expires_at", "")),
        now=now,
        rejected=rejected,
    )

    if redaction.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.redaction.contains_secret_values must be false")
    if redaction.get("scan_passed") is not True:
        rejected.append(f"{prefix}.redaction.scan_passed must be true")

    if source_tier.get("source_tier") not in PRODUCTION_ALLOWED_SOURCE_TIERS:
        rejected.append(
            f"{prefix}.source_tier.source_tier must be one of {sorted(PRODUCTION_ALLOWED_SOURCE_TIERS)}"
        )
    if source_tier.get("production_allowed") is not True:
        rejected.append(f"{prefix}.source_tier.production_allowed must be true")

    _validate_commit_binding(
        f"{prefix}.current_commit",
        current_commit,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return supplied


def _validate_template_artifact_entry(
    prefix: str,
    *,
    artifact: Mapping[str, Any],
    authentication: Mapping[str, Any],
    freshness: Mapping[str, Any],
    redaction: Mapping[str, Any],
    retention: Mapping[str, Any],
    source_tier: Mapping[str, Any],
    current_commit: Mapping[str, Any],
    command_transcript: Mapping[str, Any],
    rejected: list[str],
) -> None:
    placeholder_fields = (
        ("artifact.environment", artifact.get("environment")),
        ("authentication.reviewer_id", authentication.get("reviewer_id")),
        ("authentication.separation", authentication.get("separation")),
        ("authentication.reviewed_at", authentication.get("reviewed_at")),
        ("freshness.fresh_as_of", freshness.get("fresh_as_of")),
        ("freshness.expires_at", freshness.get("expires_at")),
        ("source_tier.source_tier", source_tier.get("source_tier")),
        ("current_commit.reviewed_commit_sha", current_commit.get("reviewed_commit_sha")),
        ("current_commit.reviewed_commit_range", current_commit.get("reviewed_commit_range")),
    )
    for field, value in placeholder_fields:
        if not _is_placeholder(str(value or "")):
            rejected.append(f"{prefix}.{field} must remain a placeholder")
    if authentication.get("independent") is not True:
        rejected.append(f"{prefix}.authentication.independent must be true")
    if redaction.get("contains_secret_values") is not False:
        rejected.append(f"{prefix}.redaction.contains_secret_values must be false")
    if redaction.get("scan_passed") is not False:
        rejected.append(f"{prefix}.redaction.scan_passed must be false in the template")
    if source_tier.get("production_allowed") is not False:
        rejected.append(f"{prefix}.source_tier.production_allowed must be false in the template")
    if not isinstance(freshness.get("max_age_hours"), int):
        rejected.append(f"{prefix}.freshness.max_age_hours must be an integer")


def _validate_strict_bhs_run_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run_refs"
    for field in REQUIRED_STRICT_BHS_RUN_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("manifest_ref", "manifest_sha256"),
            ("command_transcript_ref", "command_transcript_sha256"),
            ("review_ref", "review_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        for field in ("reviewed_commit_sha", "reviewed_commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
        return supplied

    _validate_commit_binding(
        prefix,
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if section.get("claimable_100") is not False:
        rejected.append(f"{prefix}.claimable_100 must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")
    if not isinstance(section.get("exit_code"), int) or isinstance(section.get("exit_code"), bool):
        rejected.append(f"{prefix}.exit_code must be an integer")
    if not isinstance(section.get("blockers"), list) or not _string_list(section.get("blockers")):
        rejected.append(f"{prefix}.blockers must be a non-empty list while claimable_100 is false")
    return supplied


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("aggregate_breakdown_ref", "aggregate_breakdown_sha256"),
            ("bhs_ledger_ref", "bhs_ledger_sha256"),
            ("ledger_delta_ref", "ledger_delta_sha256"),
            ("ledger_review_ref", "ledger_review_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_section_commit_or_template(
        prefix,
        section,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return supplied


def _validate_source_tier_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "source_tier_refs"
    for field in REQUIRED_SOURCE_TIER_REFS_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("rule_ref", "rule_sha256"),
            ("research_source_ledger_ref", "research_source_ledger_sha256"),
            ("source_tier_check_ref", "source_tier_check_sha256"),
            ("review_ref", "review_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    observed = set(_string_list(section.get("production_allowed_tiers")))
    if observed != PRODUCTION_ALLOWED_SOURCE_TIERS:
        rejected.append(
            f"{prefix}.production_allowed_tiers must be {sorted(PRODUCTION_ALLOWED_SOURCE_TIERS)}"
        )
    _validate_section_commit_or_template(
        prefix,
        section,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return supplied


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("pr_body_ref", "pr_body_sha256"),
            ("hosted_ci_ref", "hosted_ci_sha256"),
            ("check_run_summary_ref", "check_run_summary_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if not _validate_ref(prefix, "pr_ref", section.get("pr_ref"), mode=mode, missing=missing, rejected=rejected):
        supplied = False

    checks = section.get("checks")
    if not isinstance(checks, list) or not checks:
        rejected.append(f"{prefix}.checks must be a non-empty list")
        supplied = False
    else:
        for index, check in enumerate(checks):
            check_prefix = f"{prefix}.checks[{index}]"
            if not isinstance(check, Mapping):
                rejected.append(f"{check_prefix} must be an object")
                supplied = False
                continue
            for field in REQUIRED_CHECK_FIELDS:
                if _is_blank(check.get(field)):
                    missing.append(f"{check_prefix}.{field}")
            _validate_status(check_prefix, check.get("status"), mode=mode, rejected=rejected)
            if not _validate_ref(check_prefix, "check_ref", check.get("check_ref"), mode=mode, missing=missing, rejected=rejected):
                supplied = False
            if not _validate_digest(check_prefix, "check_sha256", check.get("check_sha256"), mode=mode, missing=missing, rejected=rejected):
                supplied = False
            if not isinstance(check.get("exit_code"), int) or isinstance(check.get("exit_code"), bool):
                rejected.append(f"{check_prefix}.exit_code must be an integer")

    if mode == "template":
        for field in ("head_sha", "commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
    else:
        head_sha = str(section.get("head_sha", "")).strip()
        commit_range = str(section.get("commit_range", "")).strip()
        _validate_commit_values(
            prefix,
            reviewed_sha=head_sha,
            reviewed_range=commit_range,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    return supplied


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
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("review_ref", "review_sha256"),
            ("score_artifact_ref", "score_artifact_sha256"),
            ("reviewer_independence_ref", "reviewer_independence_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        if not _is_placeholder(str(section.get("reviewer_id", ""))):
            rejected.append(f"{prefix}.reviewer_id must remain a placeholder")
    elif _is_placeholder(str(section.get("reviewer_id", ""))):
        rejected.append(f"{prefix}.reviewer_id must not be a placeholder")
    _validate_section_commit_or_template(
        prefix,
        section,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return supplied


def _validate_blocker_inventory_closure_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "blocker_inventory_closure_refs"
    for field in REQUIRED_BLOCKER_CLOSURE_FIELDS:
        if field not in section or _is_blank(section.get(field)):
            if field == "open_blockers" and isinstance(section.get(field), list):
                continue
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    supplied = _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("blocker_inventory_ref", "blocker_inventory_sha256"),
            ("blocker_closure_ref", "blocker_closure_sha256"),
            ("closure_review_ref", "closure_review_sha256"),
            ("unresolved_blockers_ref", "unresolved_blockers_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    open_blockers = section.get("open_blockers")
    if not isinstance(open_blockers, list):
        rejected.append(f"{prefix}.open_blockers must be a list")
    elif mode == "template" and not _string_list(open_blockers):
        rejected.append(f"{prefix}.open_blockers must keep template blockers explicit")
    elif mode == "packet" and open_blockers:
        rejected.append(f"{prefix}.open_blockers must be empty")
    _validate_section_commit_or_template(
        prefix,
        section,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return supplied


def _validate_command_transcript_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "command_transcript_refs"
    for field in REQUIRED_COMMAND_TRANSCRIPT_REFS_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    return _validate_ref_digest_pairs(
        prefix,
        section,
        (
            ("strict_bhs_run_transcript_ref", "strict_bhs_run_transcript_sha256"),
            (
                "production_artifact_validation_bundle_ref",
                "production_artifact_validation_bundle_sha256",
            ),
            ("aggregate_recompute_transcript_ref", "aggregate_recompute_transcript_sha256"),
            ("pr_check_transcript_ref", "pr_check_transcript_sha256"),
            ("manual_review_transcript_ref", "manual_review_transcript_sha256"),
            ("blocker_closure_transcript_ref", "blocker_closure_transcript_sha256"),
        ),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )


def _validate_ref_digest_pairs(
    prefix: str,
    section: Mapping[str, Any],
    pairs: tuple[tuple[str, str], ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    supplied = True
    for ref_field, digest_field in pairs:
        if not _validate_ref(prefix, ref_field, section.get(ref_field), mode=mode, missing=missing, rejected=rejected):
            supplied = False
        if not _validate_digest(prefix, digest_field, section.get(digest_field), mode=mode, missing=missing, rejected=rejected):
            supplied = False
    return supplied


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_all_production_live_classes",
        "require_typed_production_artifact_refs",
        "require_artifact_digests",
        "require_signatures_or_reviewer_attestations",
        "require_freshness_refs",
        "require_redaction_refs",
        "require_retention_refs",
        "require_source_tier_refs",
        "require_current_commit_range_refs",
        "require_strict_bhs_run_refs",
        "require_aggregate_ledger_refs",
        "require_pr_check_refs",
        "require_manual_review_refs",
        "require_blocker_inventory_closure_refs",
        "require_command_transcript_refs",
        "reject_templates_as_evidence",
        "reject_placeholders_tbd",
        "reject_fake_accepted_approved_score100_claimable_language",
        "reject_local_mock_dev_localhost_refs",
        "reject_secret_like_keys",
        "keep_official_bhs_score_zero_until_external_acceptance",
        "no_credentials_or_secret_values",
    )
    for field in required_true:
        if field not in rules:
            missing.append(f"acceptance_rules.{field}")
        elif rules.get(field) is not True:
            rejected.append(f"acceptance_rules.{field} must be true")
    if rules.get("accepted_environments") != ["production", "approved_staging"]:
        rejected.append(
            "acceptance_rules.accepted_environments must be ['production', 'approved_staging']"
        )


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_fields = (
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
        "helper_claims_manual_review",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
        "requires_real_typed_production_artifacts",
        "requires_external_manual_review",
        "template_is_not_evidence",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
        "helper_claims_manual_review",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    for field in (
        "requires_real_typed_production_artifacts",
        "requires_external_manual_review",
        "template_is_not_evidence",
    ):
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
    status = str(value or "").strip()
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_STATUSES
    if status and status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(
            f"{prefix}.status must not claim acceptance, approval, score100, or claimability"
        )


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    path = f"{prefix}.{field}"
    ref = str(value or "").strip()
    if not ref:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must remain a placeholder in the template")
            return False
        return True
    if _is_placeholder(ref):
        rejected.append(f"{path} must reference a real production artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_or_mock_ref(ref):
        rejected.append(f"{path} must not reference local/mock/dev/localhost evidence")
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
    path = f"{prefix}.{field}"
    digest = str(value or "").strip()
    if not digest:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must remain a placeholder in the template")
            return False
        return True
    if not _is_sha256_ref(digest):
        rejected.append(f"{path} must be SHA-256")
        return False
    return True


def _validate_section_commit_or_template(
    prefix: str,
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode == "template":
        for field in ("reviewed_commit_sha", "reviewed_commit_range"):
            if not _is_placeholder(str(section.get(field, ""))):
                rejected.append(f"{prefix}.{field} must remain a placeholder")
        return
    _validate_commit_binding(
        prefix,
        section,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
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
    _validate_commit_values(
        prefix,
        reviewed_sha=reviewed_sha,
        reviewed_range=reviewed_range,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_commit_values(
    prefix: str,
    *,
    reviewed_sha: str,
    reviewed_range: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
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


def _validate_max_age_hours(
    prefix: str,
    freshness: Mapping[str, Any],
    rejected: list[str],
) -> int | None:
    value = freshness.get("max_age_hours")
    if isinstance(value, bool) or not isinstance(value, int):
        rejected.append(f"{prefix}.max_age_hours must be an integer")
        return None
    if value <= 0 or value > MAX_ALLOWED_FRESHNESS_HOURS:
        rejected.append(
            f"{prefix}.max_age_hours must be between 1 and {MAX_ALLOWED_FRESHNESS_HOURS}"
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
            normalized = key_text.casefold().replace("-", "_")
            if normalized in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true {message_suffix}")
            if normalized in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100 {message_suffix}")
            if normalized in {"evidence_status", "review_status", "status"} and str(
                nested
            ).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(
                    f"{nested_path} must not claim acceptance, approval, score100, "
                    f"or claimability {message_suffix}"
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


def _reject_fake_claim_language(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if _should_scan_fake_claim_language(key_text) and isinstance(nested, str):
                if FAKE_CLAIM_LANGUAGE_PATTERN.search(nested):
                    rejected.append(
                        f"{nested_path} must not contain fake accepted, approved, "
                        "score100, BHS 100, or claimable language"
                    )
            _reject_fake_claim_language(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_fake_claim_language(
                nested,
                rejected=rejected,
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
            normalized = re.sub(r"[^a-z0-9]", "_", key_text.casefold())
            if (
                normalized not in ALLOWED_SECRET_GUARD_KEYS
                and any(token == normalized or token in normalized for token in FORBIDDEN_SECRET_FIELD_TOKENS)
            ):
                rejected.append(f"{nested_path} must not appear in acceptance packet metadata")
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
        lowered = value.casefold()
        if any(marker in lowered for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _reject_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder or TBD")


def _reject_bad_ref_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            _reject_bad_ref_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_bad_ref_values(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _path_is_ref_like(path) and _is_local_or_mock_ref(value):
        rejected.append(f"{path} must not reference local/mock/dev/localhost evidence")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_acceptance_refs_complete: bool,
    reviewed_commit_sha: str,
    reviewed_commit_range: str,
    validated_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run_refs"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    manual = _mapping(packet.get("manual_review_refs"))
    blockers = [*missing, *rejected]
    return {
        "phase": PHASE_ID,
        "scope": scope,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "packet_shape_valid": packet_shape_valid,
        "supplied_acceptance_refs_complete": supplied_acceptance_refs_complete,
        "reviewed_commit_sha": reviewed_commit_sha,
        "reviewed_commit_range": reviewed_commit_range,
        "strict_bhs_run_manifest_ref": str(strict.get("manifest_ref", "")),
        "aggregate_breakdown_ref": str(aggregate.get("aggregate_breakdown_ref", "")),
        "bhs_ledger_ref": str(aggregate.get("bhs_ledger_ref", "")),
        "manual_review_score_artifact_ref": str(manual.get("score_artifact_ref", "")),
        "validated_production_live_classes": validated_classes,
        "missing": missing,
        "rejected": rejected,
        "blockers": blockers,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_manual_review": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase20_production_artifact_acceptance_packet_blockers()
        ),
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


def _is_local_or_mock_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    localhost_prefixes = (
        "http://127.0.0.1",
        "https://127.0.0.1",
        "http://[::1]",
        "https://[::1]",
        "http://localhost",
        "https://localhost",
    )
    if lowered.startswith(localhost_prefixes):
        return True
    if lowered.startswith(("file://", "./", "../", "~/", "c:/", "d:/")):
        return True
    if lowered.startswith(("out/", "tmp/", "tests/", "docs/evidence-templates/")):
        return True
    if lowered.startswith(("local://", "mock://", "dev://")):
        return True
    segments = [segment for segment in lowered.split("/") if segment]
    return any(
        segment in {
            ".local-stack",
            "dev",
            "development",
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
        for segment in segments
    )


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


def _path_is_ref_like(path: str) -> bool:
    lowered = path.casefold()
    return any(
        token in lowered
        for token in (
            "artifact",
            "evidence",
            "manifest",
            "output",
            "path",
            "ref",
            "transcript",
            "uri",
            "url",
        )
    )


def _should_scan_fake_claim_language(key: str) -> bool:
    lowered = key.casefold()
    return lowered in {
        "acceptance_statement",
        "claim_language",
        "closure_statement",
        "decision_rationale",
        "decision_statement",
        "notes",
        "operator_statement",
        "review_statement",
        "statement",
        "summary",
    }


def _boolean_claim_keys() -> set[str]:
    return {
        "accepted",
        "approved",
        "bhs100",
        "bhs_100",
        "bhs_100_claimed",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "final_claimable",
        "helper_claims_manual_review",
        "helper_claims_official_bhs_movement",
        "helper_claims_production_or_live_evidence",
        "manual_review_claimed",
        "official_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "score100",
        "score_100",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "production_live_score",
        "score100",
        "score_100",
    }
