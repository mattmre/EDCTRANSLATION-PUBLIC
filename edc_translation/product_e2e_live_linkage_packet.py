"""PHASE-29 product E2E/live-smoke linkage packet validators.

This module validates a local, shape-only PHASE-29 packet that links deployed
product E2E refs with live-smoke refs, surface coverage, current revision
binding, strict bhs-run refs, aggregate/ledger refs, PR/check refs, and reviewer
refs. It does not read artifacts, authenticate reviewers, execute smoke tests,
or raise any official BHS score.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-29"
TEMPLATE_ARTIFACT_TYPE = "phase29_product_e2e_live_linkage_packet_template"
PACKET_ARTIFACT_TYPE = "phase29_product_e2e_live_linkage_packet"
TEMPLATE_SCHEMA_VERSION = "phase29.product_e2e_live_linkage_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase29.product_e2e_live_linkage_packet.v1"

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
PACKET_EVIDENCE_STATUS = "shape_only_not_official"

REQUIRED_SURFACES = frozenset({"api", "cli", "mcp", "admin"})
OPTIONAL_SURFACES = frozenset({"python_client", "custody_evidence", "bhs_product_e2e"})

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "review_subject",
    "deployed_product_e2e_artifact",
    "live_smoke_artifact",
    "surface_coverage_refs",
    "dataset_license_refs",
    "request_response_transcripts",
    "strict_bhs_run_linkage",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "reviewer_refs",
    "nonclaimable_boundaries",
    "remaining_blockers",
)

REQUIRED_REVIEW_SUBJECT_FIELDS = (
    "repository",
    "branch",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "generated_at",
    "binding_status",
)

REQUIRED_DEPLOYED_PRODUCT_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "deployment_ref",
    "deployment_review_ref",
    "entrypoint_ref",
    "product_transcript_ref",
    "product_transcript_sha256",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_LIVE_SMOKE_FIELDS = (
    "status",
    "artifact_ref",
    "artifact_sha256",
    "runtime_ref",
    "model_provenance_ref",
    "non_mock_assertion_ref",
    "smoke_transcript_ref",
    "smoke_transcript_sha256",
    "provider_id",
    "model_id",
    "mock_runtime",
    "request_response_artifacts_reviewed",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_SURFACE_FIELDS = (
    "surface",
    "status",
    "coverage_ref",
    "test_transcript_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_DATASET_LICENSE_FIELDS = (
    "status",
    "dataset_name",
    "license_id",
    "dataset_ref",
    "dataset_sha256",
    "license_ref",
    "license_review_ref",
    "blocker_acknowledgements",
)

REQUIRED_REQUEST_RESPONSE_FIELDS = (
    "status",
    "request_transcript_ref",
    "request_transcript_sha256",
    "response_transcript_ref",
    "response_transcript_sha256",
    "normalized_response_sha256",
    "request_response_binding_ref",
    "redaction_review_ref",
    "blocker_acknowledgements",
)

REQUIRED_STRICT_BHS_RUN_FIELDS = (
    "status",
    "strict_mode",
    "phase_id",
    "manifest_ref",
    "manifest_sha256",
    "command_ref",
    "review_ref",
    "exit_code",
    "claimable_100",
    "blocker_acknowledgements",
)

REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "recompute_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "hosted_ci_check_ref",
    "strict_bhk_gate_check_ref",
    "pr_body_validation_ref",
    "review_ref",
    "blocker_acknowledgements",
)

REQUIRED_REVIEWER_FIELDS = (
    "status",
    "product_e2e_reviewer_ref",
    "live_smoke_reviewer_ref",
    "bhs_run_reviewer_ref",
    "aggregate_reviewer_ref",
    "pr_check_reviewer_ref",
    "reviewer_independence_ref",
    "review_scope",
    "blocker_acknowledgements",
)

REQUIRED_NONCLAIMABLE_FIELDS = (
    "official_bhs_score",
    "claimable_bhs_100",
    "product_e2e_bhs_100_claimed",
    "production_or_live_bhs_claimed",
    "template_is_evidence",
    "helper_verifies_artifact_existence",
    "local_shape_validation_can_raise_official_bhs",
    "final_evidence_claimed",
    "requires_external_review",
    "synthetic_shape_only",
)

TEMPLATE_STATUSES = frozenset(
    {"template_required", "missing_real_evidence", "placeholder_non_evidence"}
)
PACKET_STATUSES = frozenset(
    {"real_ref_supplied", "external_review_pending", "blockers_acknowledged"}
)
CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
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
MOCK_MODEL_IDS = frozenset({"edc-local-smoke", "mock", "fixture"})

FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer",
        "bearer_token",
        "client_secret",
        "credential",
        "credentials",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "secret_value",
        "token",
    }
)

BHS_100_BLOCKERS = (
    "PHASE-29 linkage packet validation is shape-only and cannot raise official BHS.",
    "A reviewed deployed/demo product E2E artifact must be externally accepted.",
    "A reviewed non-mock live-smoke artifact must be externally accepted.",
    "API, CLI, MCP, and admin surface coverage refs must remain bound to reviewed artifacts.",
    "Request and response transcripts must be redacted, digest-bound, and reviewed.",
    "Strict bhs-run linkage, aggregate/ledger refs, PR/check refs, and reviewer refs must be accepted together.",
    "Templates, placeholders, local/mock/dev/localhost-only refs, and claimable language are not final evidence.",
)


@dataclass(frozen=True)
class ProductE2ELiveLinkagePacketValidation:
    """Structured PHASE-29 linkage packet validation result."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    supplied_packet_shape_valid: bool
    supplied_refs_complete: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    deployed_product_e2e_artifact_ref: str
    live_smoke_artifact_ref: str
    surface_coverage: list[str]
    missing_surfaces: list[str]
    dataset_ref: str
    license_ref: str
    request_transcript_ref: str
    response_transcript_ref: str
    strict_bhs_run_manifest_ref: str
    aggregate_breakdown_ref: str
    bhs_ledger_ref: str
    pr_ref: str
    reviewer_refs: dict[str, str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_summary: dict[str, Any]
    official_bhs_score: int
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def product_e2e_live_linkage_packet_contract() -> dict[str, Any]:
    """Return the PHASE-29 product E2E/live-smoke linkage contract."""

    return {
        "phase": PHASE_ID,
        "scope": "phase29_product_e2e_live_smoke_linkage_shape_validation",
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "template_must_be_non_evidence": True,
        "supplied_packet_shape_only": True,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_review_subject_fields": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
        "required_surface_coverage_refs": sorted(REQUIRED_SURFACES),
        "optional_surface_coverage_refs": sorted(OPTIONAL_SURFACES),
        "required_section_fields": {
            "deployed_product_e2e_artifact": list(REQUIRED_DEPLOYED_PRODUCT_FIELDS),
            "live_smoke_artifact": list(REQUIRED_LIVE_SMOKE_FIELDS),
            "surface_coverage_refs[]": list(REQUIRED_SURFACE_FIELDS),
            "dataset_license_refs": list(REQUIRED_DATASET_LICENSE_FIELDS),
            "request_response_transcripts": list(REQUIRED_REQUEST_RESPONSE_FIELDS),
            "strict_bhs_run_linkage": list(REQUIRED_STRICT_BHS_RUN_FIELDS),
            "aggregate_ledger_refs": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
            "pr_check_refs": list(REQUIRED_PR_CHECK_FIELDS),
            "reviewer_refs": list(REQUIRED_REVIEWER_FIELDS),
            "nonclaimable_boundaries": list(REQUIRED_NONCLAIMABLE_FIELDS),
        },
        "rejection_rules": [
            "templates cannot be supplied as evidence",
            "placeholders are rejected in supplied packets",
            "stale commit SHA or reviewed range is rejected",
            "passed, approved, score100, and claimable language is rejected",
            "local/mock/dev/localhost-only refs are rejected as final evidence refs",
            "missing deployed product E2E artifact refs are rejected",
            "missing live-smoke artifact refs are rejected",
            "missing API/CLI/MCP/admin surface coverage is rejected",
            "secret-like keys are rejected",
        ],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase29_product_e2e_live_linkage_packet_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-29 linkage validation."""

    return list(BHS_100_BLOCKERS)


def load_product_e2e_live_linkage_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in non-evidence PHASE-29 template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_product_e2e_live_linkage_packet_template(payload)


def validate_product_e2e_live_linkage_packet_template(payload: Any) -> dict[str, Any]:
    """Validate a PHASE-29 product E2E/live-smoke non-evidence template."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
    )


def validate_product_e2e_live_linkage_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    """Validate a supplied PHASE-29 linkage packet shape.

    A valid result means the packet is complete enough for external review. It
    remains shape-only: the helper summary always reports
    ``official_bhs_score=0`` and ``claimable_bhs_100=false``.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
    )


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    missing_surfaces: list[str] = sorted(REQUIRED_SURFACES)

    if not isinstance(payload, Mapping):
        return _result(
            payload={},
            mode=mode,
            template_shape_valid=False,
            supplied_packet_shape_valid=False,
            supplied_refs_complete=False,
            missing=[],
            rejected=["PHASE-29 product E2E live-linkage packet must be a JSON object"],
            missing_surfaces=missing_surfaces,
        )

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    _validate_review_subject(
        _mapping(payload.get("review_subject")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    product_complete = _validate_deployed_product_e2e_artifact(
        payload.get("deployed_product_e2e_artifact"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    live_complete = _validate_live_smoke_artifact(
        payload.get("live_smoke_artifact"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    surfaces_complete, missing_surfaces = _validate_surface_coverage_refs(
        payload.get("surface_coverage_refs"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    dataset_complete = _validate_dataset_license_refs(
        _mapping(payload.get("dataset_license_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    transcript_complete = _validate_request_response_transcripts(
        _mapping(payload.get("request_response_transcripts")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    bhs_complete = _validate_strict_bhs_run_linkage(
        _mapping(payload.get("strict_bhs_run_linkage")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    reviewer_complete = _validate_reviewer_refs(
        _mapping(payload.get("reviewer_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_nonclaimable_boundaries(
        _mapping(payload.get("nonclaimable_boundaries")),
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "packet":
        _reject_supplied_placeholders(payload, rejected=rejected)
        _reject_supplied_local_final_refs(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_refs_complete = (
        mode == "packet"
        and valid
        and product_complete
        and live_complete
        and surfaces_complete
        and dataset_complete
        and transcript_complete
        and bhs_complete
        and aggregate_complete
        and pr_complete
        and reviewer_complete
    )
    return _result(
        payload=payload,
        mode=mode,
        template_shape_valid=mode == "template" and valid,
        supplied_packet_shape_valid=mode == "packet" and valid,
        supplied_refs_complete=supplied_refs_complete,
        missing=missing,
        rejected=rejected,
        missing_surfaces=missing_surfaces,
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
        TEMPLATE_EVIDENCE_STATUS if mode == "template" else PACKET_EVIDENCE_STATUS
    )

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == TEMPLATE_EVIDENCE_STATUS
    ):
        rejected.append("product E2E live-linkage template must not be used as evidence")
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
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_REVIEW_SUBJECT_FIELDS:
        if _is_blank(review_subject.get(field)):
            missing.append(f"review_subject.{field}")

    expected_binding = (
        "template_placeholder" if mode == "template" else "current_revision_recorded"
    )
    if str(review_subject.get("binding_status", "")).strip() != expected_binding:
        rejected.append(f"review_subject.binding_status must be {expected_binding}")

    if mode == "template":
        for field in (
            "branch",
            "reviewed_commit_sha",
            "reviewed_commit_range",
            "generated_at",
        ):
            value = str(review_subject.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"template review_subject.{field} must remain a placeholder")
        return

    reviewed_sha = str(review_subject.get("reviewed_commit_sha", "")).strip()
    reviewed_range = str(review_subject.get("reviewed_commit_range", "")).strip()
    if reviewed_sha and not _is_git_sha(reviewed_sha):
        rejected.append("review_subject.reviewed_commit_sha must be a 40-character hex SHA")
    if reviewed_sha and reviewed_sha != current_commit_sha:
        rejected.append("review_subject.reviewed_commit_sha does not match current HEAD")
    if reviewed_range and ".." not in reviewed_range:
        rejected.append("review_subject.reviewed_commit_range must contain '..'")
    if reviewed_range and reviewed_range != current_commit_range:
        rejected.append("review_subject.reviewed_commit_range does not match reviewed range")
    if reviewed_sha and reviewed_range and _range_head(reviewed_range) != reviewed_sha:
        rejected.append("review_subject.reviewed_commit_range must end at reviewed_commit_sha")
    generated_at = str(review_subject.get("generated_at", "")).strip()
    if generated_at and not _parse_timestamp(generated_at):
        rejected.append("review_subject.generated_at must be an ISO-8601 timestamp")


def _validate_deployed_product_e2e_artifact(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "deployed_product_e2e_artifact"
    if not isinstance(value, Mapping):
        rejected.append(
            "deployed_product_e2e_artifact is required; live-smoke evidence cannot substitute for deployed product E2E"
        )
        return False

    _require_fields(value, REQUIRED_DEPLOYED_PRODUCT_FIELDS, prefix, missing=missing)
    _validate_status(prefix, value.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "artifact_ref",
        "deployment_ref",
        "deployment_review_ref",
        "entrypoint_ref",
        "product_transcript_ref",
        "review_ref",
    ):
        refs_complete = (
            _validate_ref(prefix, field, value.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    for field in ("artifact_sha256", "product_transcript_sha256"):
        refs_complete = (
            _validate_digest(prefix, field, value.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        value.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_live_smoke_artifact(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "live_smoke_artifact"
    if not isinstance(value, Mapping):
        rejected.append(
            "live_smoke_artifact is required; deployed product E2E cannot substitute for live smoke"
        )
        return False

    _require_fields(value, REQUIRED_LIVE_SMOKE_FIELDS, prefix, missing=missing)
    _validate_status(prefix, value.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "artifact_ref",
        "runtime_ref",
        "model_provenance_ref",
        "non_mock_assertion_ref",
        "smoke_transcript_ref",
        "review_ref",
    ):
        refs_complete = (
            _validate_ref(prefix, field, value.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    for field in ("artifact_sha256", "smoke_transcript_sha256"):
        refs_complete = (
            _validate_digest(prefix, field, value.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )

    provider_id = str(value.get("provider_id", "")).strip()
    model_id = str(value.get("model_id", "")).strip()
    if not provider_id:
        missing.append(f"{prefix}.provider_id")
    if not model_id:
        missing.append(f"{prefix}.model_id")
    if _looks_mock_provider(provider_id):
        rejected.append(f"{prefix}.provider_id must not be mock or fake")
    if model_id.casefold() in MOCK_MODEL_IDS:
        rejected.append(f"{prefix}.model_id must not be a mock fixture model")
    if value.get("mock_runtime") is not False:
        rejected.append(f"{prefix}.mock_runtime must be false")
    if value.get("request_response_artifacts_reviewed") is not True:
        rejected.append(f"{prefix}.request_response_artifacts_reviewed must be true")
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        value.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_surface_coverage_refs(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> tuple[bool, list[str]]:
    prefix = "surface_coverage_refs"
    if not isinstance(value, list):
        rejected.append("surface_coverage_refs must be a list")
        return False, sorted(REQUIRED_SURFACES)

    refs_complete = True
    by_surface: dict[str, Mapping[str, Any]] = {}
    allowed_surfaces = REQUIRED_SURFACES | OPTIONAL_SURFACES
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"surface_coverage_refs[{index}] must be a JSON object")
            refs_complete = False
            continue
        surface = str(item.get("surface", "")).strip().casefold()
        item_prefix = f"{prefix}[{index}]"
        if not surface:
            missing.append(f"{item_prefix}.surface")
            refs_complete = False
            continue
        if surface in by_surface:
            rejected.append(f"duplicate surface_coverage_refs surface: {surface}")
            refs_complete = False
        if surface not in allowed_surfaces:
            rejected.append(f"unknown surface_coverage_refs surface: {surface}")
            refs_complete = False
        by_surface[surface] = item

    missing_surfaces = sorted(REQUIRED_SURFACES - set(by_surface))
    if missing_surfaces:
        rejected.append(
            "surface_coverage_refs missing required surfaces: "
            + ", ".join(missing_surfaces)
        )
        refs_complete = False

    for surface in sorted(set(by_surface) & allowed_surfaces):
        item = by_surface[surface]
        surface_prefix = f"{prefix}.{surface}"
        _require_fields(item, REQUIRED_SURFACE_FIELDS, surface_prefix, missing=missing)
        _validate_status(surface_prefix, item.get("status"), mode=mode, rejected=rejected)
        for field in ("coverage_ref", "test_transcript_ref", "review_ref"):
            refs_complete = (
                _validate_ref(surface_prefix, field, item.get(field), mode=mode, missing=missing, rejected=rejected)
                and refs_complete
            )
        _validate_blocker_acknowledgements(
            f"{surface_prefix}.blocker_acknowledgements",
            item.get("blocker_acknowledgements"),
            missing=missing,
            rejected=rejected,
        )
    return refs_complete, missing_surfaces


def _validate_dataset_license_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "dataset_license_refs"
    _require_fields(section, REQUIRED_DATASET_LICENSE_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("dataset_ref", "license_ref", "license_review_ref"):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    refs_complete = (
        _validate_digest(prefix, "dataset_sha256", section.get("dataset_sha256"), mode=mode, missing=missing, rejected=rejected)
        and refs_complete
    )
    for field in ("dataset_name", "license_id"):
        if _is_blank(section.get(field)):
            missing.append(f"{prefix}.{field}")
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_request_response_transcripts(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "request_response_transcripts"
    _require_fields(section, REQUIRED_REQUEST_RESPONSE_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "request_transcript_ref",
        "response_transcript_ref",
        "request_response_binding_ref",
        "redaction_review_ref",
    ):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    for field in (
        "request_transcript_sha256",
        "response_transcript_sha256",
        "normalized_response_sha256",
    ):
        refs_complete = (
            _validate_digest(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_strict_bhs_run_linkage(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "strict_bhs_run_linkage"
    _require_fields(section, REQUIRED_STRICT_BHS_RUN_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("manifest_ref", "command_ref", "review_ref"):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    refs_complete = (
        _validate_digest(prefix, "manifest_sha256", section.get("manifest_sha256"), mode=mode, missing=missing, rejected=rejected)
        and refs_complete
    )
    if section.get("strict_mode") is not True:
        rejected.append(f"{prefix}.strict_mode must be true")
    if section.get("phase_id") != PHASE_ID:
        rejected.append(f"{prefix}.phase_id must be {PHASE_ID}")
    if not isinstance(section.get("exit_code"), int):
        rejected.append(f"{prefix}.exit_code must be an integer")
    if section.get("claimable_100") is not False:
        rejected.append(f"{prefix}.claimable_100 must be false")
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    _require_fields(section, REQUIRED_AGGREGATE_LEDGER_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in ("aggregate_breakdown_ref", "bhs_ledger_ref", "recompute_ref", "review_ref"):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    for field in ("aggregate_breakdown_sha256", "bhs_ledger_sha256"):
        refs_complete = (
            _validate_digest(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_pr_check_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "pr_check_refs"
    _require_fields(section, REQUIRED_PR_CHECK_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "pr_ref",
        "hosted_ci_check_ref",
        "strict_bhk_gate_check_ref",
        "pr_body_validation_ref",
        "review_ref",
    ):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_reviewer_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "reviewer_refs"
    _require_fields(section, REQUIRED_REVIEWER_FIELDS, prefix, missing=missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    refs_complete = True
    for field in (
        "product_e2e_reviewer_ref",
        "live_smoke_reviewer_ref",
        "bhs_run_reviewer_ref",
        "aggregate_reviewer_ref",
        "pr_check_reviewer_ref",
        "reviewer_independence_ref",
    ):
        refs_complete = (
            _validate_ref(prefix, field, section.get(field), mode=mode, missing=missing, rejected=rejected)
            and refs_complete
        )
    review_scope = str(section.get("review_scope", "")).strip()
    if not review_scope:
        missing.append(f"{prefix}.review_scope")
    elif mode == "packet" and PHASE_ID not in review_scope:
        rejected.append(f"{prefix}.review_scope must name {PHASE_ID}")
    _validate_blocker_acknowledgements(
        f"{prefix}.blocker_acknowledgements",
        section.get("blocker_acknowledgements"),
        missing=missing,
        rejected=rejected,
    )
    return refs_complete


def _validate_nonclaimable_boundaries(
    boundaries: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "nonclaimable_boundaries"
    _require_fields(boundaries, REQUIRED_NONCLAIMABLE_FIELDS, prefix, missing=missing)
    if boundaries.get("official_bhs_score") != 0:
        rejected.append(f"{prefix}.official_bhs_score must be 0")
    for field in (
        "claimable_bhs_100",
        "product_e2e_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "template_is_evidence",
        "helper_verifies_artifact_existence",
        "local_shape_validation_can_raise_official_bhs",
        "final_evidence_claimed",
    ):
        if boundaries.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")
    for field in ("requires_external_review", "synthetic_shape_only"):
        if boundaries.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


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
    if _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim passed/approved/score100")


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
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder(ref):
        rejected.append(f"{path} must reference a real artifact ref")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    reason = _disallowed_final_ref_reason(ref)
    if reason:
        rejected.append(f"{path} {reason}")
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
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder(digest):
        rejected.append(f"{path} must be a SHA-256 digest, not a placeholder")
        return False
    if not _is_sha256(digest):
        rejected.append(f"{path} must be SHA-256")
        return False
    return True


def _validate_blocker_acknowledgements(
    prefix: str,
    value: Any,
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    if value is None:
        missing.append(prefix)
        return
    if not isinstance(value, list) or not _string_list(value):
        rejected.append(f"{prefix} must be a non-empty list")


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, list) or not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _require_fields(
    payload: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    *,
    missing: list[str],
) -> None:
    for field in fields:
        if _is_blank(payload.get(field)):
            missing.append(f"{prefix}.{field}")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied packet")


def _reject_supplied_local_final_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if isinstance(nested, str) and _is_reference_like_key(key_text):
                reason = _disallowed_final_ref_reason(nested)
                if reason:
                    rejected.append(f"{nested_path} {reason}")
            _reject_supplied_local_final_refs(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_local_final_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_overclaims(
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
            if lowered in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if "score100" in lowered and nested not in (False, None, "", 0):
                rejected.append(f"{nested_path} must not claim score100")
            if _is_status_key(lowered) and _is_claiming_status(nested):
                rejected.append(f"{nested_path} must not claim passed/approved status")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered in FORBIDDEN_SECRET_KEYS or any(
                token in lowered for token in FORBIDDEN_SECRET_KEYS
            ):
                rejected.append(f"{nested_path} must not contain secret-like keys")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    payload: Mapping[str, Any],
    mode: str,
    template_shape_valid: bool,
    supplied_packet_shape_valid: bool,
    supplied_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
    missing_surfaces: list[str],
) -> dict[str, Any]:
    review_subject = _mapping(payload.get("review_subject"))
    product = _mapping(payload.get("deployed_product_e2e_artifact"))
    live = _mapping(payload.get("live_smoke_artifact"))
    dataset = _mapping(payload.get("dataset_license_refs"))
    transcripts = _mapping(payload.get("request_response_transcripts"))
    bhs_run = _mapping(payload.get("strict_bhs_run_linkage"))
    aggregate = _mapping(payload.get("aggregate_ledger_refs"))
    pr_checks = _mapping(payload.get("pr_check_refs"))
    reviewers = _mapping(payload.get("reviewer_refs"))
    blockers = [*missing, *rejected]
    helper_summary = {
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "helper_claims_official_bhs_movement": False,
        "helper_verifies_artifact_existence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "mode": mode,
    }
    return ProductE2ELiveLinkagePacketValidation(
        phase=PHASE_ID,
        scope=f"phase29_product_e2e_live_linkage_{mode}_validation",
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        supplied_packet_shape_valid=supplied_packet_shape_valid,
        supplied_refs_complete=supplied_refs_complete,
        reviewed_commit_sha=str(review_subject.get("reviewed_commit_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        deployed_product_e2e_artifact_ref=str(product.get("artifact_ref", "")),
        live_smoke_artifact_ref=str(live.get("artifact_ref", "")),
        surface_coverage=_surface_names(payload.get("surface_coverage_refs")),
        missing_surfaces=missing_surfaces,
        dataset_ref=str(dataset.get("dataset_ref", "")),
        license_ref=str(dataset.get("license_ref", "")),
        request_transcript_ref=str(transcripts.get("request_transcript_ref", "")),
        response_transcript_ref=str(transcripts.get("response_transcript_ref", "")),
        strict_bhs_run_manifest_ref=str(bhs_run.get("manifest_ref", "")),
        aggregate_breakdown_ref=str(aggregate.get("aggregate_breakdown_ref", "")),
        bhs_ledger_ref=str(aggregate.get("bhs_ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_refs=_section_ref_map(
            reviewers,
            (
                "product_e2e_reviewer_ref",
                "live_smoke_reviewer_ref",
                "bhs_run_reviewer_ref",
                "aggregate_reviewer_ref",
                "pr_check_reviewer_ref",
                "reviewer_independence_ref",
            ),
        ),
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        helper_summary=helper_summary,
        official_bhs_score=0,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _section_ref_map(
    section: Mapping[str, Any],
    fields: tuple[str, ...],
) -> dict[str, str]:
    return {field: str(section.get(field, "")) for field in fields}


def _surface_names(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    names: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            surface = str(item.get("surface", "")).strip().casefold()
            if surface:
                names.append(surface)
    return sorted(set(names))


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


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "todo", "tbd", "replace-me", "example")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template." in lowered
        or "/templates/" in lowered
        or "\\templates\\" in lowered
        or "evidence-templates" in lowered
    )


def _is_sha256(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_git_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _parse_timestamp(value: str) -> datetime | None:
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _is_reference_like_key(key: str) -> bool:
    lowered = key.casefold()
    return (
        lowered.endswith("_ref")
        or lowered.endswith("_url")
        or lowered.endswith("_uri")
        or lowered.endswith("_path")
        or "endpoint" in lowered
    )


def _disallowed_final_ref_reason(value: str) -> str:
    lowered = value.strip().casefold()
    normalized = (
        lowered.replace("non-mock", "nonmock")
        .replace("non_mock", "nonmock")
        .replace("nonmock", "nonmock")
    )
    if not normalized:
        return ""
    if "localhost" in normalized or "127.0.0.1" in normalized or "::1" in normalized:
        return "must not use localhost-only refs in supplied packet"
    if normalized.startswith("file://"):
        return "must not use local file refs in supplied packet"
    tokens = {
        token
        for token in re.split(r"[^a-z0-9]+", normalized)
        if token
    }
    if tokens & {"local", "dev", "mock", "fixture"}:
        return "must not use local/mock/dev refs as final evidence"
    return ""


def _looks_mock_provider(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if lowered in {"mock", "fake", "fixture"}:
        return True
    tokens = [token for token in lowered.replace(".", "-").split("-") if token]
    return any(token in {"mock", "fake", "fixture"} for token in tokens)


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUS_VALUES


def _boolean_claim_keys() -> set[str]:
    return {
        "bhs_100_claimed",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "final_evidence_claimed",
        "official_bhs_100_claimed",
        "product_e2e_bhs_100_claimed",
        "production_or_live_bhs_claimed",
        "score_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {
        "bhs_score",
        "official_bhs_score",
        "official_score",
        "phase29_score",
        "product_e2e_score",
        "product_e2e_score_claimed",
    }
