"""PHASE-29 product E2E dual-smoke acceptance packet validation.

This module validates the local JSON shape for a PHASE-29 product E2E lane
acceptance packet that binds a deployed/demo E2E artifact to a non-mock
live-smoke artifact. It is deliberately fail-closed: it rejects templates,
placeholders, mock smoke proof, stale commit bindings, self-review, missing
PR/check/aggregate/ledger refs, and official-BHS overclaims. It does not
dereference artifacts, authenticate reviewers, run product E2E, run live smoke,
or raise official BHS.
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass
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
    "phase29_product_e2e_dual_smoke_acceptance_packet_template"
)
PACKET_ARTIFACT_TYPE = "phase29_product_e2e_dual_smoke_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = (
    "phase29.product_e2e_dual_smoke_acceptance_packet_template.v1"
)
PACKET_SCHEMA_VERSION = "phase29.product_e2e_dual_smoke_acceptance_packet.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "local_acceptance_shape_only"
CURRENT_PRODUCT_E2E_SCORE_CONTEXT = 50

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "deployed_demo_e2e_artifact",
    "non_mock_live_smoke_artifact",
    "strict_bhs_run_linkage",
    "reviewer_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "nonclaimable_boundaries",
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
REQUIRED_DEPLOYED_E2E_FIELDS = (
    "status",
    "environment",
    "artifact_ref",
    "artifact_sha256",
    "deployment_ref",
    "deployment_sha256",
    "demo_entrypoint_ref",
    "demo_entrypoint_sha256",
    "e2e_command_ref",
    "e2e_command_sha256",
    "e2e_transcript_ref",
    "e2e_transcript_sha256",
    "request_response_bundle_ref",
    "request_response_bundle_sha256",
    "coverage_ref",
    "coverage_sha256",
    "review_ref",
    "review_sha256",
    "reviewed",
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
    "non_mock_assertion_ref",
    "non_mock_assertion_sha256",
    "smoke_command_ref",
    "smoke_command_sha256",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "request_response_artifact_ref",
    "request_response_artifact_sha256",
    "review_ref",
    "review_sha256",
    "mock_runtime",
    "live_request_executed",
    "request_response_artifacts_reviewed",
)
REQUIRED_STRICT_BHS_FIELDS = (
    "status",
    "strict_mode",
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "command_sha256",
    "result_ref",
    "result_sha256",
    "exit_code",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "official_bhs_score",
    "claimable_100",
    "current_head_sha",
    "reviewed_commit_range",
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
    "implementer_id",
    "no_self_review",
    "reviewed_at",
    "review_status",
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
    "current_head_sha",
    "reviewed_commit_range",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "branch_ref",
    "head_sha",
    "commit_range",
    "hosted_ci_check_ref",
    "hosted_ci_check_sha256",
    "strict_bhk_gate_ref",
    "strict_bhk_gate_sha256",
    "pr_body_validation_ref",
    "pr_body_validation_sha256",
    "required_checks_passed",
)
REQUIRED_BOUNDARY_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "product_e2e_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "helper_claims_deployed_demo_e2e_success",
    "helper_claims_non_mock_live_smoke_success",
    "template_is_evidence",
    "local_shape_validation_can_raise_official_bhs",
    "real_deployed_demo_e2e_reviewed",
    "real_non_mock_live_smoke_reviewed",
    "independent_review_accepted",
)

SECTION_REQUIRED_FIELDS = {
    "review_subject": REQUIRED_REVIEW_SUBJECT_FIELDS,
    "deployed_demo_e2e_artifact": REQUIRED_DEPLOYED_E2E_FIELDS,
    "non_mock_live_smoke_artifact": REQUIRED_LIVE_SMOKE_FIELDS,
    "strict_bhs_run_linkage": REQUIRED_STRICT_BHS_FIELDS,
    "reviewer_refs": REQUIRED_REVIEWER_FIELDS,
    "aggregate_ledger_refs": REQUIRED_AGGREGATE_LEDGER_FIELDS,
    "pr_check_refs": REQUIRED_PR_CHECK_FIELDS,
    "nonclaimable_boundaries": REQUIRED_BOUNDARY_FIELDS,
}

TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_STATUSES = frozenset(
    {
        "local_acceptance_shape_only",
        "real_ref_supplied_shape_only",
        "review_refs_supplied_shape_only",
        "shape_ready_for_external_review",
    }
)
REVIEW_STATUSES = frozenset(
    {
        "external_review_pending",
        "reviewed_with_blockers",
        "shape_reviewed_nonclaiming",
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
    {"fixture_provider", "mock_openai", "mock_provider", "sample_provider"}
)
MOCK_MODEL_IDS = frozenset({"edc-local-smoke", "fixture-model", "mock-model"})
FORBIDDEN_SECRET_KEYS = frozenset(
    {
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
        "private_key",
        "raw_secret",
        "refresh_token",
        "secret",
        "secret_value",
        "session_key",
        "token",
    }
)
ALLOWED_SECRET_GUARD_KEYS = frozenset(
    {"contains_secret_values", "secret_scan_ref", "secret_scan_sha256"}
)
PLACEHOLDER_MARKERS = (
    "<",
    ">",
    "placeholder",
    "template://",
    "docs/evidence-templates",
    ".template.",
)
LOCALHOST_MARKERS = (
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
)
FINAL_PROOF_MARKERS = (
    "fixture",
    "mock",
    "sample",
    "stub",
    "fake",
)
HEX_SHA_256 = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
HEX_SHA_40 = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
FAKE_CLAIM_LANGUAGE_PATTERN = re.compile(
    r"\b(accepted|approved|claimable|score[-_ ]?100|bhs[-_ ]?100)\b",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-29 product E2E dual-smoke acceptance validation is local shape-only.",
    "A real reviewed deployed/demo product E2E artifact must be supplied.",
    "A real reviewed non-mock live-smoke artifact must be supplied.",
    "Product E2E and live-smoke request/response transcripts need reviewed "
    "digests and redaction proof.",
    "Current HEAD and reviewed range must bind review subject, strict bhs-run, "
    "aggregate/ledger, PR, and check refs.",
    "Reviewer identity, authority, independence, and separation refs must be "
    "externally authenticated.",
    "PR/check, aggregate, BHS ledger, and strict BHK gate refs must be current.",
    "This helper cannot claim production/live proof, official BHS movement, "
    "or BHS 100.",
)


@dataclass(frozen=True)
class ProductE2EDualSmokeAcceptancePacketResult:
    """Structured fail-closed result for PHASE-29 local shape validation."""

    phase: str
    artifact_type: str | None
    schema_version: str | None
    template_shape_valid: bool
    packet_shape_valid: bool
    acceptance_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    deployed_demo_e2e_artifact_ref: str
    non_mock_live_smoke_artifact_ref: str
    reviewer_id: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    missing: list[str]
    rejected: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "artifact_type": self.artifact_type,
            "schema_version": self.schema_version,
            "template_shape_valid": self.template_shape_valid,
            "packet_shape_valid": self.packet_shape_valid,
            "acceptance_refs_complete": self.acceptance_refs_complete,
            "current_head_sha": self.current_head_sha,
            "reviewed_commit_range": self.reviewed_commit_range,
            "deployed_demo_e2e_artifact_ref": (
                self.deployed_demo_e2e_artifact_ref
            ),
            "non_mock_live_smoke_artifact_ref": (
                self.non_mock_live_smoke_artifact_ref
            ),
            "reviewer_id": self.reviewer_id,
            "aggregate_breakdown_ref": self.aggregate_breakdown_ref,
            "bhs_ledger_ref": self.bhs_ledger_ref,
            "pr_ref": self.pr_ref,
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "product_e2e_score_context": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
            "helper_claims_deployed_demo_e2e_success": False,
            "helper_claims_non_mock_live_smoke_success": False,
            "helper_claims_production_or_live_evidence": False,
            "helper_verifies_artifact_existence": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "remaining_blockers_for_bhs_100": (
                phase29_product_e2e_dual_smoke_acceptance_packet_blockers()
            ),
            "missing": self.missing,
            "rejected": self.rejected,
        }


def phase29_product_e2e_dual_smoke_acceptance_packet_contract() -> dict[str, Any]:
    """Return the nonclaiming PHASE-29 product E2E packet contract."""

    return {
        "phase": PHASE_ID,
        "scope": "product_e2e_dual_smoke_acceptance_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "brutal_honesty_kit": BRUTAL_HONESTY_KIT_NAME,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            key: list(value) for key, value in SECTION_REQUIRED_FIELDS.items()
        },
        "requires_deployed_demo_e2e_artifact_refs": True,
        "requires_non_mock_live_smoke_artifact_refs": True,
        "requires_current_head_binding": True,
        "requires_current_range_binding": True,
        "requires_reviewer_identity_authority_separation_refs": True,
        "requires_pr_check_refs": True,
        "requires_aggregate_breakdown_refs": True,
        "requires_bhs_ledger_refs": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_as_evidence": True,
        "rejects_mock_live_smoke": True,
        "rejects_self_review": True,
        "rejects_production_live_overclaims": True,
        "rejects_official_bhs_overclaims": True,
        "shells_out": False,
        "uses_or_records_credentials": False,
        "dereferences_artifacts": False,
        "authenticates_reviewers": False,
        "runs_product_e2e": False,
        "runs_live_smoke": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "claiming_statuses_rejected": sorted(CLAIMING_STATUSES),
        "remaining_blockers_for_bhs_100": (
            phase29_product_e2e_dual_smoke_acceptance_packet_blockers()
        ),
    }


def phase29_product_e2e_dual_smoke_acceptance_packet_summary(
    payload: Mapping[str, Any] | None = None,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Return a concise nonclaiming PHASE-29 helper summary."""

    packet_shape_valid = False
    if payload is not None:
        packet_shape_valid = validate_product_e2e_dual_smoke_acceptance_packet(
            payload,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            implementer_id=implementer_id,
        )["packet_shape_valid"]
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_ready_for_external_review"
            if packet_shape_valid
            else "missing_or_invalid_shape"
        ),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "helper_claims_deployed_demo_e2e_success": False,
        "helper_claims_non_mock_live_smoke_success": False,
        "helper_claims_production_or_live_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase29_product_e2e_dual_smoke_acceptance_packet_blockers()
        ),
    }


