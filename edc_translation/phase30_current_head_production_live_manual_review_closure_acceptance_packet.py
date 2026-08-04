"""PHASE-30 current-head production/live manual-review closure lane.

This module validates a local acceptance packet for PHASE-30's strict
production/live BHS gate and manual-review closure path. It is deliberately
fail-closed: it checks packet shape, exact current HEAD/range binding,
production/live artifact class coverage, strict ``bhs-run`` linkage, reviewer
authority and separation, aggregate/ledger refs, PR/check refs, stale data,
redaction-scan refs, placeholder/local refs, secret-like keys/values, and
helper-side overclaims.

The validator does not authenticate external systems, perform manual review,
create production/live proof, update ledgers, or make BHS 100 claimable.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)


PHASE_ID = "PHASE-30"
CURRENT_PHASE30_SCORE_CONTEXT = 80
CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT = 0
FULL_SCORE = 100
MAX_EVIDENCE_AGE_DAYS = 14

TEMPLATE_ARTIFACT_TYPE = (
    "phase30_current_head_production_live_manual_review_closure_acceptance_"
    "packet_template"
)
PACKET_ARTIFACT_TYPE = (
    "phase30_current_head_production_live_manual_review_closure_acceptance_"
    "packet"
)
TEMPLATE_SCHEMA_VERSION = (
    "phase30.current_head_production_live_manual_review_closure_acceptance_"
    "packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase30.current_head_production_live_manual_review_closure_acceptance_"
    "packet.v1"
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
    "strict_bhs_run",
    "production_live_closure",
    "manual_review_closure",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "closure_decision",
    "redaction_scan",
    "remaining_blockers",
)
REQUIRED_BHK_FIELDS = ("name", "version")
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "runner",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "strict_gate_ref",
    "strict_gate_sha256",
    "blockers_ref",
    "blockers_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "run_started_at",
    "run_completed_at",
    "blocker_count",
    "official_bhs_score",
    "production_live_score",
    "claimable_100",
)
REQUIRED_PRODUCTION_LIVE_CLOSURE_FIELDS = (
    "status",
    "bundle_ref",
    "bundle_sha256",
    "environment_ref",
    "environment_sha256",
    "product_live_smoke_ref",
    "product_live_smoke_sha256",
    "closure_review_ref",
    "closure_review_sha256",
    "validated_at",
    "artifact_refs",
    "open_blockers",
)
REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS = (
    "evidence_class",
    "env_var",
    "artifact_ref",
    "artifact_sha256",
    "review_ref",
    "review_sha256",
    "collected_at",
)
REQUIRED_MANUAL_REVIEW_CLOSURE_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "review_record_ref",
    "review_record_sha256",
    "reviewer_id",
    "candidate_implementer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "reviewer_role",
    "authority_scope",
    "separation_method",
    "independent_manual_reviewed",
    "same_agent_review",
    "reviewed_at",
    "decision_ref",
    "decision_sha256",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_recompute_ref",
    "aggregate_recompute_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_integrity_ref",
    "ledger_integrity_sha256",
    "ledger_review_ref",
    "ledger_review_sha256",
    "reviewed_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "aggregate_official_bhs_score",
    "aggregate_claimable_100",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "check_suite_ref",
    "check_suite_sha256",
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "review_ref",
    "review_sha256",
    "reviewed_head_sha",
    "reviewed_commit_range",
    "checked_at",
)
REQUIRED_CLOSURE_DECISION_FIELDS = (
    "status",
    "blocker_inventory_ref",
    "blocker_inventory_sha256",
    "closure_evidence_ref",
    "closure_evidence_sha256",
    "closure_review_ref",
    "closure_review_sha256",
    "open_blockers",
    "accepted_unresolved_blockers",
    "decided_at",
    "guardrails",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "production_live_score",
    "claimable_100",
    "claimable_bhs_100",
    "production_complete",
    "helper_claims_strict_bhs_run",
    "helper_claims_production_live_evidence",
    "helper_claims_manual_review",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "no_scorecard_update",
    "no_aggregate_update",
    "no_ledger_update",
)
REQUIRED_REDACTION_SCAN_FIELDS = (
    "status",
    "scan_ref",
    "scan_sha256",
    "scan_completed_at",
    "findings",
    "redacted_values_only",
)

PACKET_STATUS_VALUES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "closure_decision_refs_supplied",
        "current_head_refs_supplied",
        "independent_manual_review_refs_supplied",
        "local_shape_only_not_official",
        "manual_review_closure_refs_supplied",
        "pr_check_refs_supplied",
        "production_live_closure_refs_supplied",
        "redaction_scan_refs_supplied",
        "strict_bhs_run_current_head_refs_supplied",
    }
)
TEMPLATE_STATUS_VALUES = frozenset(
    {
        "missing_real_evidence",
        "template_non_evidence",
        "template_required",
    }
)
ALLOWED_REVIEWER_SEPARATION = frozenset(
    {
        "different-model",
        "different-platform",
        "external-reviewer",
        "independent-organization",
    }
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "api_key",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "session_token",
        "token",
    }
)
PLACEHOLDER_PATTERN = re.compile(
    r"(<[^>]+>|path-to|sha256-of|placeholder|replace[-_ ]?me|todo|tbd)",
    re.IGNORECASE,
)
LOCAL_DEV_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|local|"
    r"mock|mocks|dev|development|fixture|fixtures|sample|samples|fake|"
    r"tmp|test|tests|template|evidence-templates)($|[/\\_.:@-])",
    re.IGNORECASE,
)
VALID_REF_PATTERN = re.compile(
    r"^(https|s3|gs|az|oci|artifact|evidence)://[^\s<>]+$",
    re.IGNORECASE,
)
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")
SHA40_PATTERN = re.compile(r"^[a-f0-9]{40}$")
SECRET_VALUE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
)
OVERCLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(BHS\s*100\s*(is|now|ready|claimable)|claimable\s*100\s*(true|"
    r"achieved|ready)|production\s+complete|score\s*100\s*/\s*100)\b",
    re.IGNORECASE,
)
CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "production_complete",
        "ready_for_bhs_100",
        "score100",
    }
)

BHS_100_BLOCKERS = (
    "PHASE-30 closure acceptance lane validation is local shape-only and "
    "cannot raise official BHS.",
    "Real strict bhs-run output must be generated from the exact current HEAD "
    "and reviewed range.",
    "Production/live closure artifacts must be externally authenticated for "
    "every required production evidence class.",
    "Independent manual review must authenticate reviewer identity, authority, "
    "independence, and implementer separation.",
    "Aggregate/ledger refs, PR/check refs, blocker closure refs, and redaction "
    "scan refs must be current and externally reviewed.",
    "No scorecard, aggregate, ledger, PR body, production completion, or "
    "claimable BHS 100 update is made by this helper.",
)


@dataclass(frozen=True)
class Phase30CurrentHeadProductionLiveManualReviewClosureAcceptanceResult:
    """Structured PHASE-30 closure lane validation result."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    closure_refs_shape_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    strict_bhs_run_manifest_ref: str
    production_live_bundle_ref: str
    production_live_artifact_count: int
    validated_production_live_classes: list[str]
    manual_review_artifact_ref: str
    reviewer_id: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    hosted_ci_check_ref: str
    redaction_scan_ref: str
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    official_bhs_score: int
    production_live_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_current_head_production_live_manual_review_closure_acceptance_contract() -> (
    dict[str, Any]
):
    """Return the PHASE-30 current-head closure acceptance contract."""

    return {
        "phase": PHASE_ID,
        "current_phase30_score_context": CURRENT_PHASE30_SCORE_CONTEXT,
        "current_production_live_score_context": (
            CURRENT_PRODUCTION_LIVE_SCORE_CONTEXT
        ),
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "max_evidence_age_days": MAX_EVIDENCE_AGE_DAYS,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_production_live_classes": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "requires_current_head_binding": True,
        "requires_reviewed_commit_range_binding": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_production_live_artifact_refs": True,
        "requires_reviewer_authority_and_separation": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "rejects_templates_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_local_mock_dev_refs": True,
        "rejects_stale_data": True,
        "rejects_secret_like_keys": True,
        "rejects_secret_like_values": True,
        "rejects_bhs_100_overclaims": True,
        "rejects_production_completion_overclaims": True,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_without_external_authentication": 0,
        "production_live_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase30_current_head_production_live_manual_review_closure_acceptance_blockers()
        ),
    }


