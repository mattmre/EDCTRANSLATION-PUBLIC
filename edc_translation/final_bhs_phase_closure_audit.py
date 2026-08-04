"""PHASE-49 final BHS phase-closure audit governance.

The validators in this module check a supplied final closure audit as
shape-only evidence. They do not run commands, create product/live evidence,
authenticate reviewers, or claim that the current repository is BHS 100.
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
ARTIFACT_TYPE = "phase49_final_bhs_phase_closure_audit"
TEMPLATE_ARTIFACT_TYPE = "phase49_final_bhs_phase_closure_audit_template"
SCHEMA_VERSION = "phase49.final_bhs_phase_closure_audit.v1"
TEMPLATE_SCHEMA_VERSION = "phase49.final_bhs_phase_closure_audit_template.v1"
FULL_SCORE = 100

EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

REQUIRED_CLOSURE_SECTIONS = (
    "phase_rows",
    "aggregate_refs",
    "strict_bhs_run",
    "ledger_delta",
    "product_live_smoke",
    "production_artifacts",
    "manual_review",
    "pr_check_refs",
    "source_tier_backing",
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

BHS_100_BLOCKERS = (
    "Current repo artifacts still do not prove every PHASE-01 through PHASE-49 row is closed at 100.",
    "Strict bhs-run must be captured for the current reviewed range with claimable_100 true and no blockers.",
    "Product live smoke, production artifacts, manual review, PR checks, ledger delta, aggregate refs, and source-tier backing must all be real current artifacts.",
    "This helper validates closure-audit shape only and never claims current-repo BHS 100.",
)


def phase49_phase_closure_audit_contract() -> dict[str, Any]:
    """Return the PHASE-49 phase-closure audit validation contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "final_phase_closure_audit_shape_governance",
        "shells_out": False,
        "mutates_repo_state": False,
        "creates_live_or_production_evidence": False,
        "claims_current_repo_bhs_100": False,
        "expected_phase_ids": list(EXPECTED_PHASE_IDS),
        "required_closure_sections": list(REQUIRED_CLOSURE_SECTIONS),
        "production_requirements": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "required_pr_check_refs": list(REQUIRED_PR_CHECK_REFS),
        "template_statuses": sorted(TEMPLATE_STATUSES),
        "claiming_template_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": phase49_phase_closure_audit_blockers(),
    }


def load_phase49_phase_closure_audit_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a final BHS phase-closure audit template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase49_phase_closure_audit_template(payload)


