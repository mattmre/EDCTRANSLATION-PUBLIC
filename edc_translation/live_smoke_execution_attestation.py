"""PHASE-25 live-smoke execution attestation validation.

This module validates the local shape of a PHASE-25 execution attestation or
its non-evidence template. It does not execute a smoke test, read credentials,
verify referenced artifacts, or raise any official BHS score.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-25"
TEMPLATE_ARTIFACT_TYPE = "phase25_live_smoke_execution_attestation_template"
SUPPLIED_ARTIFACT_TYPE = "phase25_live_smoke_execution_attestation"
TEMPLATE_SCHEMA_VERSION = "phase25.live_smoke_execution_attestation_template.v1"
SUPPLIED_SCHEMA_VERSION = "phase25.live_smoke_execution_attestation.v1"

ACCEPTED_ENVIRONMENTS = frozenset(
    {"local_gpu_runtime", "approved_ubuntu_live_smoke"}
)
LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
MOCK_FIXTURE_MODEL_IDS = frozenset({"edc-local-smoke"})

TEMPLATE_EVIDENCE_STATUS = "template_non_evidence"
SUPPLIED_EVIDENCE_STATUS = "supplied_artifact_shape_only"
TEMPLATE_REVIEW_STATUSES = frozenset({"pending_review", "pending_operator_review"})
SUPPLIED_REVIEW_STATUSES = frozenset({"reviewed", "reviewed_with_blockers"})
CLAIMING_STATUS_VALUES = frozenset(
    {
        "accepted",
        "approved",
        "claimable",
        "complete",
        "current",
        "passed",
        "ready_for_claim",
        "score100",
        "satisfied",
        "validated",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "template_notice",
    "brutal_honesty_kit",
    "host_identity",
    "runtime_gpu_model_identity",
    "command_transcripts",
    "execution_artifacts",
    "non_mock_assertions",
    "reviewer_identity",
    "repository_binding",
    "bhs_run_linkage",
    "redaction_secret_scan",
    "claimability_guardrails",
    "remaining_blockers",
)
REQUIRED_HOST_FIELDS = (
    "host_label",
    "host_identity_ref",
    "environment",
    "os",
    "execution_host_fingerprint_ref",
    "gpu_inventory_ref",
)
REQUIRED_RUNTIME_FIELDS = (
    "provider_id",
    "runtime_kind",
    "runtime_ref",
    "runtime_version_ref",
    "model_id",
    "model_provenance_ref",
    "gpu_probe_ref",
    "gpu_count",
    "gpu_names_ref",
    "approved_runtime",
    "mock_runtime",
)
REQUIRED_COMMAND_FIELDS = (
    "smoke_command_ref",
    "smoke_transcript_ref",
    "runtime_probe_transcript_ref",
    "captured_at",
    "exit_code",
    "success_markers_ref",
)
REQUIRED_EXECUTION_ARTIFACT_FIELDS = (
    "request_artifact_ref",
    "request_artifact_sha256",
    "response_artifact_ref",
    "response_artifact_sha256",
    "normalized_response_sha256",
    "request_response_binding_ref",
)
REQUIRED_NON_MOCK_FIELDS = (
    "non_mock_runtime",
    "no_mock_provider",
    "no_fixture_model_id",
    "live_request_executed",
    "request_response_artifacts_reviewed",
    "assertion_ref",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "reviewer_identity_ref",
    "reviewed_at",
    "review_status",
    "review_scope",
)
REQUIRED_REPOSITORY_FIELDS = (
    "commit_sha",
    "commit_range",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_mode",
    "strict_bhs_run_manifest_ref",
    "strict_bhs_run_manifest_sha256",
    "strict_bhs_run_command_ref",
    "strict_bhs_run_exit_code",
    "claimable_100",
    "phase_id",
)
REQUIRED_REDACTION_SECRET_SCAN_FIELDS = (
    "redaction_review_ref",
    "redaction_review_sha256",
    "secret_scan_ref",
    "secret_scan_sha256",
    "contains_secret_values",
    "credential_values_recorded",
    "scan_passed",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_bhs_100",
    "production_or_live_bhs_claimed",
    "phase25_bhs_100_claimed",
    "template_is_evidence",
    "helper_verifies_artifact_existence",
    "synthetic_shape_only",
)

SECTION_REQUIRED_FIELDS = {
    "host_identity": REQUIRED_HOST_FIELDS,
    "runtime_gpu_model_identity": REQUIRED_RUNTIME_FIELDS,
    "command_transcripts": REQUIRED_COMMAND_FIELDS,
    "execution_artifacts": REQUIRED_EXECUTION_ARTIFACT_FIELDS,
    "non_mock_assertions": REQUIRED_NON_MOCK_FIELDS,
    "reviewer_identity": REQUIRED_REVIEWER_FIELDS,
    "repository_binding": REQUIRED_REPOSITORY_FIELDS,
    "bhs_run_linkage": REQUIRED_BHS_RUN_FIELDS,
    "redaction_secret_scan": REQUIRED_REDACTION_SECRET_SCAN_FIELDS,
    "claimability_guardrails": REQUIRED_GUARDRAIL_FIELDS,
}

FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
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
SECRET_KEY_TOKENS = (
    "access_key",
    "access_token",
    "api_key",
    "auth_token",
    "authorization",
    "bearer_token",
    "client_secret",
    "id_token",
    "password",
    "private_key",
    "refresh_token",
    "secret_key",
    "secret_value",
)
SECRET_SAFE_KEYS = frozenset(
    {
        "contains_secret_values",
        "credential_values_recorded",
        "redaction_secret_scan",
        "secret_scan_ref",
        "secret_scan_sha256",
    }
)

BHS_100_BLOCKERS = (
    "Template validation is not live-smoke evidence.",
    "Supplied attestation validation is shape-only and does not prove referenced artifacts exist.",
    "A reviewed non-mock local GPU or approved Ubuntu live-smoke execution artifact must be attached.",
    "Request and response artifacts must be redacted, digest-bound, and independently reviewed.",
    "Strict bhs-run output must remain nonclaimable until real reviewed evidence exists.",
    "Current commit and reviewed range must match the attestation before any local BHS movement is considered.",
)


@dataclass(frozen=True)
class LiveSmokeExecutionAttestationValidation:
    """Structured result for PHASE-25 execution attestation validation."""

    template_shape_valid: bool
    supplied_artifact_shape_valid: bool
    mode: Literal["template", "supplied_artifact", "invalid"]
    phase_id: str
    artifact_type: str
    schema_version: str
    evidence_status: str
    reviewer_id: str
    commit_sha: str
    commit_range: str
    missing: list[str]
    rejected: list[str]
    official_bhs_score: int
    claimable_bhs_100: bool
    helper_claims_live_smoke_success: bool
    helper_verifies_artifact_existence: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def live_smoke_execution_attestation_contract() -> dict[str, Any]:
    """Return the PHASE-25 execution attestation/template contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "supplied_artifact_type": SUPPLIED_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "supplied_schema_version": SUPPLIED_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "phase25_live_smoke_execution_attestation_shape_validation",
        "template_shape_only": True,
        "supplied_artifact_shape_only": True,
        "official_bhs_score": 0,
        "claimable_bhs_100": False,
        "accepted_environments": sorted(ACCEPTED_ENVIRONMENTS),
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_section_fields": {
            section: list(fields) for section, fields in SECTION_REQUIRED_FIELDS.items()
        },
        "request_response_digest_fields": [
            "execution_artifacts.request_artifact_sha256",
            "execution_artifacts.response_artifact_sha256",
            "execution_artifacts.normalized_response_sha256",
        ],
        "strict_bhs_run_linkage": {
            "bhs_run_linkage.strict_mode": True,
            "bhs_run_linkage.phase_id": PHASE_ID,
            "bhs_run_linkage.claimable_100": False,
        },
        "non_mock_gate": {
            "runtime_gpu_model_identity.mock_runtime": False,
            "runtime_gpu_model_identity.provider_id": LOCAL_PROVIDER_ID,
            "runtime_gpu_model_identity.runtime_kind": LOCAL_RUNTIME_KIND,
            "non_mock_assertions.non_mock_runtime": True,
            "non_mock_assertions.no_mock_provider": True,
            "non_mock_assertions.no_fixture_model_id": True,
            "rejected_model_ids": sorted(MOCK_FIXTURE_MODEL_IDS),
        },
        "template_as_evidence_rejected": True,
        "claiming_status_values_rejected": sorted(CLAIMING_STATUS_VALUES),
        "secret_like_keys_rejected": sorted(FORBIDDEN_SECRET_KEYS),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def remaining_phase25_execution_attestation_blockers() -> list[str]:
    """Return blockers that remain until real PHASE-25 smoke proof exists."""

    return list(BHS_100_BLOCKERS)