def load_phase30_current_head_production_live_manual_review_closure_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in PHASE-30 closure lane template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return (
        validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet_template(
            payload
        )
    )


def validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate a checked-in template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
        current_time=None,
    )


def validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase30",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-30 current-head closure acceptance packet.

    A valid packet only means required refs are internally complete, fresh, and
    bound to the supplied commit context. The helper always returns
    ``official_bhs_score=0``, ``production_live_score=0``, and
    ``claimable_100=false`` because it does not authenticate external evidence
    or perform the manual review.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        current_time=current_time,
    )


def phase30_current_head_production_live_manual_review_closure_acceptance_summary(
    payload: Any = None,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase30",
    current_time: datetime | str | None = None,
) -> dict[str, Any]:
    """Return a nonclaiming summary for the PHASE-30 closure lane."""

    result = (
        validate_phase30_current_head_production_live_manual_review_closure_acceptance_packet(
            payload,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            current_time=current_time,
        )
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "current_head_production_live_manual_review_closure_refs_supplied"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "closure_refs_shape_complete": result["closure_refs_shape_complete"],
        "official_bhs_score": 0,
        "production_live_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "validation": result,
        "remaining_blockers_for_bhs_100": (
            phase30_current_head_production_live_manual_review_closure_acceptance_blockers()
        ),
    }


