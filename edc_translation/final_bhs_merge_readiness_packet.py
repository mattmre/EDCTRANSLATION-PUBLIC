"""PHASE-49 final BHS merge/readiness packet governance.

The validators in this module check supplied final merge/readiness packets as
typed, shape-only evidence. They do not create evidence, run commands, approve
PRs, authenticate reviewers, or claim that the current repository is BHS 100.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
)
from edc_translation.manual_review_evidence import (
    phase30_bhs_100_blockers,
    validate_manual_review_score_artifact,
)


PHASE_ID = "PHASE-49"
ARTIFACT_TYPE = "phase49_final_bhs_merge_readiness_packet"
TEMPLATE_ARTIFACT_TYPE = "phase49_final_bhs_merge_readiness_packet_template"
SCHEMA_VERSION = "phase49.final_bhs_merge_readiness_packet.v1"
TEMPLATE_SCHEMA_VERSION = "phase49.final_bhs_merge_readiness_packet_template.v1"
FULL_SCORE = 100

EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

REQUIRED_PACKET_SECTIONS = (
    "phase_rows",
    "aggregate_ledger_refs",
    "strict_bhs_run_manifest",
    "product_live_smoke_refs",
    "production_artifact_refs",
    "independent_manual_review_refs",
    "pr_check_refs",
    "source_tier_retention_refs",
    "unresolved_blocker_inventory",
    "merge_readiness_decision_refs",
)

REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

REQUIRED_PR_CHECK_REFS = (
    "full_pytest",
    "ruff",
    "bhk_installation_validator",
    "phase_foundation_validator",
    "schema_drift_validator",
    "aggregate_breakdown_validator",
    "bhs_ledger_validator",
    "research_sources_check",
    "pr_body_validator",
    "hosted_ci",
    "strict_bhs_run",
    "branch_protection",
    "merge_queue_or_admin_gate",
)

REQUIRED_STRICT_MANIFEST_REFS = (
    "aggregate_breakdown",
    "bhs_ledger",
    "product_live_smoke",
    "production_artifacts",
    "manual_review",
    "source_tier_backing",
    "retention_refs",
    "merge_readiness_decision",
)

REQUIRED_RETENTION_REFS = (
    "legal_retention_artifact_bundle_ref",
    "zero_retention_attestation_ref",
    "baa_or_equivalent_review_ref",
    "retention_policy_review_ref",
)

TEMPLATE_STATUSES = {
    "template_required",
    "missing_real_evidence",
    "placeholder",
}

CLAIMING_STATUSES = {
    "approved",
    "claimable",
    "closed",
    "complete",
    "current",
    "passed",
    "ready_for_claim",
    "released",
    "satisfied",
    "validated",
}

PASS_STATUSES = {"passed", "satisfied"}
APPROVED_STATUSES = {"passed", "approved"}
READY_DECISIONS = {"ready_for_reviewed_merge", "merge_ready_after_external_gates"}
MERGE_DECISIONS = {"merge_when_all_refs_are_current", "hold_until_operator_merge"}
PRODUCTION_SOURCE_TIERS = {"authoritative-spec", "vendor-doc", "peer-reviewed"}

FORBIDDEN_SECRET_KEY_TOKENS = (
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "client_secret",
    "credential",
    "password",
    "private_key",
    "secret",
    "token",
)

FAKE_APPROVAL_VALUES = {
    "",
    "auto-approved",
    "auto approved",
    "fake",
    "fake approval",
    "none",
    "n/a",
    "na",
    "placeholder",
    "rubber-stamp",
    "rubber stamp",
    "self",
    "self-approved",
    "self approved",
    "tbd",
    "todo",
}

BAD_REF_FRAGMENTS = (
    "localhost",
    "127.0.0.1",
    "::1",
    "file://",
    "mock://",
    "dev://",
    "local://",
    "/mock/",
    "\\mock\\",
    "/dev/",
    "\\dev\\",
)

REF_KEY_FRAGMENTS = (
    "artifact",
    "evidence",
    "manifest",
    "output",
    "path",
    "ref",
    "uri",
    "url",
)

FAKE_CLAIM_LANGUAGE_PATTERNS = (
    re.compile(r"\bclaimable[\s_-]*(?:bhs[\s_-]*)?100\b", re.IGNORECASE),
    re.compile(r"\bbhs[\s_-]*100[\s_-]*(?:approved|claimable|closed)\b", re.IGNORECASE),
    re.compile(r"\bofficial[\s_-]*(?:bhs[\s_-]*)?score\s*(?:is|=|:)?\s*100\b", re.IGNORECASE),
    re.compile(r"\bscore\s*100\s*(?:approved|claimed|claimable)\b", re.IGNORECASE),
)

BHS_100_BLOCKERS = (
    "Current repo evidence still does not prove all PHASE-01 through PHASE-49 rows are officially closed at 100.",
    "Strict bhs-run, aggregate, ledger delta, product live smoke, production artifacts, manual review, PR checks, source-tier, retention, blocker inventory, and merge/readiness decisions must all be real current artifacts.",
    "Templates, placeholders, stale commit/range bindings, local/mock/dev refs, fake approvals, secret-bearing keys, and unresolved blockers must be absent.",
    "This helper validates merge/readiness packet shape only and never claims current-repo BHS 100.",
)


def phase49_merge_readiness_packet_contract() -> dict[str, Any]:
    """Return the PHASE-49 merge/readiness packet validation contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "final_bhs_merge_readiness_packet_shape_governance",
        "shells_out": False,
        "mutates_repo_state": False,
        "creates_live_or_production_evidence": False,
        "claims_current_repo_bhs_100": False,
        "expected_phase_ids": list(EXPECTED_PHASE_IDS),
        "required_packet_sections": list(REQUIRED_PACKET_SECTIONS),
        "required_strict_manifest_refs": list(REQUIRED_STRICT_MANIFEST_REFS),
        "required_pr_check_refs": list(REQUIRED_PR_CHECK_REFS),
        "required_retention_refs": list(REQUIRED_RETENTION_REFS),
        "production_requirements": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "claiming_template_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase49_merge_readiness_packet_blockers(),
    }