def load_live_smoke_execution_attestation(
    path: str | Path,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_artifact: bool = False,
) -> dict[str, Any]:
    """Load and validate a PHASE-25 execution attestation JSON file."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_live_smoke_execution_attestation(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        require_supplied_artifact=require_supplied_artifact,
    )


def validate_live_smoke_execution_attestation(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    require_supplied_artifact: bool = False,
) -> dict[str, Any]:
    """Validate a PHASE-25 template or supplied attestation shape.

    A valid supplied artifact result is shape-only. It does not mean the
    referenced smoke execution was real, reviewed, or sufficient for BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []
    mode: Literal["template", "supplied_artifact", "invalid"] = "invalid"

    if not isinstance(payload, Mapping):
        return _result(
            mode=mode,
            payload={},
            missing=[],
            rejected=["live-smoke execution attestation must be a JSON object"],
        )

    template_only = payload.get("template_only") is True
    supplied_artifact = payload.get("template_only") is False
    if template_only:
        mode = "template"
    elif supplied_artifact:
        mode = "supplied_artifact"

    _validate_top_level(
        payload,
        mode=mode,
        require_supplied_artifact=require_supplied_artifact,
        missing=missing,
        rejected=rejected,
    )

    for section_name, fields in SECTION_REQUIRED_FIELDS.items():
        section = _section(payload, section_name, missing=missing, rejected=rejected)
        if section is None:
            continue
        _require_fields(section, fields, section_name, missing=missing)
        _validate_reference_placeholders(
            section,
            mode=mode,
            path=section_name,
            rejected=rejected,
        )

    _validate_host_identity(
        _mapping(payload.get("host_identity")),
        mode=mode,
        rejected=rejected,
    )
    _validate_runtime_gpu_model_identity(
        _mapping(payload.get("runtime_gpu_model_identity")),
        mode=mode,
        rejected=rejected,
    )
    _validate_command_transcripts(
        _mapping(payload.get("command_transcripts")),
        mode=mode,
        rejected=rejected,
    )
    _validate_execution_artifacts(
        _mapping(payload.get("execution_artifacts")),
        mode=mode,
        rejected=rejected,
    )
    _validate_non_mock_assertions(
        _mapping(payload.get("non_mock_assertions")),
        rejected=rejected,
    )
    _validate_reviewer_identity(
        _mapping(payload.get("reviewer_identity")),
        mode=mode,
        rejected=rejected,
    )
    _validate_repository_binding(
        _mapping(payload.get("repository_binding")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        rejected=rejected,
    )
    _validate_bhs_run_linkage(
        _mapping(payload.get("bhs_run_linkage")),
        mode=mode,
        rejected=rejected,
    )
    _validate_redaction_secret_scan(
        _mapping(payload.get("redaction_secret_scan")),
        mode=mode,
        rejected=rejected,
    )
    _validate_claimability_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        rejected=rejected,
    )

    if supplied_artifact:
        _reject_supplied_placeholders(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    return _result(mode=mode, payload=payload, missing=missing, rejected=rejected)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    require_supplied_artifact: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    _require_fields(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact", missing=missing)

    if require_supplied_artifact and mode == "template":
        rejected.append("template artifacts cannot be supplied as live-smoke evidence")

    template_only = payload.get("template_only")
    if mode == "template":
        if payload.get("artifact_type") != TEMPLATE_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {TEMPLATE_ARTIFACT_TYPE}")
        if payload.get("schema_version") != TEMPLATE_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {TEMPLATE_SCHEMA_VERSION}")
        if payload.get("evidence_status") != TEMPLATE_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {TEMPLATE_EVIDENCE_STATUS}")
    elif mode == "supplied_artifact":
        if payload.get("artifact_type") != SUPPLIED_ARTIFACT_TYPE:
            rejected.append(f"artifact_type must be {SUPPLIED_ARTIFACT_TYPE}")
        if payload.get("schema_version") != SUPPLIED_SCHEMA_VERSION:
            rejected.append(f"schema_version must be {SUPPLIED_SCHEMA_VERSION}")
        if payload.get("evidence_status") != SUPPLIED_EVIDENCE_STATUS:
            rejected.append(f"evidence_status must be {SUPPLIED_EVIDENCE_STATUS}")
    else:
        rejected.append("template_only must be true for templates or false for supplied artifacts")

    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if template_only not in (True, False):
        rejected.append("template_only must be a boolean")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )

    blockers = payload.get("remaining_blockers")
    if not _string_list(blockers):
        rejected.append("remaining_blockers must list blockers before PHASE-25 closure")


def _validate_host_identity(
    host: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    if mode == "template":
        return
    for field in REQUIRED_HOST_FIELDS:
        if _is_blank(host.get(field)):
            rejected.append(f"host_identity.{field} must be non-empty")
    if host.get("environment") not in ACCEPTED_ENVIRONMENTS:
        rejected.append(
            "host_identity.environment must be local_gpu_runtime or approved_ubuntu_live_smoke"
        )


def _validate_runtime_gpu_model_identity(
    runtime: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    if runtime.get("provider_id") != LOCAL_PROVIDER_ID:
        rejected.append(f"runtime_gpu_model_identity.provider_id must be {LOCAL_PROVIDER_ID}")
    if runtime.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        rejected.append(
            f"runtime_gpu_model_identity.runtime_kind must be {LOCAL_RUNTIME_KIND}"
        )
    if runtime.get("approved_runtime") is not True:
        rejected.append("runtime_gpu_model_identity.approved_runtime must be true")
    if runtime.get("mock_runtime") is not False:
        rejected.append("runtime_gpu_model_identity.mock_runtime must be false")

    model_id = str(runtime.get("model_id", "")).strip()
    if not model_id:
        rejected.append("runtime_gpu_model_identity.model_id must be non-empty")
    if model_id.casefold() in MOCK_FIXTURE_MODEL_IDS:
        rejected.append("runtime_gpu_model_identity.model_id must not be edc-local-smoke")
    if _looks_mock_provider(str(runtime.get("provider_id", ""))):
        rejected.append("runtime_gpu_model_identity.provider_id must not be mock or fake")

    gpu_count = runtime.get("gpu_count")
    if mode == "supplied_artifact":
        if not isinstance(gpu_count, int) or gpu_count < 1:
            rejected.append("runtime_gpu_model_identity.gpu_count must be an integer >= 1")
        provenance = str(runtime.get("model_provenance_ref", "")).strip()
        if model_id and provenance and model_id not in provenance:
            rejected.append(
                "runtime_gpu_model_identity.model_provenance_ref must bind model_id"
            )


def _validate_command_transcripts(
    command: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    exit_code = command.get("exit_code")
    if not isinstance(exit_code, int):
        rejected.append("command_transcripts.exit_code must be an integer")
    elif mode == "supplied_artifact" and exit_code != 0:
        rejected.append("command_transcripts.exit_code must be 0 for supplied shape")


def _validate_execution_artifacts(
    artifacts: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    if mode != "supplied_artifact":
        return
    for field in (
        "request_artifact_sha256",
        "response_artifact_sha256",
        "normalized_response_sha256",
    ):
        if not _is_sha256_ref(str(artifacts.get(field, ""))):
            rejected.append(f"execution_artifacts.{field} must be SHA-256")


def _validate_non_mock_assertions(
    assertions: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    for field in (
        "non_mock_runtime",
        "no_mock_provider",
        "no_fixture_model_id",
        "live_request_executed",
        "request_response_artifacts_reviewed",
    ):
        if assertions.get(field) is not True:
            rejected.append(f"non_mock_assertions.{field} must be true")
    if _is_blank(assertions.get("assertion_ref")):
        rejected.append("non_mock_assertions.assertion_ref must be non-empty")


def _validate_reviewer_identity(
    reviewer: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    review_status = str(reviewer.get("review_status", "")).strip()
    if mode == "template":
        if review_status not in TEMPLATE_REVIEW_STATUSES:
            rejected.append(
                "reviewer_identity.review_status must be pending_review or pending_operator_review"
            )
    elif mode == "supplied_artifact":
        if review_status not in SUPPLIED_REVIEW_STATUSES:
            rejected.append(
                "reviewer_identity.review_status must be reviewed or reviewed_with_blockers"
            )
        for field in REQUIRED_REVIEWER_FIELDS:
            if _is_blank(reviewer.get(field)):
                rejected.append(f"reviewer_identity.{field} must be non-empty")


def _validate_repository_binding(
    repo: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    current_commit_sha: str,
    current_commit_range: str,
    rejected: list[str],
) -> None:
    if mode != "supplied_artifact":
        return
    commit_sha = str(repo.get("commit_sha", "")).strip()
    commit_range = str(repo.get("commit_range", "")).strip()
    if not _is_git_sha(commit_sha):
        rejected.append("repository_binding.commit_sha must be a 40-character hex SHA")
    if ".." not in commit_range:
        rejected.append("repository_binding.commit_range must contain '..'")
    if commit_sha and commit_range and commit_sha not in commit_range:
        rejected.append("repository_binding.commit_range must include commit_sha")
    if current_commit_sha and commit_sha != current_commit_sha:
        rejected.append("repository_binding.commit_sha does not match current revision")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("repository_binding.commit_range does not match reviewed range")


def _validate_bhs_run_linkage(
    bhs_run: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    if bhs_run.get("strict_mode") is not True:
        rejected.append("bhs_run_linkage.strict_mode must be true")
    if bhs_run.get("claimable_100") is not False:
        rejected.append("bhs_run_linkage.claimable_100 must be false")
    if bhs_run.get("phase_id") != PHASE_ID:
        rejected.append(f"bhs_run_linkage.phase_id must be {PHASE_ID}")
    if not isinstance(bhs_run.get("strict_bhs_run_exit_code"), int):
        rejected.append("bhs_run_linkage.strict_bhs_run_exit_code must be an integer")
    if mode == "supplied_artifact" and not _is_sha256_ref(
        str(bhs_run.get("strict_bhs_run_manifest_sha256", ""))
    ):
        rejected.append("bhs_run_linkage.strict_bhs_run_manifest_sha256 must be SHA-256")


def _validate_redaction_secret_scan(
    scan: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    rejected: list[str],
) -> None:
    if scan.get("contains_secret_values") is not False:
        rejected.append("redaction_secret_scan.contains_secret_values must be false")
    if scan.get("credential_values_recorded") is not False:
        rejected.append("redaction_secret_scan.credential_values_recorded must be false")
    if scan.get("scan_passed") is not True:
        rejected.append("redaction_secret_scan.scan_passed must be true")
    if mode == "supplied_artifact":
        for field in ("redaction_review_sha256", "secret_scan_sha256"):
            if not _is_sha256_ref(str(scan.get(field, ""))):
                rejected.append(f"redaction_secret_scan.{field} must be SHA-256")


def _validate_claimability_guardrails(
    guardrails: Mapping[str, Any],
    *,
    rejected: list[str],
) -> None:
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "claimable_bhs_100",
        "production_or_live_bhs_claimed",
        "phase25_bhs_100_claimed",
        "template_is_evidence",
        "helper_verifies_artifact_existence",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("synthetic_shape_only") is not True:
        rejected.append("claimability_guardrails.synthetic_shape_only must be true")


def _validate_reference_placeholders(
    value: Mapping[str, Any],
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    path: str,
    rejected: list[str],
) -> None:
    if mode != "template":
        return
    for key, nested in value.items():
        nested_path = f"{path}.{key}"
        if isinstance(nested, Mapping):
            _validate_reference_placeholders(
                nested,
                mode=mode,
                path=nested_path,
                rejected=rejected,
            )
        elif isinstance(nested, list):
            for index, item in enumerate(nested):
                if isinstance(item, Mapping):
                    _validate_reference_placeholders(
                        item,
                        mode=mode,
                        path=f"{nested_path}[{index}]",
                        rejected=rejected,
                    )
        elif _is_reference_or_digest_field(str(key)):
            text = str(nested).strip()
            if text and not _is_placeholder(text):
                rejected.append(f"{nested_path} must be a placeholder in a template")


def _reject_supplied_placeholders(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_supplied_placeholders(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_supplied_placeholders(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder(value):
        rejected.append(f"{path} must not be a placeholder in supplied artifact shape")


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
            if lowered in {
                "bhs_100_claimed",
                "claimable",
                "claimable_100",
                "claimable_bhs_100",
                "phase25_bhs_100_claimed",
                "production_or_live_bhs_claimed",
            } and nested is True:
                rejected.append(f"{nested_path} must not be true")
            if lowered in {
                "bhs_score",
                "official_bhs_score",
                "official_score",
                "phase25_score",
            } and nested == 100:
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
    elif isinstance(value, str):
        lowered_value = value.casefold()
        if any(token in lowered_value for token in ("100/100", "bhs_official: 100", "score100")):
            rejected.append(f"{path} must not contain fake score100 wording")


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            lowered = key_text.casefold()
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEYS
                or any(token in lowered for token in SECRET_KEY_TOKENS)
            ):
                rejected.append(f"{nested_path} must not contain secret-like keys")
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(nested, rejected=rejected, path=f"{path}[{index}]")


def _result(
    *,
    mode: Literal["template", "supplied_artifact", "invalid"],
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    reviewer = _mapping(payload.get("reviewer_identity"))
    repo = _mapping(payload.get("repository_binding"))
    template_valid = mode == "template" and not missing and not rejected
    supplied_valid = mode == "supplied_artifact" and not missing and not rejected
    return LiveSmokeExecutionAttestationValidation(
        template_shape_valid=template_valid,
        supplied_artifact_shape_valid=supplied_valid,
        mode=mode,
        phase_id=str(payload.get("phase_id", "")).strip(),
        artifact_type=str(payload.get("artifact_type", "")).strip(),
        schema_version=str(payload.get("schema_version", "")).strip(),
        evidence_status=str(payload.get("evidence_status", "")).strip(),
        reviewer_id=str(reviewer.get("reviewer_id", "")).strip(),
        commit_sha=str(repo.get("commit_sha", "")).strip(),
        commit_range=str(repo.get("commit_range", "")).strip(),
        missing=missing,
        rejected=rejected,
        official_bhs_score=0,
        claimable_bhs_100=False,
        helper_claims_live_smoke_success=False,
        helper_verifies_artifact_existence=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _section(
    payload: Mapping[str, Any],
    section_name: str,
    *,
    missing: list[str],
    rejected: list[str],
) -> Mapping[str, Any] | None:
    section = payload.get(section_name)
    if section is None:
        missing.append(section_name)
        return None
    if not isinstance(section, Mapping):
        rejected.append(f"{section_name} must be a JSON object")
        return None
    return section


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




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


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


def _is_reference_or_digest_field(key: str) -> bool:
    lowered = key.casefold()
    return lowered.endswith("_ref") or lowered.endswith("_sha256")


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    return stripped.startswith("<") and stripped.endswith(">")


def _is_sha256_ref(value: str) -> bool:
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


def _is_status_key(value: str) -> bool:
    return value == "status" or value.endswith("_status") or value == "evidence_status"


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUS_VALUES


def _looks_mock_provider(value: str) -> bool:
    lowered = value.strip().casefold().replace("_", "-")
    if lowered in {"mock", "fake", "fixture"}:
        return True
    tokens = [token for token in lowered.replace(".", "-").split("-") if token]
    return any(token in {"mock", "fake", "fixture"} for token in tokens)