def phase29_product_e2e_dual_smoke_acceptance_packet_template() -> dict[str, Any]:
    """Return a fresh non-evidence PHASE-29 product E2E packet template."""

    return deepcopy(_TEMPLATE_PACKET)


def load_product_e2e_dual_smoke_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a PHASE-29 product E2E packet template file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_product_e2e_dual_smoke_acceptance_packet(payload)


def load_product_e2e_dual_smoke_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Load and validate a PHASE-29 product E2E acceptance packet JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_product_e2e_dual_smoke_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def validate_product_e2e_dual_smoke_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    implementer_id: str | None = None,
) -> dict[str, Any]:
    """Validate a PHASE-29 template or supplied packet shape.

    A valid packet only proves local structure. Real deployed/demo product E2E
    evidence, real non-mock live-smoke evidence, and independent review remain
    missing unless those external refs are supplied and authenticated outside
    this helper.
    """

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            template_shape_valid=False,
            packet_shape_valid=False,
            missing=[],
            rejected=["PHASE-29 product E2E dual-smoke packet must be an object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    _validate_required_fields(payload, missing)
    _reject_secret_like_keys(payload, rejected)
    _validate_brutal_honesty_kit(payload, rejected)
    _validate_nonclaimable_boundaries(payload, rejected)

    artifact_type = _str(payload.get("artifact_type"))
    schema_version = _str(payload.get("schema_version"))
    if _str(payload.get("phase_id")) != PHASE_ID:
        rejected.append("phase_id must be PHASE-29")

    if artifact_type == TEMPLATE_ARTIFACT_TYPE:
        _validate_template_packet(payload, rejected)
        return _result(
            payload=payload,
            template_shape_valid=not missing and not rejected,
            packet_shape_valid=False,
            missing=missing,
            rejected=rejected,
        )

    if artifact_type != PACKET_ARTIFACT_TYPE:
        rejected.append(
            "product E2E dual-smoke acceptance packet template must not be "
            "used as evidence"
        )
    if schema_version != PACKET_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {PACKET_SCHEMA_VERSION}")
    _validate_real_packet(
        payload,
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    packet_shape_valid = not missing and not rejected
    return _result(
        payload=payload,
        template_shape_valid=False,
        packet_shape_valid=packet_shape_valid,
        missing=missing,
        rejected=rejected,
    )


def phase29_product_e2e_dual_smoke_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain until real external PHASE-29 evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_required_fields(payload: Mapping[str, Any], missing: list[str]) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if field not in payload:
            missing.append(field)
    for section_name, fields in SECTION_REQUIRED_FIELDS.items():
        section = _mapping(payload.get(section_name))
        if not section:
            missing.append(section_name)
            continue
        for field in fields:
            if field not in section:
                missing.append(f"{section_name}.{field}")
    bhk = _mapping(payload.get("brutal_honesty_kit"))
    if not bhk:
        missing.append("brutal_honesty_kit")
    else:
        for field in REQUIRED_BHK_FIELDS:
            if field not in bhk:
                missing.append(f"brutal_honesty_kit.{field}")


def _validate_template_packet(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _str(payload.get("schema_version")) != TEMPLATE_SCHEMA_VERSION:
        rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
    if payload.get("template_only") is not True:
        rejected.append("template_only must be true for template packets")
    if _str(payload.get("evidence_status")) != TEMPLATE_EVIDENCE_STATUS:
        rejected.append("evidence_status must be template_non_evidence")

    for section_name in SECTION_REQUIRED_FIELDS:
        section = _mapping(payload.get(section_name))
        status = _str(section.get("status"))
        if status and status not in TEMPLATE_STATUSES:
            rejected.append(f"{section_name}.status must be a template status")


def _validate_real_packet(
    payload: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    implementer_id: str | None,
) -> None:
    if payload.get("template_only") is not False:
        rejected.append("template_only must be false for supplied packets")
    evidence_status = _str(payload.get("evidence_status"))
    if evidence_status in CLAIMING_STATUSES:
        rejected.append("evidence_status must not claim PHASE-29 completion")
    elif evidence_status != PACKET_EVIDENCE_STATUS:
        rejected.append("evidence_status must be local_acceptance_shape_only")

    _validate_statuses(payload, rejected)
    _validate_review_subject(
        _mapping(payload.get("review_subject")),
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_deployed_demo_e2e(
        _mapping(payload.get("deployed_demo_e2e_artifact")),
        rejected,
    )
    _validate_non_mock_live_smoke(
        _mapping(payload.get("non_mock_live_smoke_artifact")),
        rejected,
    )
    _validate_strict_bhs_linkage(
        _mapping(payload.get("strict_bhs_run_linkage")),
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_reviewer_refs(
        _mapping(payload.get("reviewer_refs")),
        rejected,
        implementer_id=implementer_id,
    )
    _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        rejected,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )
    _validate_remaining_blockers(payload, rejected)


def _validate_statuses(payload: Mapping[str, Any], rejected: list[str]) -> None:
    for section_name in SECTION_REQUIRED_FIELDS:
        if section_name in {"review_subject", "nonclaimable_boundaries"}:
            continue
        section = _mapping(payload.get(section_name))
        status = _str(section.get("status"))
        if status in TEMPLATE_STATUSES:
            rejected.append(f"{section_name}.status must not be a template status")
        elif status in CLAIMING_STATUSES:
            rejected.append(f"{section_name}.status must not claim acceptance")
        elif status and status not in PACKET_STATUSES | REVIEW_STATUSES:
            rejected.append(f"{section_name}.status is not accepted")


def _validate_review_subject(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    _require_commit_sha("review_subject.current_head_sha", section, rejected)
    _require_commit_range("review_subject.reviewed_commit_range", section, rejected)
    if _str(section.get("binding_status")) in TEMPLATE_STATUSES:
        rejected.append("review_subject.binding_status must not be a template status")
    _reject_fake_claim_language(
        "review_subject.binding_status",
        section.get("binding_status"),
        rejected,
    )
    _reject_stale_binding(
        "review_subject.current_head_sha",
        section.get("current_head_sha"),
        current_commit_sha,
        rejected,
    )
    _reject_stale_binding(
        "review_subject.reviewed_commit_range",
        section.get("reviewed_commit_range"),
        current_commit_range,
        rejected,
    )


def _validate_deployed_demo_e2e(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if _str(section.get("environment")) not in DEPLOYED_DEMO_ENVIRONMENTS:
        rejected.append(
            "deployed_demo_e2e_artifact.environment must be an accepted "
            "deployed/demo environment"
        )
    if section.get("reviewed") is not True:
        rejected.append("deployed_demo_e2e_artifact.reviewed must be true")
    _validate_ref_and_digest_fields("deployed_demo_e2e_artifact", section, rejected)
    for field in (
        "artifact_ref",
        "deployment_ref",
        "demo_entrypoint_ref",
        "e2e_transcript_ref",
        "request_response_bundle_ref",
        "coverage_ref",
        "review_ref",
    ):
        _reject_localhost_ref(
            f"deployed_demo_e2e_artifact.{field}",
            section.get(field),
            rejected,
        )


def _validate_non_mock_live_smoke(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    provider_id = _str(section.get("provider_id"))
    model_id = _str(section.get("model_id"))
    if provider_id in MOCK_PROVIDER_IDS or _contains_final_proof_marker(provider_id):
        rejected.append(
            "non_mock_live_smoke_artifact.provider_id must not be mock, "
            "fixture, sample, stub, or fake"
        )
    if model_id in MOCK_MODEL_IDS or _contains_final_proof_marker(model_id):
        rejected.append(
            "non_mock_live_smoke_artifact.model_id must not be a mock or "
            "fixture model"
        )
    if section.get("mock_runtime") is not False:
        rejected.append("non_mock_live_smoke_artifact.mock_runtime must be false")
    if section.get("live_request_executed") is not True:
        rejected.append(
            "non_mock_live_smoke_artifact.live_request_executed must be true"
        )
    if section.get("request_response_artifacts_reviewed") is not True:
        rejected.append(
            "non_mock_live_smoke_artifact.request_response_artifacts_reviewed "
            "must be true"
        )
    _validate_ref_and_digest_fields("non_mock_live_smoke_artifact", section, rejected)
    for field in (
        "artifact_ref",
        "runtime_ref",
        "smoke_command_ref",
        "smoke_transcript_ref",
        "request_response_artifact_ref",
        "review_ref",
    ):
        _reject_localhost_ref(
            f"non_mock_live_smoke_artifact.{field}",
            section.get(field),
            rejected,
        )
        _reject_mock_ref(
            f"non_mock_live_smoke_artifact.{field}",
            section.get(field),
            rejected,
        )


def _validate_strict_bhs_linkage(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    if section.get("strict_mode") is not True:
        rejected.append("strict_bhs_run_linkage.strict_mode must be true")
    if section.get("claimable_100") is not False:
        rejected.append("strict_bhs_run_linkage.claimable_100 must be false")
    if _score(section.get("official_bhs_score")) not in (None, 0):
        rejected.append("strict_bhs_run_linkage.official_bhs_score must be 0")
    if _score(section.get("production_live_score")) not in (None, 0):
        rejected.append("strict_bhs_run_linkage.production_live_score must be 0")
    if _score(section.get("product_e2e_score")) not in (
        None,
        CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
    ):
        rejected.append(
            "strict_bhs_run_linkage.product_e2e_score must stay at the current "
            "nonclaiming context"
        )
    _reject_stale_binding(
        "strict_bhs_run_linkage.current_head_sha",
        section.get("current_head_sha"),
        current_commit_sha,
        rejected,
    )
    _reject_stale_binding(
        "strict_bhs_run_linkage.reviewed_commit_range",
        section.get("reviewed_commit_range"),
        current_commit_range,
        rejected,
    )
    _validate_ref_and_digest_fields("strict_bhs_run_linkage", section, rejected)


def _validate_reviewer_refs(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    implementer_id: str | None,
) -> None:
    reviewer_id = _str(section.get("reviewer_id"))
    candidate_id = _str(section.get("implementer_id"))
    if _str(section.get("review_status")) not in REVIEW_STATUSES:
        rejected.append("reviewer_refs.review_status must be nonclaiming")
    if section.get("no_self_review") is not True:
        rejected.append("reviewer_refs.no_self_review must be true")
    if reviewer_id and candidate_id and reviewer_id == candidate_id:
        rejected.append("reviewer_refs.reviewer_id must not match implementer_id")
    if implementer_id and reviewer_id == implementer_id:
        rejected.append("reviewer_refs.reviewer_id must not match current worker")
    _validate_ref_and_digest_fields("reviewer_refs", section, rejected)


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    if section.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")
    _reject_stale_binding(
        "aggregate_ledger_refs.current_head_sha",
        section.get("current_head_sha"),
        current_commit_sha,
        rejected,
    )
    _reject_stale_binding(
        "aggregate_ledger_refs.reviewed_commit_range",
        section.get("reviewed_commit_range"),
        current_commit_range,
        rejected,
    )
    _validate_ref_and_digest_fields("aggregate_ledger_refs", section, rejected)


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    rejected: list[str],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
) -> None:
    if section.get("required_checks_passed") is not True:
        rejected.append("pr_check_refs.required_checks_passed must be true")
    _reject_stale_binding(
        "pr_check_refs.head_sha",
        section.get("head_sha"),
        current_commit_sha,
        rejected,
    )
    _reject_stale_binding(
        "pr_check_refs.commit_range",
        section.get("commit_range"),
        current_commit_range,
        rejected,
    )
    _validate_ref_and_digest_fields("pr_check_refs", section, rejected)
    pr_ref = _str(section.get("pr_ref"))
    parsed = urlparse(pr_ref)
    if not parsed.scheme and not pr_ref.startswith("branch:"):
        rejected.append("pr_check_refs.pr_ref must be a URL or branch ref")


def _validate_nonclaimable_boundaries(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    section = _mapping(payload.get("nonclaimable_boundaries"))
    expected_false = (
        "claimable_100",
        "claimable_bhs_100",
        "product_e2e_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "helper_claims_deployed_demo_e2e_success",
        "helper_claims_non_mock_live_smoke_success",
        "template_is_evidence",
        "local_shape_validation_can_raise_official_bhs",
        "real_deployed_demo_e2e_reviewed",
        "real_non_mock_live_smoke_reviewed",
        "independent_review_accepted",
    )
    if _score(section.get("official_bhs_score")) not in (None, 0):
        rejected.append("nonclaimable_boundaries.official_bhs_score must be 0")
    for field in expected_false:
        if section.get(field) is not False:
            rejected.append(f"nonclaimable_boundaries.{field} must be false")


def _validate_brutal_honesty_kit(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    bhk = _mapping(payload.get("brutal_honesty_kit"))
    if _str(bhk.get("name")) != BRUTAL_HONESTY_KIT_NAME:
        rejected.append("brutal_honesty_kit.name must be Brutal Honesty Kit")
    if _str(bhk.get("version")) != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append("brutal_honesty_kit.version must be 3.7.1")


def _validate_remaining_blockers(
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    blockers = payload.get("remaining_blockers")
    if not isinstance(blockers, list) or not blockers:
        rejected.append("remaining_blockers must list unresolved PHASE-29 blockers")
        return
    blocker_text = " ".join(_str(item).lower() for item in blockers)
    for required_phrase in (
        "deployed/demo",
        "non-mock live-smoke",
        "independent review",
    ):
        if required_phrase not in blocker_text:
            rejected.append(
                f"remaining_blockers must acknowledge {required_phrase} is missing"
            )


def _validate_ref_and_digest_fields(
    prefix: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field, value in section.items():
        if field.endswith("_sha256"):
            _require_sha256(f"{prefix}.{field}", value, rejected)
        elif field.endswith("_ref"):
            _reject_bad_ref(f"{prefix}.{field}", value, rejected)
        elif field in {"current_head_sha", "head_sha"}:
            _require_commit_sha(f"{prefix}.{field}", section, rejected)
        elif field in {"reviewed_commit_range", "commit_range"}:
            _require_commit_range(f"{prefix}.{field}", section, rejected)
        elif field == "closure_statement":
            _reject_fake_claim_language(f"{prefix}.{field}", value, rejected)


def _require_sha256(field_name: str, value: Any, rejected: list[str]) -> None:
    if not HEX_SHA_256.fullmatch(_str(value)):
        rejected.append(f"{field_name} must be a 64-character hex SHA-256")


def _require_commit_sha(
    field_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    field = field_name.rsplit(".", 1)[-1]
    if not HEX_SHA_40.fullmatch(_str(section.get(field))):
        rejected.append(f"{field_name} must be a 40-character hex commit SHA")


def _require_commit_range(
    field_name: str,
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    field = field_name.rsplit(".", 1)[-1]
    value = _str(section.get(field))
    parts = value.split("..")
    if len(parts) != 2 or not all(HEX_SHA_40.fullmatch(part) for part in parts):
        rejected.append(f"{field_name} must be <base-sha>..<head-sha>")


def _reject_stale_binding(
    field_name: str,
    actual: Any,
    expected: str | None,
    rejected: list[str],
) -> None:
    if expected is not None and _str(actual) != expected:
        rejected.append(f"{field_name} does not match current review binding")


def _reject_bad_ref(field_name: str, value: Any, rejected: list[str]) -> None:
    text = _str(value)
    if not text:
        rejected.append(f"{field_name} must reference a real current artifact")
        return
    lowered = text.lower()
    if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
        rejected.append(f"{field_name} must not reference a template or placeholder")


def _reject_localhost_ref(field_name: str, value: Any, rejected: list[str]) -> None:
    lowered = _str(value).lower()
    if any(marker in lowered for marker in LOCALHOST_MARKERS):
        rejected.append(f"{field_name} must not reference localhost-only proof")


def _reject_mock_ref(field_name: str, value: Any, rejected: list[str]) -> None:
    if _contains_final_proof_marker(_str(value)):
        rejected.append(
            f"{field_name} must not reference mock, fixture, sample, stub, "
            "or fake proof"
        )


def _reject_fake_claim_language(
    field_name: str,
    value: Any,
    rejected: list[str],
) -> None:
    if FAKE_CLAIM_LANGUAGE_PATTERN.search(_str(value)):
        rejected.append(f"{field_name} must not contain fake BHS 100 claim language")


def _reject_secret_like_keys(payload: Any, rejected: list[str], path: str = "") -> None:
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            key_text = _str(key).lower()
            child_path = f"{path}.{key}" if path else _str(key)
            if key_text in FORBIDDEN_SECRET_KEYS and key_text not in (
                ALLOWED_SECRET_GUARD_KEYS
            ):
                rejected.append(f"{child_path} must not appear in evidence metadata")
            _reject_secret_like_keys(value, rejected, child_path)
    elif isinstance(payload, list):
        for index, item in enumerate(payload):
            _reject_secret_like_keys(item, rejected, f"{path}[{index}]")


def _contains_final_proof_marker(value: str) -> bool:
    lowered = value.lower()
    normalized = lowered.replace("non-mock", "").replace("non_mock", "")
    return any(marker in normalized for marker in FINAL_PROOF_MARKERS)


def _score(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None




def _str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _result(
    *,
    payload: Mapping[str, Any],
    template_shape_valid: bool,
    packet_shape_valid: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    deployed = _mapping(payload.get("deployed_demo_e2e_artifact"))
    smoke = _mapping(payload.get("non_mock_live_smoke_artifact"))
    review = _mapping(payload.get("reviewer_refs"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_check = _mapping(payload.get("pr_check_refs"))
    subject = _mapping(payload.get("review_subject"))
    return ProductE2EDualSmokeAcceptancePacketResult(
        phase=PHASE_ID,
        artifact_type=_str(payload.get("artifact_type")) or None,
        schema_version=_str(payload.get("schema_version")) or None,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=packet_shape_valid,
        current_head_sha=_str(subject.get("current_head_sha")),
        reviewed_commit_range=_str(subject.get("reviewed_commit_range")),
        deployed_demo_e2e_artifact_ref=_str(deployed.get("artifact_ref")),
        non_mock_live_smoke_artifact_ref=_str(smoke.get("artifact_ref")),
        reviewer_id=_str(review.get("reviewer_id")),
        aggregate_breakdown_ref=_str(aggregate.get("aggregate_breakdown_ref")),
        bhs_ledger_ref=_str(aggregate.get("bhs_ledger_ref")),
        pr_ref=_str(pr_check.get("pr_ref")),
        missing=missing,
        rejected=rejected,
    ).as_dict()


_TEMPLATE_PACKET: dict[str, Any] = {
    "artifact_type": TEMPLATE_ARTIFACT_TYPE,
    "schema_version": TEMPLATE_SCHEMA_VERSION,
    "phase_id": PHASE_ID,
    "template_only": True,
    "evidence_status": TEMPLATE_EVIDENCE_STATUS,
    "template_notice": (
        "This PHASE-29 product E2E dual-smoke acceptance packet is a "
        "template only. It is not deployed/demo evidence, non-mock "
        "live-smoke evidence, independent review, or claimable BHS 100 proof."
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
    "deployed_demo_e2e_artifact": {
        "status": "template_required",
        "environment": "deployed_demo",
        "artifact_ref": "<reviewed-deployed-demo-e2e-artifact-ref>",
        "artifact_sha256": "<sha256-of-deployed-demo-e2e-artifact>",
        "deployment_ref": "<reviewed-deployment-ref>",
        "deployment_sha256": "<sha256-of-reviewed-deployment>",
        "demo_entrypoint_ref": "<reviewed-demo-entrypoint-ref>",
        "demo_entrypoint_sha256": "<sha256-of-demo-entrypoint>",
        "e2e_command_ref": "<product-e2e-command-ref>",
        "e2e_command_sha256": "<sha256-of-product-e2e-command>",
        "e2e_transcript_ref": "<redacted-product-e2e-transcript-ref>",
        "e2e_transcript_sha256": "<sha256-of-product-e2e-transcript>",
        "request_response_bundle_ref": "<request-response-bundle-ref>",
        "request_response_bundle_sha256": "<sha256-of-request-response-bundle>",
        "coverage_ref": "<reviewed-product-surface-coverage-ref>",
        "coverage_sha256": "<sha256-of-product-surface-coverage>",
        "review_ref": "<reviewed-product-e2e-review-ref>",
        "review_sha256": "<sha256-of-product-e2e-review>",
        "reviewed": False,
    },
    "non_mock_live_smoke_artifact": {
        "status": "template_required",
        "artifact_ref": "<reviewed-non-mock-live-smoke-artifact-ref>",
        "artifact_sha256": "<sha256-of-non-mock-live-smoke-artifact>",
        "provider_id": "<provider-id>",
        "model_id": "<approved-non-mock-model-id>",
        "runtime_ref": "<reviewed-runtime-ref>",
        "runtime_sha256": "<sha256-of-runtime-proof>",
        "model_provenance_ref": "<reviewed-model-provenance-ref>",
        "model_provenance_sha256": "<sha256-of-model-provenance>",
        "non_mock_assertion_ref": "<reviewed-non-mock-assertion-ref>",
        "non_mock_assertion_sha256": "<sha256-of-non-mock-assertion>",
        "smoke_command_ref": "<live-smoke-command-ref>",
        "smoke_command_sha256": "<sha256-of-live-smoke-command>",
        "smoke_transcript_ref": "<redacted-live-smoke-transcript-ref>",
        "smoke_transcript_sha256": "<sha256-of-live-smoke-transcript>",
        "request_response_artifact_ref": "<live-smoke-request-response-ref>",
        "request_response_artifact_sha256": "<sha256-of-request-response>",
        "review_ref": "<reviewed-live-smoke-review-ref>",
        "review_sha256": "<sha256-of-live-smoke-review>",
        "mock_runtime": False,
        "live_request_executed": False,
        "request_response_artifacts_reviewed": False,
    },
    "strict_bhs_run_linkage": {
        "status": "template_required",
        "strict_mode": True,
        "manifest_ref": "<strict-bhs-run-manifest-ref>",
        "manifest_sha256": "<sha256-of-strict-bhs-run-manifest>",
        "command_ref": "<strict-bhs-run-command-ref>",
        "command_sha256": "<sha256-of-strict-bhs-run-command>",
        "result_ref": "<strict-bhs-run-result-ref>",
        "result_sha256": "<sha256-of-strict-bhs-run-result>",
        "exit_code": 1,
        "local_score": 100,
        "product_e2e_score": CURRENT_PRODUCT_E2E_SCORE_CONTEXT,
        "production_live_score": 0,
        "official_bhs_score": 0,
        "claimable_100": False,
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
    },
    "reviewer_refs": {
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
        "implementer_id": "<implementer-id>",
        "no_self_review": False,
        "reviewed_at": "<iso-8601-timestamp>",
        "review_status": "external_review_pending",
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
        "current_head_sha": "<current-head-sha>",
        "reviewed_commit_range": "<base-sha>..<current-head-sha>",
        "refs_bind_current_commit": False,
    },
    "pr_check_refs": {
        "status": "template_required",
        "pr_ref": "<current-pr-or-branch-ref>",
        "branch_ref": "<current-branch-ref>",
        "head_sha": "<current-head-sha>",
        "commit_range": "<base-sha>..<current-head-sha>",
        "hosted_ci_check_ref": "<hosted-ci-check-ref>",
        "hosted_ci_check_sha256": "<sha256-of-hosted-ci-check>",
        "strict_bhk_gate_ref": "<strict-bhk-gate-ref>",
        "strict_bhk_gate_sha256": "<sha256-of-strict-bhk-gate>",
        "pr_body_validation_ref": "<pr-body-validation-ref>",
        "pr_body_validation_sha256": "<sha256-of-pr-body-validation>",
        "required_checks_passed": False,
    },
    "nonclaimable_boundaries": {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "product_e2e_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_claims_deployed_demo_e2e_success": False,
        "helper_claims_non_mock_live_smoke_success": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_deployed_demo_e2e_reviewed": False,
        "real_non_mock_live_smoke_reviewed": False,
        "independent_review_accepted": False,
    },
    "remaining_blockers": list(BHS_100_BLOCKERS),
}
