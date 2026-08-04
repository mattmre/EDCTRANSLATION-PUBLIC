"""PHASE-19 readiness failure attestation validation.

This module validates the local shape of readiness failure attestation packets.
It does not call /readyz, contact live providers, authenticate reviewers,
verify artifacts, or raise official/production BHS.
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
TEMPLATE_ARTIFACT_TYPE = "phase19_readiness_failure_attestation_template"
ATTESTATION_ARTIFACT_TYPE = "phase19_readiness_failure_attestation"
TEMPLATE_SCHEMA_VERSION = "phase19.readiness_failure_attestation_template.v1"
ATTESTATION_SCHEMA_VERSION = "phase19.readiness_failure_attestation.v1"

READYZ_ENDPOINT_ID = "readyz"
AUTO_ROUTE_ENDPOINT_ID = "auto_route_readiness"
READYZ_PATH = "/readyz"
AUTO_ROUTE_PATH = "/api/v1/translation/readiness/auto-route"
REQUIRED_ENDPOINT_IDS = (READYZ_ENDPOINT_ID, AUTO_ROUTE_ENDPOINT_ID)
EXPECTED_FAILURE_HTTP_STATUS = 503
MAX_ALLOWED_FRESHNESS_HOURS = 720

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
    "dependency_failure_probes",
    "pr_check_refs",
    "aggregate_ledger_linkage",
    "manual_review_refs",
    "acceptance_rules",
    "claimability_guardrails",
    "required_before_phase19_close",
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
    "cluster_or_runtime_ref",
    "namespace_or_service_ref",
    "readiness_base_url_ref",
    "identity_review_ref",
    "identity_review_sha256",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pull_request_ref",
    "pull_request_review_ref",
    "check_run_ref",
    "ci_workflow_ref",
    "branch_protection_ref",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_breakdown_ref",
    "aggregate_breakdown_sha256",
    "bhs_ledger_ref",
    "bhs_ledger_sha256",
    "ledger_row_ref",
    "ledger_review_ref",
)
REQUIRED_MANUAL_REVIEW_FIELDS = (
    "manual_review_ref",
    "manual_review_sha256",
    "reviewer_identity_ref",
    "independence_attestation_ref",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "review_status",
)
REQUIRED_DEPENDENCY_FIELDS = (
    "dependency_family",
    "configured_by",
    "required_failure_mode",
    "status",
    "endpoint_probes",
    "manual_review_ref",
    "manual_review_sha256",
    "reviewed_commit_sha",
    "reviewed_commit_range",
    "review_status",
)
REQUIRED_ENDPOINT_PROBE_FIELDS = (
    "endpoint_id",
    "endpoint_path",
    "method",
    "expected_fail_closed",
    "expected_http_status",
    "observed_http_status",
    "endpoint_ref",
    "command_transcript_ref",
    "command_transcript_sha256",
    "response_ref",
    "response_sha256",
    "failure_injection_ref",
    "failure_injection_sha256",
    "review_ref",
    "review_sha256",
)

TEMPLATE_DEPENDENCY_STATUSES = {
    "missing_real_evidence",
    "placeholder_non_evidence",
    "template_required",
}
SUPPLIED_DEPENDENCY_STATUSES = {
    "failure_probe_supplied",
    "pending_external_validation",
    "shape_only_reviewed",
}
TEMPLATE_REVIEW_STATUSES = {
    "missing_real_review",
    "template_required",
}
SUPPLIED_REVIEW_STATUSES = {
    "pending_external_validation",
    "review_ref_supplied",
    "shape_only_reviewed",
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
    "ready",
    "ready_for_claim",
    "reviewed-approved",
    "reviewed-pass",
    "satisfied",
    "score100",
    "validated",
}
FORBIDDEN_SECRET_FIELD_NAMES = {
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
SECRET_VALUE_MARKERS = (
    "authorization: bearer ",
    "bearer ",
    "password=",
    "api_key=",
    "client_secret=",
    "secret=",
    "token=",
    "-----begin private key-----",
)

BHS_100_BLOCKERS = (
    "PHASE-19 readiness failure attestation is local shape validation only.",
    "Reviewed /readyz and auto-route failure probes must exist for database, "
    "Kafka, auth store/provider, model cache, GPU/runtime, and live-provider "
    "dependencies.",
    "Every endpoint ref, command transcript, digest, environment identity, PR "
    "check ref, aggregate/ledger link, and manual review ref must be authentic.",
    "Templates, placeholders, local/mock/dev probe refs, stale commit ranges, "
    "fake ready/approved/score100/claimable flags, and secret-like metadata "
    "remain rejected.",
    "Strict bhs-run plus independent manual review are still required before "
    "any production/live BHS movement.",
    "Official BHS remains 0 and claimable BHS 100 remains false in this helper.",
)


@dataclass(frozen=True)
class Phase19ReadinessFailureAttestationResult:
    """Structured result for PHASE-19 readiness failure attestation checks."""

    phase: str
    scope: str
    template_artifact_type: str
    attestation_artifact_type: str
    template_schema_version: str
    attestation_schema_version: str
    template_shape_valid: bool
    attestation_shape_valid: bool
    supplied_shape_complete: bool
    validated_dependency_families: list[str]
    missing: list[str]
    rejected: list[str]
    helper_claims_production_or_live_evidence: bool
    helper_claims_official_bhs_movement: bool
    official_bhs_score: int
    claimable_bhs_100: bool
    summary: dict[str, Any]
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase19_readiness_failure_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-19 readiness failure attestation contract."""

    categories = _dependency_categories()
    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "attestation_artifact_type": ATTESTATION_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "attestation_schema_version": ATTESTATION_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "readiness_failure_attestation_shape_validation",
        "required_dependency_families": list(categories),
        "required_endpoint_ids": list(REQUIRED_ENDPOINT_IDS),
        "required_endpoint_paths": [READYZ_PATH, AUTO_ROUTE_PATH],
        "expected_failure_http_status": EXPECTED_FAILURE_HTTP_STATUS,
        "max_allowed_freshness_hours": MAX_ALLOWED_FRESHNESS_HOURS,
        "required_dependency_configuration": {
            family: list(spec.get("configured_by", []))
            for family, spec in categories.items()
        },
        "required_current_revision_fields": list(REQUIRED_REVISION_FIELDS),
        "required_environment_identity_fields": list(REQUIRED_ENVIRONMENT_FIELDS),
        "required_pr_check_fields": list(REQUIRED_PR_CHECK_FIELDS),
        "required_aggregate_ledger_fields": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
        "required_manual_review_fields": list(REQUIRED_MANUAL_REVIEW_FIELDS),
        "required_dependency_probe_fields": list(REQUIRED_DEPENDENCY_FIELDS),
        "required_endpoint_probe_fields": list(REQUIRED_ENDPOINT_PROBE_FIELDS),
        "template_must_be_non_evidence": True,
        "reject_templates_as_evidence": True,
        "reject_placeholder_refs_in_supplied_packets": True,
        "reject_local_mock_dev_probe_refs": True,
        "reject_fake_current_claimability": True,
        "synthetic_supplied_shape_can_validate": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase19_readiness_failure_attestation_blockers(),
    }


