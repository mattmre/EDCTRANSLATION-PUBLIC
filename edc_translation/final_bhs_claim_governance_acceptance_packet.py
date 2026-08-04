"""PHASE-49 final BHS claim-governance acceptance packet helpers.

The validators in this module check supplied final claim-governance packets as
local-only, shape evidence. They do not create production evidence, authenticate
reviewers, run external systems, or claim that the current repository is BHS 100.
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
from edc_translation.manual_review_evidence import phase30_bhs_100_blockers


PHASE_ID = "PHASE-49"
ARTIFACT_TYPE = "phase49_final_bhs_claim_governance_acceptance_packet"
TEMPLATE_ARTIFACT_TYPE = (
    "phase49_final_bhs_claim_governance_acceptance_packet_template"
)
SCHEMA_VERSION = "phase49.final_bhs_claim_governance_acceptance_packet.v1"
TEMPLATE_SCHEMA_VERSION = (
    "phase49.final_bhs_claim_governance_acceptance_packet_template.v1"
)
FULL_SCORE = 100

EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

REQUIRED_PACKET_SECTIONS = (
    "phase_score_rows",
    "strict_bhs_run_refs",
    "product_live_refs",
    "production_evidence_bundle_refs",
    "independent_manual_review_refs",
    "source_tier_retention_refs",
    "ledger_aggregate_refs",
    "pr_check_refs",
    "merge_decision_refs",
    "nonclaimable_boundary",
)

REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

REQUIRED_STRICT_BHS_RUN_REFS = (
    "manifest_ref",
    "command_ref",
    "output_ref",
    "repository_revision",
    "commit_range",
    "strict_mode",
    "exit_code",
    "aggregate_breakdown_ref",
    "bhs_ledger_ref",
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
    "merge_decision_review",
)

REQUIRED_RETENTION_REFS = (
    "legal_retention_artifact_bundle_ref",
    "zero_retention_attestation_ref",
    "baa_or_equivalent_review_ref",
    "retention_policy_review_ref",
)

REQUIRED_NONCLAIMABLE_FLAGS = (
    "claimable_100",
    "claimable_bhs_100",
    "bhs_100_claimed",
    "current_repo_claimable",
    "final_claimable",
    "helper_claims_current_repo_bhs_100",
    "production_live_evidence_claimed_by_helper",
    "official_bhs_score",
    "local_only_governance_evidence",
    "requires_external_production_attestation",
    "reject_template_as_evidence",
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
REVIEW_SEPARATIONS = {"different-model", "different-platform"}
MERGE_DECISIONS = {
    "hold_until_external_claim_evidence",
    "ready_for_governance_review_not_claimable",
}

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

SECRET_VALUE_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{12,}"),
    re.compile(r"xox[aboprs]-[A-Za-z0-9-]{12,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bbearer\s+[A-Za-z0-9._-]{12,}", re.IGNORECASE),
    re.compile(r"\bpassword\s*[:=]\s*\S+", re.IGNORECASE),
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
    "/dev/",
    "/local/",
    "\\mock\\",
    "\\dev\\",
    "\\local\\",
)

REF_KEY_FRAGMENTS = (
    "artifact",
    "bundle",
    "command",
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
    re.compile(
        r"\bbhs[\s_-]*100[\s_-]*(?:approved|claimable|closed|claimed)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bofficial[\s_-]*(?:bhs[\s_-]*)?score\s*(?:is|=|:)?\s*[1-9]\d*",
        re.IGNORECASE,
    ),
)

BHS_100_BLOCKERS = (
    "This helper only validates a local claim-governance packet shape.",
    "Official BHS score remains 0 unless external production, live, manual review, "
    "strict bhs-run, PR/check, retention, ledger, aggregate, and merge decision "
    "artifacts are independently supplied and current.",
    "Templates, stale commit/range bindings, local/mock/dev refs, self-review, "
    "secret-bearing material, official score claims, and claimable BHS 100 "
    "overclaims are rejected.",
)


def phase49_final_bhs_claim_governance_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-49 final claim-governance validation contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "final_bhs_claim_governance_acceptance_packet",
        "shells_out": False,
        "mutates_repo_state": False,
        "creates_live_or_production_evidence": False,
        "claims_current_repo_bhs_100": False,
        "expected_phase_ids": list(EXPECTED_PHASE_IDS),
        "required_packet_sections": list(REQUIRED_PACKET_SECTIONS),
        "required_strict_bhs_run_refs": list(REQUIRED_STRICT_BHS_RUN_REFS),
        "required_pr_check_refs": list(REQUIRED_PR_CHECK_REFS),
        "required_retention_refs": list(REQUIRED_RETENTION_REFS),
        "required_nonclaimable_flags": list(REQUIRED_NONCLAIMABLE_FLAGS),
        "production_requirements": sorted(PRODUCTION_EVIDENCE_REQUIREMENTS),
        "remaining_blockers_for_bhs_100": (
            phase49_final_bhs_claim_governance_acceptance_packet_blockers()
        ),
    }


def load_final_bhs_claim_governance_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a final claim-governance packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_final_bhs_claim_governance_acceptance_packet_template(payload)


def validate_final_bhs_claim_governance_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the non-evidence final claim-governance packet template."""

    if not isinstance(payload, Mapping):
        return _template_result(
            template_shape_valid=False,
            missing=[],
            rejected=["claim governance template must be a JSON object"],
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
        "sections",
        "claimability_guardrails",
        "required_before_claim_governance",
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

    required_before = payload.get("required_before_claim_governance")
    if not isinstance(required_before, list) or not required_before:
        rejected.append("required_before_claim_governance must be a non-empty list")

    _reject_template_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected, target="template")
    _reject_fake_approval_values(payload, rejected=rejected)

    return _template_result(
        template_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        validated_sections=validated_sections,
    )


