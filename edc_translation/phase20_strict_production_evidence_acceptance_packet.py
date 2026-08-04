"""PHASE-20 strict production evidence acceptance packet validation.

This module validates a local packet shape for PHASE-20 production evidence.
It is deliberately fail-closed: it requires complete refs for every
production evidence class, but it never dereferences artifacts, authenticates
signatures or reviewers, updates ledgers, or claims official BHS movement.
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
TEMPLATE_ARTIFACT_TYPE = "phase20_strict_production_evidence_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase20_strict_production_evidence_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase20.strict_production_evidence_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase20.strict_production_evidence_acceptance_packet.v1"
PRODUCTION_EVIDENCE_ARTIFACT_TYPE = "edc_translation_production_evidence"

ACCEPTED_ENVIRONMENTS = {"approved_staging", "production"}
ALLOWED_REVIEW_SEPARATIONS = {"different-model", "different-platform", "human"}
ALLOWED_SIGNATURE_STATUSES = {
    "externally_signed_shape_only",
    "pending_external_signature_validation",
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
    "required_production_evidence_classes",
    "strict_bhs_validation",
    "production_evidence_acceptance",
    "aggregate_ledger_linkage",
    "pr_check_refs",
    "manual_review_score_artifact",
    "external_artifact_review_acceptance",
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
REQUIRED_STRICT_BHS_FIELDS = (
    "status",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "review_ref",
    "review_sha256",
    "exit_code",
    "official_bhs_score",
    "claimable_100",
    "blockers_present",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_EVIDENCE_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_kind",
    "required_controls",
    "status",
    "typed_artifact",
    "digest_refs",
    "signatures",
    "reviewer_attestation",
    "freshness_record",
    "redaction_record",
    "retention_record",
    "current_commit",
)
REQUIRED_TYPED_ARTIFACT_FIELDS = (
    "artifact_ref",
    "artifact_type",
    "artifact_requirement",
    "environment",
)
REQUIRED_DIGEST_REF_FIELDS = (
    "artifact_sha256",
    "transcript_ref",
    "transcript_sha256",
    "review_ref",
    "review_sha256",
)
REQUIRED_SIGNATURE_FIELDS = (
    "artifact_signature_ref",
    "artifact_signature_sha256",
    "signer_attestation_ref",
    "signer_attestation_sha256",
    "signature_status",
)
REQUIRED_REVIEWER_ATTESTATION_FIELDS = (
    "reviewer_id",
    "independent",
    "separation",
    "reviewed_at",
    "attestation_ref",
    "attestation_sha256",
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
    "legal_hold_required",
    "retained_artifact_ref",
)
REQUIRED_COMMIT_FIELDS = (
    "reviewed_commit_sha",
    "reviewed_commit_range",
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
    "strict_bhs_manifest_ref",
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
    "score_artifact_ref",
    "score_artifact_sha256",
    "review_packet_ref",
    "review_packet_sha256",
    "reviewer_id",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "official_bhs_score",
    "claimable_100",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_EXTERNAL_REVIEW_ACCEPTANCE_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "candidate_implementer_id",
    "acceptance_decision_ref",
    "acceptance_decision_sha256",
    "decision_rationale_ref",
    "decision_rationale_sha256",
    "decision_timestamp",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
    "strict_packet_ref",
    "strict_packet_sha256",
    "artifact_bundle_ref",
    "artifact_bundle_sha256",
    "digest_manifest_ref",
    "digest_manifest_sha256",
    "redaction_scan_ref",
    "redaction_scan_sha256",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "unresolved_blockers_ref",
    "unresolved_blockers_sha256",
    "open_blockers",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)

TEMPLATE_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
PACKET_STATUSES = {
    "external_review_pending",
    "external_review_refs_supplied",
    "pending_external_acceptance",
    "real_ref_supplied",
    "review_decision_refs_supplied",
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
    "secret_scan_ref",
    "secret_scan_sha256",
}
BLOCKED_REVIEWER_IDENTITIES = {
    "candidate",
    "codex-worker-phase20",
    "implementer",
    "same-agent",
    "self",
    "self-review",
}
BLOCKED_REVIEWER_SEPARATIONS = {
    "candidate",
    "implementer",
    "same-agent",
    "same-session",
    "self",
    "self-review",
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
    "PHASE-20 strict production evidence acceptance packet is local shape "
    "validation only.",
    "Every production evidence class must be backed by real typed production "
    "artifacts.",
    "Artifact, transcript, review, signature, reviewer attestation, freshness, "
    "redaction, retention, aggregate, ledger, PR/check, and manual score refs "
    "must be externally authenticated.",
    "Independent external artifact-review acceptance must bind reviewer "
    "identity, authority, separation, decision refs, digest coverage, redaction "
    "scan, blocker inventory, and the exact reviewed commit/range.",
    "The strict bhs-run result must remain tied to the exact current commit "
    "and reviewed range and must not claim BHS 100 from this helper.",
    "Templates, placeholders, local/mock/dev refs, stale commit bindings, weak "
    "digests, invalid signatures, stale freshness, missing retention/legal "
    "hold, and score-100 overclaims remain rejected.",
    "Current repo official production/live BHS remains 0 until real evidence "
    "and independent manual review are accepted.",
)


def phase20_strict_production_evidence_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-20 strict production evidence packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "strict_production_evidence_acceptance_shape_validation",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_production_evidence_classes": sorted(
            PRODUCTION_EVIDENCE_REQUIREMENTS
        ),
        "required_env_vars": [
            spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
        ],
        "required_evidence_fields": list(REQUIRED_EVIDENCE_FIELDS),
        "required_nested_fields": {
            "typed_artifact": list(REQUIRED_TYPED_ARTIFACT_FIELDS),
            "digest_refs": list(REQUIRED_DIGEST_REF_FIELDS),
            "signatures": list(REQUIRED_SIGNATURE_FIELDS),
            "reviewer_attestation": list(REQUIRED_REVIEWER_ATTESTATION_FIELDS),
            "freshness_record": list(REQUIRED_FRESHNESS_FIELDS),
            "redaction_record": list(REQUIRED_REDACTION_FIELDS),
            "retention_record": list(REQUIRED_RETENTION_FIELDS),
            "current_commit": list(REQUIRED_COMMIT_FIELDS),
        },
        "required_strict_bhs_fields": list(REQUIRED_STRICT_BHS_FIELDS),
        "required_aggregate_ledger_fields": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
        "required_pr_check_fields": list(REQUIRED_PR_CHECK_FIELDS),
        "required_manual_review_score_artifact_fields": list(
            REQUIRED_MANUAL_REVIEW_FIELDS
        ),
        "required_external_artifact_review_acceptance_fields": list(
            REQUIRED_EXTERNAL_REVIEW_ACCEPTANCE_FIELDS
        ),
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "template_must_be_non_evidence": True,
        "requires_typed_production_artifacts": True,
        "requires_artifact_transcript_review_digests": True,
        "requires_signatures_and_reviewer_attestations": True,
        "requires_freshness_redaction_retention_records": True,
        "requires_strict_bhs_validation": True,
        "requires_aggregate_ledger_linkage": True,
        "requires_pr_check_refs": True,
        "requires_current_commit_range_refs": True,
        "requires_manual_reviewed_score_artifact": True,
        "requires_external_artifact_review_acceptance": True,
        "requires_independent_reviewer_identity_authority_separation": True,
        "requires_review_decision_digest_refs": True,
        "requires_digest_coverage_redaction_and_blocker_inventory_refs": True,
        "rejects_placeholder_local_mock_proofs": True,
        "rejects_score_100_overclaims": True,
        "rejects_same_agent_or_self_review": True,
        "rejects_external_acceptance_open_blockers": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def load_phase20_strict_production_evidence_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in non-evidence packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_strict_production_evidence_acceptance_packet_template(
        payload
    )


def load_phase20_strict_production_evidence_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-20 strict evidence packet shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase20_strict_production_evidence_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
    )


def validate_phase20_strict_production_evidence_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the local template without treating it as evidence."""

    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_strict_evidence_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_classes=[],
            missing=[],
            rejected=["strict production evidence template must be a JSON object"],
            packet={},
            scope="strict_production_evidence_template_validation",
        )

    _validate_top_level(payload, template=True, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    _validate_review_subject(
        _mapping(payload.get("review_subject")),
        template=True,
        current_commit_sha=None,
        current_commit_range=None,
        missing=missing,
        rejected=rejected,
    )
    validated_classes = _validate_required_class_roster(
        payload.get("required_production_evidence_classes"),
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
    _reject_recursive_overclaims(
        payload,
        rejected=rejected,
        message_suffix="in strict production evidence template",
    )
    _reject_secret_like_fields_and_values(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=valid,
        packet_shape_valid=False,
        supplied_strict_evidence_complete=False,
        reviewed_commit_sha="",
        reviewed_commit_range="",
        validated_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope="strict_production_evidence_template_validation",
    )


def validate_phase20_strict_production_evidence_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied packet shape without claiming production BHS."""

    missing: list[str] = []
    rejected: list[str] = []
    validation_time = _coerce_now(now)

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_strict_evidence_complete=False,
            reviewed_commit_sha="",
            reviewed_commit_range="",
            validated_classes=[],
            missing=[],
            rejected=["strict production evidence packet must be a JSON object"],
            packet={},
            scope="strict_production_evidence_packet_validation",
        )

    _validate_top_level(payload, template=False, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), rejected=rejected)
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        template=False,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_required_class_roster(
        payload.get("required_production_evidence_classes"),
        missing=missing,
        rejected=rejected,
    )
    validated_classes = _validate_production_evidence_acceptance(
        payload.get("production_evidence_acceptance"),
        now=validation_time,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_strict_bhs_validation(
        _mapping(payload.get("strict_bhs_validation")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_aggregate_ledger_linkage(
        _mapping(payload.get("aggregate_ledger_linkage")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_manual_review_score_artifact(
        _mapping(payload.get("manual_review_score_artifact")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_external_artifact_review_acceptance(
        _mapping(payload.get("external_artifact_review_acceptance")),
        now=validation_time,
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
    _reject_recursive_overclaims(
        payload,
        rejected=rejected,
        message_suffix="in strict production evidence packet",
    )
    _reject_fake_claim_language(payload, rejected=rejected)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)
    _reject_placeholders(payload, rejected=rejected)
    _reject_bad_ref_values(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_complete = valid and set(validated_classes) == set(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    return _result(
        template_shape_valid=False,
        packet_shape_valid=valid,
        supplied_strict_evidence_complete=supplied_complete,
        reviewed_commit_sha=str(review_subject.get("current_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope="strict_production_evidence_packet_validation",
    )


def phase20_strict_production_evidence_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain before PHASE-20 can claim BHS 100."""

    return list(BHS_100_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    template: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)
            continue
        if template and field == "production_evidence_acceptance":
            continue
        if _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact_type = (
        TEMPLATE_ARTIFACT_TYPE if template else PACKET_ARTIFACT_TYPE
    )
    expected_schema = TEMPLATE_SCHEMA_VERSION if template else PACKET_SCHEMA_VERSION
    expected_template_only = template
    expected_status = "template_non_evidence" if template else "supplied_shape_only"
    if payload.get("artifact_type") != expected_artifact_type:
        rejected.append(f"artifact_type must be {expected_artifact_type}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")
    if not template and payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "strict production evidence template must not be used as evidence"
        )


def _validate_bhk(kit: Mapping[str, Any], *, rejected: list[str]) -> None:
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    subject: Mapping[str, Any],
    *,
    template: bool,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(subject.get(field)):
            missing.append(f"review_subject.{field}")
    if template:
        if subject.get("binding_status") != "template_placeholder":
            rejected.append(
                "review_subject.binding_status must be template_placeholder"
            )
        return

    if subject.get("binding_status") not in {
        "current_head_range_bound",
        "current_revision_recorded",
    }:
        rejected.append(
            "review_subject.binding_status must bind the current HEAD and range"
        )
    _validate_commit_values(
        "review_subject",
        subject.get("current_commit_sha"),
        subject.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_required_class_roster(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    if not isinstance(value, list):
        missing.append("required_production_evidence_classes")
        return []
    observed = {item for item in value if isinstance(item, str) and item.strip()}
    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    for evidence_class in sorted(expected - observed):
        missing.append(f"required_production_evidence_classes.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")
    return sorted(expected & observed)


def _validate_production_evidence_acceptance(
    value: Any,
    *,
    now: datetime,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    if not isinstance(value, list):
        rejected.append("production_evidence_acceptance must be a list")
        return []

    by_class: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(
                f"production_evidence_acceptance[{index}] must be an object"
            )
            continue
        evidence_class = str(item.get("evidence_class", "")).strip()
        if not evidence_class:
            missing.append(f"production_evidence_acceptance[{index}].evidence_class")
            continue
        if evidence_class in by_class:
            rejected.append(f"duplicate production evidence class: {evidence_class}")
        by_class[evidence_class] = item

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    observed = set(by_class)
    for evidence_class in sorted(expected - observed):
        missing.append(f"production_evidence_acceptance.{evidence_class}")
    for evidence_class in sorted(observed - expected):
        rejected.append(f"unknown production evidence class: {evidence_class}")

    validated: list[str] = []
    for evidence_class in sorted(expected & observed):
        item = by_class[evidence_class]
        validated.append(evidence_class)
        _validate_evidence_entry(
            evidence_class,
            item,
            now=now,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )
    return validated


def _validate_evidence_entry(
    evidence_class: str,
    item: Mapping[str, Any],
    *,
    now: datetime,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    path = f"production_evidence_acceptance.{evidence_class}"
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS[evidence_class]
    for field in REQUIRED_EVIDENCE_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{path}.{field}")

    if item.get("env_var") != spec["env"]:
        rejected.append(f"{path}.env_var must be {spec['env']}")
    if item.get("artifact_kind") != spec["kind"]:
        rejected.append(f"{path}.artifact_kind must be {spec['kind']}")
    if set(_string_list(item.get("required_controls"))) != set(spec["controls"]):
        rejected.append(f"{path}.required_controls must match BHS requirement controls")
    _validate_status(
        f"{path}.status",
        item.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )

    typed = _mapping(item.get("typed_artifact"))
    digest_refs = _mapping(item.get("digest_refs"))
    signatures = _mapping(item.get("signatures"))
    reviewer = _mapping(item.get("reviewer_attestation"))
    freshness = _mapping(item.get("freshness_record"))
    redaction = _mapping(item.get("redaction_record"))
    retention = _mapping(item.get("retention_record"))
    commit = _mapping(item.get("current_commit"))

    _require_fields(
        path, "typed_artifact", typed, REQUIRED_TYPED_ARTIFACT_FIELDS, missing
    )
    _require_fields(
        path, "digest_refs", digest_refs, REQUIRED_DIGEST_REF_FIELDS, missing
    )
    _require_fields(path, "signatures", signatures, REQUIRED_SIGNATURE_FIELDS, missing)
    _require_fields(
        path,
        "reviewer_attestation",
        reviewer,
        REQUIRED_REVIEWER_ATTESTATION_FIELDS,
        missing,
    )
    _require_fields(
        path,
        "freshness_record",
        freshness,
        REQUIRED_FRESHNESS_FIELDS,
        missing,
    )
    _require_fields(
        path, "redaction_record", redaction, REQUIRED_REDACTION_FIELDS, missing
    )
    _require_fields(
        path, "retention_record", retention, REQUIRED_RETENTION_FIELDS, missing
    )
    _require_fields(path, "current_commit", commit, REQUIRED_COMMIT_FIELDS, missing)

    if typed.get("artifact_type") != PRODUCTION_EVIDENCE_ARTIFACT_TYPE:
        rejected.append(
            f"{path}.typed_artifact.artifact_type must be "
            f"{PRODUCTION_EVIDENCE_ARTIFACT_TYPE}"
        )
    if typed.get("artifact_requirement") != evidence_class:
        rejected.append(
            f"{path}.typed_artifact.artifact_requirement must be {evidence_class}"
        )
    if typed.get("environment") not in ACCEPTED_ENVIRONMENTS:
        rejected.append(
            f"{path}.typed_artifact.environment must be production or approved_staging"
        )

    _validate_ref(
        f"{path}.typed_artifact.artifact_ref", typed.get("artifact_ref"), rejected
    )
    _validate_digest(
        f"{path}.digest_refs.artifact_sha256",
        digest_refs.get("artifact_sha256"),
        rejected,
    )
    _validate_ref(
        f"{path}.digest_refs.transcript_ref",
        digest_refs.get("transcript_ref"),
        rejected,
    )
    _validate_digest(
        f"{path}.digest_refs.transcript_sha256",
        digest_refs.get("transcript_sha256"),
        rejected,
    )
    _validate_ref(
        f"{path}.digest_refs.review_ref", digest_refs.get("review_ref"), rejected
    )
    _validate_digest(
        f"{path}.digest_refs.review_sha256",
        digest_refs.get("review_sha256"),
        rejected,
    )

    _validate_signature_block(path, signatures, rejected=rejected)
    _validate_reviewer_attestation(
        path,
        reviewer,
        now=now,
        rejected=rejected,
    )
    _validate_freshness(path, freshness, now=now, rejected=rejected)
    _validate_redaction(path, redaction, rejected=rejected)
    _validate_retention(path, retention, rejected=rejected)
    _validate_commit_values(
        f"{path}.current_commit",
        commit.get("reviewed_commit_sha"),
        commit.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_signature_block(
    path: str,
    signatures: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    _validate_ref(
        f"{path}.signatures.artifact_signature_ref",
        signatures.get("artifact_signature_ref"),
        rejected,
    )
    _validate_digest(
        f"{path}.signatures.artifact_signature_sha256",
        signatures.get("artifact_signature_sha256"),
        rejected,
    )
    _validate_ref(
        f"{path}.signatures.signer_attestation_ref",
        signatures.get("signer_attestation_ref"),
        rejected,
    )
    _validate_digest(
        f"{path}.signatures.signer_attestation_sha256",
        signatures.get("signer_attestation_sha256"),
        rejected,
    )
    if signatures.get("signature_status") not in ALLOWED_SIGNATURE_STATUSES:
        rejected.append(f"{path}.signatures.signature_status is not an allowed value")


def _validate_reviewer_attestation(
    path: str,
    reviewer: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if reviewer.get("independent") is not True:
        rejected.append(f"{path}.reviewer_attestation.independent must be true")
    if reviewer.get("separation") not in ALLOWED_REVIEW_SEPARATIONS:
        rejected.append(
            f"{path}.reviewer_attestation.separation must show independent separation"
        )
    _validate_timestamp(
        f"{path}.reviewer_attestation.reviewed_at",
        reviewer.get("reviewed_at"),
        now=now,
        max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
        rejected=rejected,
    )
    _validate_ref(
        f"{path}.reviewer_attestation.attestation_ref",
        reviewer.get("attestation_ref"),
        rejected,
    )
    _validate_digest(
        f"{path}.reviewer_attestation.attestation_sha256",
        reviewer.get("attestation_sha256"),
        rejected,
    )


def _validate_freshness(
    path: str,
    freshness: Mapping[str, Any],
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    max_age = _validate_max_age_hours(
        f"{path}.freshness_record.max_age_hours",
        freshness.get("max_age_hours"),
        rejected=rejected,
    )
    _validate_ref(
        f"{path}.freshness_record.freshness_ref",
        freshness.get("freshness_ref"),
        rejected,
    )
    _validate_digest(
        f"{path}.freshness_record.freshness_sha256",
        freshness.get("freshness_sha256"),
        rejected,
    )
    _validate_timestamp(
        f"{path}.freshness_record.fresh_as_of",
        freshness.get("fresh_as_of"),
        now=now,
        max_age_hours=max_age,
        rejected=rejected,
    )
    _validate_expires_at(
        f"{path}.freshness_record.expires_at",
        freshness.get("expires_at"),
        now=now,
        rejected=rejected,
    )


def _validate_redaction(
    path: str,
    redaction: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("redaction_ref", "secret_scan_ref"):
        _validate_ref(
            f"{path}.redaction_record.{field}",
            redaction.get(field),
            rejected,
        )
    for field in ("redaction_sha256", "secret_scan_sha256"):
        _validate_digest(
            f"{path}.redaction_record.{field}",
            redaction.get(field),
            rejected,
        )
    if redaction.get("contains_secret_values") is not False:
        rejected.append(f"{path}.redaction_record.contains_secret_values must be false")
    if redaction.get("scan_passed") is not True:
        rejected.append(f"{path}.redaction_record.scan_passed must be true")


def _validate_retention(
    path: str,
    retention: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in (
        "retention_ref",
        "retention_policy_ref",
        "legal_hold_ref",
        "retained_artifact_ref",
    ):
        _validate_ref(
            f"{path}.retention_record.{field}",
            retention.get(field),
            rejected,
        )
    for field in (
        "retention_sha256",
        "retention_policy_sha256",
        "legal_hold_sha256",
    ):
        _validate_digest(
            f"{path}.retention_record.{field}",
            retention.get(field),
            rejected,
        )
    if retention.get("legal_hold_required") is not True:
        rejected.append(f"{path}.retention_record.legal_hold_required must be true")


def _validate_strict_bhs_validation(
    strict: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_root_fields(
        "strict_bhs_validation", strict, REQUIRED_STRICT_BHS_FIELDS, missing
    )
    _validate_status(
        "strict_bhs_validation.status",
        strict.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )
    for field in ("manifest_ref", "result_ref", "command_transcript_ref", "review_ref"):
        _validate_ref(f"strict_bhs_validation.{field}", strict.get(field), rejected)
    for field in (
        "manifest_sha256",
        "result_sha256",
        "command_transcript_sha256",
        "review_sha256",
    ):
        _validate_digest(f"strict_bhs_validation.{field}", strict.get(field), rejected)
    if strict.get("exit_code") != 1:
        rejected.append(
            "strict_bhs_validation.exit_code must be 1 while blockers remain"
        )
    if strict.get("official_bhs_score") not in (None, 0):
        rejected.append("strict_bhs_validation.official_bhs_score must be null or 0")
    if strict.get("claimable_100") is not False:
        rejected.append("strict_bhs_validation.claimable_100 must be false")
    if strict.get("blockers_present") is not True:
        rejected.append("strict_bhs_validation.blockers_present must be true")
    _validate_commit_values(
        "strict_bhs_validation",
        strict.get("reviewed_commit_sha"),
        strict.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_aggregate_ledger_linkage(
    aggregate: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_root_fields(
        "aggregate_ledger_linkage",
        aggregate,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        missing,
    )
    _validate_status(
        "aggregate_ledger_linkage.status",
        aggregate.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )
    for field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
        "ledger_review_ref",
        "strict_bhs_manifest_ref",
    ):
        _validate_ref(
            f"aggregate_ledger_linkage.{field}", aggregate.get(field), rejected
        )
    for field in (
        "aggregate_breakdown_sha256",
        "bhs_ledger_sha256",
        "ledger_delta_sha256",
        "ledger_review_sha256",
    ):
        _validate_digest(
            f"aggregate_ledger_linkage.{field}",
            aggregate.get(field),
            rejected,
        )
    _validate_commit_values(
        "aggregate_ledger_linkage",
        aggregate.get("reviewed_commit_sha"),
        aggregate.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_pr_check_refs(
    pr_checks: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_root_fields("pr_check_refs", pr_checks, REQUIRED_PR_CHECK_FIELDS, missing)
    _validate_status(
        "pr_check_refs.status",
        pr_checks.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )
    if pr_checks.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha does not match current HEAD")
    if pr_checks.get("commit_range") != current_commit_range:
        rejected.append("pr_check_refs.commit_range does not match current range")
    for field in ("pr_ref", "pr_body_ref", "hosted_ci_ref", "check_run_summary_ref"):
        _validate_ref(f"pr_check_refs.{field}", pr_checks.get(field), rejected)
    for field in ("pr_body_sha256", "hosted_ci_sha256", "check_run_summary_sha256"):
        _validate_digest(f"pr_check_refs.{field}", pr_checks.get(field), rejected)
    checks = pr_checks.get("checks")
    if not isinstance(checks, list) or not checks:
        rejected.append("pr_check_refs.checks must be a non-empty list")
        return
    for index, check in enumerate(checks):
        if not isinstance(check, Mapping):
            rejected.append(f"pr_check_refs.checks[{index}] must be an object")
            continue
        _require_root_fields(
            f"pr_check_refs.checks[{index}]",
            check,
            REQUIRED_CHECK_FIELDS,
            missing,
        )
        _validate_status(
            f"pr_check_refs.checks[{index}].status",
            check.get("status"),
            allowed=PACKET_STATUSES,
            rejected=rejected,
        )
        _validate_ref(
            f"pr_check_refs.checks[{index}].check_ref",
            check.get("check_ref"),
            rejected,
        )
        _validate_digest(
            f"pr_check_refs.checks[{index}].check_sha256",
            check.get("check_sha256"),
            rejected,
        )
        if not isinstance(check.get("exit_code"), int):
            rejected.append(
                f"pr_check_refs.checks[{index}].exit_code must be an integer"
            )


def _validate_manual_review_score_artifact(
    manual: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_root_fields(
        "manual_review_score_artifact",
        manual,
        REQUIRED_MANUAL_REVIEW_FIELDS,
        missing,
    )
    _validate_status(
        "manual_review_score_artifact.status",
        manual.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )
    for field in (
        "score_artifact_ref",
        "review_packet_ref",
        "reviewer_independence_ref",
    ):
        _validate_ref(
            f"manual_review_score_artifact.{field}",
            manual.get(field),
            rejected,
        )
    for field in (
        "score_artifact_sha256",
        "review_packet_sha256",
        "reviewer_independence_sha256",
    ):
        _validate_digest(
            f"manual_review_score_artifact.{field}",
            manual.get(field),
            rejected,
        )
    if manual.get("official_bhs_score") not in (None, 0):
        rejected.append(
            "manual_review_score_artifact.official_bhs_score must be null or 0"
        )
    if manual.get("claimable_100") is not False:
        rejected.append("manual_review_score_artifact.claimable_100 must be false")
    _validate_commit_values(
        "manual_review_score_artifact",
        manual.get("reviewed_commit_sha"),
        manual.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_external_artifact_review_acceptance(
    external: Mapping[str, Any],
    *,
    now: datetime,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    path = "external_artifact_review_acceptance"
    for field in REQUIRED_EXTERNAL_REVIEW_ACCEPTANCE_FIELDS:
        if field not in external or (
            field != "open_blockers" and _is_blank(external.get(field))
        ):
            missing.append(f"{path}.{field}")

    _validate_status(
        f"{path}.status",
        external.get("status"),
        allowed=PACKET_STATUSES,
        rejected=rejected,
    )

    ref_fields = (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_independence_ref",
        "reviewer_separation_ref",
        "acceptance_decision_ref",
        "decision_rationale_ref",
        "strict_packet_ref",
        "artifact_bundle_ref",
        "digest_manifest_ref",
        "redaction_scan_ref",
        "blocker_inventory_ref",
        "unresolved_blockers_ref",
    )
    for field in ref_fields:
        _validate_ref(f"{path}.{field}", external.get(field), rejected)

    digest_fields = (
        "reviewer_identity_sha256",
        "reviewer_authority_sha256",
        "reviewer_independence_sha256",
        "reviewer_separation_sha256",
        "acceptance_decision_sha256",
        "decision_rationale_sha256",
        "strict_packet_sha256",
        "artifact_bundle_sha256",
        "digest_manifest_sha256",
        "redaction_scan_sha256",
        "blocker_inventory_sha256",
        "unresolved_blockers_sha256",
    )
    for field in digest_fields:
        _validate_digest(f"{path}.{field}", external.get(field), rejected)

    reviewer_id = str(external.get("reviewer_id", "")).strip()
    candidate_id = str(external.get("candidate_implementer_id", "")).strip()
    if _looks_like_self_review(reviewer_id):
        rejected.append(f"{path}.reviewer_id must identify an independent reviewer")
    if (
        reviewer_id
        and candidate_id
        and reviewer_id.casefold() == candidate_id.casefold()
    ):
        rejected.append(f"{path}.reviewer_id must differ from candidate_implementer_id")

    separation = str(external.get("reviewer_separation", "")).strip()
    if separation not in ALLOWED_REVIEW_SEPARATIONS:
        rejected.append(f"{path}.reviewer_separation must show independent separation")
    if separation.casefold() in BLOCKED_REVIEWER_SEPARATIONS:
        rejected.append(f"{path}.reviewer_separation must not be self-review")

    _validate_timestamp(
        f"{path}.decision_timestamp",
        external.get("decision_timestamp"),
        now=now,
        max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
        rejected=rejected,
    )

    if external.get("decision_claims_official_bhs") is not False:
        rejected.append(f"{path}.decision_claims_official_bhs must be false")
    if external.get("decision_claims_claimable_100") is not False:
        rejected.append(f"{path}.decision_claims_claimable_100 must be false")
    if not isinstance(external.get("open_blockers"), list):
        rejected.append(f"{path}.open_blockers must be a list")
    elif _string_list(external.get("open_blockers")):
        rejected.append(f"{path}.open_blockers must be empty")

    _validate_commit_values(
        path,
        external.get("reviewed_commit_sha"),
        external.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "requires_all_production_evidence_classes",
        "requires_real_typed_production_artifacts",
        "requires_authentic_artifact_transcript_review_digests",
        "requires_signatures_and_reviewer_attestations",
        "requires_freshness_redaction_retention_records",
        "requires_strict_bhs_validation",
        "requires_aggregate_ledger_linkage",
        "requires_pr_check_refs",
        "requires_current_commit_range",
        "requires_manual_reviewed_score_artifact",
        "requires_external_artifact_review_acceptance",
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
    required_fields = (
        "local_shape_validation_only",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "official_bhs_score",
        "claimable_100",
        "claimable_bhs_100",
        "requires_external_acceptance_before_bhs_100",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")
    if guardrails.get("local_shape_validation_only") is not True:
        rejected.append(
            "claimability_guardrails.local_shape_validation_only must be true"
        )
    for field in (
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "claimable_100",
        "claimable_bhs_100",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    if guardrails.get("requires_external_acceptance_before_bhs_100") is not True:
        rejected.append(
            "claimability_guardrails.requires_external_acceptance_before_bhs_100 "
            "must be true"
        )


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if len(_string_list(value)) < 3:
        rejected.append("remaining_blockers must list unresolved BHS 100 blockers")


def _require_fields(
    parent_path: str,
    section_name: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    missing: list[str],
) -> None:
    for field in fields:
        if _is_blank(section.get(field)):
            missing.append(f"{parent_path}.{section_name}.{field}")


def _require_root_fields(
    path: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    missing: list[str],
) -> None:
    for field in fields:
        if _is_blank(section.get(field)):
            missing.append(f"{path}.{field}")


def _validate_status(
    path: str,
    value: Any,
    *,
    allowed: set[str],
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    if status not in allowed:
        rejected.append(f"{path} must be one of {sorted(allowed)}")
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"{path} must not claim acceptance, approval, or BHS 100")


def _validate_ref(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not value.strip():
        return
    if _is_placeholder(value):
        rejected.append(f"{path} must reference a real production artifact")
    if _is_template_ref(value):
        rejected.append(f"{path} must not reference a template")
    if _is_local_or_mock_ref(value):
        rejected.append(f"{path} must not reference local/mock/dev/localhost evidence")


def _validate_digest(path: str, value: Any, rejected: list[str]) -> None:
    if not isinstance(value, str) or not _is_sha256_ref(value):
        rejected.append(f"{path} must be SHA-256")


def _validate_commit_values(
    path: str,
    commit_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    if not isinstance(commit_sha, str) or not _is_full_sha(commit_sha):
        rejected.append(f"{path}.reviewed_commit_sha must be a full git SHA")
    if not isinstance(commit_range, str) or ".." not in commit_range:
        rejected.append(f"{path}.reviewed_commit_range must be a base..head range")
    if current_commit_sha is not None and commit_sha != current_commit_sha:
        rejected.append(f"{path}.reviewed_commit_sha does not match current HEAD")
    if current_commit_range is not None and commit_range != current_commit_range:
        rejected.append(f"{path}.reviewed_commit_range does not match current range")
    if isinstance(commit_range, str) and ".." in commit_range:
        if isinstance(commit_sha, str) and _range_head(commit_range) != commit_sha:
            rejected.append(f"{path}.reviewed_commit_range head must match commit SHA")


def _looks_like_self_review(value: str) -> bool:
    lowered = value.strip().casefold()
    return lowered in BLOCKED_REVIEWER_IDENTITIES


def _validate_max_age_hours(
    path: str,
    value: Any,
    *,
    rejected: list[str],
) -> int:
    if not isinstance(value, int) or value <= 0:
        rejected.append(f"{path} must be a positive integer")
        return MAX_ALLOWED_FRESHNESS_HOURS
    if value > MAX_ALLOWED_FRESHNESS_HOURS:
        rejected.append(f"{path} must be <= {MAX_ALLOWED_FRESHNESS_HOURS}")
        return MAX_ALLOWED_FRESHNESS_HOURS
    return value


def _validate_timestamp(
    path: str,
    value: Any,
    *,
    now: datetime,
    max_age_hours: int,
    rejected: list[str],
) -> None:
    if not isinstance(value, str):
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
    if now - parsed > timedelta(hours=max_age_hours):
        rejected.append(f"{path} is stale")


def _validate_expires_at(
    path: str,
    value: Any,
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    if not isinstance(value, str):
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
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
            if (
                normalized in {"evidence_status", "review_status", "status"}
                and str(nested).strip().casefold() in CLAIMING_STATUSES
            ):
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
            if normalized not in ALLOWED_SECRET_GUARD_KEYS and any(
                token == normalized or token in normalized
                for token in FORBIDDEN_SECRET_FIELD_TOKENS
            ):
                rejected.append(
                    f"{nested_path} must not appear in strict evidence packet metadata"
                )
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
    elif (
        isinstance(value, str)
        and _path_is_ref_like(path)
        and _is_local_or_mock_ref(value)
    ):
        rejected.append(f"{path} must not reference local/mock/dev/localhost evidence")


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    supplied_strict_evidence_complete: bool,
    reviewed_commit_sha: str,
    reviewed_commit_range: str,
    validated_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_validation"))
    aggregate = _mapping(packet.get("aggregate_ledger_linkage"))
    manual = _mapping(packet.get("manual_review_score_artifact"))
    external = _mapping(packet.get("external_artifact_review_acceptance"))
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
        "supplied_strict_evidence_complete": supplied_strict_evidence_complete,
        "reviewed_commit_sha": reviewed_commit_sha,
        "reviewed_commit_range": reviewed_commit_range,
        "strict_bhs_manifest_ref": str(strict.get("manifest_ref", "")),
        "aggregate_breakdown_ref": str(aggregate.get("aggregate_breakdown_ref", "")),
        "bhs_ledger_ref": str(aggregate.get("bhs_ledger_ref", "")),
        "manual_review_score_artifact_ref": str(manual.get("score_artifact_ref", "")),
        "external_review_reviewer_id": str(external.get("reviewer_id", "")),
        "external_review_decision_ref": str(
            external.get("acceptance_decision_ref", "")
        ),
        "external_review_artifact_bundle_ref": str(
            external.get("artifact_bundle_ref", "")
        ),
        "validated_production_evidence_classes": validated_classes,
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
            phase20_strict_production_evidence_acceptance_packet_blockers()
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
        segment
        in {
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
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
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
