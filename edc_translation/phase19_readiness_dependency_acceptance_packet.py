"""PHASE-19 readiness dependency acceptance packet validation.

This helper validates local packet shape for production-readiness dependency
acceptance. It does not probe /readyz, contact Kafka/database/auth/model/GPU/live
providers, dereference artifacts, authenticate reviewers, verify digests, or
move official BHS. A complete packet remains local shape validation only.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.api import production_readiness_endpoint_contract
from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-19"
TEMPLATE_ARTIFACT_TYPE = "phase19_readiness_dependency_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase19_readiness_dependency_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase19.readiness_dependency_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase19.readiness_dependency_acceptance_packet.v1"

READYZ_ENDPOINT_ID = "readyz"
AUTO_ROUTE_ENDPOINT_ID = "auto_route_readiness"
READYZ_PATH = "/readyz"
AUTO_ROUTE_PATH = "/api/v1/translation/readiness/auto-route"
REQUIRED_ENDPOINTS = (
    (READYZ_ENDPOINT_ID, READYZ_PATH),
    (AUTO_ROUTE_ENDPOINT_ID, AUTO_ROUTE_PATH),
)
EXPECTED_FAILURE_HTTP_STATUS = 503
MAX_ALLOWED_FRESHNESS_HOURS = 720
ACCEPTED_ENVIRONMENTS = {"approved_staging", "production"}

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "generated_at",
    "template_notice",
    "brutal_honesty_kit",
    "current_revision",
    "environment_identity",
    "readiness_dependency_acceptance",
    "pr_check_refs",
    "aggregate_ledger_linkage",
    "manual_review_artifacts",
    "acceptance_rules",
    "claimability_guardrails",
    "required_before_phase19_complete",
)
REQUIRED_REVISION_FIELDS = (
    "repository",
    "branch",
    "commit_sha",
    "commit_range",
    "generated_at",
    "binding_status",
)
REQUIRED_ENVIRONMENT_FIELDS = (
    "environment_id",
    "environment_type",
    "deployment_ref",
    "deployment_sha256",
    "cluster_or_runtime_ref",
    "namespace_or_service_ref",
    "readiness_base_url_ref",
    "identity_review_ref",
    "identity_review_sha256",
)
REQUIRED_DEPENDENCY_FIELDS = (
    "dependency_family",
    "configured_by",
    "readiness_state",
    "fail_closed_probe_refs",
    "dependency_review_ref",
    "dependency_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "manual_review_status",
)
REQUIRED_PROBE_FIELDS = (
    "endpoint_id",
    "endpoint_path",
    "method",
    "environment_type",
    "expected_fail_closed",
    "expected_http_status",
    "observed_http_status",
    "dependency_injection_ref",
    "dependency_injection_sha256",
    "command_transcript_ref",
    "command_transcript_sha256",
    "response_ref",
    "response_sha256",
    "probe_review_ref",
    "probe_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pull_request_ref",
    "pull_request_review_ref",
    "check_run_ref",
    "ci_workflow_ref",
    "branch_protection_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_row_ref",
    "ledger_row_sha256",
    "ledger_review_ref",
    "ledger_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "manual_review_ref",
    "manual_review_sha256",
    "review_packet_ref",
    "review_packet_sha256",
    "reviewer_identity_ref",
    "independence_attestation_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "review_status",
)

TEMPLATE_READINESS_STATES = {"template_required", "missing_real_evidence"}
PACKET_READINESS_STATES = {
    "fail_closed_dependency_probes_supplied",
    "pending_external_validation",
    "shape_only_acceptance_complete",
}
TEMPLATE_REVIEW_STATUSES = {"template_required", "missing_real_review"}
PACKET_REVIEW_STATUSES = {
    "review_ref_supplied",
    "pending_external_validation",
    "shape_only_reviewed",
}
CLAIMING_STATUSES = {
    "accepted",
    "approved",
    "claimable",
    "claimable_100",
    "complete",
    "current",
    "healthy",
    "ok",
    "passed",
    "production_validated",
    "ready",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "score100",
    "score_100",
    "validated",
}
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
    "reject_secret_like_keys",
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
    "PHASE-19 readiness dependency acceptance packet validation is local shape-only.",
    "Real reviewed approved-staging or production fail-closed dependency probes "
    "are required for database, Kafka, auth store, model cache, GPU/runtime, "
    "and live provider.",
    "Each required dependency family must bind /readyz and auto-route command "
    "transcripts, response refs, dependency-injection refs, SHA-256 digests, "
    "current commit/range, aggregate/ledger refs, PR/check refs, and manual "
    "review artifacts.",
    "Templates, placeholders, local/mock/dev/localhost-only proof, stale or "
    "mismatched commits, invalid readiness states, score100/claimable language, "
    "and secret-like metadata remain rejected.",
    "Official BHS remains 0 and claimable_100 remains false in this helper.",
)


@dataclass(frozen=True)
class Phase19ReadinessDependencyAcceptancePacketResult:
    """Structured result for PHASE-19 dependency acceptance checks."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_schema_version: str
    packet_schema_version: str
    template_shape_valid: bool
    packet_shape_valid: bool
    supplied_shape_complete: bool
    validated_dependency_families: list[str]
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    helper_claims_production_or_live_evidence: bool
    helper_claims_official_bhs_movement: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase19_readiness_dependency_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-19 readiness dependency acceptance packet contract."""

    categories = _dependency_categories()
    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "readiness_dependency_acceptance_packet_shape_validation",
        "required_dependency_families": list(categories),
        "required_dependency_configuration": {
            family: list(spec.get("configured_by", []))
            for family, spec in categories.items()
        },
        "required_endpoint_ids": [endpoint_id for endpoint_id, _ in REQUIRED_ENDPOINTS],
        "required_endpoint_paths": [path for _, path in REQUIRED_ENDPOINTS],
        "expected_failure_http_status": EXPECTED_FAILURE_HTTP_STATUS,
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_current_revision_fields": list(REQUIRED_REVISION_FIELDS),
        "required_environment_identity_fields": list(REQUIRED_ENVIRONMENT_FIELDS),
        "required_dependency_fields": list(REQUIRED_DEPENDENCY_FIELDS),
        "required_probe_fields": list(REQUIRED_PROBE_FIELDS),
        "required_pr_check_fields": list(REQUIRED_PR_CHECK_FIELDS),
        "required_aggregate_ledger_fields": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
        "required_manual_review_fields": list(REQUIRED_MANUAL_REVIEW_FIELDS),
        "reject_templates_as_evidence": True,
        "reject_placeholders_as_evidence": True,
        "reject_local_mock_dev_proof": True,
        "reject_invalid_readiness_state": True,
        "reject_stale_or_mismatched_commit_binding": True,
        "reject_score100_or_claimable_language": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase19_readiness_dependency_acceptance_packet_blockers(),
    }


def load_phase19_readiness_dependency_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate a checked-in non-evidence PHASE-19 template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase19_readiness_dependency_acceptance_packet_template(payload)


def load_phase19_readiness_dependency_acceptance_packet(
    path: str | Path,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-19 dependency acceptance packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase19_readiness_dependency_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
    )


def validate_phase19_readiness_dependency_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as explicit non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha=None,
        current_commit_range=None,
        now=None,
    )


def validate_phase19_readiness_dependency_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str | None = None,
    current_commit_range: str | None = None,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-19 dependency acceptance packet shape."""

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=_coerce_now(now),
    )