def validate_final_bhs_claim_governance_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase49",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate a final claim-governance packet as local-only shape evidence."""

    if not isinstance(payload, Mapping):
        return _packet_result(
            governance_shape_valid=False,
            missing=[],
            rejected=["claim governance packet must be a JSON object"],
            section_results={},
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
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
    phase_rows = _validate_phase_score_rows(
        payload.get("phase_score_rows"),
        missing=missing,
        rejected=rejected,
    )
    section_results["phase_score_rows"] = {
        "phase_count": len(phase_rows),
        "valid": not _has_section_issues("phase_score_rows", missing, rejected),
    }

    ledger_aggregate_refs = _validate_ledger_aggregate_refs(
        payload.get("ledger_aggregate_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    section_results["ledger_aggregate_refs"] = {
        "aggregate_breakdown_ref": ledger_aggregate_refs.get(
            "aggregate_breakdown_ref",
            "",
        ),
        "valid": not _has_section_issues("ledger_aggregate_refs", missing, rejected),
    }

    strict_bhs_run_refs = _validate_strict_bhs_run_refs(
        payload.get("strict_bhs_run_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        ledger_aggregate_refs=ledger_aggregate_refs,
        missing=missing,
        rejected=rejected,
    )
    section_results["strict_bhs_run_refs"] = {
        "manifest_ref": strict_bhs_run_refs.get("manifest_ref", ""),
        "valid": not _has_section_issues("strict_bhs_run_refs", missing, rejected),
    }

    product_live_refs = _validate_product_live_refs(
        payload.get("product_live_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["product_live_refs"] = {
        "artifact_ref": product_live_refs.get("artifact_ref", ""),
        "valid": not _has_section_issues("product_live_refs", missing, rejected),
    }

    production_refs = _validate_production_evidence_bundle_refs(
        payload.get("production_evidence_bundle_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["production_evidence_bundle_refs"] = {
        "artifact_ref_count": len(production_refs),
        "valid": not _has_section_issues(
            "production_evidence_bundle_refs",
            missing,
            rejected,
        ),
    }

    manual_review_refs = _validate_independent_manual_review_refs(
        payload.get("independent_manual_review_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    section_results["independent_manual_review_refs"] = {
        "reviewer": manual_review_refs.get("reviewer_id", ""),
        "valid": not _has_section_issues(
            "independent_manual_review_refs",
            missing,
            rejected,
        ),
    }

    source_tier_retention_refs = _validate_source_tier_retention_refs(
        payload.get("source_tier_retention_refs"),
        missing=missing,
        rejected=rejected,
    )
    section_results["source_tier_retention_refs"] = {
        "source_tier_ref": source_tier_retention_refs.get("source_tier_ref", ""),
        "valid": not _has_section_issues(
            "source_tier_retention_refs",
            missing,
            rejected,
        ),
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

    merge_decision_refs = _validate_merge_decision_refs(
        payload.get("merge_decision_refs"),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    section_results["merge_decision_refs"] = {
        "decision_ref": merge_decision_refs.get("decision_ref", ""),
        "valid": not _has_section_issues("merge_decision_refs", missing, rejected),
    }

    _validate_nonclaimable_boundary(
        payload.get("nonclaimable_boundary"),
        missing=missing,
        rejected=rejected,
    )
    section_results["nonclaimable_boundary"] = {
        "valid": not _has_section_issues("nonclaimable_boundary", missing, rejected),
    }

    _validate_cross_section_refs(
        payload,
        phase_rows=phase_rows,
        ledger_aggregate_refs=ledger_aggregate_refs,
        strict_bhs_run_refs=strict_bhs_run_refs,
        product_live_refs=product_live_refs,
        production_refs=production_refs,
        manual_review_refs=manual_review_refs,
        source_tier_retention_refs=source_tier_retention_refs,
        merge_decision_refs=merge_decision_refs,
        rejected=rejected,
    )

    _reject_placeholders(payload, rejected=rejected)
    _reject_bad_ref_values(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected, target="claim governance packet")
    _reject_secret_like_values(payload, rejected=rejected)
    _reject_fake_approval_values(payload, rejected=rejected)
    _reject_official_score_claims(payload, rejected=rejected)
    _reject_claimable_overclaims(payload, rejected=rejected)
    _reject_fake_claim_language(payload, rejected=rejected)

    return _packet_result(
        governance_shape_valid=not missing and not rejected,
        missing=missing,
        rejected=rejected,
        section_results=section_results,
    )


def phase49_final_bhs_claim_governance_acceptance_packet_summary(
    *,
    packet: Any = None,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "codex-worker-phase49",
) -> dict[str, Any]:
    """Return a nonclaiming PHASE-49 claim-governance packet summary."""

    validation = validate_final_bhs_claim_governance_acceptance_packet(
        packet,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "shape-complete"
        if validation["governance_shape_valid"]
        else "blocked",
        "contract": phase49_final_bhs_claim_governance_acceptance_packet_contract(),
        "packet_validation": validation,
        "production_or_live_evidence_claimed_by_helper": False,
        "manual_review_claimed_by_helper": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "helper_claims_current_repo_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase49_final_bhs_claim_governance_acceptance_packet_blockers()
        ),
    }


def phase49_final_bhs_claim_governance_acceptance_packet_blockers() -> list[str]:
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
            f"sections.{section_name}.status must be one of "
            f"{sorted(TEMPLATE_STATUSES)}"
        )
    if status.casefold() in CLAIMING_STATUSES:
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, "
            "not a real evidence ref"
        )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must list "
            "required real artifacts"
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
    for flag in REQUIRED_NONCLAIMABLE_FLAGS:
        if flag not in guardrails:
            missing.append(f"claimability_guardrails.{flag}")

    _validate_nonclaimable_flag_values(
        "claimability_guardrails",
        guardrails,
        rejected=rejected,
    )


def _validate_phase_score_rows(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Mapping[str, Any]]:
    rows = value
    if not isinstance(rows, list):
        rejected.append("phase_score_rows must be a list")
        return {}

    by_phase: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            rejected.append(f"phase_score_rows[{index}] must be a JSON object")
            continue
        phase_id = str(row.get("phase_id", "")).strip()
        if phase_id:
            by_phase[phase_id] = row
        prefix = f"phase_score_rows.{phase_id or index}"
        for field in ("phase_id", "score", "status", "evidence_refs"):
            if _is_blank(row.get(field)):
                missing.append(f"{prefix}.{field}")
        if _int_value(row.get("score")) != FULL_SCORE:
            rejected.append(f"{prefix}.score must be 100")
        if "local_score" in row and _int_value(row.get("local_score")) != FULL_SCORE:
            rejected.append(f"{prefix}.local_score must be 100")
        if str(row.get("status", "")).strip().casefold() not in PASS_STATUSES:
            rejected.append(f"{prefix}.status must be passed or satisfied")

        refs = _mapping(row.get("evidence_refs"))
        for field in (
            "aggregate_breakdown",
            "bhs_ledger",
            "strict_bhs_run",
            "manual_review",
            "production_evidence_bundle",
        ):
            if _is_blank(refs.get(field)):
                missing.append(f"{prefix}.evidence_refs.{field}")

    _validate_phase_coverage("phase_score_rows", by_phase, missing=missing, rejected=rejected)
    return by_phase


def _validate_ledger_aggregate_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
        "aggregate_validator_ref",
        "ledger_validator_ref",
        "head_sha",
        "commit_range",
        "aggregate_local",
        "lowest_relevant_score",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"ledger_aggregate_refs.{field}")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("ledger_aggregate_refs.head_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("ledger_aggregate_refs.commit_range must match reviewed range")
    if _int_value(section.get("aggregate_local")) != FULL_SCORE:
        rejected.append("ledger_aggregate_refs.aggregate_local must be 100")
    lowest = _mapping(section.get("lowest_relevant_score"))
    if _int_value(lowest.get("score")) != FULL_SCORE:
        rejected.append("ledger_aggregate_refs.lowest_relevant_score.score must be 100")
    return section


def _validate_strict_bhs_run_refs(
    value: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    ledger_aggregate_refs: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in REQUIRED_STRICT_BHS_RUN_REFS:
        if _is_blank(section.get(field)):
            missing.append(f"strict_bhs_run_refs.{field}")
    if section.get("repository_revision") != current_commit_sha:
        rejected.append("strict_bhs_run_refs.repository_revision must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("strict_bhs_run_refs.commit_range must match reviewed range")
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_refs.strict_mode must be true")
    if _int_value(section.get("exit_code")) is None:
        rejected.append("strict_bhs_run_refs.exit_code must be an integer")
    if section.get("aggregate_breakdown_ref") != ledger_aggregate_refs.get(
        "aggregate_breakdown_ref"
    ):
        rejected.append(
            "strict_bhs_run_refs.aggregate_breakdown_ref must match "
            "ledger_aggregate_refs.aggregate_breakdown_ref"
        )
    if section.get("bhs_ledger_ref") != ledger_aggregate_refs.get("bhs_ledger_ref"):
        rejected.append(
            "strict_bhs_run_refs.bhs_ledger_ref must match "
            "ledger_aggregate_refs.bhs_ledger_ref"
        )
    return section


def _validate_product_live_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in ("artifact_ref", "smoke_ref", "review_ref", "status", "reviewed_by"):
        if _is_blank(section.get(field)):
            missing.append(f"product_live_refs.{field}")
    if section.get("status") not in APPROVED_STATUSES:
        rejected.append("product_live_refs.status must be passed or approved")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append("product_live_refs.reviewed_by must be a real reviewer identity")
    return section


def _validate_production_evidence_bundle_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> list[str]:
    section = _mapping(value)
    for field in ("bundle_ref", "review_ref", "status", "reviewed_by", "requirements"):
        if _is_blank(section.get(field)):
            missing.append(f"production_evidence_bundle_refs.{field}")
    if section.get("status") not in APPROVED_STATUSES:
        rejected.append("production_evidence_bundle_refs.status must be passed or approved")
    if _is_fake_identity(str(section.get("reviewed_by", ""))):
        rejected.append(
            "production_evidence_bundle_refs.reviewed_by must be a real reviewer identity"
        )

    requirements = section.get("requirements")
    if not isinstance(requirements, list):
        rejected.append("production_evidence_bundle_refs.requirements must be a list")
        return []

    refs: list[str] = []
    by_requirement: dict[str, Mapping[str, Any]] = {}
    for index, row in enumerate(requirements):
        if not isinstance(row, Mapping):
            rejected.append(
                f"production_evidence_bundle_refs.requirements[{index}] "
                "must be a JSON object"
            )
            continue
        requirement = str(row.get("requirement", "")).strip()
        artifact_ref = str(row.get("artifact_ref", "")).strip()
        if artifact_ref:
            refs.append(artifact_ref)
        if requirement:
            by_requirement[requirement] = row
        prefix = f"production_evidence_bundle_refs.requirements[{index}]"
        for field in ("requirement", "artifact_ref", "status", "reviewed_by"):
            if _is_blank(row.get(field)):
                missing.append(f"{prefix}.{field}")
        if row.get("status") not in APPROVED_STATUSES:
            rejected.append(f"{prefix}.status must be passed or approved")
        if _is_fake_identity(str(row.get("reviewed_by", ""))):
            rejected.append(f"{prefix}.reviewed_by must be a real reviewer identity")

    expected = set(PRODUCTION_EVIDENCE_REQUIREMENTS)
    missing_requirements = sorted(expected - set(by_requirement))
    unexpected = sorted(set(by_requirement) - expected)
    if missing_requirements:
        missing.append(
            "production_evidence_bundle_refs.missing_requirements: "
            + ", ".join(missing_requirements)
        )
    if unexpected:
        rejected.append(
            "production_evidence_bundle_refs.unexpected_requirements: "
            + ", ".join(unexpected)
        )
    return refs


def _validate_independent_manual_review_refs(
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
        "artifact_ref",
        "reviewer_id",
        "independent",
        "separation",
        "reviewed_commit_sha",
        "reviewed_commit_range",
        "evidence_refs",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"independent_manual_review_refs.{field}")

    reviewer = str(section.get("reviewer_id", "")).strip()
    if _is_fake_identity(reviewer):
        rejected.append(
            "independent_manual_review_refs.reviewer_id must be a real reviewer identity"
        )
    if reviewer == implementer_id:
        rejected.append(
            "independent_manual_review_refs.reviewer_id must differ from implementer_id"
        )
    if section.get("independent") is not True:
        rejected.append("independent_manual_review_refs.independent must be true")
    if section.get("separation") not in REVIEW_SEPARATIONS:
        rejected.append(
            "independent_manual_review_refs.separation must be different-model "
            "or different-platform"
        )
    if section.get("reviewed_commit_sha") != current_commit_sha:
        rejected.append(
            "independent_manual_review_refs.reviewed_commit_sha must match current HEAD"
        )
    if section.get("reviewed_commit_range") != current_commit_range:
        rejected.append(
            "independent_manual_review_refs.reviewed_commit_range must match "
            "reviewed range"
        )

    refs = _mapping(section.get("evidence_refs"))
    for field in (
        "aggregate_breakdown",
        "bhs_ledger",
        "strict_bhs_run",
        "product_live",
        "production_evidence_bundle",
        "source_tier",
        "retention",
        "merge_decision",
    ):
        if _is_blank(refs.get(field)):
            missing.append(f"independent_manual_review_refs.evidence_refs.{field}")
    return section


def _validate_source_tier_retention_refs(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any]:
    section = _mapping(value)
    for field in ("source_tier_ref", "source_tier_check_ref", "retention_refs"):
        if _is_blank(section.get(field)):
            missing.append(f"source_tier_retention_refs.{field}")

    retention_refs = _mapping(section.get("retention_refs"))
    for field in REQUIRED_RETENTION_REFS:
        if _is_blank(retention_refs.get(field)):
            missing.append(f"source_tier_retention_refs.retention_refs.{field}")
    if retention_refs.get("status") not in APPROVED_STATUSES:
        rejected.append(
            "source_tier_retention_refs.retention_refs.status must be passed or approved"
        )
    if _is_fake_identity(str(retention_refs.get("reviewed_by", ""))):
        rejected.append(
            "source_tier_retention_refs.retention_refs.reviewed_by must be a "
            "real reviewer identity"
        )
    return section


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
    for field in ("pr_ref", "head_sha", "commit_range", "checks", "approvals"):
        if _is_blank(section.get(field)):
            missing.append(f"pr_check_refs.{field}")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("pr_check_refs.head_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("pr_check_refs.commit_range must match reviewed range")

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
            if check.get("status") not in APPROVED_STATUSES:
                rejected.append(
                    f"pr_check_refs.checks.{check_name}.status must be passed "
                    "or approved"
                )
            if _int_value(check.get("exit_code")) != 0:
                rejected.append(f"pr_check_refs.checks.{check_name}.exit_code must be 0")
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
                f"pr_check_refs.approvals[{index}].reviewer must be a real "
                "reviewer identity"
            )
        if reviewer == implementer_id:
            rejected.append(
                f"pr_check_refs.approvals[{index}].reviewer must differ from "
                "implementer_id"
            )
        if approval.get("independent") is not True:
            rejected.append(
                f"pr_check_refs.approvals[{index}].independent must be true"
            )
        if approval.get("status") not in APPROVED_STATUSES:
            rejected.append(
                f"pr_check_refs.approvals[{index}].status must be passed or approved"
            )
        if _is_blank(approval.get("approval_ref")):
            missing.append(f"pr_check_refs.approvals[{index}].approval_ref")


def _validate_merge_decision_refs(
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
        "decision",
        "decided_by",
        "head_sha",
        "commit_range",
        "evidence_refs",
    ):
        if _is_blank(section.get(field)):
            missing.append(f"merge_decision_refs.{field}")
    if section.get("decision") not in MERGE_DECISIONS:
        rejected.append(
            "merge_decision_refs.decision must be a nonclaiming governance decision"
        )
    decided_by = str(section.get("decided_by", "")).strip()
    if _is_fake_identity(decided_by):
        rejected.append("merge_decision_refs.decided_by must be a real reviewer identity")
    if decided_by == implementer_id:
        rejected.append("merge_decision_refs.decided_by must differ from implementer_id")
    if section.get("head_sha") != current_commit_sha:
        rejected.append("merge_decision_refs.head_sha must match current HEAD")
    if section.get("commit_range") != current_commit_range:
        rejected.append("merge_decision_refs.commit_range must match reviewed range")

    refs = _mapping(section.get("evidence_refs"))
    for field in (
        "strict_bhs_run",
        "ledger_aggregate",
        "manual_review",
        "pr_checks",
        "nonclaimable_boundary",
    ):
        if _is_blank(refs.get(field)):
            missing.append(f"merge_decision_refs.evidence_refs.{field}")
    return section


def _validate_nonclaimable_boundary(
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    section = _mapping(value)
    for flag in REQUIRED_NONCLAIMABLE_FLAGS:
        if flag not in section:
            missing.append(f"nonclaimable_boundary.{flag}")
    _validate_nonclaimable_flag_values(
        "nonclaimable_boundary",
        section,
        rejected=rejected,
    )


def _validate_nonclaimable_flag_values(
    prefix: str,
    section: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    false_flags = (
        "claimable_100",
        "claimable_bhs_100",
        "bhs_100_claimed",
        "current_repo_claimable",
        "final_claimable",
        "helper_claims_current_repo_bhs_100",
        "production_live_evidence_claimed_by_helper",
    )
    for flag in false_flags:
        if section.get(flag) is not False:
            rejected.append(f"{prefix}.{flag} must be false")
    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")
    for flag in (
        "local_only_governance_evidence",
        "requires_external_production_attestation",
        "reject_template_as_evidence",
    ):
        if section.get(flag) is not True:
            rejected.append(f"{prefix}.{flag} must be true")


def _validate_cross_section_refs(
    payload: Mapping[str, Any],
    *,
    phase_rows: Mapping[str, Mapping[str, Any]],
    ledger_aggregate_refs: Mapping[str, Any],
    strict_bhs_run_refs: Mapping[str, Any],
    product_live_refs: Mapping[str, Any],
    production_refs: list[str],
    manual_review_refs: Mapping[str, Any],
    source_tier_retention_refs: Mapping[str, Any],
    merge_decision_refs: Mapping[str, Any],
    rejected: list[str],
) -> None:
    aggregate_ref = ledger_aggregate_refs.get("aggregate_breakdown_ref")
    ledger_ref = ledger_aggregate_refs.get("bhs_ledger_ref")
    strict_ref = strict_bhs_run_refs.get("manifest_ref")
    product_live_ref = product_live_refs.get("artifact_ref")
    production_bundle_ref = _mapping(payload.get("production_evidence_bundle_refs")).get(
        "bundle_ref"
    )
    source_tier_ref = source_tier_retention_refs.get("source_tier_ref")
    retention_ref = _mapping(
        source_tier_retention_refs.get("retention_refs")
    ).get("legal_retention_artifact_bundle_ref")
    merge_decision_ref = merge_decision_refs.get("decision_ref")

    for phase_id, row in phase_rows.items():
        refs = _mapping(row.get("evidence_refs"))
        _require_matching_ref(
            refs.get("aggregate_breakdown"),
            aggregate_ref,
            f"phase_score_rows.{phase_id}.evidence_refs.aggregate_breakdown",
            rejected,
        )
        _require_matching_ref(
            refs.get("bhs_ledger"),
            ledger_ref,
            f"phase_score_rows.{phase_id}.evidence_refs.bhs_ledger",
            rejected,
        )
        _require_matching_ref(
            refs.get("strict_bhs_run"),
            strict_ref,
            f"phase_score_rows.{phase_id}.evidence_refs.strict_bhs_run",
            rejected,
        )
        _require_matching_ref(
            refs.get("production_evidence_bundle"),
            production_bundle_ref,
            f"phase_score_rows.{phase_id}.evidence_refs.production_evidence_bundle",
            rejected,
        )

    strict_refs = _mapping(strict_bhs_run_refs.get("evidence_refs"))
    if strict_refs:
        _require_matching_ref(
            strict_refs.get("product_live"),
            product_live_ref,
            "strict_bhs_run_refs.evidence_refs.product_live",
            rejected,
        )
        _require_matching_ref(
            strict_refs.get("production_evidence_bundle"),
            production_bundle_ref,
            "strict_bhs_run_refs.evidence_refs.production_evidence_bundle",
            rejected,
        )

    manual_refs = _mapping(manual_review_refs.get("evidence_refs"))
    expected_manual_refs = {
        "aggregate_breakdown": aggregate_ref,
        "bhs_ledger": ledger_ref,
        "strict_bhs_run": strict_ref,
        "product_live": product_live_ref,
        "production_evidence_bundle": production_bundle_ref,
        "source_tier": source_tier_ref,
        "retention": retention_ref,
        "merge_decision": merge_decision_ref,
    }
    for field, expected in expected_manual_refs.items():
        _require_matching_ref(
            manual_refs.get(field),
            expected,
            f"independent_manual_review_refs.evidence_refs.{field}",
            rejected,
        )

    production_live_refs = set(
        _string_list(manual_review_refs.get("production_evidence_refs"))
    )
    if production_live_refs and production_live_refs != set(production_refs):
        rejected.append(
            "independent_manual_review_refs.production_evidence_refs must match "
            "production_evidence_bundle_refs requirement refs"
        )

    decision_refs = _mapping(merge_decision_refs.get("evidence_refs"))
    _require_matching_ref(
        decision_refs.get("strict_bhs_run"),
        strict_ref,
        "merge_decision_refs.evidence_refs.strict_bhs_run",
        rejected,
    )
    _require_matching_ref(
        decision_refs.get("ledger_aggregate"),
        ledger_aggregate_refs.get("ledger_delta_ref"),
        "merge_decision_refs.evidence_refs.ledger_aggregate",
        rejected,
    )
    _require_matching_ref(
        decision_refs.get("manual_review"),
        manual_review_refs.get("artifact_ref"),
        "merge_decision_refs.evidence_refs.manual_review",
        rejected,
    )


def _require_matching_ref(
    observed: Any,
    expected: Any,
    label: str,
    rejected: list[str],
) -> None:
    if _is_blank(observed) or _is_blank(expected):
        return
    if observed != expected:
        rejected.append(f"{label} must match {expected}")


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
            if lowered in {
                "claimable_100",
                "claimable_bhs_100",
                "bhs_100_claimed",
                "final_claimable",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true in a template")
            if lowered in {"official_bhs_score", "official_score"} and (
                _int_value(nested) or 0
            ) > 0:
                rejected.append(f"{nested_path} must not be above 0 in a template")
            if lowered == "status" and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim current evidence")
            _reject_template_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_template_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_templates_as_evidence(
    payload: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if payload.get("template_only") is True:
        rejected.append("claim governance packet must not be marked template_only")
    if payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append(
            "template artifact_type cannot be used as claim governance evidence"
        )
    evidence_status = str(payload.get("evidence_status", "")).strip().casefold()
    if "template" in evidence_status:
        rejected.append(
            "template evidence_status cannot be used as claim governance evidence"
        )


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


def _reject_secret_like_values(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_secret_like_values(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_values(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in SECRET_VALUE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain secret-looking material")
                return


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
                "reviewer_id",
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


def _reject_official_score_claims(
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
            if normalized in {"official_score", "official_bhs_score", "bhs_official_score"}:
                number = _int_value(nested)
                if number is not None and number > 0:
                    rejected.append(f"{nested_path} must not claim official score > 0")
            _reject_official_score_claims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_official_score_claims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_claimable_overclaims(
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
            if normalized in {
                "claimable_100",
                "claimable_bhs_100",
                "bhs_100_claimed",
                "current_repo_claimable",
                "final_claimable",
                "helper_claims_current_repo_bhs_100",
            } and nested is True:
                rejected.append(f"{nested_path} must not overclaim BHS 100")
            _reject_claimable_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_claimable_overclaims(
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
            _reject_fake_claim_language(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str):
        for pattern in FAKE_CLAIM_LANGUAGE_PATTERNS:
            if pattern.search(value):
                rejected.append(f"{path} must not contain BHS 100 overclaim language")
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
        "scope": "final_bhs_claim_governance_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": template_shape_valid,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "helper_claims_current_repo_bhs_100": False,
        "remaining_blockers_for_bhs_100": (
            phase49_final_bhs_claim_governance_acceptance_packet_blockers()
        ),
    }


def _packet_result(
    *,
    governance_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
    section_results: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "final_bhs_claim_governance_shape_validation",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "governance_shape_valid": governance_shape_valid,
        "local_only_governance_evidence": True,
        "governance_shape_score": FULL_SCORE if governance_shape_valid else 0,
        "section_results": dict(section_results),
        "missing": missing,
        "rejected": rejected,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "helper_claims_current_repo_bhs_100": False,
        "production_or_live_evidence_claimed_by_helper": False,
        "remaining_blockers_for_bhs_100": (
            phase49_final_bhs_claim_governance_acceptance_packet_blockers()
        ),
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


def _path_is_ref_like(path: str) -> bool:
    lowered = path.casefold()
    return any(fragment in lowered for fragment in REF_KEY_FRAGMENTS)


def _has_bad_ref_fragment(value: str) -> bool:
    normalized = value.strip().casefold().replace("\\", "/")
    return any(fragment in normalized for fragment in BAD_REF_FRAGMENTS)
