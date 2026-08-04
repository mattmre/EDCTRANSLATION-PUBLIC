"""PHASE-29 product E2E current-HEAD acceptance packet validation.

This module validates a local JSON shape that binds a reviewed deployed-demo
product E2E artifact and a reviewed non-mock live-smoke artifact to the same
current HEAD, reviewed range, strict bhs-run, aggregate/ledger refs, PR/check
refs, and independent reviewer refs. It is intentionally fail-closed and
nonclaiming: it does not dereference artifacts, run smoke tests, authenticate
reviewers, or raise official BHS.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-29"
TEMPLATE_ARTIFACT_TYPE = (
    "phase29_product_e2e_current_head_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase29_product_e2e_current_head_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase29.product_e2e_current_head_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = (
    "phase29.product_e2e_current_head_acceptance_packet.v1"
)

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 80

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "deployed_demo_artifact_refs",
    "live_smoke_artifact_refs",
    "command_transcript_digest_refs",
    "strict_bhs_run_linkage",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_acceptance_refs",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "current_head_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_DEPLOYED_DEMO_FIELDS = (
    "status",
    "environment",
    "artifact_ref",
    "artifact_sha256",
    "deployment_ref",
    "deployment_sha256",
    "entrypoint_ref",
    "entrypoint_sha256",
    "request_response_bundle_ref",
    "request_response_bundle_sha256",
    "surface_coverage_ref",
    "surface_coverage_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "reviewer_ref",
    "reviewer_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "artifact_reviewed",
)
REQUIRED_LIVE_SMOKE_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "provider_id",
    "model_id",
    "runtime_ref",
    "runtime_sha256",
    "model_provenance_ref",
    "model_provenance_sha256",
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "non_mock_assertion_ref",
    "non_mock_assertion_sha256",
    "reviewer_ref",
    "reviewer_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "mock_runtime",
    "non_mock_runtime",
    "live_request_executed",
    "request_response_artifacts_reviewed",
)
REQUIRED_COMMAND_FIELDS = (
    "status",
    "product_e2e_command_ref",
    "product_e2e_command_sha256",
    "product_e2e_transcript_ref",
    "product_e2e_transcript_sha256",
    "live_smoke_command_ref",
    "live_smoke_command_sha256",
    "live_smoke_transcript_ref",
    "live_smoke_transcript_sha256",
    "strict_bhs_command_ref",
    "strict_bhs_command_sha256",
    "strict_bhs_transcript_ref",
    "strict_bhs_transcript_sha256",
    "transcript_bundle_ref",
    "transcript_bundle_sha256",
    "redaction_review_ref",
    "redaction_review_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "captured_at",
    "command_digest_matches_artifacts",
    "transcripts_redacted",
)
REQUIRED_STRICT_BHS_FIELDS = (
    "status",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "result_ref",
    "result_sha256",
    "command_ref",
    "command_sha256",
    "current_head_sha",
    "reviewed_commit_range",
    "evidence_artifact_refs",
    "includes_deployed_demo_artifact",
    "includes_live_smoke_artifact",
    "exit_code",
    "product_e2e_score",
    "official_bhs_score",
    "claimable_100",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "aggregate_review_ref",
    "aggregate_review_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_delta_ref",
    "ledger_delta_sha256",
    "refs_bind_current_commit",
    "current_head_sha",
    "reviewed_commit_range",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "head_sha",
    "reviewed_commit_range",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "pr_body_validation_ref",
    "pr_body_validation_sha256",
    "checks_bind_current_commit",
    "required_checks_passed",
)
REQUIRED_REVIEWER_FIELDS = (
    "status",
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewer_identity_sha256",
    "reviewer_authority_ref",
    "reviewer_authority_sha256",
    "reviewer_independence_ref",
    "reviewer_independence_sha256",
    "reviewer_separation_ref",
    "reviewer_separation_sha256",
    "authority_current_as_of",
    "reviewed_at",
    "current_head_sha",
    "reviewed_commit_range",
    "implementer_id",
    "independent",
    "no_self_review",
    "reviewer_accepts_shape_only",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "product_e2e_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "helper_claims_deployed_demo_e2e_success",
    "helper_claims_non_mock_live_smoke_success",
    "helper_verifies_artifact_existence",
    "local_shape_validation_can_raise_official_bhs",
    "template_is_evidence",
    "real_deployed_demo_e2e_reviewed",
    "real_non_mock_live_smoke_reviewed",
    "independent_review_accepted",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "deployed_demo_artifact_refs": REQUIRED_DEPLOYED_DEMO_FIELDS,
    "live_smoke_artifact_refs": REQUIRED_LIVE_SMOKE_FIELDS,
    "command_transcript_digest_refs": REQUIRED_COMMAND_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_STRICT_BHS_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "reviewer_acceptance_refs": REQUIRED_REVIEWER_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

REF_FIELDS_BY_SECTION = {
    "deployed_demo_artifact_refs": (
        "artifact_ref",
        "deployment_ref",
        "entrypoint_ref",
        "request_response_bundle_ref",
        "surface_coverage_ref",
        "redaction_review_ref",
        "reviewer_ref",
    ),
    "live_smoke_artifact_refs": (
        "artifact_ref",
        "runtime_ref",
        "model_provenance_ref",
        "request_artifact_ref",
        "response_artifact_ref",
        "non_mock_assertion_ref",
        "reviewer_ref",
    ),
    "command_transcript_digest_refs": (
        "product_e2e_command_ref",
        "product_e2e_transcript_ref",
        "live_smoke_command_ref",
        "live_smoke_transcript_ref",
        "strict_bhs_command_ref",
        "strict_bhs_transcript_ref",
        "transcript_bundle_ref",
        "redaction_review_ref",
    ),
    "strict_bhs_run_linkage": ("manifest_ref", "result_ref", "command_ref"),
    "aggregate_ledger_refs": (
        "aggregate_breakdown_ref",
        "aggregate_review_ref",
        "bhs_ledger_ref",
        "ledger_delta_ref",
    ),
    "pr_check_refs": (
        "pr_ref",
        "branch_ref",
        "hosted_ci_check_ref",
        "strict_bhk_gate_ref",
        "pr_body_validation_ref",
    ),
    "reviewer_acceptance_refs": (
        "reviewer_identity_ref",
        "reviewer_authority_ref",
        "reviewer_independence_ref",
        "reviewer_separation_ref",
    ),
}

HEAD_RANGE_FIELDS_BY_SECTION = {
    "review_subject": ("current_head_sha", "reviewed_commit_range"),
    "deployed_demo_artifact_refs": ("current_head_sha", "reviewed_commit_range"),
    "live_smoke_artifact_refs": ("current_head_sha", "reviewed_commit_range"),
    "command_transcript_digest_refs": ("current_head_sha", "reviewed_commit_range"),
    "strict_bhs_run_linkage": ("current_head_sha", "reviewed_commit_range"),
    "aggregate_ledger_refs": ("current_head_sha", "reviewed_commit_range"),
    "pr_check_refs": ("head_sha", "reviewed_commit_range"),
    "reviewer_acceptance_refs": ("current_head_sha", "reviewed_commit_range"),
}

TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {
        "external_review_pending",
        "real_ref_supplied",
        "review_refs_supplied_shape_only",
        "shape_ready_for_external_review",
    }
)
DEPLOYED_DEMO_ENVIRONMENTS = frozenset(
    {"approved_demo", "deployed_demo", "deployed_product", "reviewed_demo"}
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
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
)
MOCK_PROVIDER_IDS = frozenset(
    {"fake", "fixture_provider", "mock", "mock_openai", "mock_provider"}
)
MOCK_MODEL_IDS = frozenset(
    {"demo-model", "edc-local-smoke", "fixture-model", "mock-model"}
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "apikey",
        "auth_token",
        "authorization",
        "bearer",
        "bearer_token",
        "client_secret",
        "cookie",
        "credential",
        "credentials",
        "id_token",
        "password",
        "passwd",
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_key",
        "secret_value",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset(
    {"contains_secret_values", "secret_scan_ref", "secret_scan_sha256"}
)
SECRET_VALUE_MARKERS = (
    "-----BEGIN " "PRIVATE KEY-----",
    "AKIA",
    "Bearer ",
    "ghp_",
    "sk-",
    "xoxb-",
)
PLACEHOLDER_MARKERS = ("<", ">", "placeholder", "replace-me", "tbd", "todo")
CLAIM_TEXT_MARKERS = (
    "claimable_100=true",
    "bhs 100 achieved",
    "claimable bhs 100 achieved",
    "official bhs 100 achieved",
    "live proof accepted",
    "production complete",
    "production completion claimed",
    "production validated",
    "score100",
    "score_100",
)
SHA256_RE = re.compile(r"^(?:sha256:)?[0-9a-fA-F]{64}$")
SHA40_RE = re.compile(r"^[0-9a-fA-F]{40}$")

BHS_100_BLOCKERS = (
    "PHASE-29 current-HEAD acceptance validation is local shape-only.",
    "A real reviewed deployed/demo product E2E artifact must be supplied and "
    "bound to the current HEAD.",
    "A real reviewed non-mock live-smoke artifact must be supplied and bound "
    "to the same current HEAD.",
    "Product E2E, live-smoke, and strict bhs-run command transcripts need "
    "reviewed SHA-256 digests and redaction proof.",
    "Strict bhs-run linkage must include both deployed-demo and live-smoke "
    "artifacts for the same reviewed range.",
    "Aggregate breakdown, BHS ledger, PR, required check, and strict BHK gate "
    "refs must be current and externally accepted.",
    "Independent reviewer identity, authority, separation, and no-self-review "
    "refs must be externally authenticated.",
    "This helper cannot claim production/live proof, official BHS movement, "
    "or BHS 100.",
)


@dataclass(frozen=True)
class ProductE2ECurrentHeadAcceptancePacketResult:
    """Structured fail-closed result for PHASE-29 current-HEAD validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    current_head_acceptance_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    deployed_demo_artifact_ref: str
    live_smoke_artifact_ref: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_id: str
    official_bhs_score: int
    product_e2e_score_context: int
    claimable_100: bool
    claimable_bhs_100: bool
    helper_claims_deployed_demo_e2e_success: bool
    helper_claims_non_mock_live_smoke_success: bool
    helper_verifies_artifact_existence: bool
    local_shape_validation_can_raise_official_bhs: bool
    missing: list[str]
    rejected: list[str]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase29_product_e2e_current_head_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-29 current-HEAD acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "product_e2e_current_head_acceptance_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields)
            for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "requires_deployed_demo_artifact": True,
        "requires_non_mock_live_smoke_artifact": True,
        "requires_command_transcript_digests": True,
        "requires_strict_bhs_run_linkage": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_head_and_range": True,
        "requires_independent_reviewer_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders": True,
        "rejects_mock_live_smoke": True,
        "rejects_stale_current_head": True,
        "rejects_secret_like_values": True,
        "rejects_official_bhs_or_bhs100_overclaims": True,
        "runs_product_e2e": False,
        "runs_live_smoke": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "official_bhs_score": 0,
        "product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase29_product_e2e_current_head_acceptance_packet_blockers()
        ),
    }