def validate_phase49_phase_closure_audit_template(payload: Any) -> dict[str, Any]:
    """Validate the non-evidence PHASE-49 closure audit template."""

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=["phase closure audit template must be a JSON object"],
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
        "brutal_honesty_kit",
        "closure_mode",
        "sections",
        "claimability_guardrails",
        "required_before_phase49_close",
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
    for section_name in REQUIRED_CLOSURE_SECTIONS:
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

    required_before_close = payload.get("required_before_phase49_close")
    if not isinstance(required_before_close, list) or not required_before_close:
        rejected.append("required_before_phase49_close must be a non-empty list")

    _reject_template_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected, target="template")
    _reject_fake_approval_values(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_phase49_phase_closure_audit(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase49",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a final phase-closure audit as closure-shape evidence only."""

    if not isinstance(payload, Mapping):
        return _audit_result(
            closure_shape_valid=False,
            missing=[],
            rejected=["phase closure audit must be a JSON object"],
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
        *REQUIRED_CLOSURE_SECTIONS,
    ):
        if field not in payload:
            missing.append(field)

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is True:
        rejected.append("phase closure audit must not be marked template_only")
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

    aggregate_refs = _validate_aggregate_refs(
        payload.get("aggregate_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["aggregate_refs"] = {
        "aggregate_breakdown_ref": aggregate_refs.get("aggregate_breakdown_ref", ""),
        "valid": not _has_section_issues("aggregate_refs", missing, rejected),
    }

    strict_bhs_run = _validate_strict_bhs_run(
        payload.get("strict_bhs_run"),
        review_subject=review_subject,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        aggregate_refs=aggregate_refs,
        missing=missing,
        rejected=rejected,
    )
    section_results["strict_bhs_run"] = {
        "manifest_ref": strict_bhs_run.get("manifest_ref", ""),
        "valid": not _has_section_issues("strict_bhs_run", missing, rejected),
    }

    ledger_delta = _validate_ledger_delta(
        payload.get("ledger_delta"),
        review_subject=review_subject,
        strict_bhs_run=strict_bhs_run,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    section_results["ledger_delta"] = {
        "ledger_ref": ledger_delta.get("ledger_ref", ""),
        "valid": not _has_section_issues("ledger_delta", missing, rejected),
    }

    product_live_smoke = _validate_product_live_smoke(
        payload.get("product_live_smoke"),
        missing=missing,
        rejected=rejected,
    )
    section_results["product_live_smoke"] = {
        "artifact_ref": product_live_smoke.get("artifact_ref", ""),
        "valid": not _has_section_issues("product_live_smoke", missing, rejected),
    }

    production_refs = _validate_production_artifacts(
        payload.get("production_artifacts"),
        missing=missing,
        rejected=rejected,
    )
    section_results["production_artifacts"] = {
        "artifact_ref_count": len(production_refs),
        "valid": not _has_section_issues("production_artifacts", missing, rejected),
    }

    manual_review_result = _validate_manual_review(
        payload.get("manual_review"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
        rejected=rejected,
    )
    section_results["manual_review"] = {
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

    _validate_source_tier_backing(
        payload.get("source_tier_backing"),
        missing=missing,
        rejected=rejected,
    )
    section_results["source_tier_backing"] = {
        "valid": not _has_section_issues("source_tier_backing", missing, rejected),
    }

    _validate_cross_section_refs(
        payload,
        aggregate_refs=aggregate_refs,
        strict_bhs_run=strict_bhs_run,
        ledger_delta=ledger_delta,
        product_live_smoke=product_live_smoke,
        production_refs=production_refs,
        manual_review_result=manual_review_result,
        rejected=rejected,
    )

    _reject_secret_like_keys(payload, rejected=rejected, target="phase closure audit")
    _reject_fake_approval_values(payload, rejected=rejected)

    return _audit_result(
        closure_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        section_results=section_results,
        closure_mode=closure_mode,
    )


def phase49_phase_closure_audit_summary(
    *,
    audit: Any = None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase49",
) -> dict[str, Any]:
    """Return a nonclaiming current-repo summary for PHASE-49 closure audit."""

    validation = validate_phase49_phase_closure_audit(
        audit,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "closure-shape-complete"
        if validation["closure_shape_valid"]
        else "blocked",
        "contract": phase49_phase_closure_audit_contract(),
        "audit_validation": validation,
        "production_or_live_evidence_claimed_by_helper": False,
        "manual_review_claimed_by_helper": False,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_phase_closure_audit_blockers(),
    }


def phase49_phase_closure_audit_blockers() -> list[str]:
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
        "closure_shape_only",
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
    if guardrails.get("closure_shape_only") is not True:
        rejected.append("claimability_guardrails.closure_shape_only must be true")
    if guardrails.get("requires_real_evidence") is not True:
        rejected.append("claimability_guardrails.requires_real_evidence must be true")
    if guardrails.get("reject_template_as_evidence") is not True:
        rejected.append("claimability_guardrails.reject_template_as_evidence must be true")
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
    rows = value
    if not isinstance(rows, list):
        rejected.append("phase_rows must be a list")
        return {}

    by_phase: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(rows):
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
            rejected.append(f"{prefix}.closure_mode must match audit closure_mode")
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
        for ref_name in ("aggregate_breakdown", "bhs_ledger", "source_tier_backing"):
            if _is_blank(refs.get(ref_name)):
                missing.append(f"{prefix}.evidence_refs.{ref_name}")

    _validate_phase_coverage("phase_rows", by_phase, missing=missing, rejected=rejected)
    return by_phase


def _validate_aggregate_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "phase_scorecard_ref",
        "aggregate_breakdown_ref",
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
            missing.append(f"aggregate_refs.{field}")

    for field in (
        "aggregate_local",
        "aggregate_production",
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(section.get(field)) != FULL_SCORE:
            rejected.append(f"aggregate_refs.{field} must be 100")

    lowest = _mapping(section.get("lowest_relevant_score"))
    if _int_value(lowest.get("score")) != FULL_SCORE:
        rejected.append("aggregate_refs.lowest_relevant_score.score must be 100")

    categories = section.get("categories")
    if not isinstance(categories, list) or not categories:
        rejected.append("aggregate_refs.categories must be a non-empty list")
    else:
        controlling_count = 0
        for index, category in enumerate(categories):
            if not isinstance(category, Mapping):
                rejected.append(f"aggregate_refs.categories[{index}] must be a JSON object")
                continue
            category_id = str(category.get("category_id", "")).strip() or str(index)
            if category.get("controlling") is True:
                controlling_count += 1
            if category.get("in_scope") is True and _int_value(category.get("score")) != FULL_SCORE:
                rejected.append(f"aggregate_refs.categories.{category_id}.score must be 100")
        if controlling_count != 1:
            rejected.append("aggregate_refs.categories must contain exactly one controlling category")

    return section


def _validate_strict_bhs_run(
    value: Any,
    *,
    review_subject: Mapping[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
    aggregate_refs: Mapping[str, Any],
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
        "manifest",
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "blockers",
    ):
        if field == "blockers":
            if field not in section:
                missing.append(f"strict_bhs_run.{field}")
            continue
        if _is_blank(section.get(field)):
            missing.append(f"strict_bhs_run.{field}")

    if "bhs-run" not in str(section.get("command", "")):
        rejected.append("strict_bhs_run.command must invoke bhs-run")
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run.strict_mode must be true")
    if section.get("repository_revision") != current_commit_sha:
        rejected.append("strict_bhs_run.repository_revision must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("strict_bhs_run.commit_range must match reviewed range")
    if section.get("repository_revision") != review_subject.get("commit_sha"):
        rejected.append("strict_bhs_run.repository_revision must match review_subject.commit_sha")
    if section.get("commit_range") != review_subject.get("commit_range"):
        rejected.append("strict_bhs_run.commit_range must match review_subject.commit_range")
    if _int_value(section.get("exit_code")) != 0:
        rejected.append("strict_bhs_run.exit_code must be 0")
    if section.get("aggregate_breakdown_ref") != aggregate_refs.get("aggregate_breakdown_ref"):
        rejected.append("strict_bhs_run.aggregate_breakdown_ref must match aggregate_refs.aggregate_breakdown_ref")
    if _string_list(section.get("blockers")):
        rejected.append("strict_bhs_run.blockers must be empty")

    manifest = _mapping(section.get("manifest"))
    if manifest.get("claimable_100") is not True:
        rejected.append("strict_bhs_run.manifest.claimable_100 must be true")
    if section.get("claimable_100") is not None and section.get("claimable_100") is not True:
        rejected.append("strict_bhs_run.claimable_100 must be true when present")
    for field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(manifest.get(field)) != FULL_SCORE:
            rejected.append(f"strict_bhs_run.manifest.{field} must be 100")
    if _string_list(manifest.get("blockers")):
        rejected.append("strict_bhs_run.manifest.blockers must be empty")
    return section


def _validate_ledger_delta(
    value: Any,
    *,
    review_subject: Mapping[str, Any],
    strict_bhs_run: Mapping[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "ledger_ref",
        "line_number",
        "validator_exit_code",
        "record_kind",
        "criterion",
        "delta_from",
        "delta_to",
        "evidence_kind",
        "evidence_ref",
        "reviewer_agent",
        "commit_sha",
        "commit_range",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"ledger_delta.{field}")

    if section.get("ledger_ref") != strict_bhs_run.get("bhs_ledger_ref"):
        rejected.append("ledger_delta.ledger_ref must match strict_bhs_run.bhs_ledger_ref")
    if section.get("evidence_ref") != strict_bhs_run.get("manifest_ref"):
        rejected.append("ledger_delta.evidence_ref must match strict_bhs_run.manifest_ref")
    if section.get("commit_sha") != current_commit_sha:
        rejected.append("ledger_delta.commit_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("ledger_delta.commit_range must match reviewed range")
    if section.get("commit_sha") != review_subject.get("commit_sha"):
        rejected.append("ledger_delta.commit_sha must match review_subject.commit_sha")
    if section.get("commit_range") != review_subject.get("commit_range"):
        rejected.append("ledger_delta.commit_range must match review_subject.commit_range")
    if _int_value(section.get("validator_exit_code")) != 0:
        rejected.append("ledger_delta.validator_exit_code must be 0")
    if section.get("criterion") != "bhs_official":
        rejected.append("ledger_delta.criterion must be bhs_official")
    if section.get("evidence_kind") not in {"rubric_recompute", "manual_review", "release_audit"}:
        rejected.append("ledger_delta.evidence_kind must back the final official score")
    if _int_value(section.get("delta_to")) != FULL_SCORE:
        rejected.append("ledger_delta.delta_to must be 100")

    delta_from = _int_value(section.get("delta_from"))
    delta_to = _int_value(section.get("delta_to"))
    record_kind = section.get("record_kind")
    if record_kind not in {"score_raise", "score_unchanged_iteration"}:
        rejected.append("ledger_delta.record_kind must be score_raise or score_unchanged_iteration")
    elif record_kind == "score_raise":
        if delta_from is None or delta_to is None or delta_to <= delta_from:
            rejected.append("ledger_delta score_raise must increase toward 100")
        if delta_from is not None and delta_to is not None and delta_to - delta_from > 10:
            rejected.append("ledger_delta score_raise must not exceed the max +10 delta")
    elif delta_from != FULL_SCORE:
        rejected.append("ledger_delta score_unchanged_iteration must remain at 100")

    reviewer = str(section.get("reviewer_agent", "")).strip()
    if reviewer == implementer_id:
        rejected.append("ledger_delta.reviewer_agent must differ from implementer_id")
    if _is_fake_identity(reviewer):
        rejected.append("ledger_delta.reviewer_agent must be a real reviewer identity")
    return section


def _validate_product_live_smoke(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in ("artifact_ref", "artifact_type", "status", "reviewed_by", "timestamp", "smoke"):
        if _is_blank(section.get(field)):
            missing.append(f"product_live_smoke.{field}")
    if section.get("artifact_type") != "edc_translation_live_smoke":
        rejected.append("product_live_smoke.artifact_type must be edc_translation_live_smoke")
    if section.get("status") != "passed":
        rejected.append("product_live_smoke.status must be passed")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append("product_live_smoke.reviewed_by must be a real reviewer identity")

    smoke = _mapping(section.get("smoke"))
    if smoke.get("success") is not True:
        rejected.append("product_live_smoke.smoke.success must be true")
    provider_id = str(smoke.get("provider_id", "")).strip()
    model_id = str(smoke.get("model_id", "")).strip()
    if not provider_id:
        missing.append("product_live_smoke.smoke.provider_id")
    if not model_id:
        missing.append("product_live_smoke.smoke.model_id")
    if "mock" in provider_id.casefold() or "mock" in model_id.casefold():
        rejected.append("product_live_smoke must not use mock provider or model ids")
    if provider_id == "local_openai_compat":
        _validate_local_runtime_smoke(section, missing=missing, rejected=rejected)
    return section


def _validate_local_runtime_smoke(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    runtime = _mapping(section.get("runtime"))
    if not runtime:
        missing.append("product_live_smoke.runtime")
        return
    if runtime.get("runtime_kind") != "local_openai_compatible_gpu":
        rejected.append("product_live_smoke.runtime.runtime_kind must be local_openai_compatible_gpu")
    if runtime.get("approved_runtime") is not True:
        rejected.append("product_live_smoke.runtime.approved_runtime must be true")
    if runtime.get("mock_runtime") is True:
        rejected.append("product_live_smoke.runtime.mock_runtime must not be true")
    if _is_blank(runtime.get("model_provenance_ref")):
        missing.append("product_live_smoke.runtime.model_provenance_ref")
    gpu = _mapping(runtime.get("gpu_readiness"))
    count = _int_value(gpu.get("gpu_count"))
    if gpu.get("available") is not True or count is None:
        rejected.append("product_live_smoke.runtime.gpu_readiness must show available GPUs")
    elif count < 1:
        rejected.append("product_live_smoke.runtime.gpu_readiness.gpu_count must be >= 1")


def _validate_production_artifacts(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    section = _mapping(value)
    artifacts = section.get("artifacts")
    if not isinstance(artifacts, list):
        rejected.append("production_artifacts.artifacts must be a list")
        return []

    refs: list[str] = []
    by_requirement: dict[str, Mapping[str, Any]] = {}
    for index, artifact in enumerate(artifacts):
        if not isinstance(artifact, Mapping):
            rejected.append(f"production_artifacts.artifacts[{index}] must be a JSON object")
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
            "production_artifacts.missing_requirements: " + ", ".join(missing_requirements)
        )
    if unexpected:
        rejected.append(
            "production_artifacts.unexpected_requirements: " + ", ".join(unexpected)
        )
    return refs


def _validate_production_artifact(
    index: int,
    artifact: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = f"production_artifacts.artifacts[{index}]"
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


def _validate_manual_review(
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
    rejected.extend(f"manual_review: {blocker}" for blocker in result["blockers"])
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
            rejected.append(f"pr_check_refs.approvals[{index}].reviewer must be a real reviewer identity")
        if reviewer == implementer_id:
            rejected.append(f"pr_check_refs.approvals[{index}].reviewer must differ from implementer_id")
        if approval.get("status") not in APPROVED_STATUSES:
            rejected.append(f"pr_check_refs.approvals[{index}].status must be passed or approved")
        if approval.get("independent") is not True:
            rejected.append(f"pr_check_refs.approvals[{index}].independent must be true")
        if _is_blank(approval.get("approval_ref")):
            missing.append(f"pr_check_refs.approvals[{index}].approval_ref")


def _validate_source_tier_backing(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    section = _mapping(value)
    for field in ("rule_ref", "research_source_ledger_ref", "check_exit_code", "run_summary"):
        if _is_blank(section.get(field)):
            missing.append(f"source_tier_backing.{field}")
    if _int_value(section.get("check_exit_code")) != 0:
        rejected.append("source_tier_backing.check_exit_code must be 0")

    summary = _mapping(section.get("run_summary"))
    if summary.get("kind") != "run_summary":
        rejected.append("source_tier_backing.run_summary.kind must be run_summary")
    if _int_value(summary.get("prod_tier_claims_unbacked_total")) != 0:
        rejected.append("source_tier_backing.run_summary.prod_tier_claims_unbacked_total must be 0")
    if _int_value(summary.get("dangling_source_id_total")) != 0:
        rejected.append("source_tier_backing.run_summary.dangling_source_id_total must be 0")
    if (_int_value(summary.get("prod_tier_claims_total")) or 0) < 1:
        rejected.append("source_tier_backing.run_summary.prod_tier_claims_total must be >= 1")

    sources_by_tier = _mapping(summary.get("sources_by_tier"))
    if sum(_int_value(sources_by_tier.get(tier)) or 0 for tier in PRODUCTION_SOURCE_TIERS) < 1:
        rejected.append("source_tier_backing must include production-allowed source tiers")
    if summary.get("rule_yaml_path") and summary.get("rule_yaml_path") != section.get("rule_ref"):
        rejected.append("source_tier_backing.run_summary.rule_yaml_path must match rule_ref")


def _validate_cross_section_refs(
    payload: Mapping[str, Any],
    *,
    aggregate_refs: Mapping[str, Any],
    strict_bhs_run: Mapping[str, Any],
    ledger_delta: Mapping[str, Any],
    product_live_smoke: Mapping[str, Any],
    production_refs: list[str],
    manual_review_result: Mapping[str, Any],
    rejected: list[str],
) -> None:
    aggregate_ref = aggregate_refs.get("aggregate_breakdown_ref")
    ledger_ref = ledger_delta.get("ledger_ref")
    strict_manifest_ref = strict_bhs_run.get("manifest_ref")
    manual_refs = _mapping(_mapping(payload.get("manual_review")).get("evidence_refs"))

    if manual_refs.get("aggregate_breakdown") != aggregate_ref:
        rejected.append("manual_review.evidence_refs.aggregate_breakdown must match aggregate_refs.aggregate_breakdown_ref")
    if manual_refs.get("bhs_ledger") != ledger_ref:
        rejected.append("manual_review.evidence_refs.bhs_ledger must match ledger_delta.ledger_ref")
    if manual_refs.get("bhs_run_manifest") != strict_manifest_ref:
        rejected.append("manual_review.evidence_refs.bhs_run_manifest must match strict_bhs_run.manifest_ref")

    evidence_refs = _mapping(strict_bhs_run.get("evidence_refs"))
    if evidence_refs and evidence_refs.get("product_live_smoke") != product_live_smoke.get("artifact_ref"):
        rejected.append("strict_bhs_run.evidence_refs.product_live_smoke must match product_live_smoke.artifact_ref")

    manual_production_refs = set(manual_review_result.get("production_live_artifact_refs", []))
    if set(production_refs) != manual_production_refs:
        rejected.append("manual_review.production_live.artifact_refs must match production_artifacts refs")

    phase_rows = payload.get("phase_rows")
    if isinstance(phase_rows, list):
        for row in phase_rows:
            if not isinstance(row, Mapping):
                continue
            phase_id = str(row.get("phase_id", "")).strip()
            refs = _mapping(row.get("evidence_refs"))
            if refs.get("aggregate_breakdown") != aggregate_ref:
                rejected.append(f"phase_rows.{phase_id}.evidence_refs.aggregate_breakdown must match aggregate_refs.aggregate_breakdown_ref")
            if refs.get("bhs_ledger") != ledger_ref:
                rejected.append(f"phase_rows.{phase_id}.evidence_refs.bhs_ledger must match ledger_delta.ledger_ref")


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
            _reject_secret_like_keys(nested, rejected=rejected, target=target, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(nested, rejected=rejected, target=target, path=f"{path}[{index}]")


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
                "reviewed_by",
                "approved_by",
                "approver",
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
            _reject_fake_approval_values(nested, rejected=rejected, path=f"{path}[{index}]")


def _template_result(
    *,
    template_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    validated_sections: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_phase_closure_audit_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_phase_closure_audit_blockers(),
    }


def _audit_result(
    *,
    closure_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    section_results: Mapping[str, Any],
    closure_mode: str,
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_phase_closure_audit_shape_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "closure_mode": closure_mode,
        "closure_shape_valid": closure_shape_valid,
        "closure_shape_only": True,
        "closure_shape_score": FULL_SCORE if closure_shape_valid else 0,
        "section_results": dict(section_results),
        "missing": missing,
        "rejected": rejected,
        "helper_claims_current_repo_bhs_100": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_phase_closure_audit_blockers(),
    }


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