def phase30_current_head_production_live_manual_review_closure_acceptance_blockers() -> (
    list[str]
):
    """Return blockers that remain after local closure lane validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    current_time: datetime | str | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            closure_refs_shape_complete=False,
            current_head_sha="",
            reviewed_commit_range="",
            validated_production_live_classes=[],
            missing=[],
            rejected=[
                "PHASE-30 current-head production/live manual-review closure "
                "acceptance packet must be a JSON object"
            ],
            packet={},
            scope=f"phase30_current_head_closure_acceptance_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing, rejected)

    if mode == "template":
        _validate_template_sections(payload, missing)
        valid = not missing and not rejected
        review_subject = _mapping(payload.get("review_subject"))
        return _result(
            template_shape_valid=valid,
            packet_shape_valid=False,
            closure_refs_shape_complete=False,
            current_head_sha=str(review_subject.get("current_head_sha", "")),
            reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
            validated_production_live_classes=[],
            missing=missing,
            rejected=rejected,
            packet=payload,
            scope="phase30_current_head_closure_acceptance_template_validation",
        )

    now = _coerce_current_time(current_time)
    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    strict_complete = _validate_strict_bhs_run(
        _mapping(payload.get("strict_bhs_run")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    production_complete, validated_classes = _validate_production_live_closure(
        _mapping(payload.get("production_live_closure")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_manual_review_closure(
        _mapping(payload.get("manual_review_closure")),
        implementer_id=implementer_id,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    closure_complete = _validate_closure_decision(
        _mapping(payload.get("closure_decision")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    redaction_complete = _validate_redaction_scan(
        _mapping(payload.get("redaction_scan")),
        current_time=now,
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)
    _reject_recursive_secret_like_data(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)

    complete_flags = (
        strict_complete,
        production_complete,
        manual_complete,
        aggregate_complete,
        pr_complete,
        closure_complete,
        redaction_complete,
    )
    valid = not missing and not rejected
    closure_refs_shape_complete = mode == "packet" and valid and all(complete_flags)

    return _result(
        template_shape_valid=False,
        packet_shape_valid=valid,
        closure_refs_shape_complete=closure_refs_shape_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        validated_production_live_classes=validated_classes,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope="phase30_current_head_closure_acceptance_packet_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)
        elif _is_blank(payload.get(field)) and field != "remaining_blockers":
            missing.append(field)

    template = mode == "template"
    expected_artifact_type = TEMPLATE_ARTIFACT_TYPE if template else PACKET_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if template else PACKET_SCHEMA_VERSION
    expected_status = "template_non_evidence" if template else "local_shape_only_not_official"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
    ):
        rejected.append(
            "current-head closure acceptance packet template must not be used as evidence"
        )
    if payload.get("artifact_type") != expected_artifact_type:
        rejected.append(f"artifact_type must be {expected_artifact_type}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not template:
        rejected.append(f"template_only must be {template}")
    if payload.get("evidence_status") != expected_status:
        rejected.append(f"evidence_status must be {expected_status}")


def _validate_template_sections(payload: Mapping[str, Any], missing: list[str]) -> None:
    sections: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("review_subject", REQUIRED_REVIEW_SUBJECT_FIELDS),
        ("strict_bhs_run", REQUIRED_STRICT_BHS_RUN_FIELDS),
        ("production_live_closure", REQUIRED_PRODUCTION_LIVE_CLOSURE_FIELDS),
        ("manual_review_closure", REQUIRED_MANUAL_REVIEW_CLOSURE_FIELDS),
        ("aggregate_ledger_refs", REQUIRED_AGGREGATE_LEDGER_FIELDS),
        ("pr_check_refs", REQUIRED_PR_CHECK_FIELDS),
        ("closure_decision", REQUIRED_CLOSURE_DECISION_FIELDS),
        ("redaction_scan", REQUIRED_REDACTION_SCAN_FIELDS),
    )
    for section_name, fields in sections:
        section = _mapping(payload.get(section_name))
        for field in fields:
            if field not in section:
                missing.append(f"{section_name}.{field}")
    guardrails = _mapping(_mapping(payload.get("closure_decision")).get("guardrails"))
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"closure_decision.guardrails.{field}")


def _validate_bhk(
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_BHK_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "review_subject"
    _require_fields(prefix, section, REQUIRED_REVIEW_SUBJECT_FIELDS, missing)
    _validate_status(prefix, section.get("binding_status"), rejected)
    _validate_commit_values(
        prefix,
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        f"{prefix}.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )


def _validate_strict_bhs_run(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run"
    _require_fields(prefix, section, REQUIRED_STRICT_BHS_RUN_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    if section.get("runner") != "bhs-run":
        rejected.append("strict_bhs_run.runner must be bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run.strict_mode must be true")
    _validate_commit_values(
        prefix,
        section.get("current_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "manifest_ref",
            "result_ref",
            "command_ref",
            "strict_gate_ref",
            "blockers_ref",
        ),
        rejected,
    )
    _validate_fresh_timestamp(
        "strict_bhs_run.run_started_at",
        section.get("run_started_at"),
        current_time=current_time,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "strict_bhs_run.run_completed_at",
        section.get("run_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    if not isinstance(section.get("blocker_count"), int):
        rejected.append("strict_bhs_run.blocker_count must be an integer")
    elif section.get("blocker_count") != 0:
        rejected.append("strict_bhs_run.blocker_count must be 0 for closure review")
    _validate_nonclaiming_score(
        "strict_bhs_run",
        "official_bhs_score",
        section,
        rejected,
    )
    _validate_nonclaiming_score(
        "strict_bhs_run",
        "production_live_score",
        section,
        rejected,
    )
    _validate_false("strict_bhs_run.claimable_100", section.get("claimable_100"), rejected)
    return _section_refs_complete(
        section,
        (
            "manifest_ref",
            "result_ref",
            "command_ref",
            "strict_gate_ref",
            "blockers_ref",
        ),
    )


def _validate_production_live_closure(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> tuple[bool, list[str]]:
    prefix = "production_live_closure"
    _require_fields(prefix, section, REQUIRED_PRODUCTION_LIVE_CLOSURE_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "bundle_ref",
            "environment_ref",
            "product_live_smoke_ref",
            "closure_review_ref",
        ),
        rejected,
    )
    _validate_fresh_timestamp(
        "production_live_closure.validated_at",
        section.get("validated_at"),
        current_time=current_time,
        rejected=rejected,
    )
    if _string_list(section.get("open_blockers")):
        rejected.append("production_live_closure.open_blockers must be empty")

    artifacts = section.get("artifact_refs")
    if not isinstance(artifacts, list):
        missing.append("production_live_closure.artifact_refs")
        return False, []

    validated_classes: list[str] = []
    for index, artifact in enumerate(artifacts):
        item_prefix = f"production_live_closure.artifact_refs[{index}]"
        if not isinstance(artifact, Mapping):
            rejected.append(f"{item_prefix} must be an object")
            continue
        _require_fields(
            item_prefix,
            artifact,
            REQUIRED_PRODUCTION_LIVE_ARTIFACT_FIELDS,
            missing,
        )
        evidence_class = str(artifact.get("evidence_class", "")).strip()
        if evidence_class:
            validated_classes.append(evidence_class)
        expected = PRODUCTION_EVIDENCE_REQUIREMENTS.get(evidence_class)
        if expected is None:
            rejected.append(f"{item_prefix}.evidence_class is not recognized")
        elif artifact.get("env_var") != expected["env"]:
            rejected.append(
                f"{item_prefix}.env_var must be {expected['env']} for {evidence_class}"
            )
        _validate_ref_digest_section(
            item_prefix,
            artifact,
            ("artifact_ref", "review_ref"),
            rejected,
        )
        _validate_fresh_timestamp(
            f"{item_prefix}.collected_at",
            artifact.get("collected_at"),
            current_time=current_time,
            rejected=rejected,
        )

    for evidence_class in sorted(PRODUCTION_EVIDENCE_REQUIREMENTS):
        if evidence_class not in validated_classes:
            missing.append(f"production_live_closure.artifact_refs.{evidence_class}")

    return (
        _section_refs_complete(
            section,
            (
                "bundle_ref",
                "environment_ref",
                "product_live_smoke_ref",
                "closure_review_ref",
            ),
        )
        and set(validated_classes) == set(PRODUCTION_EVIDENCE_REQUIREMENTS),
        sorted(set(validated_classes)),
    )


def _validate_manual_review_closure(
    section: Mapping[str, Any],
    *,
    implementer_id: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "manual_review_closure"
    _require_fields(prefix, section, REQUIRED_MANUAL_REVIEW_CLOSURE_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "artifact_ref",
            "review_record_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "decision_ref",
        ),
        rejected,
    )
    reviewer_id = str(section.get("reviewer_id", "")).strip()
    candidate_id = str(section.get("candidate_implementer_id", "")).strip()
    if not reviewer_id:
        missing.append("manual_review_closure.reviewer_id")
    if reviewer_id and candidate_id and reviewer_id == candidate_id:
        rejected.append(
            "manual_review_closure.reviewer_id must not match candidate_implementer_id"
        )
    if reviewer_id and implementer_id and reviewer_id == implementer_id:
        rejected.append("manual_review_closure.reviewer_id must not match implementer_id")
    if section.get("independent_manual_reviewed") is not True:
        rejected.append("manual_review_closure.independent_manual_reviewed must be true")
    if section.get("same_agent_review") is not False:
        rejected.append("manual_review_closure.same_agent_review must be false")
    separation_method = str(section.get("separation_method", "")).strip()
    if separation_method not in ALLOWED_REVIEWER_SEPARATION:
        rejected.append(
            "manual_review_closure.separation_method must prove different "
            "model, platform, external reviewer, or independent organization"
        )
    if not str(section.get("reviewer_role", "")).strip():
        missing.append("manual_review_closure.reviewer_role")
    if "phase-30" not in str(section.get("authority_scope", "")).lower():
        rejected.append("manual_review_closure.authority_scope must include PHASE-30")
    _validate_false(
        "manual_review_closure.decision_claims_official_bhs",
        section.get("decision_claims_official_bhs"),
        rejected,
    )
    _validate_false(
        "manual_review_closure.decision_claims_claimable_100",
        section.get("decision_claims_claimable_100"),
        rejected,
    )
    _validate_fresh_timestamp(
        "manual_review_closure.reviewed_at",
        section.get("reviewed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "artifact_ref",
            "review_record_ref",
            "reviewer_identity_ref",
            "reviewer_authority_ref",
            "reviewer_independence_ref",
            "reviewer_separation_ref",
            "decision_ref",
        ),
    )


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    _require_fields(prefix, section, REQUIRED_AGGREGATE_LEDGER_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
        ),
        rejected,
    )
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "aggregate_ledger_refs.generated_at",
        section.get("generated_at"),
        current_time=current_time,
        rejected=rejected,
    )
    _validate_nonclaiming_score(
        prefix,
        "aggregate_official_bhs_score",
        section,
        rejected,
    )
    _validate_false(
        "aggregate_ledger_refs.aggregate_claimable_100",
        section.get("aggregate_claimable_100"),
        rejected,
    )
    return _section_refs_complete(
        section,
        (
            "aggregate_breakdown_ref",
            "aggregate_recompute_ref",
            "bhs_ledger_ref",
            "ledger_integrity_ref",
            "ledger_review_ref",
        ),
    )


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    _require_fields(prefix, section, REQUIRED_PR_CHECK_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        (
            "hosted_ci_check_ref",
            "check_suite_ref",
            "strict_bhk_gate_ref",
            "review_ref",
        ),
        rejected,
    )
    if not _is_real_ref(section.get("pr_ref")):
        rejected.append("pr_check_refs.pr_ref must reference a real current artifact")
    if _has_placeholder_or_local_ref(section.get("branch_ref")):
        rejected.append("pr_check_refs.branch_ref must not reference local/mock/dev data")
    _validate_commit_values(
        prefix,
        section.get("reviewed_head_sha"),
        section.get("reviewed_commit_range"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_fresh_timestamp(
        "pr_check_refs.checked_at",
        section.get("checked_at"),
        current_time=current_time,
        rejected=rejected,
    )
    return _section_refs_complete(
        section,
        (
            "hosted_ci_check_ref",
            "check_suite_ref",
            "strict_bhk_gate_ref",
            "review_ref",
        ),
    )


def _validate_closure_decision(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "closure_decision"
    _require_fields(prefix, section, REQUIRED_CLOSURE_DECISION_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(
        prefix,
        section,
        ("blocker_inventory_ref", "closure_evidence_ref", "closure_review_ref"),
        rejected,
    )
    if _string_list(section.get("open_blockers")):
        rejected.append("closure_decision.open_blockers must be empty")
    if _string_list(section.get("accepted_unresolved_blockers")):
        rejected.append("closure_decision.accepted_unresolved_blockers must be empty")
    _validate_fresh_timestamp(
        "closure_decision.decided_at",
        section.get("decided_at"),
        current_time=current_time,
        rejected=rejected,
    )
    guardrails = _mapping(section.get("guardrails"))
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"closure_decision.guardrails.{field}")
    _validate_nonclaiming_score(
        "closure_decision.guardrails",
        "official_bhs_score",
        guardrails,
        rejected,
    )
    _validate_nonclaiming_score(
        "closure_decision.guardrails",
        "production_live_score",
        guardrails,
        rejected,
    )
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "production_complete",
        "helper_claims_strict_bhs_run",
        "helper_claims_production_live_evidence",
        "helper_claims_manual_review",
        "local_shape_validation_can_raise_official_bhs",
    ):
        _validate_false(
            f"closure_decision.guardrails.{field}",
            guardrails.get(field),
            rejected,
        )
    for field in (
        "local_shape_validation_only",
        "no_scorecard_update",
        "no_aggregate_update",
        "no_ledger_update",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"closure_decision.guardrails.{field} must be true")
    return _section_refs_complete(
        section,
        ("blocker_inventory_ref", "closure_evidence_ref", "closure_review_ref"),
    )


def _validate_redaction_scan(
    section: Mapping[str, Any],
    *,
    current_time: datetime,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "redaction_scan"
    _require_fields(prefix, section, REQUIRED_REDACTION_SCAN_FIELDS, missing)
    _validate_status(prefix, section.get("status"), rejected)
    _validate_ref_digest_section(prefix, section, ("scan_ref",), rejected)
    _validate_fresh_timestamp(
        "redaction_scan.scan_completed_at",
        section.get("scan_completed_at"),
        current_time=current_time,
        rejected=rejected,
    )
    if _string_list(section.get("findings")):
        rejected.append("redaction_scan.findings must be empty")
    if section.get("redacted_values_only") is not True:
        rejected.append("redaction_scan.redacted_values_only must be true")
    return _section_refs_complete(section, ("scan_ref",))


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    blockers = _string_list(value)
    if not blockers:
        rejected.append(
            "remaining_blockers must document external authentication blockers"
        )
        return
    if not any("external" in blocker.lower() for blocker in blockers):
        rejected.append("remaining_blockers must include external authentication limits")


def _require_fields(
    prefix: str,
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    missing: list[str],
) -> None:
    for field in fields:
        if field not in section or _is_blank(section.get(field)):
            if field in {"accepted_unresolved_blockers", "findings", "open_blockers"}:
                if field in section and section.get(field) == []:
                    continue
            if field in {"blocker_count", "official_bhs_score", "production_live_score"}:
                if field in section and section.get(field) in {0, False}:
                    continue
            missing.append(f"{prefix}.{field}")


def _validate_status(prefix: str, status: Any, rejected: list[str]) -> None:
    status_value = str(status).strip()
    if status_value in CLAIMING_STATUS_VALUES:
        rejected.append(f"{prefix}.status must not claim approval or completion")
    if status_value and status_value not in PACKET_STATUS_VALUES:
        rejected.append(f"{prefix}.status is not an accepted fail-closed status")


def _validate_commit_values(
    prefix: str,
    head_sha: Any,
    commit_range: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = str(head_sha).strip()
    reviewed_range = str(commit_range).strip()
    if not SHA40_PATTERN.fullmatch(head):
        rejected.append(f"{prefix}.current_head_sha must be a 40-character hex SHA")
    if current_commit_sha and head != current_commit_sha:
        rejected.append(f"{prefix}.current_head_sha does not match current HEAD")
    if ".." not in reviewed_range:
        rejected.append(f"{prefix}.reviewed_commit_range must contain '..'")
    if current_commit_range and reviewed_range != current_commit_range:
        rejected.append(
            f"{prefix}.reviewed_commit_range does not match reviewed range"
        )


def _validate_ref_digest_section(
    prefix: str,
    section: Mapping[str, Any],
    ref_fields: tuple[str, ...],
    rejected: list[str],
) -> None:
    for ref_field in ref_fields:
        digest_field = f"{ref_field.removesuffix('_ref')}_sha256"
        ref_value = section.get(ref_field)
        if not _is_real_ref(ref_value):
            rejected.append(f"{prefix}.{ref_field} must reference a real current artifact")
        digest = str(section.get(digest_field, "")).strip()
        if not SHA256_PATTERN.fullmatch(digest):
            rejected.append(
                f"{prefix}.{digest_field} must be a 64-character hex SHA-256"
            )


def _validate_fresh_timestamp(
    path: str,
    value: Any,
    *,
    current_time: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > current_time + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if current_time - parsed > timedelta(days=MAX_EVIDENCE_AGE_DAYS):
        rejected.append(f"{path} is stale for PHASE-30 closure acceptance")


def _validate_nonclaiming_score(
    prefix: str,
    field: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    value = section.get(field)
    if value not in (None, 0):
        rejected.append(f"{prefix}.{field} must be null or 0")


def _validate_false(path: str, value: Any, rejected: list[str]) -> None:
    if value is not False:
        rejected.append(f"{path} must be false")


def _section_refs_complete(section: Mapping[str, Any], ref_fields: tuple[str, ...]) -> bool:
    for ref_field in ref_fields:
        digest_field = f"{ref_field.removesuffix('_ref')}_sha256"
        if not _is_real_ref(section.get(ref_field)):
            return False
        if not SHA256_PATTERN.fullmatch(str(section.get(digest_field, "")).strip()):
            return False
    return True


def _is_real_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    ref = value.strip()
    if not ref or _has_placeholder_or_local_ref(ref):
        return False
    return VALID_REF_PATTERN.fullmatch(ref) is not None


def _has_placeholder_or_local_ref(value: Any) -> bool:
    if not isinstance(value, str):
        return True
    text = value.strip()
    return (
        not text
        or PLACEHOLDER_PATTERN.search(text) is not None
        or LOCAL_DEV_REF_PATTERN.search(text) is not None
    )


def _reject_recursive_secret_like_data(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.lower()
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                rejected.append(f"{child_path} must not appear in closure packet data")
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=child_path,
            )
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_secret_like_data(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain secret-like values")
                return


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.lower()
            if lowered in {"claimable_100", "claimable_bhs_100"} and nested is True:
                rejected.append(f"{child_path} must not overclaim BHS 100")
            if lowered in {"official_bhs_score", "official_score"} and nested == FULL_SCORE:
                rejected.append(f"{child_path} must not overclaim current repo BHS 100")
            if lowered == "production_complete" and nested is True:
                rejected.append(f"{child_path} must not claim production completion")
            _reject_recursive_overclaims(nested, rejected=rejected, path=child_path)
        return
    if isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
        return
    if isinstance(value, str):
        text = value.strip()
        lowered = text.lower()
        if lowered in CLAIMING_STATUS_VALUES:
            rejected.append(f"{path} must not claim approval, completion, or BHS 100")
        elif OVERCLAIM_LANGUAGE_PATTERN.search(text):
            rejected.append(f"{path} must not contain BHS 100 overclaim language")


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _coerce_current_time(value: datetime | str | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    parsed = _parse_timestamp(value)
    if parsed is None:
        return datetime.now(UTC)
    return parsed




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _is_blank(value: Any) -> bool:
    return value is None or value == "" or value == []


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    closure_refs_shape_complete: bool,
    current_head_sha: str,
    reviewed_commit_range: str,
    validated_production_live_classes: list[str],
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    strict = _mapping(packet.get("strict_bhs_run"))
    production = _mapping(packet.get("production_live_closure"))
    manual = _mapping(packet.get("manual_review_closure"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    redaction = _mapping(packet.get("redaction_scan"))
    blockers = phase30_current_head_production_live_manual_review_closure_acceptance_blockers()
    return Phase30CurrentHeadProductionLiveManualReviewClosureAcceptanceResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        closure_refs_shape_complete=closure_refs_shape_complete,
        current_head_sha=current_head_sha,
        reviewed_commit_range=reviewed_commit_range,
        strict_bhs_run_manifest_ref=str(strict.get("manifest_ref", "")),
        production_live_bundle_ref=str(production.get("bundle_ref", "")),
        production_live_artifact_count=len(production.get("artifact_refs", []) or []),
        validated_production_live_classes=validated_production_live_classes,
        manual_review_artifact_ref=str(manual.get("artifact_ref", "")),
        reviewer_id=str(manual.get("reviewer_id", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        hosted_ci_check_ref=str(pr_checks.get("hosted_ci_check_ref", "")),
        redaction_scan_ref=str(redaction.get("scan_ref", "")),
        missing=sorted(set(missing)),
        rejected=sorted(set(rejected)),
        blockers=[] if packet_shape_valid else blockers,
        official_bhs_score=0,
        production_live_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=blockers,
    ).to_dict()