def phase29_product_e2e_current_head_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real external PHASE-29 evidence exists."""

    return list(BHS_100_BLOCKERS)


def phase29_product_e2e_current_head_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-29 current-HEAD packet template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_product_e2e_current_head_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-29 current-HEAD packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_product_e2e_current_head_acceptance_packet_template(payload)


def validate_product_e2e_current_head_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in non-evidence PHASE-29 packet template."""

    return _validate(payload, mode="template")


def validate_product_e2e_current_head_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-29 current-HEAD packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase29_product_e2e_current_head_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a compact nonclaiming summary for a supplied packet."""

    result = validate_product_e2e_current_head_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_review"
            if result["packet_shape_valid"]
            else "blocked"
        ),
        "packet_shape_valid": result["packet_shape_valid"],
        "current_head_acceptance_refs_complete": result[
            "current_head_acceptance_refs_complete"
        ],
        "current_head_sha": result["current_head_sha"],
        "reviewed_commit_range": result["reviewed_commit_range"],
        "deployed_demo_artifact_ref": result["deployed_demo_artifact_ref"],
        "live_smoke_artifact_ref": result["live_smoke_artifact_ref"],
        "strict_bhs_run_manifest_ref": result["strict_bhs_run_manifest_ref"],
        "aggregate_breakdown_ref": result["aggregate_breakdown_ref"],
        "bhs_ledger_ref": result["bhs_ledger_ref"],
        "pr_ref": result["pr_ref"],
        "reviewer_id": result["reviewer_id"],
        "official_bhs_score": 0,
        "product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "missing_count": len(result["missing"]),
        "rejected_count": len(result["rejected"]),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str | None = None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            scope=f"phase29_product_e2e_current_head_{mode}_validation",
            template_shape_valid=False,
            packet_shape_valid=False,
            refs_complete=False,
            missing=[],
            rejected=["PHASE-29 current-HEAD acceptance packet must be an object"],
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(
        _mapping(payload.get("brutal_honesty_kit")),
        missing=missing,
        rejected=rejected,
    )

    sections: dict[str, Mapping[str, Any]] = {}
    for section_name, required_fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        sections[section_name] = section
        _require_fields(section, required_fields, section_name, missing=missing)

    _reject_secret_like_metadata(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_claim_text(payload, rejected=rejected)

    if mode == "template":
        _validate_template_sections(sections, rejected=rejected)
    else:
        _reject_packet_placeholders(payload, rejected=rejected)
        _validate_packet_sections(
            sections,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
            rejected=rejected,
        )
        _validate_remaining_blockers(payload.get("remaining_blockers"), rejected)

    valid = not missing and not rejected
    return _result(
        payload=payload,
        scope=f"phase29_product_e2e_current_head_{mode}_validation",
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        refs_complete=mode == "packet" and valid,
        missing=missing,
        rejected=rejected,
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload or _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"
    expected_status = (
        TEMPLATE_EVIDENCE_STATUS if mode == "template" else PACKET_EVIDENCE_STATUS
    )

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == TEMPLATE_EVIDENCE_STATUS
    ):
        rejected.append(
            "product E2E current-HEAD acceptance packet template must not be "
            "used as evidence"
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
    if _is_claiming_status(payload.get("evidence_status")):
        rejected.append("evidence_status must not claim PHASE-29 completion")


def _validate_bhk(
    section: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in ("name", "version"):
        if _is_blank(section.get(field)):
            missing.append(f"brutal_honesty_kit.{field}")
    if section.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if section.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_template_sections(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, section in sections.items():
        status = section.get("status")
        if status and status not in TEMPLATE_STATUSES:
            rejected.append(f"{section_name}.status must be a template status")
        for field, value in section.items():
            if field.endswith("_ref") or field.endswith("_sha256"):
                if isinstance(value, str) and not _is_placeholder(value):
                    rejected.append(f"template {section_name}.{field} must be a placeholder")
            if field in {"current_head_sha", "head_sha", "reviewed_commit_range"}:
                if isinstance(value, str) and not _is_placeholder(value):
                    rejected.append(f"template {section_name}.{field} must be a placeholder")
        if section_name == "review_subject":
            if section.get("binding_status") != "template_required":
                rejected.append("review_subject.binding_status must be template_required")
            generated_at = _text(section.get("generated_at"))
            if generated_at and not _is_placeholder(generated_at):
                rejected.append("template review_subject.generated_at must be a placeholder")


def _validate_packet_sections(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    _validate_review_subject(
        sections.get("review_subject", {}),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    for section_name, (head_field, range_field) in HEAD_RANGE_FIELDS_BY_SECTION.items():
        _validate_head_range(
            sections.get(section_name, {}),
            section_name=section_name,
            head_field=head_field,
            range_field=range_field,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )
    for section_name, section in sections.items():
        _validate_status(section_name, section.get("status"), rejected=rejected)
        _validate_digest_fields(section, section_name, rejected=rejected)
    _validate_ref_fields(sections, rejected=rejected)
    _validate_deployed_demo(sections.get("deployed_demo_artifact_refs", {}), rejected)
    _validate_live_smoke(sections.get("live_smoke_artifact_refs", {}), rejected)
    _validate_command_transcripts(
        sections.get("command_transcript_digest_refs", {}),
        rejected,
    )
    _validate_strict_bhs_linkage(
        sections.get("strict_bhs_run_linkage", {}),
        deployed_ref=_text(
            sections.get("deployed_demo_artifact_refs", {}).get("artifact_ref")
        ),
        live_ref=_text(sections.get("live_smoke_artifact_refs", {}).get("artifact_ref")),
        rejected=rejected,
    )
    _validate_aggregate_ledger(
        sections.get("aggregate_ledger_refs", {}),
        rejected,
    )
    _validate_pr_checks(sections.get("pr_check_refs", {}), rejected)
    _validate_reviewer(
        sections.get("reviewer_acceptance_refs", {}),
        implementer_id=implementer_id,
        rejected=rejected,
    )
    _validate_guardrails(sections.get("claimability_guardrails", {}), rejected)


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if section.get("binding_status") != "current_head_range_bound_shape_only":
        rejected.append(
            "review_subject.binding_status must be current_head_range_bound_shape_only"
        )
    _validate_timestamp(section, "generated_at", "review_subject", rejected)
    _validate_head_range(
        section,
        section_name="review_subject",
        head_field="current_head_sha",
        range_field="reviewed_commit_range",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )


def _validate_deployed_demo(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("environment") not in DEPLOYED_DEMO_ENVIRONMENTS:
        rejected.append("deployed_demo_artifact_refs.environment is not a deployed demo")
    _require_true(section, "artifact_reviewed", "deployed_demo_artifact_refs", rejected)


def _validate_live_smoke(section: Mapping[str, Any], rejected: list[str]) -> None:
    provider_id = _text(section.get("provider_id")).casefold()
    model_id = _text(section.get("model_id")).casefold()
    if provider_id in MOCK_PROVIDER_IDS or _contains_mock_token(provider_id):
        rejected.append("live_smoke_artifact_refs.provider_id must not be mock or fake")
    if model_id in MOCK_MODEL_IDS or _contains_mock_token(model_id):
        rejected.append(
            "live_smoke_artifact_refs.model_id must not be a mock or fixture model"
        )
    _require_false(section, "mock_runtime", "live_smoke_artifact_refs", rejected)
    _require_true(section, "non_mock_runtime", "live_smoke_artifact_refs", rejected)
    _require_true(section, "live_request_executed", "live_smoke_artifact_refs", rejected)
    _require_true(
        section,
        "request_response_artifacts_reviewed",
        "live_smoke_artifact_refs",
        rejected,
    )


def _validate_command_transcripts(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(
        section,
        "command_digest_matches_artifacts",
        "command_transcript_digest_refs",
        rejected,
    )
    _require_true(
        section,
        "transcripts_redacted",
        "command_transcript_digest_refs",
        rejected,
    )
    _validate_timestamp(
        section,
        "captured_at",
        "command_transcript_digest_refs",
        rejected,
    )


def _validate_strict_bhs_linkage(
    section: Mapping[str, Any],
    *,
    deployed_ref: str,
    live_ref: str,
    rejected: list[str],
) -> None:
    _require_true(section, "strict_mode", "strict_bhs_run_linkage", rejected)
    _require_true(
        section,
        "includes_deployed_demo_artifact",
        "strict_bhs_run_linkage",
        rejected,
    )
    _require_true(
        section,
        "includes_live_smoke_artifact",
        "strict_bhs_run_linkage",
        rejected,
    )
    _require_false(section, "claimable_100", "strict_bhs_run_linkage", rejected)
    if section.get("official_bhs_score") != 0:
        rejected.append("strict_bhs_run_linkage.official_bhs_score must be 0")
    if section.get("product_e2e_score") != CURRENT_PRODUCT_E2E_SCORE_CONTEXT:
        rejected.append(
            "strict_bhs_run_linkage.product_e2e_score must match current "
            "PHASE-29 score context"
        )
    if section.get("exit_code") != 1:
        rejected.append("strict_bhs_run_linkage.exit_code must remain blocked at 1")
    refs = section.get("evidence_artifact_refs")
    if not isinstance(refs, list) or not refs:
        rejected.append("strict_bhs_run_linkage.evidence_artifact_refs must be non-empty")
        return
    text_refs = {_text(ref) for ref in refs}
    if deployed_ref and deployed_ref not in text_refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include "
            "the deployed-demo artifact ref"
        )
    if live_ref and live_ref not in text_refs:
        rejected.append(
            "strict_bhs_run_linkage.evidence_artifact_refs must include "
            "the non-mock live-smoke artifact ref"
        )
    for ref in text_refs:
        reason = _disallowed_ref_reason(ref)
        if reason:
            rejected.append(f"strict_bhs_run_linkage.evidence_artifact_refs {reason}")


def _validate_aggregate_ledger(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    _require_true(section, "refs_bind_current_commit", "aggregate_ledger_refs", rejected)


def _validate_pr_checks(section: Mapping[str, Any], rejected: list[str]) -> None:
    _require_true(section, "checks_bind_current_commit", "pr_check_refs", rejected)
    _require_true(section, "required_checks_passed", "pr_check_refs", rejected)
    pr_ref = _text(section.get("pr_ref"))
    parsed = urlparse(pr_ref)
    if not parsed.scheme and not pr_ref.startswith("branch:"):
        rejected.append("pr_check_refs.pr_ref must be a URL or branch ref")


def _validate_reviewer(
    section: Mapping[str, Any],
    *,
    implementer_id: str | None,
    rejected: list[str],
) -> None:
    _require_true(section, "independent", "reviewer_acceptance_refs", rejected)
    _require_true(section, "no_self_review", "reviewer_acceptance_refs", rejected)
    _require_true(
        section,
        "reviewer_accepts_shape_only",
        "reviewer_acceptance_refs",
        rejected,
    )
    reviewer_id = _text(section.get("reviewer_id"))
    packet_implementer = _text(section.get("implementer_id"))
    if reviewer_id and packet_implementer and reviewer_id == packet_implementer:
        rejected.append("reviewer_acceptance_refs.reviewer_id must differ from implementer_id")
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_acceptance_refs.reviewer_id must not match current worker")
    _validate_timestamp(
        section,
        "authority_current_as_of",
        "reviewer_acceptance_refs",
        rejected,
    )
    _validate_timestamp(section, "reviewed_at", "reviewer_acceptance_refs", rejected)


def _validate_guardrails(section: Mapping[str, Any], rejected: list[str]) -> None:
    if section.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "product_e2e_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_claims_deployed_demo_e2e_success",
        "helper_claims_non_mock_live_smoke_success",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "template_is_evidence",
        "real_deployed_demo_e2e_reviewed",
        "real_non_mock_live_smoke_reviewed",
        "independent_review_accepted",
    ):
        _require_false(section, field, "claimability_guardrails", rejected)


def _validate_status(prefix: str, value: Any, *, rejected: list[str]) -> None:
    status = _text(value)
    if status and status not in PACKET_STATUSES:
        rejected.append(f"{prefix}.status must be one of {sorted(PACKET_STATUSES)}")
    if _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim passed/approved/score100")


def _validate_head_range(
    section: Mapping[str, Any],
    *,
    section_name: str,
    head_field: str,
    range_field: str,
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    head = _text(section.get(head_field))
    commit_range = _text(section.get(range_field))
    if head and not SHA40_RE.fullmatch(head):
        rejected.append(f"{section_name}.{head_field} must be a 40-character hex SHA")
    if head and head != current_commit_sha:
        rejected.append(f"{section_name}.{head_field} does not match current HEAD")
    if commit_range and commit_range != current_commit_range:
        rejected.append(f"{section_name}.{range_field} does not match reviewed range")
    if commit_range and ".." not in commit_range:
        rejected.append(f"{section_name}.{range_field} must be <base-sha>..<head-sha>")
    if commit_range and ".." in commit_range:
        base = _range_base(commit_range)
        if not SHA40_RE.fullmatch(base):
            rejected.append(
                f"{section_name}.{range_field} base must be a 40-character hex SHA"
            )
    if commit_range and _range_head(commit_range) != head:
        rejected.append(f"{section_name}.{range_field} must end at {head_field}")


def _validate_ref_fields(
    sections: Mapping[str, Mapping[str, Any]],
    *,
    rejected: list[str],
) -> None:
    for section_name, fields in REF_FIELDS_BY_SECTION.items():
        section = sections.get(section_name, {})
        for field in fields:
            value = _text(section.get(field))
            if not value:
                continue
            reason = _disallowed_ref_reason(value)
            if reason:
                rejected.append(f"{section_name}.{field} {reason}")
            if not _has_ref_scheme(value):
                rejected.append(
                    f"{section_name}.{field} must be a structured evidence ref or URL"
                )


def _validate_digest_fields(
    section: Mapping[str, Any],
    section_name: str,
    *,
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256") and not _is_sha256(value):
            rejected.append(f"{section_name}.{field} must be SHA-256")


def _validate_remaining_blockers(value: Any, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")
        return
    text = " ".join(_text(item).casefold() for item in value)
    for phrase in (
        "deployed/demo",
        "non-mock live-smoke",
        "strict bhs-run",
        "aggregate",
        "ledger",
        "pr/check",
        "independent review",
    ):
        if phrase not in text:
            rejected.append(f"remaining_blockers must acknowledge {phrase}")


def _reject_packet_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_packet_placeholders(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_packet_placeholders(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packet")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            lowered = str(key).casefold()
            if lowered in _boolean_claim_keys() and child is True:
                rejected.append(f"{child_path} must not be true")
            if lowered in _score_claim_keys() and child == 100:
                rejected.append(f"{child_path} must not be 100")
            if _is_status_key(lowered) and _is_claiming_status(child):
                rejected.append(f"{child_path} must not claim passed/approved status")
            _reject_recursive_overclaims(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_recursive_overclaims(child, rejected=rejected, path=f"{path}[{index}]")


def _reject_claim_text(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            _reject_claim_text(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_claim_text(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str):
        lowered = value.casefold()
        if any(marker in lowered for marker in CLAIM_TEXT_MARKERS):
            rejected.append(f"{path} contains fake BHS 100 or claimable wording")


def _reject_secret_like_metadata(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            key_text = str(key)
            child_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or any(token in lowered for token in FORBIDDEN_SECRET_KEYS)
            ):
                rejected.append(f"{child_path} must not contain secret-like keys")
            _reject_secret_like_metadata(child, rejected=rejected, path=child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_secret_like_metadata(child, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and any(marker in value for marker in SECRET_VALUE_MARKERS):
        rejected.append(f"{path} must not contain secret-like values")


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if field not in payload:
            missing.append(f"{prefix}.{field}")


def _section(
    payload: Mapping[str, Any],
    name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    if name not in payload:
        missing.append(name)
        return None
    section = payload[name]
    if not isinstance(section, Mapping):
        rejected.append(f"{name} must be a JSON object")
        return None
    return section


def _require_true(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not True:
        rejected.append(f"{section_name}.{field} must be true")


def _require_false(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    if section.get(field) is not False:
        rejected.append(f"{section_name}.{field} must be false")


def _validate_timestamp(
    section: Mapping[str, Any],
    field: str,
    section_name: str,
    rejected: list[str],
) -> None:
    value = _text(section.get(field))
    if not value:
        return
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        rejected.append(f"{section_name}.{field} must be ISO-8601")


def _has_ref_scheme(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme in {"artifact", "branch", "evidence", "https", "review"}:
        return True
    return value.startswith("out/") or value.startswith("docs/")


def _disallowed_ref_reason(value: str) -> str:
    lowered = value.strip().casefold()
    if not lowered:
        return ""
    if _is_placeholder(value):
        return "must not contain placeholders"
    if ".template." in lowered or "evidence-templates" in lowered:
        return "must not reference a template"
    if lowered.startswith("file://"):
        return "must not use local file refs"
    if "localhost" in lowered or "127.0.0.1" in lowered or "::1" in lowered:
        return "must not use localhost-only refs"
    normalized = lowered.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    if tokens & {"fake", "fixture", "mock", "sample", "stub"}:
        return "must not reference mock, fixture, sample, stub, or fake proof"
    return ""


def _contains_mock_token(value: str) -> bool:
    normalized = value.replace("non-mock", "nonruntime").replace(
        "non_mock",
        "nonruntime",
    )
    tokens = {token for token in re.split(r"[^a-z0-9]+", normalized) if token}
    return bool(tokens & {"fake", "fixture", "mock", "sample", "stub"})


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and bool(SHA256_RE.fullmatch(value))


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




def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _range_base(value: str) -> str:
    return value.split("..", maxsplit=1)[0].strip()


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_deployed_demo_e2e_success",
        "helper_claims_non_mock_live_smoke_success",
        "helper_claims_production_or_live_evidence",
        "independent_review_accepted",
        "official_bhs_100_claimed",
        "product_e2e_bhs_100_claimed",
        "production_live_bhs_100_claimed",
        "production_or_live_evidence_claimed",
        "production_or_live_bhs_claimed",
        "real_deployed_demo_e2e_reviewed",
        "real_non_mock_live_smoke_reviewed",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "local_score",
        "official_bhs_score",
        "official_bhs_score_claimed",
        "official_score",
        "phase29_score",
        "product_e2e_score",
        "production_live_score",
        "production_live_score_claimed",
    }


def _result(
    *,
    payload: Mapping[str, Any],
    scope: str,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    refs_complete: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    subject = _mapping(payload.get("review_subject"))
    deployed = _mapping(payload.get("deployed_demo_artifact_refs"))
    live = _mapping(payload.get("live_smoke_artifact_refs"))
    strict = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    reviewer = _mapping(payload.get("reviewer_acceptance_refs"))
    return ProductE2ECurrentHeadAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        current_head_acceptance_refs_complete=refs_complete,
        current_head_sha=_text(subject.get("current_head_sha")),
        reviewed_commit_range=_text(subject.get("reviewed_commit_range")),
        deployed_demo_artifact_ref=_text(deployed.get("artifact_ref")),
        live_smoke_artifact_ref=_text(live.get("artifact_ref")),
        strict_bhs_run_manifest_ref=_text(strict.get("manifest_ref")),
        aggregate_breakdown_ref=_text(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_text(aggregate.get("bhs_ledger_ref")),
        pr_ref=_text(pr_checks.get("pr_ref")),
        reviewer_id=_text(reviewer.get("reviewer_id")),
        official_bhs_score=0,
        product_e2e_score_context=CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        claimable_100=False,
        claimable_bhs_100=False,
        helper_claims_deployed_demo_e2e_success=False,
        helper_claims_non_mock_live_smoke_success=False,
        helper_verifies_artifact_existence=False,
        local_shape_validation_can_raise_official_bhs=False,
        missing=missing,
        rejected=rejected,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-29 product E2E current-HEAD acceptance packet is a "
        "template only. It is not deployed/demo evidence, non-mock live-smoke "
        "evidence, independent review, or claimable BHS 100 proof."
    ),
    "brutal_honesty_kit": {
        "name": BRUTAL_HONESTY_KIT_NAME,
        "version": BRUTAL_HONESTY_KIT_VERSION,
    },
    "review_subject": {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "<current-branch>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "generated_at": "<iso-8601-timestamp>",
        "binding_status": "template_required",
    },
    "deployed_demo_artifact_refs": {
        "status": "template_required",
        "environment": "deployed_demo",
        "artifact_ref": "<reviewed-deployed-demo-product-e2e-artifact-ref>",
        "artifact_sha256": "<sha256-of-deployed-demo-product-e2e-artifact>",
        "deployment_ref": "<reviewed-deployment-ref>",
        "deployment_sha256": "<sha256-of-reviewed-deployment>",
        "entrypoint_ref": "<reviewed-entrypoint-ref>",
        "entrypoint_sha256": "<sha256-of-entrypoint-proof>",
        "request_response_bundle_ref": "<request-response-bundle-ref>",
        "request_response_bundle_sha256": "<sha256-of-request-response-bundle>",
        "surface_coverage_ref": "<surface-coverage-ref>",
        "surface_coverage_sha256": "<sha256-of-surface-coverage>",
        "redaction_review_ref": "<redaction-review-ref>",
        "redaction_review_sha256": "<sha256-of-redaction-review>",
        "reviewer_ref": "<product-e2e-reviewer-ref>",
        "reviewer_sha256": "<sha256-of-product-e2e-reviewer-record>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "artifact_reviewed": False,
    },
    "live_smoke_artifact_refs": {
        "status": "template_required",
        "artifact_ref": "<reviewed-non-mock-live-smoke-artifact-ref>",
        "artifact_sha256": "<sha256-of-non-mock-live-smoke-artifact>",
        "provider_id": "<provider-id>",
        "model_id": "<approved-non-mock-model-id>",
        "runtime_ref": "<reviewed-runtime-ref>",
        "runtime_sha256": "<sha256-of-runtime-proof>",
        "model_provenance_ref": "<reviewed-model-provenance-ref>",
        "model_provenance_sha256": "<sha256-of-model-provenance>",
        "request_artifact_ref": "<redacted-live-smoke-request-artifact-ref>",
        "request_artifact_sha256": "<sha256-of-live-smoke-request-artifact>",
        "response_artifact_ref": "<redacted-live-smoke-response-artifact-ref>",
        "response_artifact_sha256": "<sha256-of-live-smoke-response-artifact>",
        "non_mock_assertion_ref": "<reviewed-non-mock-assertion-ref>",
        "non_mock_assertion_sha256": "<sha256-of-non-mock-assertion>",
        "reviewer_ref": "<live-smoke-reviewer-ref>",
        "reviewer_sha256": "<sha256-of-live-smoke-reviewer-record>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "mock_runtime": False,
        "non_mock_runtime": False,
        "live_request_executed": False,
        "request_response_artifacts_reviewed": False,
    },
    "command_transcript_digest_refs": {
        "status": "template_required",
        "product_e2e_command_ref": "<product-e2e-command-ref>",
        "product_e2e_command_sha256": "<sha256-of-product-e2e-command>",
        "product_e2e_transcript_ref": "<redacted-product-e2e-transcript-ref>",
        "product_e2e_transcript_sha256": "<sha256-of-product-e2e-transcript>",
        "live_smoke_command_ref": "<live-smoke-command-ref>",
        "live_smoke_command_sha256": "<sha256-of-live-smoke-command>",
        "live_smoke_transcript_ref": "<redacted-live-smoke-transcript-ref>",
        "live_smoke_transcript_sha256": "<sha256-of-live-smoke-transcript>",
        "strict_bhs_command_ref": "<strict-bhs-run-command-ref>",
        "strict_bhs_command_sha256": "<sha256-of-strict-bhs-run-command>",
        "strict_bhs_transcript_ref": "<redacted-strict-bhs-run-transcript-ref>",
        "strict_bhs_transcript_sha256": "<sha256-of-strict-bhs-run-transcript>",
        "transcript_bundle_ref": "<command-transcript-bundle-ref>",
        "transcript_bundle_sha256": "<sha256-of-command-transcript-bundle>",
        "redaction_review_ref": "<command-redaction-review-ref>",
        "redaction_review_sha256": "<sha256-of-command-redaction-review>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "captured_at": "<iso-8601-timestamp>",
        "command_digest_matches_artifacts": False,
        "transcripts_redacted": False,
    },
    "strict_bhs_run_linkage": {
        "status": "template_required",
        "strict_mode": True,
        "manifest_ref": "<strict-bhs-run-manifest-ref>",
        "manifest_sha256": "<sha256-of-strict-bhs-run-manifest>",
        "result_ref": "<strict-bhs-run-result-ref>",
        "result_sha256": "<sha256-of-strict-bhs-run-result>",
        "command_ref": "<strict-bhs-run-command-ref>",
        "command_sha256": "<sha256-of-strict-bhs-run-command>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "evidence_artifact_refs": [
            "<reviewed-deployed-demo-product-e2e-artifact-ref>",
            "<reviewed-non-mock-live-smoke-artifact-ref>",
        ],
        "includes_deployed_demo_artifact": False,
        "includes_live_smoke_artifact": False,
        "exit_code": 1,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "official_bhs_score": 0,
        "claimable_100": False,
    },
    "aggregate_ledger_refs": {
        "status": "template_required",
        "aggregate_breakdown_ref": "<current-aggregate-breakdown-ref>",
        "aggregate_breakdown_sha256": "<sha256-of-aggregate-breakdown>",
        "aggregate_review_ref": "<aggregate-review-ref>",
        "aggregate_review_sha256": "<sha256-of-aggregate-review>",
        "bhs_ledger_ref": "<current-bhs-ledger-ref>",
        "bhs_ledger_sha256": "<sha256-of-bhs-ledger>",
        "ledger_delta_ref": "<ledger-delta-ref>",
        "ledger_delta_sha256": "<sha256-of-ledger-delta>",
        "refs_bind_current_commit": False,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<current-pr-or-branch-ref>",
        "branch_ref": "<current-branch-ref>",
        "head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "hosted_ci_check_ref": "<hosted-ci-check-ref>",
        "hosted_ci_check_sha256": "<sha256-of-hosted-ci-check>",
        "strict_bhk_gate_ref": "<strict-bhk-gate-ref>",
        "strict_bhk_gate_sha256": "<sha256-of-strict-bhk-gate>",
        "pr_body_validation_ref": "<pr-body-validation-ref>",
        "pr_body_validation_sha256": "<sha256-of-pr-body-validation>",
        "checks_bind_current_commit": False,
        "required_checks_passed": False,
    },
    "reviewer_acceptance_refs": {
        "status": "template_required",
        "reviewer_id": "<independent-reviewer-id>",
        "reviewer_identity_ref": "<reviewer-identity-ref>",
        "reviewer_identity_sha256": "<sha256-of-reviewer-identity>",
        "reviewer_authority_ref": "<reviewer-authority-ref>",
        "reviewer_authority_sha256": "<sha256-of-reviewer-authority>",
        "reviewer_independence_ref": "<reviewer-independence-ref>",
        "reviewer_independence_sha256": "<sha256-of-reviewer-independence>",
        "reviewer_separation_ref": "<reviewer-separation-ref>",
        "reviewer_separation_sha256": "<sha256-of-reviewer-separation>",
        "authority_current_as_of": "<iso-8601-timestamp>",
        "reviewed_at": "<iso-8601-timestamp>",
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "implementer_id": "<implementer-id>",
        "independent": False,
        "no_self_review": False,
        "reviewer_accepts_shape_only": False,
    },
    "claimability_guardrails": {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "product_e2e_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_deployed_demo_e2e_success": False,
        "helper_claims_non_mock_live_smoke_success": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "real_deployed_demo_e2e_reviewed": False,
        "real_non_mock_live_smoke_reviewed": False,
        "independent_review_accepted": False,
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