def load_phase19_readiness_failure_attestation_template(path: str | Path) -> dict[str, Any]:
    """Load and validate a checked-in PHASE-19 attestation template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase19_readiness_failure_attestation_template(payload)


def load_phase19_readiness_failure_attestation(
    path: str | Path,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Load and validate a supplied PHASE-19 attestation packet shape."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase19_readiness_failure_attestation(payload, now=now)


def validate_phase19_readiness_failure_attestation_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as explicit non-evidence."""

    return _validate(payload, mode="template", now=None)


def validate_phase19_readiness_failure_attestation(
    payload: Any,
    *,
    now: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate a supplied PHASE-19 readiness failure attestation shape.

    A valid supplied shape means every required field and reference is present.
    It remains local shape validation only and never makes BHS 100 claimable.
    """

    return _validate(payload, mode="attestation", now=_coerce_now(now))


def phase19_readiness_failure_attestation_blockers() -> list[str]:
    """Return PHASE-19 blockers that remain after local shape validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    now: datetime | None,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    validated_dependency_families: list[str] = []

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            attestation_shape_valid=False,
            supplied_shape_complete=False,
            missing=[],
            rejected=["PHASE-19 readiness failure attestation must be a JSON object"],
            validated_dependency_families=[],
            scope=f"phase19_readiness_failure_{mode}_validation",
        )

    _validate_top_level(payload, mode=mode, now=now, missing=missing, rejected=rejected)
    _validate_bhk(_mapping(payload.get("brutal_honesty_kit")), missing=missing, rejected=rejected)
    current_revision = _mapping(payload.get("current_revision"))
    current_commit, current_range = _validate_current_revision(
        current_revision,
        mode=mode,
        now=now,
        missing=missing,
        rejected=rejected,
    )
    _validate_environment_identity(
        _mapping(payload.get("environment_identity")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    probes_complete = _validate_dependency_failure_probes(
        payload.get("dependency_failure_probes"),
        mode=mode,
        current_commit_sha=current_commit,
        current_commit_range=current_range,
        missing=missing,
        rejected=rejected,
        validated_dependency_families=validated_dependency_families,
    )
    _validate_pr_check_refs(
        _mapping(payload.get("pr_check_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_aggregate_ledger_linkage(
        _mapping(payload.get("aggregate_ledger_linkage")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_manual_review_refs(
        _mapping(payload.get("manual_review_refs")),
        mode=mode,
        current_commit_sha=current_commit,
        current_commit_range=current_range,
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
    if not _string_list(payload.get("required_before_phase19_close")):
        rejected.append("required_before_phase19_close must be a non-empty list")

    _reject_recursive_overclaims(payload, rejected=rejected, mode=mode)
    _reject_secret_like_fields_and_values(payload, rejected=rejected)
    if mode == "attestation":
        _reject_recursive_placeholders(payload, rejected=rejected)

    valid = not missing and not rejected
    return _result(
        template_shape_valid=mode == "template" and valid,
        attestation_shape_valid=mode == "attestation" and valid,
        supplied_shape_complete=mode == "attestation" and probes_complete and valid,
        missing=missing,
        rejected=rejected,
        validated_dependency_families=validated_dependency_families,
        scope=f"phase19_readiness_failure_{mode}_validation",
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

    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else ATTESTATION_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else ATTESTATION_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"
    expected_status = (
        "template_non_evidence" if mode == "template" else "supplied_shape_only"
    )

    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if mode == "attestation" and payload.get("artifact_type") == TEMPLATE_ARTIFACT_TYPE:
        rejected.append("template artifact_type must not be supplied as evidence")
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
    else:
        if now is None:
            raise AssertionError("now is required for attestation validation")
        _validate_timestamp(
            "generated_at",
            generated_at,
            now=now,
            max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
            rejected=rejected,
        )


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
    now: datetime | None,
    missing: list[str],
    rejected: list[str],
) -> tuple[str | None, str | None]:
    for field in REQUIRED_REVISION_FIELDS:
        if _is_blank(revision.get(field)):
            missing.append(f"current_revision.{field}")

    binding_status = str(revision.get("binding_status", "")).strip()
    expected_binding = (
        "template_placeholder" if mode == "template" else "current_revision_recorded"
    )
    if binding_status != expected_binding:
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

    if commit_sha and not _is_full_sha(commit_sha):
        rejected.append("current_revision.commit_sha must be a 40-character hex SHA")
    range_parts = _parse_commit_range(commit_range)
    if commit_range and range_parts is None:
        rejected.append("current_revision.commit_range must be '<base-sha>..<head-sha>'")
    elif range_parts and commit_sha and range_parts[1] != commit_sha:
        rejected.append("current_revision.commit_range head must match commit_sha")
    if generated_at:
        if now is None:
            raise AssertionError("now is required for attestation validation")
        _validate_timestamp(
            "current_revision.generated_at",
            generated_at,
            now=now,
            max_age_hours=MAX_ALLOWED_FRESHNESS_HOURS,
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
) -> None:
    for field in REQUIRED_ENVIRONMENT_FIELDS:
        if _is_blank(environment.get(field)):
            missing.append(f"environment_identity.{field}")

    if mode == "template":
        for field in REQUIRED_ENVIRONMENT_FIELDS:
            if field == "environment_type":
                continue
            value = str(environment.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"environment_identity.{field} must remain a placeholder")
        return

    environment_type = str(environment.get("environment_type", "")).strip()
    if environment_type not in {"approved_staging", "production"}:
        rejected.append(
            "environment_identity.environment_type must be approved_staging or production"
        )
    environment_id = str(environment.get("environment_id", "")).strip()
    if _contains_dev_mock_local(environment_id):
        rejected.append("environment_identity.environment_id must not be local/mock/dev")

    for field in (
        "deployment_ref",
        "cluster_or_runtime_ref",
        "namespace_or_service_ref",
        "readiness_base_url_ref",
        "identity_review_ref",
    ):
        _require_real_ref(
            f"environment_identity.{field}",
            environment.get(field),
            rejected,
        )
    _require_sha256(
        "environment_identity.identity_review_sha256",
        environment.get("identity_review_sha256"),
        rejected,
    )


def _validate_dependency_failure_probes(
    value: Any,
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
    validated_dependency_families: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append("dependency_failure_probes must be a list")
        return False

    by_family: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"dependency_failure_probes[{index}] must be an object")
            continue
        family = str(item.get("dependency_family", "")).strip()
        if not family:
            missing.append(f"dependency_failure_probes[{index}].dependency_family")
            continue
        if family in by_family:
            rejected.append(f"duplicate dependency failure probe: {family}")
        by_family[family] = item

    expected = set(_dependency_categories())
    observed = set(by_family)
    for family in sorted(expected - observed):
        missing.append(f"dependency_failure_probes.{family}")
    for family in sorted(observed - expected):
        rejected.append(f"unknown dependency family: {family}")

    complete_count = 0
    for family in _dependency_categories():
        item = by_family.get(family)
        if not item:
            continue
        validated_dependency_families.append(family)
        item_complete = _validate_dependency_failure_probe(
            family,
            item,
            mode=mode,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            missing=missing,
            rejected=rejected,
        )
        if mode == "attestation" and item_complete:
            complete_count += 1

    return complete_count == len(_dependency_categories())


def _validate_dependency_failure_probe(
    family: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = f"dependency_failure_probes.{family}"
    for field in REQUIRED_DEPENDENCY_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{prefix}.{field}")

    expected_config = set(_dependency_categories()[family].get("configured_by", []))
    observed_config = set(_string_list(item.get("configured_by")))
    if expected_config != observed_config:
        rejected.append(
            f"{prefix}.configured_by must match production_readiness_endpoint_contract"
        )

    status = str(item.get("status", "")).strip()
    allowed_statuses = (
        TEMPLATE_DEPENDENCY_STATUSES if mode == "template" else SUPPLIED_DEPENDENCY_STATUSES
    )
    if status not in allowed_statuses:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed_statuses)}")
    if _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim readiness or approval")

    if mode == "template":
        _validate_template_review_binding(prefix, item, rejected=rejected)
    else:
        _validate_supplied_review_binding(
            prefix,
            item,
            current_commit_sha=current_commit_sha,
            current_commit_range=current_commit_range,
            rejected=rejected,
        )

    endpoint_complete = _validate_endpoint_probes(
        prefix,
        item.get("endpoint_probes"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "template":
        return False
    return endpoint_complete and _has_real_review_binding(item)


def _validate_endpoint_probes(
    prefix: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    if not isinstance(value, list):
        rejected.append(f"{prefix}.endpoint_probes must be a list")
        return False

    by_endpoint: dict[str, Mapping[str, Any]] = {}
    for index, item in enumerate(value):
        if not isinstance(item, Mapping):
            rejected.append(f"{prefix}.endpoint_probes[{index}] must be an object")
            continue
        endpoint_id = str(item.get("endpoint_id", "")).strip()
        if not endpoint_id:
            missing.append(f"{prefix}.endpoint_probes[{index}].endpoint_id")
            continue
        if endpoint_id in by_endpoint:
            rejected.append(f"{prefix}.endpoint_probes duplicate endpoint: {endpoint_id}")
        by_endpoint[endpoint_id] = item

    observed = set(by_endpoint)
    expected = set(REQUIRED_ENDPOINT_IDS)
    for endpoint_id in sorted(expected - observed):
        missing.append(f"{prefix}.endpoint_probes.{endpoint_id}")
    for endpoint_id in sorted(observed - expected):
        rejected.append(f"{prefix}.endpoint_probes unknown endpoint: {endpoint_id}")

    complete_count = 0
    for endpoint_id in REQUIRED_ENDPOINT_IDS:
        item = by_endpoint.get(endpoint_id)
        if not item:
            continue
        if _validate_endpoint_probe(prefix, endpoint_id, item, mode=mode, missing=missing, rejected=rejected):
            complete_count += 1
    return complete_count == len(REQUIRED_ENDPOINT_IDS)


def _validate_endpoint_probe(
    prefix: str,
    endpoint_id: str,
    item: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    endpoint_prefix = f"{prefix}.endpoint_probes.{endpoint_id}"
    for field in REQUIRED_ENDPOINT_PROBE_FIELDS:
        if _is_blank(item.get(field)):
            missing.append(f"{endpoint_prefix}.{field}")

    expected_path = READYZ_PATH if endpoint_id == READYZ_ENDPOINT_ID else AUTO_ROUTE_PATH
    if item.get("endpoint_path") != expected_path:
        rejected.append(f"{endpoint_prefix}.endpoint_path must be {expected_path}")
    if item.get("method") != "GET":
        rejected.append(f"{endpoint_prefix}.method must be GET")
    if item.get("expected_fail_closed") is not True:
        rejected.append(f"{endpoint_prefix}.expected_fail_closed must be true")
    if item.get("expected_http_status") != EXPECTED_FAILURE_HTTP_STATUS:
        rejected.append(
            f"{endpoint_prefix}.expected_http_status must be {EXPECTED_FAILURE_HTTP_STATUS}"
        )

    if mode == "template":
        for field in (
            "observed_http_status",
            "endpoint_ref",
            "command_transcript_ref",
            "command_transcript_sha256",
            "response_ref",
            "response_sha256",
            "failure_injection_ref",
            "failure_injection_sha256",
            "review_ref",
            "review_sha256",
        ):
            value = str(item.get(field, "")).strip()
            if value and not _is_placeholder(value):
                rejected.append(f"{endpoint_prefix}.{field} must remain a placeholder")
        return False

    if item.get("observed_http_status") != EXPECTED_FAILURE_HTTP_STATUS:
        rejected.append(
            f"{endpoint_prefix}.observed_http_status must be {EXPECTED_FAILURE_HTTP_STATUS}"
        )
    for field in (
        "endpoint_ref",
        "command_transcript_ref",
        "response_ref",
        "failure_injection_ref",
        "review_ref",
    ):
        _require_real_ref(f"{endpoint_prefix}.{field}", item.get(field), rejected)
    for field in (
        "command_transcript_sha256",
        "response_sha256",
        "failure_injection_sha256",
        "review_sha256",
    ):
        _require_sha256(f"{endpoint_prefix}.{field}", item.get(field), rejected)

    return all(
        _has_real_ref(item.get(field))
        for field in (
            "endpoint_ref",
            "command_transcript_ref",
            "response_ref",
            "failure_injection_ref",
            "review_ref",
        )
    ) and all(
        _is_sha256_ref(str(item.get(field, "")))
        for field in (
            "command_transcript_sha256",
            "response_sha256",
            "failure_injection_sha256",
            "review_sha256",
        )
    )


def _validate_template_review_binding(
    prefix: str,
    item: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in ("manual_review_ref", "manual_review_sha256", "reviewed_commit_sha", "reviewed_commit_range"):
        value = str(item.get(field, "")).strip()
        if value and not _is_placeholder(value):
            rejected.append(f"{prefix}.{field} must remain a placeholder")
    if item.get("review_status") not in TEMPLATE_REVIEW_STATUSES:
        rejected.append(
            f"{prefix}.review_status must be one of {sorted(TEMPLATE_REVIEW_STATUSES)}"
        )


def _validate_supplied_review_binding(
    prefix: str,
    item: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    _require_real_ref(f"{prefix}.manual_review_ref", item.get("manual_review_ref"), rejected)
    _require_sha256(f"{prefix}.manual_review_sha256", item.get("manual_review_sha256"), rejected)
    _validate_reviewed_commit_binding(
        prefix,
        item,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if item.get("review_status") not in SUPPLIED_REVIEW_STATUSES:
        rejected.append(
            f"{prefix}.review_status must be one of {sorted(SUPPLIED_REVIEW_STATUSES)}"
        )


def _validate_reviewed_commit_binding(
    prefix: str,
    item: Mapping[str, Any],
    *,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    rejected: list[str],
) -> None:
    reviewed_commit_sha = str(item.get("reviewed_commit_sha", "")).strip()
    reviewed_commit_range = str(item.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(reviewed_commit_sha):
        rejected.append(f"{prefix}.reviewed_commit_sha must be a 40-character hex SHA")
    elif current_commit_sha and reviewed_commit_sha != current_commit_sha:
        rejected.append(f"{prefix}.reviewed_commit_sha must match current_revision.commit_sha")
    if _parse_commit_range(reviewed_commit_range) is None:
        rejected.append(f"{prefix}.reviewed_commit_range must be '<base-sha>..<head-sha>'")
    elif current_commit_range and reviewed_commit_range != current_commit_range:
        rejected.append(f"{prefix}.reviewed_commit_range must match current_revision.commit_range")


def _validate_pr_check_refs(
    refs: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_PR_CHECK_FIELDS:
        if _is_blank(refs.get(field)):
            missing.append(f"pr_check_refs.{field}")
    if mode == "template":
        _require_template_placeholders("pr_check_refs", refs, REQUIRED_PR_CHECK_FIELDS, rejected)
        return
    for field in REQUIRED_PR_CHECK_FIELDS:
        _require_real_ref(f"pr_check_refs.{field}", refs.get(field), rejected)


def _validate_aggregate_ledger_linkage(
    linkage: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_AGGREGATE_LEDGER_FIELDS:
        if _is_blank(linkage.get(field)):
            missing.append(f"aggregate_ledger_linkage.{field}")
    if mode == "template":
        _require_template_placeholders(
            "aggregate_ledger_linkage",
            linkage,
            REQUIRED_AGGREGATE_LEDGER_FIELDS,
            rejected,
        )
        return
    for field in (
        "aggregate_breakdown_ref",
        "bhs_ledger_ref",
        "ledger_row_ref",
        "ledger_review_ref",
    ):
        _require_real_ref(f"aggregate_ledger_linkage.{field}", linkage.get(field), rejected)
    for field in ("aggregate_breakdown_sha256", "bhs_ledger_sha256"):
        _require_sha256(f"aggregate_ledger_linkage.{field}", linkage.get(field), rejected)


def _validate_manual_review_refs(
    review: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str | None,
    current_commit_range: str | None,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_MANUAL_REVIEW_FIELDS:
        if _is_blank(review.get(field)):
            missing.append(f"manual_review_refs.{field}")
    if mode == "template":
        _require_template_placeholders(
            "manual_review_refs",
            review,
            ("manual_review_ref", "manual_review_sha256", "reviewer_identity_ref", "independence_attestation_ref", "reviewed_commit_sha", "reviewed_commit_range"),
            rejected,
        )
        if review.get("review_status") not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                f"manual_review_refs.review_status must be one of {sorted(TEMPLATE_REVIEW_STATUSES)}"
            )
        return

    for field in (
        "manual_review_ref",
        "reviewer_identity_ref",
        "independence_attestation_ref",
    ):
        _require_real_ref(f"manual_review_refs.{field}", review.get(field), rejected)
    _require_sha256(
        "manual_review_refs.manual_review_sha256",
        review.get("manual_review_sha256"),
        rejected,
    )
    _validate_reviewed_commit_binding(
        "manual_review_refs",
        review,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    if review.get("review_status") not in SUPPLIED_REVIEW_STATUSES:
        rejected.append(
            f"manual_review_refs.review_status must be one of {sorted(SUPPLIED_REVIEW_STATUSES)}"
        )


def _validate_acceptance_rules(
    rules: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    required_true = (
        "fail_closed",
        "require_readyz_failure_probe",
        "require_auto_route_failure_probe",
        "require_all_dependency_families",
        "require_current_commit_and_range",
        "require_environment_identity",
        "require_pr_and_check_refs",
        "require_aggregate_ledger_linkage",
        "require_manual_review_refs",
        "require_command_transcript_digests",
        "reject_templates_as_evidence",
        "reject_placeholders_as_evidence",
        "reject_local_mock_dev_probe_refs",
        "reject_secret_like_metadata",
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
        "claimable_bhs_100",
        "claimable_100",
        "current_repo_claimable",
        "official_bhs_score",
        "production_live_score",
        "helper_claims_production_or_live_evidence",
        "helper_claims_official_bhs_movement",
        "local_shape_validation_can_raise_official_bhs",
        "synthetic_packet_validates_shape_only",
    )
    for field in required_fields:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_bhs_100",
        "claimable_100",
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
    if guardrails.get("synthetic_packet_validates_shape_only") is not True:
        rejected.append(
            "claimability_guardrails.synthetic_packet_validates_shape_only must be true"
        )


def _require_template_placeholders(
    prefix: str,
    item: Mapping[str, Any],
    fields: tuple[str, ...],
    rejected: list[str],
) -> None:
    for field in fields:
        value = str(item.get(field, "")).strip()
        if value and not _is_placeholder(value):
            rejected.append(f"{prefix}.{field} must remain a placeholder")


def _has_real_review_binding(item: Mapping[str, Any]) -> bool:
    return (
        _has_real_ref(item.get("manual_review_ref"))
        and _is_sha256_ref(str(item.get("manual_review_sha256", "")))
        and _is_full_sha(str(item.get("reviewed_commit_sha", "")).strip())
        and _parse_commit_range(str(item.get("reviewed_commit_range", "")).strip())
        is not None
    )


def _require_real_ref(path: str, value: Any, rejected: list[str]) -> None:
    ref = str(value or "").strip()
    if not ref or _is_placeholder(ref):
        rejected.append(f"{path} must reference a real artifact")
        return
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
    if _is_dev_or_local_ref(ref):
        rejected.append(f"{path} must not reference local/mock/dev artifacts")


def _require_sha256(path: str, value: Any, rejected: list[str]) -> None:
    digest = str(value or "").strip()
    if not digest or _is_placeholder(digest):
        rejected.append(f"{path} must be a real SHA-256 digest")
        return
    if not _is_sha256_ref(digest):
        rejected.append(f"{path} must be SHA-256")


def _validate_timestamp(
    path: str,
    value: str,
    *,
    now: datetime,
    max_age_hours: int,
    rejected: list[str],
) -> None:
    parsed = _parse_timestamp(value)
    if parsed is None:
        rejected.append(f"{path} must be an ISO-8601 timestamp")
        return
    if parsed > now + timedelta(minutes=5):
        rejected.append(f"{path} must not be in the future")
        return
    if now - parsed > timedelta(hours=max_age_hours):
        rejected.append(f"{path} is stale")


def _reject_recursive_overclaims(
    value: Any,
    *,
    rejected: list[str],
    mode: str,
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            normalized = key_text.casefold().replace("-", "_")
            if normalized in _boolean_claim_keys() and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if normalized in _score_claim_keys() and nested == 100:
                rejected.append(f"{nested_path} must not be 100")
            if normalized in _status_keys() and _is_claiming_status(nested):
                rejected.append(f"{nested_path} must not claim readiness or approval")
            if mode == "attestation" and normalized == "artifact_type" and nested == TEMPLATE_ARTIFACT_TYPE:
                rejected.append(f"{nested_path} must not be a template artifact type")
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                mode=mode,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                mode=mode,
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
            _reject_recursive_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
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
                rejected.append(f"{nested_path} must not appear in readiness metadata")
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
        lowered_value = value.casefold()
        if any(marker in lowered_value for marker in SECRET_VALUE_MARKERS):
            rejected.append(f"{path} must not contain secret-like values")


def _result(
    *,
    template_shape_valid: bool,
    attestation_shape_valid: bool,
    supplied_shape_complete: bool,
    missing: list[str],
    rejected: list[str],
    validated_dependency_families: list[str],
    scope: str,
) -> dict[str, Any]:
    summary = {
        "local_shape_only": True,
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_movement": False,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
    }
    return Phase19ReadinessFailureAttestationResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        attestation_artifact_type=ATTESTATION_ARTIFACT_TYPE,
        template_schema_version=(
            TEMPLATE_SCHEMA_VERSION
        ),
        attestation_schema_version=(
            ATTESTATION_SCHEMA_VERSION
        ),
        template_shape_valid=template_shape_valid,
        attestation_shape_valid=attestation_shape_valid,
        supplied_shape_complete=supplied_shape_complete,
        validated_dependency_families=validated_dependency_families,
        missing=missing,
        rejected=rejected,
        helper_claims_production_or_live_evidence=False,
        helper_claims_official_bhs_movement=False,
        official_bhs_score=0,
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


def _has_real_ref(value: Any) -> bool:
    text = str(value or "").strip()
    return bool(text) and not _is_placeholder(text) and not _is_dev_or_local_ref(text)


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_template_ref(value: str) -> bool:
    lowered = value.casefold().replace("\\", "/")
    name = lowered.rsplit("/", 1)[-1]
    return "docs/evidence-templates/" in lowered or name.endswith(".template.json")


def _is_dev_or_local_ref(value: str) -> bool:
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


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_forbidden_secret_key(normalized: str) -> bool:
    return (
        normalized in FORBIDDEN_SECRET_FIELD_NAMES
        or normalized.endswith("_api_key")
        or normalized.endswith("_apikey")
        or normalized.endswith("_password")
        or normalized.endswith("_private_key")
        or normalized.endswith("_raw_secret")
        or normalized.endswith("_refresh_token")
        or normalized.endswith("_secret")
        or normalized.endswith("_secret_value")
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
        "review_status",
        "status",
    }