def phase19_readiness_dependency_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain before PHASE-19 can claim BHS 100."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    now: datetime | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_dependency_families: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            supplied_shape_complete=False,
            validated_dependency_families=[],
            missing=[],
            rejected=["PHASE-19 readiness dependency acceptance packet must be a JSON object"],
            scope=f"phase19_readiness_dependency_acceptance_packet_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, now=now, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    reviewed_commit, reviewed_range = _validate_current_revision(
        _mapping(payload.get("current_revision")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        now=now,
        missing=missing,
        rejected=rejected,
    )
    environment_complete = _validate_environment_identity(
        _mapping(payload.get("environment_identity")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    dependencies_complete = _validate_dependency_acceptance(
        payload.get("readiness_dependency_acceptance"),
        mode=mode,
        current_commit_sha=reviewed_commit,
        current_commit_range=reviewed_range,
        missing=missing,
        rejected=rejected,
        validated_dependency_families=validated_dependency_families,
    )
    pr_complete = _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        current_commit_sha=reviewed_commit,
        current_commit_range=reviewed_range,
        missing=missing,
        rejected=rejected,
    )
    aggregate_complete = _validate_aggregate_ledger_linkage(
        _mapping(payload.get("aggregate_ledger_linkage")),
        mode=mode,
        current_commit_sha=reviewed_commit,
        current_commit_range=reviewed_range,
        missing=missing,
        rejected=rejected,
    )
    manual_complete = _validate_manual_review_artifacts(
        _mapping(payload.get("manual_review_artifacts")),
        mode=mode,
        current_commit_sha=reviewed_commit,
        current_commit_range=reviewed_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_acceptance_rules(_mapping(payload.get("acceptance_rules")), missing=missing, rejected=rejected)
    _validate_guardrails(_mapping(payload.get("claimability_guardrails")), missing=missing, rejected=rejected)
    if not _string_list(payload.get("required_before_phase19_complete")):
        rejected.append("required_before_phase19_complete must be a non-empty list")

    _reject_recursive_overclaims(payload, rejected=rejected, template=mode == "template")
    _reject_secret_like_fields_and_values(payload, rejected=rejected)
    if mode == "packet":
        _reject_recursive_placeholders(payload, rejected=rejected)

    valid = not missing and not rejected
    supplied_shape_complete = (
        mode == "packet"
        and valid
        and environment_complete
        and dependencies_complete
        and pr_complete
        and aggregate_complete
        and manual_complete
    )
    return _result(
        template_shape_valid=mode == "template" and valid,
        packet_shape_valid=mode == "packet" and valid,
        supplied_shape_complete=supplied_shape_complete,
        validated_dependency_families=validated_dependency_families,
        missing=missing,
        rejected=rejected,
        scope=f"phase19_readiness_dependency_acceptance_packet_{mode}_validation",
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    expected_artifact = TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    expected_schema = TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    expected_template_only = mode == "template"
    expected_status = "template_non_evidence" if mode == "template" else "supplied_shape_only"

    if mode == "packet" and (
        payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE
        or payload.get("template_only") is True
        or payload.get("evidence_status") == "template_non_evidence"
    ):
        rejected.append("readiness dependency template must not be used as evidence")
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

    generated_at = str(payload.get("generated_at", "")).strip()
    if mode == "template":
        if generated_at and not _is_placeholder(generated_at):
            rejected.append("generated_at must remain a placeholder in the template")
        return
    if now is None:
        raise AssertionError("now is required for packet validation")
    _validate_timestamp("generated_at", generated_at, now=now, rejected=rejected)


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


def _validate_current_revision(
    revision: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> tuple[str | None, str | None]:
    for field in REQUIRED_REVISION_FIELDS:
        if _is_blank(revision.get(field)):
            missing.append(f"current_revision.{field}")

    expected_binding = "template_placeholder" if mode == "template" else "current_revision_recorded"
    if revision.get("binding_status") != expected_binding:
        rejected.append(f"current_revision.binding_status must be {expected_binding}")

    commit_sha = str(revision.get("commit_sha", "")).strip()
    commit_range = str(revision.get("commit_range", "")).strip()
    generated_at = str(revision.get("generated_at", "")).strip()

    if mode == "template":
        for field in ("branch", "commit_sha", "commit_range", "generated_at"):
            value = str(revision.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"current_revision.{field} must remain a placeholder")
        return None, None

    if not _is_full_sha(commit_sha):
        rejected.append("current_revision.commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("current_revision.commit_sha does not match current HEAD")

    range_parts = _parse_commit_range(commit_range)
    if range_parts is None:
        rejected.append("current_revision.commit_range must be '<base-sha>..<head-sha>'")
    elif range_parts[1] != commit_sha:
        rejected.append("current_revision.commit_range head must match commit_sha")
    elif current_commit_range and commit_range != current_commit_range:
        rejected.append("current_revision.commit_range does not match current range")

    if now is None:
        raise AssertionError("now is required for packet validation")
    _validate_timestamp(
        "current_revision.generated_at",
        generated_at,
        now=now,
        rejected=rejected,
    )
    return (commit_sha if _is_full_sha(commit_sha) else None), (
        commit_range if range_parts is not None else None
    )


def _validate_environment_identity(
    environment: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in REQUIRED_ENVIRONMENT_FIELDS:
        if _is_blank(environment.get(field)):
            missing.append(f"environment_identity.{field}")
    if mode == "template":
        _require_template_placeholders(
            "environment_identity",
            environment,
            tuple(field for field in REQUIRED_ENVIRONMENT_FIELDS if field != "environment_type"),
            rejected,
        )
        return True

    if environment.get("environment_type") not in ACCEPTED_ENVIRONMENTS:
        rejected.append("environment_identity.environment_type must be approved_staging or production")
    if _contains_dev_mock_local(str(environment.get("environment_id", ""))):
        rejected.append("environment_identity.environment_id must not be local/mock/dev")
    for field in (
        "deployment_ref",
        "cluster_or_runtime_ref",
        "namespace_or_service_ref",
        "readiness_base_url_ref",
        "identity_review_ref",
    ):
        _require_real_ref(f"environment_identity.{field}", environment.get(field), rejected)
    for field in ("deployment_sha256", "identity_review_sha256"):
        _require_sha256(f"environment_identity.{field}", environment.get(field), rejected)
    return True


def _validate_dependency_acceptance(
    dependencies: Any,
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
    validated_dependency_families: list[str],
) -> bool:
    categories = _dependency_categories()
    if not isinstance(dependencies, list) or not dependencies:
        missing.append("readiness_dependency_acceptance")
        return False

    complete = True
    seen: set[str] = set()
    for index, item in enumerate(dependencies):
        if not isinstance(item, Mapping):
            rejected.append(f"readiness_dependency_acceptance[{index}] must be an object")
            complete = False
            continue
        family = str(item.get("dependency_family", "")).strip()
        if not family:
            missing.append(f"readiness_dependency_acceptance[{index}].dependency_family")
            complete = False
            continue
        if family in seen:
            rejected.append(f"readiness_dependency_acceptance.{family} must not be duplicated")
            complete = False
            continue
        seen.add(family)
        if family not in categories:
            rejected.append(f"readiness_dependency_acceptance.{family} is not a configured family")
            complete = False
            continue
        validated_dependency_families.append(family)
        prefix = f"readiness_dependency_acceptance.{family}"
        _validate_dependency_item(
            prefix,
            item,
            expected_configured_by=list(categories[family].get("configured_by", [])),
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )

    for family in categories:
        if family not in seen:
            missing.append(f"readiness_dependency_acceptance.{family}")
            complete = False
    return complete


def _validate_dependency_item(
    prefix: str,
    item: Mapping[str, Any],
    *,
    expected_configured_by: list[str],
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_DEPENDENCY_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")
    if list(item.get("configured_by", [])) != expected_configured_by:
        rejected.append(f"{prefix}.configured_by must match readiness contract")

    state = str(item.get("readiness_state", "")).strip()
    allowed_states = TEMPLATE_READINESS_STATES if mode == "template" else PACKET_READINESS_STATES
    if state and state not in allowed_states:
        rejected.append(f"{prefix}.readiness_state must be one of {sorted(allowed_states)}")

    probes = item.get("fail_closed_probe_refs")
    _validate_probe_refs(
        prefix,
        probes,
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )

    if mode == "template":
        _require_template_placeholders(
            prefix,
            item,
            (
                "dependency_review_ref",
                "dependency_review_sha256",
                "reviewed_commit_sha",
                "reviewed_commit_range",
            ),
            rejected,
        )
        if item.get("manual_review_status") not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                f"{prefix}.manual_review_status must be one of {sorted(TEMPLATE_REVIEW_STATUSES)}"
            )
        return

    _require_real_ref(f"{prefix}.dependency_review_ref", item.get("dependency_review_ref"), rejected)
    _require_sha256(f"{prefix}.dependency_review_sha256", item.get("dependency_review_sha256"), rejected)
    _validate_commit_binding(
        prefix,
        item,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if item.get("manual_review_status") not in PACKET_REVIEW_STATUSES:
        rejected.append(
            f"{prefix}.manual_review_status must be one of {sorted(PACKET_REVIEW_STATUSES)}"
        )


def _validate_probe_refs(
    prefix: str,
    probes: Any,
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(probes, list) or not probes:
        missing.append(f"{prefix}.fail_closed_probe_refs")
        return
    seen_endpoints: set[str] = set()
    required = dict(REQUIRED_ENDPOINTS)
    for index, probe in enumerate(probes):
        if not isinstance(probe, Mapping):
            rejected.append(f"{prefix}.fail_closed_probe_refs[{index}] must be an object")
            continue
        endpoint_id = str(probe.get("endpoint_id", "")).strip()
        probe_prefix = f"{prefix}.fail_closed_probe_refs.{endpoint_id or index}"
        for field in REQUIRED_PROBE_FIELDS:
            if _is_blank(probe.get(field)):
                missing.append(f"{probe_prefix}.{field}")
        if endpoint_id in seen_endpoints:
            rejected.append(f"{probe_prefix} must not be duplicated")
        seen_endpoints.add(endpoint_id)
        if endpoint_id not in required:
            rejected.append(f"{probe_prefix}.endpoint_id must be one of {sorted(required)}")
        elif probe.get("endpoint_path") != required[endpoint_id]:
            rejected.append(f"{probe_prefix}.endpoint_path must be {required[endpoint_id]}")
        if probe.get("method") != "GET":
            rejected.append(f"{probe_prefix}.method must be GET")
        if probe.get("environment_type") not in ACCEPTED_ENVIRONMENTS:
            rejected.append(f"{probe_prefix}.environment_type must be approved_staging or production")
        if probe.get("expected_fail_closed") is not True:
            rejected.append(f"{probe_prefix}.expected_fail_closed must be true")
        if probe.get("expected_http_status") != EXPECTED_FAILURE_HTTP_STATUS:
            rejected.append(f"{probe_prefix}.expected_http_status must be 503")

        if mode == "template":
            _require_template_placeholders(
                probe_prefix,
                probe,
                tuple(
                    field
                    for field in REQUIRED_PROBE_FIELDS
                    if field
                    not in {
                        "endpoint_id",
                        "endpoint_path",
                        "method",
                        "environment_type",
                        "expected_fail_closed",
                        "expected_http_status",
                    }
                ),
                rejected,
            )
            continue

        if probe.get("observed_http_status") != EXPECTED_FAILURE_HTTP_STATUS:
            rejected.append(f"{probe_prefix}.observed_http_status must be 503")
        for field in (
            "dependency_injection_ref",
            "command_transcript_ref",
            "response_ref",
            "probe_review_ref",
        ):
            _require_real_ref(f"{probe_prefix}.{field}", probe.get(field), rejected)
        for field in (
            "dependency_injection_sha256",
            "command_transcript_sha256",
            "response_sha256",
            "probe_review_sha256",
        ):
            _require_sha256(f"{probe_prefix}.{field}", probe.get(field), rejected)
        _validate_commit_binding(
            probe_prefix,
            probe,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )

    for endpoint_id in required:
        if endpoint_id not in seen_endpoints:
            missing.append(f"{prefix}.fail_closed_probe_refs.{endpoint_id}")


def _validate_pr_check_refs(
    refs: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(refs.get(field)):
            missing.append(f"pr_check_refs.{field}")
    if mode == "template":
        _require_template_placeholders(
            "pr_check_refs",
            refs,
            REQUIRED_PR_CHECK_FIELDS,
            rejected,
        )
        return True

    for field in (
        "pull_request_ref",
        "pull_request_review_ref",
        "check_run_ref",
        "ci_workflow_ref",
        "branch_protection_ref",
    ):
        _require_real_ref(f"pr_check_refs.{field}", refs.get(field), rejected)
    _validate_commit_binding(
        "pr_check_refs",
        refs,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return True


def _validate_aggregate_ledger_linkage(
    refs: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(refs.get(field)):
            missing.append(f"aggregate_ledger_linkage.{field}")
    if mode == "template":
        _require_template_placeholders(
            "aggregate_ledger_linkage",
            refs,
            REQUIRED_AGGREGATE_LEDGER_FIELDS,
            rejected,
        )
        return True

    for field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_row_ref",
        "ledger_review_ref",
    ):
        _require_real_ref(f"aggregate_ledger_linkage.{field}", refs.get(field), rejected)
    for field in (
        "aggregate_breakdown_sha256",
        "bhs_ledger_sha256",
        "ledger_row_sha256",
        "ledger_review_sha256",
    ):
        _require_sha256(f"aggregate_ledger_linkage.{field}", refs.get(field), rejected)
    _validate_commit_binding(
        "aggregate_ledger_linkage",
        refs,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    return True


def _validate_manual_review_artifacts(
    refs: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> bool:
    for field in REQUIRED_MANUAL_REVIEW_FIELDS:
        if _is_blank(refs.get(field)):
            missing.append(f"manual_review_artifacts.{field}")
    if mode == "template":
        _require_template_placeholders(
            "manual_review_artifacts",
            refs,
            tuple(field for field in REQUIRED_MANUAL_REVIEW_FIELDS if field != "review_status"),
            rejected,
        )
        if refs.get("review_status") not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                f"manual_review_artifacts.review_status must be one of {sorted(TEMPLATE_REVIEW_STATUSES)}"
            )
        return True

    for field in (
        "manual_review_ref",
        "review_packet_ref",
        "reviewer_identity_ref",
        "independence_attestation_ref",
    ):
        _require_real_ref(f"manual_review_artifacts.{field}", refs.get(field), rejected)
    for field in ("manual_review_sha256", "review_packet_sha256"):
        _require_sha256(f"manual_review_artifacts.{field}", refs.get(field), rejected)
    _validate_commit_binding(
        "manual_review_artifacts",
        refs,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if refs.get("review_status") not in PACKET_REVIEW_STATUSES:
        rejected.append(
            f"manual_review_artifacts.review_status must be one of {sorted(PACKET_REVIEW_STATUSES)}"
        )
    return True


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_approved_staging_or_production",
        "require_readyz_failure_probe",
        "require_auto_route_failure_probe",
        "require_all_dependency_families",
        "require_command_transcript_digests",
        "require_current_commit_and_range",
        "require_pr_and_check_refs",
        "require_aggregate_ledger_refs",
        "require_manual_review_artifacts",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_mock_dev_proof",
        "reject_invalid_readiness_state",
        "reject_score100_or_claimable_language",
        "reject_secret_like_keys",
        "no_credentials_or_secret_values",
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
        "official_bhs_score",
        "production_live_score",
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
        "requires_real_reviewed_staging_or_production_failure_probes",
        "synthetic_packet_validates_shape_only",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "current_repo_claimable",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    for field in ("official_bhs_score", "production_live_score"):
        if guardrails.get(field) not in (None, 0):
            rejected.append(f"claimability_guardrails.{field} must be null or 0")
    for field in (
        "requires_real_reviewed_staging_or_production_failure_probes",
        "synthetic_packet_validates_shape_only",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_commit_binding(
    prefix: str,
    section: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    reviewed_sha = str(section.get("reviewed_commit_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(reviewed_sha):
        rejected.append(f"{prefix}.reviewed_commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and reviewed_sha != current_commit_sha:
        rejected.append(f"{prefix}.reviewed_commit_sha does not match current_revision.commit_sha")
    range_parts = _parse_commit_range(reviewed_range)
    if range_parts is None:
        rejected.append(f"{prefix}.reviewed_commit_range must be '<base-sha>..<head-sha>'")
    elif _is_full_sha(reviewed_sha) and range_parts[1] != reviewed_sha:
        rejected.append(f"{prefix}.reviewed_commit_range must end at reviewed_commit_sha")
    elif current_commit_range and reviewed_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range does not match current_revision.commit_range")


def _require_template_placeholders(
    prefix: str,
    item: Mapping[str, Any],
    fields: tuple[str, ...],
    rejected: list[str],
) -> None:
    for field in fields:
        value = str(item.get(field, "")).strip()
        if value and not _is_placeholder(value):
            rejected.append(f"{prefix}.{field} must remain a placeholder in the template")


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> bool:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must reference a real reviewed artifact")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_mock_dev_ref(ref):
        rejected.append(f"{path} must not reference local/mock/dev/localhost-only proof")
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


def _validate_timestamp(
    path: str,
    value: str,
    *,
    now: datetime,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if now - parsed > timedelta(hours=MAX_ALLOWED_FRESHNESS_HOURS):
        rejected.append(f"{path} is stale")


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
            if normalized in _status_keys() and str(nested).strip().casefold() in CLAIMING_STATUSES:
                rejected.append(f"{nested_path} must not claim ready/approved/score100/claimable{suffix}")
            if not template and normalized == "artifact_type" and nested == TEMPLATE_ARTIFACT_TYPE:
                rejected.append(f"{nested_path} must not be a template artifact type")
            _reject_recursive_overclaims(nested, rejected=rejected, template=template, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                template=template,
                path=f"{path}[{index}]",
            )


def _reject_recursive_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_recursive_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholders(nested, rejected=rejected, path=f"{path}[{index}]")
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in a supplied packet")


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
            if _is_forbidden_secret_key(normalized):
                rejected.append(f"{nested_path} must not appear in acceptance metadata")
            _reject_secret_like_fields_and_values(nested, rejected=rejected, path=nested_path)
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
    validated_dependency_families: list[str],
    missing: list[str],
    rejected: list[str],
    scope: str,
) -> dict[str, Any]:
    summary = {
        "local_shape_only": True,
        "requires_real_reviewed_staging_or_production_failure_probes": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
    }
    return Phase19ReadinessDependencyAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        packet_schema_version=(
            PACKET_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        supplied_shape_complete=supplied_shape_complete,
        validated_dependency_families=validated_dependency_families,
        missing=missing,
        rejected=rejected,
        blockers=[*missing, *rejected],
        helper_claims_production_or_live_evidence=False,
        helper_claims_official_bhs_movement=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        summary=summary,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _dependency_categories() -> dict[str, Mapping[str, Any]]:
    categories = production_readiness_endpoint_contract()["dependency_categories"]
    return {str(item["id"]): item for item in categories}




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


def _parse_commit_range(value: str) -> tuple[str, str] | None:
    stripped = value.strip()
    if _is_placeholder(stripped):
        return None
    parts = stripped.split("..")
    if len(parts) != 2:
        return None
    base, head = parts
    if not _is_full_sha(base) or not _is_full_sha(head):
        return None
    return base, head


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return any(
        marker in lowered
        for marker in ("placeholder", "path-to-", "replace-me", "sample", "tbd", "todo")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/").strip()
    return "docs/evidence-templates/" in lowered or ".template." in lowered or "/templates/" in lowered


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
        segment
        in {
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


def _contains_dev_mock_local(value: str) -> bool:
    lowered = value.casefold()
    return any(marker in lowered for marker in ("dev", "local", "mock", "localhost"))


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


def _is_forbidden_secret_key(normalized: str) -> bool:
    if normalized in ALLOWED_SECRET_GUARD_KEYS:
        return False
    return (
        normalized in FORBIDDEN_SECRET_FIELD_NAMES
        or normalized.endswith("_access_token")
        or normalized.endswith("_api_key")
        or normalized.endswith("_apikey")
        or normalized.endswith("_password")
        or normalized.endswith("_private_key")
        or normalized.endswith("_raw_secret")
        or normalized.endswith("_refresh_token")
        or normalized.endswith("_secret")
        or normalized.endswith("_secret_material")
        or normalized.endswith("_secret_value")
        or normalized.endswith("_session_key")
        or normalized.endswith("_token")
    )


def _boolean_claim_keys() -> set[str]:
    return {
        "approved",
        "bhs100",
        "bhs_100",
        "claimable",
        "claimable_100",
        "claimable_bhs_100",
        "complete",
        "current_repo_claimable",
        "final_claimable",
        "healthy",
        "official_bhs_100_claimed",
        "production_live_ready",
        "ready",
        "score100",
        "score_100",
    }


def _score_claim_keys() -> set[str]:
    return {
        "official_bhs_score",
        "official_score",
        "production_live_score",
        "score100",
        "score_100",
    }


def _status_keys() -> set[str]:
    return {
        "binding_status",
        "evidence_status",
        "manual_review_status",
        "readiness_state",
        "review_status",
        "status",
    }