def load_phase49_merge_readiness_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a PHASE-49 merge/readiness packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase49_merge_readiness_packet_template(payload)


def validate_phase49_merge_readiness_packet_template(payload: Any) -> dict[str, Any]:
    """Validate the non-evidence PHASE-49 merge/readiness packet template."""

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=["merge readiness packet template must be a JSON object"],
            validated_sections=[],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "template_notice",
        "brutal_honesty_kit",
        "closure_mode",
        "sections",
        "claimability_guardrails",
        "required_before_merge_readiness",
    ):
        if _is_blank(payload.get(field)):
            missing.append(field)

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

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )

    sections = _mapping(payload.get("sections"))
    validated_sections: list[str] = []
    for section_name in REQUIRED_PACKET_SECTIONS:
        section = sections.get(section_name)
        if not isinstance(section, Mapping):
            missing.append(f"sections.{section_name}")
            continue
        validated_sections.append(section_name)
        _validate_template_section(
            section_name,
            section,
            missing=missing,
            rejected=rejected,
        )

    _validate_template_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )

    required_before = payload.get("required_before_merge_readiness")
    if not isinstance(required_before, list) or not required_before:
        rejected.append("required_before_merge_readiness must be a non-empty list")

    _reject_template_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(
        payload,
        rejected=rejected,
        target="merge readiness packet template",
    )
    _reject_fake_approval_values(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_phase49_merge_readiness_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase49",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a final merge/readiness packet as shape-only evidence."""

    if not isinstance(payload, Mapping):
        return _packet_result(
            merge_readiness_shape_valid=False,
            missing=[],
            rejected=["merge readiness packet must be a JSON object"],
            section_results={},
            closure_mode="",
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "closure_mode",
        "review_subject",
        "brutal_honesty_kit",
        *REQUIRED_PACKET_SECTIONS,
    ):
        if field not in payload:
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    _reject_templates_as_evidence(payload, rejected=rejected)
    _reject_top_level_current_repo_claims(payload, rejected=rejected)

    closure_mode = str(payload.get("closure_mode", "")).strip()
    if not closure_mode:
        missing.append("closure_mode")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if _is_blank(kit.get("version")):
        missing.append("brutal_honesty_kit.version")
    elif kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    review_subject = _mapping(payload.get("review_subject"))
    _validate_review_subject(
        review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    section_results: dict[str, dict[str, Any]] = {}
    phase_rows = _validate_phase_rows(
        payload.get("phase_rows"),
        closure_mode=closure_mode,
        missing=missing,
        rejected=rejected,
    )
    section_results["phase_rows"] = {
        "phase_count": len(phase_rows),
        "valid": not _has_section_issues("phase_rows", missing, rejected),
    }

    aggregate_ledger_refs = _validate_aggregate_ledger_refs(
        payload.get("aggregate_ledger_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    section_results["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": aggregate_ledger_refs.get(
            "aggregate_breakdown_ref",
            "",
        ),
        "bhs_ledger_ref": aggregate_ledger_refs.get("bhs_ledger_ref", ""),
        "valid": not _has_section_issues("aggregate_ledger_refs", missing, rejected),
    }

    strict_bhs_run = _validate_strict_bhs_run_manifest(
        payload.get("strict_bhs_run_manifest"),
        review_subject=review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        aggregate_ledger_refs=aggregate_ledger_refs,
        missing=missing,
        rejected=rejected,
    )
    section_results["strict_bhs_run_manifest"] = {
        "manifest_ref": strict_bhs_run.get("manifest_ref", ""),
        "valid": not _has_section_issues(
            "strict_bhs_run_manifest",
            missing,
            rejected,
        ),
    }

    product_live_smoke = _validate_product_live_smoke_refs(
        payload.get("product_live_smoke_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["product_live_smoke_refs"] = {
        "artifact_ref": product_live_smoke.get("artifact_ref", ""),
        "valid": not _has_section_issues(
            "product_live_smoke_refs",
            missing,
            rejected,
        ),
    }

    production_refs = _validate_production_artifact_refs(
        payload.get("production_artifact_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["production_artifact_refs"] = {
        "artifact_ref_count": len(production_refs),
        "valid": not _has_section_issues(
            "production_artifact_refs",
            missing,
            rejected,
        ),
    }

    manual_review_result = _validate_independent_manual_review_refs(
        payload.get("independent_manual_review_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
        rejected=rejected,
    )
    section_results["independent_manual_review_refs"] = {
        "valid": manual_review_result.get("valid") is True,
        "reviewer": manual_review_result.get("reviewer", ""),
    }

    _validate_pr_check_refs(
        payload.get("pr_check_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    section_results["pr_check_refs"] = {
        "valid": not _has_section_issues("pr_check_refs", missing, rejected),
    }

    source_tier_retention_refs = _validate_source_tier_retention_refs(
        payload.get("source_tier_retention_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["source_tier_retention_refs"] = {
        "source_tier_ref": source_tier_retention_refs.get(
            "research_source_ledger_ref",
            "",
        ),
        "valid": not _has_section_issues(
            "source_tier_retention_refs",
            missing,
            rejected,
        ),
    }

    blocker_inventory = _validate_unresolved_blocker_inventory(
        payload.get("unresolved_blocker_inventory"),
        missing=missing,
        rejected=rejected,
    )
    section_results["unresolved_blocker_inventory"] = {
        "blocker_count": blocker_inventory.get("blocker_count"),
        "valid": not _has_section_issues(
            "unresolved_blocker_inventory",
            missing,
            rejected,
        ),
    }

    merge_decision = _validate_merge_readiness_decision_refs(
        payload.get("merge_readiness_decision_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    section_results["merge_readiness_decision_refs"] = {
        "decision_ref": merge_decision.get("decision_ref", ""),
        "valid": not _has_section_issues(
            "merge_readiness_decision_refs",
            missing,
            rejected,
        ),
    }

    _validate_cross_section_refs(
        payload,
        phase_rows=phase_rows,
        aggregate_ledger_refs=aggregate_ledger_refs,
        strict_bhs_run=strict_bhs_run,
        product_live_smoke=product_live_smoke,
        production_refs=production_refs,
        manual_review_result=manual_review_result,
        source_tier_retention_refs=source_tier_retention_refs,
        blocker_inventory=blocker_inventory,
        merge_decision=merge_decision,
        rejected=rejected,
    )

    _reject_placeholders(payload, rejected=rejected)
    _reject_bad_ref_values(payload, rejected=rejected)
    _reject_secret_like_keys(
        payload,
        rejected=rejected,
        target="merge readiness packet evidence",
    )
    _reject_fake_approval_values(payload, rejected=rejected)
    _reject_fake_claim_language(payload, rejected=rejected)

    return _packet_result(
        merge_readiness_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        section_results=section_results,
        closure_mode=closure_mode,
    )


def phase49_merge_readiness_packet_summary(
    *,
    packet: Any = None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase49",
) -> dict[str, Any]:
    """Return a nonclaiming PHASE-49 merge/readiness packet summary."""

    validation = validate_phase49_merge_readiness_packet(
        packet,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape-complete"
            if validation["merge_readiness_shape_valid"]
            else "blocked"
        ),
        "contract": phase49_merge_readiness_packet_contract(),
        "packet_validation": validation,
        "production_or_live_evidence_claimed_by_helper": False,
        "manual_review_claimed_by_helper": False,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_merge_readiness_packet_blockers(),
    }


def phase49_merge_readiness_packet_blockers() -> list[str]:
    """Return blockers that keep this helper from claiming current BHS 100."""

    return [*BHS_100_BLOCKERS, *phase30_bhs_100_blockers()]


def _validate_template_section(
    section_name: str,
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TEMPLATE_SECTION_FIELDS:
        if _is_blank(section.get(field)):
            missing.append(f"sections.{section_name}.{field}")

    status = str(section.get("status", "")).strip()
    if status not in TEMPLATE_STATUSES:
        rejected.append(
            f"sections.{section_name}.status must be one of {sorted(TEMPLATE_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, not a real evidence ref"
        )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list required real artifacts"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(
            f"sections.{section_name}.acceptance_checks must list acceptance checks"
        )


def _validate_template_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in (
        "claimable_100",
        "official_bhs_score",
        "shape_only",
        "requires_real_evidence",
        "reject_template_as_evidence",
        "helper_claims_current_repo_bhs_100",
    ):
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    if guardrails.get("claimable_100") is not False:
        rejected.append("claimability_guardrails.claimable_100 must be false")
    if guardrails.get("official_bhs_score") not in (None, 0):
        rejected.append("claimability_guardrails.official_bhs_score must be null or 0")
    if guardrails.get("shape_only") is not True:
        rejected.append("claimability_guardrails.shape_only must be true")
    if guardrails.get("requires_real_evidence") is not True:
        rejected.append("claimability_guardrails.requires_real_evidence must be true")
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append(
            "claimability_guardrails.reject_template_as_evidence must be true"
        )
    if guardrails.get("helper_claims_current_repo_bhs_100") is not False:
        rejected.append(
            "claimability_guardrails.helper_claims_current_repo_bhs_100 must be false"
        )


def _validate_phase_rows(
    value: Any,
    *,
    closure_mode: str,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Mapping[str, Any]]:
    if not isinstance(value, list):
        rejected.append("phase_rows must be a list")
        return {}

    by_phase: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(value):
        if not isinstance(row, Mapping):
            rejected.append(f"phase_rows[{index}] must be a JSON object")
            continue
        phase_id = str(row.get("phase_id", "")).strip()
        if phase_id:
            by_phase[phase_id] = row
        prefix = f"phase_rows.{phase_id or index}"
        for field in ("phase_id", "closure_mode", "score", "scores", "status", "evidence_refs"):
            if _is_blank(row.get(field)):
                missing.append(f"{prefix}.{field}")
        if closure_mode and row.get("closure_mode") != closure_mode:
            rejected.append(f"{prefix}.closure_mode must match packet closure_mode")
        if _int_value(row.get("score")) != FULL_SCORE:
            rejected.append(f"{prefix}.score must be 100")
        if str(row.get("status", "")).strip().casefold() not in PASS_STATUSES:
            rejected.append(f"{prefix}.status must be passed or satisfied")

        scores = _mapping(row.get("scores"))
        if closure_mode and _int_value(scores.get(closure_mode)) != FULL_SCORE:
            rejected.append(f"{prefix}.scores.{closure_mode} must be 100")
        for score_name, score_value in scores.items():
            if _int_value(score_value) != FULL_SCORE:
                rejected.append(f"{prefix}.scores.{score_name} must be 100")

        refs = _mapping(row.get("evidence_refs"))
        for ref_name in (
            "aggregate_breakdown",
            "bhs_ledger",
            "strict_bhs_run_manifest",
            "source_tier_backing",
            "retention_refs",
        ):
            if _is_blank(refs.get(ref_name)):
                missing.append(f"{prefix}.evidence_refs.{ref_name}")

    _validate_phase_coverage("phase_rows", by_phase, missing=missing, rejected=rejected)
    return by_phase


def _validate_aggregate_ledger_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "phase_scorecard_ref",
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_delta",
        "ledger_validator_ref",
        "ledger_validator_exit_code",
        "aggregate_local",
        "aggregate_production",
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
        "lowest_relevant_score",
        "categories",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"aggregate_ledger_refs.{field}")

    for score_field in (
        "aggregate_local",
        "aggregate_production",
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(section.get(score_field)) != FULL_SCORE:
            rejected.append(f"aggregate_ledger_refs.{score_field} must be 100")

    if _int_value(section.get("ledger_validator_exit_code")) != 0:
        rejected.append("aggregate_ledger_refs.ledger_validator_exit_code must be 0")

    lowest = _mapping(section.get("lowest_relevant_score"))
    if _int_value(lowest.get("score")) != FULL_SCORE:
        rejected.append("aggregate_ledger_refs.lowest_relevant_score.score must be 100")

    categories = section.get("categories")
    if not isinstance(categories, list) or not categories:
        rejected.append("aggregate_ledger_refs.categories must be a non-empty list")
    else:
        controlling_count = 0
        for index, category in enumerate(categories):
            if not isinstance(category, Mapping):
                rejected.append(
                    f"aggregate_ledger_refs.categories[{index}] must be a JSON object"
                )
                continue
            category_id = str(category.get("category_id", "")).strip()
            prefix = f"aggregate_ledger_refs.categories.{category_id or index}"
            if _is_blank(category.get("category_id")):
                missing.append(f"{prefix}.category_id")
            if category.get("in_scope") is True and _int_value(category.get("score")) != FULL_SCORE:
                rejected.append(f"{prefix}.score must be 100")
            if category.get("controlling") is True:
                controlling_count += 1
        if controlling_count != 1:
            rejected.append("aggregate_ledger_refs.categories must have one controlling category")

    delta = _mapping(section.get("ledger_delta"))
    if not delta:
        missing.append("aggregate_ledger_refs.ledger_delta")
    else:
        _validate_ledger_delta(
            delta,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )
    return section


def _validate_ledger_delta(
    delta: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "aggregate_ledger_refs.ledger_delta"
    for field in (
        "ledger_ref",
        "line_number",
        "record_kind",
        "criterion",
        "delta_from",
        "delta_to",
        "evidence_kind",
        "evidence_ref",
        "reviewer_agent",
        "commit_sha",
        "commit_range",
        "validator_exit_code",
    ):
        if _is_blank(delta.get(field)):
            missing.append(f"{prefix}.{field}")
    if delta.get("record_kind") != "score_raise":
        rejected.append(f"{prefix}.record_kind must be score_raise")
    if delta.get("criterion") != "bhs_official":
        rejected.append(f"{prefix}.criterion must be bhs_official")
    if _int_value(delta.get("delta_to")) != FULL_SCORE:
        rejected.append(f"{prefix}.delta_to must be 100")
    if _int_value(delta.get("validator_exit_code")) != 0:
        rejected.append(f"{prefix}.validator_exit_code must be 0")
    if delta.get("commit_sha") != current_commit_sha:
        rejected.append(f"{prefix}.commit_sha must match current HEAD")
    if delta.get("commit_range") != current_commit_range:
        rejected.append(f"{prefix}.commit_range must match reviewed range")


def _validate_strict_bhs_run_manifest(
    value: Any,
    *,
    review_subject: Mapping[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
    aggregate_ledger_refs: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "manifest_ref",
        "command",
        "strict_mode",
        "repository_revision",
        "commit_range",
        "exit_code",
        "claimable_100",
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "evidence_refs",
        "manifest",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"strict_bhs_run_manifest.{field}")
    if "blockers" not in section:
        missing.append("strict_bhs_run_manifest.blockers")

    if "bhs-run" not in str(section.get("command", "")):
        rejected.append("strict_bhs_run_manifest.command must invoke bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_manifest.strict_mode must be true")
    if section.get("repository_revision") != current_commit_sha:
        rejected.append("strict_bhs_run_manifest.repository_revision must match current HEAD")
    if section.get("repository_revision") != review_subject.get("commit_sha"):
        rejected.append(
            "strict_bhs_run_manifest.repository_revision must match review_subject.commit_sha"
        )
    if section.get("commit_range") != current_commit_range:
        rejected.append("strict_bhs_run_manifest.commit_range must match reviewed range")
    if section.get("commit_range") != review_subject.get("commit_range"):
        rejected.append(
            "strict_bhs_run_manifest.commit_range must match review_subject.commit_range"
        )
    if _int_value(section.get("exit_code")) != 0:
        rejected.append("strict_bhs_run_manifest.exit_code must be 0")
    if section.get("claimable_100") is not True:
        rejected.append("strict_bhs_run_manifest.claimable_100 must be true")
    _validate_empty_blockers(
        section.get("blockers"),
        "strict_bhs_run_manifest.blockers",
        missing=missing,
        rejected=rejected,
    )
    if section.get("aggregate_breakdown_ref") != aggregate_ledger_refs.get("aggregate_breakdown_ref"):
        rejected.append(
            "strict_bhs_run_manifest.aggregate_breakdown_ref must match aggregate_ledger_refs.aggregate_breakdown_ref"
        )
    if section.get("bhs_ledger_ref") != aggregate_ledger_refs.get("bhs_ledger_ref"):
        rejected.append(
            "strict_bhs_run_manifest.bhs_ledger_ref must match aggregate_ledger_refs.bhs_ledger_ref"
        )

    refs = _mapping(section.get("evidence_refs"))
    for ref_name in REQUIRED_STRICT_MANIFEST_REFS:
        if _is_blank(refs.get(ref_name)):
            missing.append(f"strict_bhs_run_manifest.evidence_refs.{ref_name}")

    manifest = _mapping(section.get("manifest"))
    for score_field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(manifest.get(score_field)) != FULL_SCORE:
            rejected.append(f"strict_bhs_run_manifest.manifest.{score_field} must be 100")
    if manifest.get("claimable_100") is not True:
        rejected.append("strict_bhs_run_manifest.manifest.claimable_100 must be true")
    _validate_empty_blockers(
        manifest.get("blockers"),
        "strict_bhs_run_manifest.manifest.blockers",
        missing=missing,
        rejected=rejected,
    )
    return section


def _validate_product_live_smoke_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in ("artifact_ref", "artifact_type", "status", "reviewed_by", "timestamp", "smoke"):
        if _is_blank(section.get(field)):
            missing.append(f"product_live_smoke_refs.{field}")
    if section.get("artifact_type") != "edc_translation_live_smoke":
        rejected.append("product_live_smoke_refs.artifact_type must be edc_translation_live_smoke")
    if section.get("status") != "passed":
        rejected.append("product_live_smoke_refs.status must be passed")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append("product_live_smoke_refs.reviewed_by must be a real reviewer identity")

    smoke = _mapping(section.get("smoke"))
    for field in ("success", "provider_id", "model_id"):
        if _is_blank(smoke.get(field)):
            missing.append(f"product_live_smoke_refs.smoke.{field}")
    if smoke.get("success") is not True:
        rejected.append("product_live_smoke_refs.smoke.success must be true")
    for field in ("provider_id", "model_id"):
        value_text = str(smoke.get(field, "")).strip().casefold()
        if _has_bad_ref_fragment(value_text) or "mock" in value_text:
            rejected.append(f"product_live_smoke_refs.smoke.{field} must not be local/mock/dev")
    return section


def _validate_production_artifact_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    section = _mapping(value)
    artifacts = section.get("artifacts")
    if not isinstance(artifacts, list):
        rejected.append("production_artifact_refs.artifacts must be a list")
        return []

    refs: list[str] = []
    by_requirement: dict[str, Mapping[str, Any]] = {}
    for index, artifact in enumerate(artifacts):
        if not isinstance(artifact, Mapping):
            rejected.append(f"production_artifact_refs.artifacts[{index}] must be a JSON object")
            continue
        requirement = str(artifact.get("requirement", "")).strip()
        artifact_ref = str(artifact.get("artifact_ref", "")).strip()
        if artifact_ref:
            refs.append(artifact_ref)
        if requirement:
            by_requirement[requirement] = artifact
        _validate_production_artifact(index, artifact, missing=missing, rejected=rejected)

    missing_requirements = sorted(set(PRODUCTION_EVIDENCE_REQUIREMENTS) - set(by_requirement))
    unexpected = sorted(set(by_requirement) - set(PRODUCTION_EVIDENCE_REQUIREMENTS))
    if missing_requirements:
        missing.append(
            "production_artifact_refs.missing_requirements: "
            + ", ".join(missing_requirements)
        )
    if unexpected:
        rejected.append(
            "production_artifact_refs.unexpected_requirements: " + ", ".join(unexpected)
        )
    return refs


def _validate_production_artifact(
    index: int,
    artifact: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_artifact_refs.artifacts[{index}]"
    for field in ("artifact_ref", "requirement", "environment", "status", "reviewed_by", "controls"):
        if _is_blank(artifact.get(field)):
            missing.append(f"{prefix}.{field}")
    requirement = str(artifact.get("requirement", "")).strip()
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS.get(requirement)
    if spec is None:
        return
    if artifact.get("environment") not in {"production", "approved_staging"}:
        rejected.append(f"{prefix}.environment must be production or approved_staging")
    if artifact.get("status") not in APPROVED_STATUSES:
        rejected.append(f"{prefix}.status must be passed or approved")
    if _is_fake_identity(str(artifact.get("reviewed_by", ""))):
        rejected.append(f"{prefix}.reviewed_by must be a real reviewer identity")

    controls = artifact.get("controls")
    if not isinstance(controls, list):
        rejected.append(f"{prefix}.controls must be a list")
        return
    by_control = {
        str(control.get("id", "")).strip(): control
        for control in controls
        if isinstance(control, Mapping)
    }
    expected_controls = set(spec.get("controls", []))
    missing_controls = sorted(expected_controls - set(by_control))
    if missing_controls:
        missing.append(f"{prefix}.missing_controls: {', '.join(missing_controls)}")
    for control_id in sorted(expected_controls & set(by_control)):
        control = by_control[control_id]
        if control.get("passed") is not True:
            rejected.append(f"{prefix}.controls.{control_id}.passed must be true")
        if _is_blank(control.get("evidence_ref")):
            missing.append(f"{prefix}.controls.{control_id}.evidence_ref")
        if _is_blank(control.get("command")):
            missing.append(f"{prefix}.controls.{control_id}.command")


def _validate_independent_manual_review_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str,
    rejected: list[str],
) -> Mapping[str, Any]:
    result = validate_manual_review_score_artifact(
        dict(value) if isinstance(value, Mapping) else value,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    rejected.extend(
        f"independent_manual_review_refs: {blocker}"
        for blocker in result["blockers"]
    )
    return result


def _validate_pr_check_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    section = _mapping(value)
    for field in (
        "pr_ref",
        "head_sha",
        "commit_range",
        "pr_body_ref",
        "pr_body_validator_ref",
        "pr_body_validator_exit_code",
        "hosted_ci_ref",
        "hosted_ci_status",
        "checks",
        "approvals",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"pr_check_refs.{field}")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("pr_check_refs.commit_range must match reviewed range")
    if _int_value(section.get("pr_body_validator_exit_code")) != 0:
        rejected.append("pr_check_refs.pr_body_validator_exit_code must be 0")
    if section.get("hosted_ci_status") != "passed":
        rejected.append("pr_check_refs.hosted_ci_status must be passed")

    checks = section.get("checks")
    if not isinstance(checks, list):
        rejected.append("pr_check_refs.checks must be a list")
    else:
        by_name = {
            str(check.get("name", "")).strip(): check
            for check in checks
            if isinstance(check, Mapping)
        }
        missing_checks = sorted(set(REQUIRED_PR_CHECK_REFS) - set(by_name))
        if missing_checks:
            missing.append("pr_check_refs.missing_checks: " + ", ".join(missing_checks))
        for check_name in sorted(set(REQUIRED_PR_CHECK_REFS) & set(by_name)):
            check = by_name[check_name]
            if check.get("status") != "passed":
                rejected.append(f"pr_check_refs.checks.{check_name}.status must be passed")
            if _int_value(check.get("exit_code")) != 0:
                rejected.append(f"pr_check_refs.checks.{check_name}.exit_code must be 0")
            if _is_blank(check.get("output_ref")):
                missing.append(f"pr_check_refs.checks.{check_name}.output_ref")
            if _is_blank(check.get("artifact_ref")):
                missing.append(f"pr_check_refs.checks.{check_name}.artifact_ref")

    approvals = section.get("approvals")
    if not isinstance(approvals, list) or not approvals:
        rejected.append("pr_check_refs.approvals must be a non-empty list")
        return
    for index, approval in enumerate(approvals):
        if not isinstance(approval, Mapping):
            rejected.append(f"pr_check_refs.approvals[{index}] must be a JSON object")
            continue
        reviewer = str(approval.get("reviewer", "")).strip()
        if _is_fake_identity(reviewer):
            rejected.append(
                f"pr_check_refs.approvals[{index}].reviewer must be a real reviewer identity"
            )
        if reviewer == implementer_id:
            rejected.append(
                f"pr_check_refs.approvals[{index}].reviewer must differ from implementer_id"
            )
        if approval.get("status") not in APPROVED_STATUSES:
            rejected.append(
                f"pr_check_refs.approvals[{index}].status must be passed or approved"
            )
        if approval.get("independent") is not True:
            rejected.append(f"pr_check_refs.approvals[{index}].independent must be true")
        if _is_blank(approval.get("approval_ref")):
            missing.append(f"pr_check_refs.approvals[{index}].approval_ref")


def _validate_source_tier_retention_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in ("source_tier_backing", "retention_refs"):
        if _is_blank(section.get(field)):
            missing.append(f"source_tier_retention_refs.{field}")

    source = _mapping(section.get("source_tier_backing"))
    for field in ("rule_ref", "research_source_ledger_ref", "check_exit_code", "run_summary"):
        if _is_blank(source.get(field)):
            missing.append(f"source_tier_retention_refs.source_tier_backing.{field}")
    if _int_value(source.get("check_exit_code")) != 0:
        rejected.append("source_tier_retention_refs.source_tier_backing.check_exit_code must be 0")

    summary = _mapping(source.get("run_summary"))
    if summary.get("kind") != "run_summary":
        rejected.append(
            "source_tier_retention_refs.source_tier_backing.run_summary.kind must be run_summary"
        )
    if _int_value(summary.get("prod_tier_claims_unbacked_total")) != 0:
        rejected.append(
            "source_tier_retention_refs.source_tier_backing.run_summary.prod_tier_claims_unbacked_total must be 0"
        )
    if _int_value(summary.get("dangling_source_id_total")) != 0:
        rejected.append(
            "source_tier_retention_refs.source_tier_backing.run_summary.dangling_source_id_total must be 0"
        )
    if (_int_value(summary.get("prod_tier_claims_total")) or 0) < 1:
        rejected.append(
            "source_tier_retention_refs.source_tier_backing.run_summary.prod_tier_claims_total must be >= 1"
        )

    sources_by_tier = _mapping(summary.get("sources_by_tier"))
    source_count = sum(
        _int_value(sources_by_tier.get(tier)) or 0
        for tier in PRODUCTION_SOURCE_TIERS
    )
    if source_count < 1:
        rejected.append(
            "source_tier_retention_refs.source_tier_backing must include production-allowed source tiers"
        )
    if summary.get("rule_yaml_path") and summary.get("rule_yaml_path") != source.get("rule_ref"):
        rejected.append(
            "source_tier_retention_refs.source_tier_backing.run_summary.rule_yaml_path must match rule_ref"
        )

    retention = _mapping(section.get("retention_refs"))
    for field in (*REQUIRED_RETENTION_REFS, "status", "reviewed_by", "reviewed_at"):
        if _is_blank(retention.get(field)):
            missing.append(f"source_tier_retention_refs.retention_refs.{field}")
    if retention.get("status") not in APPROVED_STATUSES:
        rejected.append("source_tier_retention_refs.retention_refs.status must be passed or approved")
    if _is_fake_identity(str(retention.get("reviewed_by", ""))):
        rejected.append(
            "source_tier_retention_refs.retention_refs.reviewed_by must be a real reviewer identity"
        )
    return {
        "research_source_ledger_ref": source.get("research_source_ledger_ref", ""),
        "retention_ref": retention.get("legal_retention_artifact_bundle_ref", ""),
        "source_tier_backing": source,
        "retention_refs": retention,
    }


def _validate_unresolved_blocker_inventory(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "inventory_ref",
        "reviewed_by",
        "reviewed_at",
        "blocker_count",
        "disposition",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"unresolved_blocker_inventory.{field}")
    if "blockers" not in section:
        missing.append("unresolved_blocker_inventory.blockers")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append("unresolved_blocker_inventory.reviewed_by must be a real reviewer identity")
    blockers = section.get("blockers")
    if not isinstance(blockers, list):
        rejected.append("unresolved_blocker_inventory.blockers must be a list")
    elif blockers:
        rejected.append("unresolved_blocker_inventory.blockers must be empty for final merge readiness")
    if _int_value(section.get("blocker_count")) != 0:
        rejected.append("unresolved_blocker_inventory.blocker_count must be 0")
    if section.get("disposition") not in {"none_open", "resolved"}:
        rejected.append("unresolved_blocker_inventory.disposition must be none_open or resolved")
    return section


def _validate_merge_readiness_decision_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "decision_ref",
        "readiness_decision",
        "merge_decision",
        "decided_by",
        "decided_at",
        "head_sha",
        "commit_range",
        "evidence_refs",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"merge_readiness_decision_refs.{field}")
    if "conditions" not in section:
        missing.append("merge_readiness_decision_refs.conditions")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("merge_readiness_decision_refs.head_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("merge_readiness_decision_refs.commit_range must match reviewed range")
    if section.get("readiness_decision") not in READY_DECISIONS:
        rejected.append(
            "merge_readiness_decision_refs.readiness_decision must be a nonclaiming ready decision"
        )
    if section.get("merge_decision") not in MERGE_DECISIONS:
        rejected.append(
            "merge_readiness_decision_refs.merge_decision must be a nonclaiming merge decision"
        )
    if _is_fake_identity(str(section.get("decided_by", ""))):
        rejected.append("merge_readiness_decision_refs.decided_by must be a real reviewer identity")
    if section.get("decided_by") == implementer_id:
        rejected.append("merge_readiness_decision_refs.decided_by must differ from implementer_id")
    conditions = section.get("conditions")
    if not isinstance(conditions, list):
        rejected.append("merge_readiness_decision_refs.conditions must be a list")
    elif conditions:
        rejected.append("merge_readiness_decision_refs.conditions must be empty")

    refs = _mapping(section.get("evidence_refs"))
    for field in (
        "aggregate_ledger_refs",
        "strict_bhs_run_manifest",
        "pr_check_refs",
        "unresolved_blocker_inventory",
    ):
        if _is_blank(refs.get(field)):
            missing.append(f"merge_readiness_decision_refs.evidence_refs.{field}")
    return section


def _validate_cross_section_refs(
    payload: Mapping[str, Any],
    *,
    phase_rows: Mapping[str, Mapping[str, Any]],
    aggregate_ledger_refs: Mapping[str, Any],
    strict_bhs_run: Mapping[str, Any],
    product_live_smoke: Mapping[str, Any],
    production_refs: list[str],
    manual_review_result: Mapping[str, Any],
    source_tier_retention_refs: Mapping[str, Any],
    blocker_inventory: Mapping[str, Any],
    merge_decision: Mapping[str, Any],
    rejected: list[str],
) -> None:
    aggregate_ref = aggregate_ledger_refs.get("aggregate_breakdown_ref")
    ledger_ref = aggregate_ledger_refs.get("bhs_ledger_ref")
    strict_manifest_ref = strict_bhs_run.get("manifest_ref")
    source_tier_ref = source_tier_retention_refs.get("research_source_ledger_ref")
    retention_ref = source_tier_retention_refs.get("retention_ref")

    for phase_id, row in phase_rows.items():
        refs = _mapping(row.get("evidence_refs"))
        if refs.get("aggregate_breakdown") != aggregate_ref:
            rejected.append(
                f"phase_rows.{phase_id}.evidence_refs.aggregate_breakdown must match aggregate_ledger_refs.aggregate_breakdown_ref"
            )
        if refs.get("bhs_ledger") != ledger_ref:
            rejected.append(
                f"phase_rows.{phase_id}.evidence_refs.bhs_ledger must match aggregate_ledger_refs.bhs_ledger_ref"
            )
        if refs.get("strict_bhs_run_manifest") != strict_manifest_ref:
            rejected.append(
                f"phase_rows.{phase_id}.evidence_refs.strict_bhs_run_manifest must match strict_bhs_run_manifest.manifest_ref"
            )
        if refs.get("source_tier_backing") != source_tier_ref:
            rejected.append(
                f"phase_rows.{phase_id}.evidence_refs.source_tier_backing must match source_tier_retention_refs source ledger"
            )
        if refs.get("retention_refs") != retention_ref:
            rejected.append(
                f"phase_rows.{phase_id}.evidence_refs.retention_refs must match source_tier_retention_refs retention bundle"
            )

    delta = _mapping(aggregate_ledger_refs.get("ledger_delta"))
    if delta.get("ledger_ref") != ledger_ref:
        rejected.append(
            "aggregate_ledger_refs.ledger_delta.ledger_ref must match aggregate_ledger_refs.bhs_ledger_ref"
        )
    if delta.get("evidence_ref") != strict_manifest_ref:
        rejected.append(
            "aggregate_ledger_refs.ledger_delta.evidence_ref must match strict_bhs_run_manifest.manifest_ref"
        )

    strict_refs = _mapping(strict_bhs_run.get("evidence_refs"))
    if strict_refs.get("aggregate_breakdown") != aggregate_ref:
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.aggregate_breakdown must match aggregate_ledger_refs.aggregate_breakdown_ref"
        )
    if strict_refs.get("bhs_ledger") != ledger_ref:
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.bhs_ledger must match aggregate_ledger_refs.bhs_ledger_ref"
        )
    if strict_refs.get("product_live_smoke") != product_live_smoke.get("artifact_ref"):
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.product_live_smoke must match product_live_smoke_refs.artifact_ref"
        )
    if strict_refs.get("manual_review") != _manual_review_ref(payload):
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.manual_review must match independent_manual_review_refs.artifact_ref"
        )
    if strict_refs.get("source_tier_backing") != source_tier_ref:
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.source_tier_backing must match source_tier_retention_refs source ledger"
        )
    if strict_refs.get("retention_refs") != retention_ref:
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.retention_refs must match source_tier_retention_refs retention bundle"
        )
    if strict_refs.get("merge_readiness_decision") != merge_decision.get("decision_ref"):
        rejected.append(
            "strict_bhs_run_manifest.evidence_refs.merge_readiness_decision must match merge_readiness_decision_refs.decision_ref"
        )

    manual_refs = _mapping(_mapping(payload.get("independent_manual_review_refs")).get("evidence_refs"))
    if manual_refs.get("aggregate_breakdown") != aggregate_ref:
        rejected.append(
            "independent_manual_review_refs.evidence_refs.aggregate_breakdown must match aggregate_ledger_refs.aggregate_breakdown_ref"
        )
    if manual_refs.get("bhs_ledger") != ledger_ref:
        rejected.append(
            "independent_manual_review_refs.evidence_refs.bhs_ledger must match aggregate_ledger_refs.bhs_ledger_ref"
        )
    if manual_refs.get("bhs_run_manifest") != strict_manifest_ref:
        rejected.append(
            "independent_manual_review_refs.evidence_refs.bhs_run_manifest must match strict_bhs_run_manifest.manifest_ref"
        )

    manual_production_refs = set(manual_review_result.get("production_live_artifact_refs", []))
    if set(production_refs) != manual_production_refs:
        rejected.append(
            "independent_manual_review_refs.production_live.artifact_refs must match production_artifact_refs refs"
        )

    decision_refs = _mapping(merge_decision.get("evidence_refs"))
    if decision_refs.get("strict_bhs_run_manifest") != strict_manifest_ref:
        rejected.append(
            "merge_readiness_decision_refs.evidence_refs.strict_bhs_run_manifest must match strict_bhs_run_manifest.manifest_ref"
        )
    if decision_refs.get("unresolved_blocker_inventory") != blocker_inventory.get("inventory_ref"):
        rejected.append(
            "merge_readiness_decision_refs.evidence_refs.unresolved_blocker_inventory must match unresolved_blocker_inventory.inventory_ref"
        )


def _validate_review_subject(
    review_subject: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("commit_sha", "commit_range"):
        if _is_blank(review_subject.get(field)):
            missing.append(f"review_subject.{field}")
    commit_sha = str(review_subject.get("commit_sha", "")).strip()
    commit_range = str(review_subject.get("commit_range", "")).strip()
    if not _is_full_sha(current_commit_sha):
        rejected.append("current_commit_sha must be supplied as a 40-character hex SHA")
    if not current_commit_range or ".." not in current_commit_range:
        rejected.append("current_commit_range must be supplied as a reviewed range")
    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("review_subject.commit_sha must be a 40-character hex SHA")
    if commit_sha and current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("review_subject.commit_sha does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append("review_subject.commit_range does not match reviewed range")
    if commit_range and ".." not in commit_range:
        rejected.append("review_subject.commit_range must contain '..'")


def _validate_phase_coverage(
    label: str,
    by_phase: Mapping[str, Mapping[str, Any]],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    expected = set(EXPECTED_PHASE_IDS)
    observed = set(by_phase)
    missing_phases = sorted(expected - observed)
    unexpected_phases = sorted(observed - expected)
    if missing_phases:
        missing.append(f"{label} missing phases: {', '.join(missing_phases)}")
    if unexpected_phases:
        rejected.append(f"{label} contains unexpected phases: {', '.join(unexpected_phases)}")


def _validate_empty_blockers(
    value: Any,
    label: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if value is None:
        missing.append(label)
        return
    if not isinstance(value, list):
        rejected.append(f"{label} must be a list")
    elif value:
        rejected.append(f"{label} must be empty")


def _reject_template_overclaims(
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
            if lowered in {"claimable_100", "claimable_bhs_100", "final_claimable"} and nested is True:
                rejected.append(f"{nested_path} must not be true in a template")
            if lowered in {"official_bhs_score", "official_score"} and nested == FULL_SCORE:
                rejected.append(f"{nested_path} must not be 100 in a template")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            _reject_template_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_overclaims(nested, rejected=rejected, path=f"{path}[{index}]")


def _reject_templates_as_evidence(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if payload.get("template_only") is True:
        rejected.append("merge readiness packet must not be marked template_only")
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type cannot be used as merge readiness evidence")
    evidence_status = str(payload.get("evidence_status", "")).strip().casefold()
    if "template" in evidence_status:
        rejected.append("template evidence_status cannot be used as merge readiness evidence")


def _reject_top_level_current_repo_claims(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if payload.get("claimable_100") is True:
        rejected.append("top-level claimable_100 must not claim the current repo")
    if payload.get("claimable_bhs_100") is True:
        rejected.append("top-level claimable_bhs_100 must not claim the current repo")
    if payload.get("current_repo_claimable") is True:
        rejected.append("current_repo_claimable must not be true in a shape-only helper")
    if payload.get("helper_claims_current_repo_bhs_100") is True:
        rejected.append("helper_claims_current_repo_bhs_100 must be false")
    if payload.get("official_bhs_score") == FULL_SCORE:
        rejected.append("top-level official_bhs_score must not overclaim current repo BHS 100")
    if payload.get("official_score") == FULL_SCORE:
        rejected.append("top-level official_score must not overclaim current repo BHS 100")
    if payload.get("bhs_100_claimed") is True:
        rejected.append("bhs_100_claimed must not be true in a shape-only helper")
    if payload.get("final_claimable") is True:
        rejected.append("final_claimable must not be true in a shape-only helper")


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
        rejected.append(f"{path} must not be a placeholder")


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
    elif isinstance(value, str) and _path_is_ref_like(path) and _has_bad_ref_fragment(value):
        rejected.append(f"{path} must not use local/mock/dev/localhost refs")


def _reject_secret_like_keys(
    value: Any,
    *,
    rejected: list[str],
    target: str,
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = re.sub(r"[^a-z0-9]", "_", key_text.casefold())
            if any(token in normalized for token in FORBIDDEN_SECRET_KEY_TOKENS):
                rejected.append(f"{nested_path} must not appear in {target}")
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                target=target,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                target=target,
                path=f"{path}[{index}]",
            )


def _reject_fake_approval_values(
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
            reviewer_id_path = nested_path.casefold().endswith(".reviewer.id")
            approval_identity_key = lowered in {
                "approved_by",
                "approver",
                "decided_by",
                "reviewed_by",
                "reviewer",
                "reviewer_agent",
            }
            if (
                (approval_identity_key or reviewer_id_path)
                and isinstance(nested, str)
                and _is_fake_identity(nested)
            ):
                rejected.append(f"{nested_path} must not be a fake approval identity")
            _reject_fake_approval_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_fake_approval_values(
                nested,
                rejected=rejected,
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
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_fake_claim_language(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_fake_claim_language(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        for pattern in FAKE_CLAIM_LANGUAGE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain fake score100/claimable language")
                return


def _template_result(
    *,
    template_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_merge_readiness_packet_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_merge_readiness_packet_blockers(),
    }


def _packet_result(
    *,
    merge_readiness_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    section_results: Mapping[str, Any],
    closure_mode: str,
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_merge_readiness_packet_shape_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "closure_mode": closure_mode,
        "merge_readiness_shape_valid": merge_readiness_shape_valid,
        "shape_only": True,
        "shape_complete_score": FULL_SCORE if merge_readiness_shape_valid else 0,
        "section_results": dict(section_results),
        "missing": missing,
        "rejected": rejected,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_merge_readiness_packet_blockers(),
    }


def _manual_review_ref(payload: Mapping[str, Any]) -> str:
    review = _mapping(payload.get("independent_manual_review_refs"))
    return str(review.get("artifact_ref") or review.get("review_ref") or "").strip()


def _has_section_issues(section: str, missing: list[str], rejected: list[str]) -> bool:
    prefix = f"{section}."
    return any(item.startswith(prefix) or item == section for item in [*missing, *rejected])




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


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


def _is_fake_identity(value: str) -> bool:
    normalized = re.sub(r"\s+", " ", value.strip().casefold())
    if _is_placeholder(value):
        return True
    return normalized in FAKE_APPROVAL_VALUES or "fake" in normalized


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _path_is_ref_like(path: str) -> bool:
    lowered = path.casefold()
    return any(fragment in lowered for fragment in REF_KEY_FRAGMENTS)


def _has_bad_ref_fragment(value: str) -> bool:
    normalized = value.strip().casefold().replace("\\", "/")
    if any(fragment in normalized for fragment in BAD_REF_FRAGMENTS):
        return True
    return "/dev/" in normalized or "/mock/" in normalized
