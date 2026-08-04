"""PHASE-25 live-smoke capture package evidence helpers.

The validator in this module checks the JSON shape required before a local GPU
or approved Ubuntu live-smoke capture can be considered reviewed evidence. It
does not run a smoke test, read SSH credentials, or promote any BHS score.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal


ARTIFACT_TYPE = "edc_translation_live_smoke_capture_package"
ARTIFACT_VERSION = "1.0"
TEMPLATE_STATUS = "template"
ACCEPTED_ARTIFACT_STATUSES = frozenset({"passed", "reviewed"})
ACCEPTED_EVIDENCE_KINDS = frozenset(
    {"local_gpu_runtime", "approved_ubuntu_live_smoke"}
)
ACCEPTED_REVIEW_STATUSES = frozenset({"approved", "accepted"})
MOCK_MODEL_IDS = frozenset({"edc-local-smoke"})

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "artifact_version",
    "status",
    "evidence_kind",
    "host_identity",
    "model_runtime_identity",
    "command_transcript",
    "non_mock_assertion",
    "reviewer",
    "repository_binding",
    "bhs_run_linkage",
    "bhs_claim",
)
REQUIRED_HOST_FIELDS = (
    "host_label",
    "host_id",
    "environment",
    "os",
    "gpu_summary_ref",
)
REQUIRED_MODEL_RUNTIME_FIELDS = (
    "provider_id",
    "runtime_kind",
    "model_id",
    "model_provenance_ref",
    "approved_runtime",
    "mock_runtime",
)
REQUIRED_TRANSCRIPT_FIELDS = (
    "transcript_ref",
    "command_ref",
    "captured_at",
    "exit_code",
    "contains_success_markers",
    "redacted_secrets",
)
REQUIRED_NON_MOCK_FIELDS = (
    "non_mock",
    "no_mock_provider",
    "no_fixture_model",
    "attestation",
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewed_by",
    "reviewed_at",
    "review_status",
)
REQUIRED_REPOSITORY_FIELDS = (
    "commit_sha",
    "commit_range",
)
REQUIRED_BHS_RUN_FIELDS = (
    "strict_bhs_run_manifest_ref",
    "strict_bhs_run_command_ref",
    "claimable_100",
    "phase_id",
)
REQUIRED_BHS_CLAIM_FIELDS = (
    "production_or_live_bhs_claimed",
    "phase25_bhs_100_claimed",
)


@dataclass(frozen=True)
class LiveSmokeCaptureValidation:
    """Structured validation result for a PHASE-25 capture package."""

    valid: bool
    mode: Literal["template", "artifact"]
    evidence_kind: str
    status: str
    reviewer: str
    commit_sha: str
    commit_range: str
    blockers: list[str]
    production_or_live_bhs_claimed: bool
    phase25_bhs_100_claimed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def live_smoke_capture_package_contract() -> dict[str, Any]:
    """Return the reviewed capture-package/template evidence contract."""

    return {
        "scope": "phase25_live_smoke_capture_package",
        "artifact_type": ARTIFACT_TYPE,
        "artifact_version": ARTIFACT_VERSION,
        "accepted_status_values": sorted(ACCEPTED_ARTIFACT_STATUSES),
        "template_status": TEMPLATE_STATUS,
        "accepted_evidence_kinds": sorted(ACCEPTED_EVIDENCE_KINDS),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "host_identity": list(REQUIRED_HOST_FIELDS),
            "model_runtime_identity": list(REQUIRED_MODEL_RUNTIME_FIELDS),
            "command_transcript": list(REQUIRED_TRANSCRIPT_FIELDS),
            "non_mock_assertion": list(REQUIRED_NON_MOCK_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "repository_binding": list(REQUIRED_REPOSITORY_FIELDS),
            "bhs_run_linkage": list(REQUIRED_BHS_RUN_FIELDS),
            "bhs_claim": list(REQUIRED_BHS_CLAIM_FIELDS),
        },
        "non_mock_gate": {
            "non_mock_assertion.non_mock": True,
            "non_mock_assertion.no_mock_provider": True,
            "non_mock_assertion.no_fixture_model": True,
            "model_runtime_identity.mock_runtime": False,
            "rejected_model_ids": sorted(MOCK_MODEL_IDS),
        },
        "review_gate": {
            "reviewer.review_status": sorted(ACCEPTED_REVIEW_STATUSES),
            "reviewer.reviewed_by": "required",
            "reviewer.reviewed_at": "required",
        },
        "current_revision_gate": {
            "repository_binding.commit_sha": "must match current revision when supplied",
            "repository_binding.commit_range": "must match reviewed range when supplied",
        },
        "strict_bhs_run_linkage": {
            "bhs_run_linkage.phase_id": "PHASE-25",
            "bhs_run_linkage.claimable_100": False,
            "bhs_run_linkage.strict_bhs_run_manifest_ref": "required",
            "bhs_run_linkage.strict_bhs_run_command_ref": "required",
        },
        "non_claiming_template_rule": (
            "Templates may validate structurally only with status=template and "
            "must keep both bhs_claim flags false."
        ),
        "remaining_blockers_for_current_repo": remaining_phase25_capture_blockers(),
    }


def remaining_phase25_capture_blockers() -> list[str]:
    """Return blockers that still prevent current PHASE-25 live-smoke closure."""

    return [
        "No reviewed non-mock local GPU/runtime or approved Ubuntu live-smoke capture package is committed here.",
        "The prior Ubuntu SSH attempt was not usable through passwordless noninteractive authentication.",
        "No credentials, passwords, or private keys may be committed to satisfy this evidence gate.",
        "Strict bhs-run remains linked only as non-claimable until reviewed live-smoke proof exists.",
        "PHASE-25 local BHS 100 remains blocked until current-revision reviewed non-mock proof is captured.",
    ]


def validate_live_smoke_capture_package(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    mode: Literal["template", "artifact"] = "artifact",
) -> dict[str, Any]:
    """Validate a capture template or reviewed capture package."""

    blockers = _capture_package_blockers(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        mode=mode,
    )
    data = payload if isinstance(payload, dict) else {}
    reviewer = data.get("reviewer", {}) if isinstance(data.get("reviewer"), dict) else {}
    repo = (
        data.get("repository_binding", {})
        if isinstance(data.get("repository_binding"), dict)
        else {}
    )
    claim = data.get("bhs_claim", {}) if isinstance(data.get("bhs_claim"), dict) else {}
    return LiveSmokeCaptureValidation(
        valid=not blockers,
        mode=mode,
        evidence_kind=str(data.get("evidence_kind", "")).strip(),
        status=str(data.get("status", "")).strip(),
        reviewer=str(reviewer.get("reviewed_by", "")).strip(),
        commit_sha=str(repo.get("commit_sha", "")).strip(),
        commit_range=str(repo.get("commit_range", "")).strip(),
        blockers=blockers,
        production_or_live_bhs_claimed=claim.get("production_or_live_bhs_claimed")
        is True,
        phase25_bhs_100_claimed=claim.get("phase25_bhs_100_claimed") is True,
    ).to_dict()


def _capture_package_blockers(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    mode: Literal["template", "artifact"],
) -> list[str]:
    if not isinstance(payload, dict):
        return ["artifact must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(_missing_field_blockers(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact"))

    if payload.get("artifact_type") != ARTIFACT_TYPE:
        blockers.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("artifact_version") != ARTIFACT_VERSION:
        blockers.append(f"artifact_version must be {ARTIFACT_VERSION}")

    status = payload.get("status")
    if mode == "template":
        if status != TEMPLATE_STATUS:
            blockers.append("template status must be template")
    elif status not in ACCEPTED_ARTIFACT_STATUSES:
        blockers.append("artifact status must be passed or reviewed")

    if payload.get("evidence_kind") not in ACCEPTED_EVIDENCE_KINDS:
        blockers.append(
            "evidence_kind must be local_gpu_runtime or approved_ubuntu_live_smoke"
        )

    host = _object_field(payload, "host_identity", blockers)
    runtime = _object_field(payload, "model_runtime_identity", blockers)
    transcript = _object_field(payload, "command_transcript", blockers)
    non_mock = _object_field(payload, "non_mock_assertion", blockers)
    reviewer = _object_field(payload, "reviewer", blockers)
    repo = _object_field(payload, "repository_binding", blockers)
    bhs_run = _object_field(payload, "bhs_run_linkage", blockers)
    claim = _object_field(payload, "bhs_claim", blockers)

    if host is not None:
        blockers.extend(_host_blockers(host))
    if runtime is not None:
        blockers.extend(_model_runtime_blockers(runtime))
    if transcript is not None:
        blockers.extend(_transcript_blockers(transcript, mode=mode))
    if non_mock is not None:
        blockers.extend(_non_mock_blockers(non_mock))
    if reviewer is not None:
        blockers.extend(_reviewer_blockers(reviewer, mode=mode))
    if repo is not None:
        blockers.extend(
            _repository_blockers(
                repo,
                current_commit_sha=current_commit_sha,
                current_commit_range=current_commit_range,
                mode=mode,
            )
        )
    if bhs_run is not None:
        blockers.extend(_bhs_run_blockers(bhs_run))
    if claim is not None:
        blockers.extend(_bhs_claim_blockers(claim))

    if mode == "artifact":
        blockers.extend(_artifact_overclaim_blockers(payload, transcript, reviewer, claim))
    return blockers


def _host_blockers(host: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(host, REQUIRED_HOST_FIELDS, "host_identity")
    for field in REQUIRED_HOST_FIELDS:
        if not str(host.get(field, "")).strip():
            blockers.append(f"host_identity.{field} must be non-empty")
    return blockers


def _model_runtime_blockers(runtime: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        runtime,
        REQUIRED_MODEL_RUNTIME_FIELDS,
        "model_runtime_identity",
    )
    for field in ("provider_id", "runtime_kind", "model_id", "model_provenance_ref"):
        if not str(runtime.get(field, "")).strip():
            blockers.append(f"model_runtime_identity.{field} must be non-empty")
    if runtime.get("approved_runtime") is not True:
        blockers.append("model_runtime_identity.approved_runtime must be true")
    if runtime.get("mock_runtime") is not False:
        blockers.append("model_runtime_identity.mock_runtime must be false")
    if str(runtime.get("model_id", "")).strip().casefold() in MOCK_MODEL_IDS:
        blockers.append("fixture model id is not reviewed non-mock live-smoke proof")
    return blockers


def _transcript_blockers(
    transcript: dict[str, Any],
    *,
    mode: Literal["template", "artifact"],
) -> list[str]:
    blockers = _missing_field_blockers(
        transcript,
        REQUIRED_TRANSCRIPT_FIELDS,
        "command_transcript",
    )
    for field in ("transcript_ref", "command_ref", "captured_at"):
        if not str(transcript.get(field, "")).strip():
            blockers.append(f"command_transcript.{field} must be non-empty")
    if mode == "artifact" and transcript.get("exit_code") != 0:
        blockers.append("command_transcript.exit_code must be 0 for reviewed artifacts")
    elif mode == "template" and not isinstance(transcript.get("exit_code"), int):
        blockers.append("command_transcript.exit_code must be an integer")
    if transcript.get("contains_success_markers") is not True:
        blockers.append("command_transcript.contains_success_markers must be true")
    if transcript.get("redacted_secrets") is not True:
        blockers.append("command_transcript.redacted_secrets must be true")
    return blockers


def _non_mock_blockers(non_mock: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        non_mock,
        REQUIRED_NON_MOCK_FIELDS,
        "non_mock_assertion",
    )
    for field in ("non_mock", "no_mock_provider", "no_fixture_model"):
        if non_mock.get(field) is not True:
            blockers.append(f"non_mock_assertion.{field} must be true")
    if not str(non_mock.get("attestation", "")).strip():
        blockers.append("non_mock_assertion.attestation must be non-empty")
    return blockers


def _reviewer_blockers(
    reviewer: dict[str, Any],
    *,
    mode: Literal["template", "artifact"],
) -> list[str]:
    blockers = _missing_field_blockers(reviewer, REQUIRED_REVIEWER_FIELDS, "reviewer")
    for field in ("reviewed_by", "reviewed_at"):
        if not str(reviewer.get(field, "")).strip():
            blockers.append(f"reviewer.{field} must be non-empty")
    if mode == "artifact" and reviewer.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
        blockers.append("reviewer.review_status must be approved or accepted")
    elif mode == "template" and not str(reviewer.get("review_status", "")).strip():
        blockers.append("reviewer.review_status must be non-empty")
    return blockers


def _repository_blockers(
    repo: dict[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    mode: Literal["template", "artifact"],
) -> list[str]:
    blockers = _missing_field_blockers(
        repo,
        REQUIRED_REPOSITORY_FIELDS,
        "repository_binding",
    )
    commit_sha = str(repo.get("commit_sha", "")).strip()
    commit_range = str(repo.get("commit_range", "")).strip()
    if not commit_sha:
        blockers.append("repository_binding.commit_sha must be non-empty")
    if not commit_range:
        blockers.append("repository_binding.commit_range must be non-empty")
    if mode == "artifact":
        if commit_range and ".." not in commit_range:
            blockers.append("repository_binding.commit_range must contain '..'")
        if current_commit_sha and commit_sha != current_commit_sha:
            blockers.append("repository_binding.commit_sha does not match current revision")
        if current_commit_range and commit_range != current_commit_range:
            blockers.append(
                "repository_binding.commit_range does not match reviewed range"
            )
    return blockers


def _bhs_run_blockers(bhs_run: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        bhs_run,
        REQUIRED_BHS_RUN_FIELDS,
        "bhs_run_linkage",
    )
    for field in ("strict_bhs_run_manifest_ref", "strict_bhs_run_command_ref"):
        if not str(bhs_run.get(field, "")).strip():
            blockers.append(f"bhs_run_linkage.{field} must be non-empty")
    if bhs_run.get("claimable_100") is not False:
        blockers.append("bhs_run_linkage.claimable_100 must be false for PHASE-25 capture evidence")
    if bhs_run.get("phase_id") != "PHASE-25":
        blockers.append("bhs_run_linkage.phase_id must be PHASE-25")
    return blockers


def _bhs_claim_blockers(claim: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(claim, REQUIRED_BHS_CLAIM_FIELDS, "bhs_claim")
    if claim.get("production_or_live_bhs_claimed") is not False:
        blockers.append("bhs_claim.production_or_live_bhs_claimed must be false")
    if claim.get("phase25_bhs_100_claimed") is not False:
        blockers.append("bhs_claim.phase25_bhs_100_claimed must be false")
    return blockers


def _artifact_overclaim_blockers(
    payload: dict[str, Any],
    transcript: dict[str, Any] | None,
    reviewer: dict[str, Any] | None,
    claim: dict[str, Any] | None,
) -> list[str]:
    blockers: list[str] = []
    if payload.get("status") in ACCEPTED_ARTIFACT_STATUSES:
        if transcript is None or transcript.get("contains_success_markers") is not True:
            blockers.append("successful artifact requires reviewed command transcript success markers")
        if reviewer is None or reviewer.get("review_status") not in ACCEPTED_REVIEW_STATUSES:
            blockers.append("successful artifact requires approved reviewer status")
    if claim and (
        claim.get("production_or_live_bhs_claimed") is True
        or claim.get("phase25_bhs_100_claimed") is True
    ):
        blockers.append("capture package cannot claim production/live BHS or PHASE-25 BHS 100")
    return blockers


def _object_field(
    payload: dict[str, Any],
    field: str,
    blockers: list[str],
) -> dict[str, Any] | None:
    value = payload.get(field)
    if not isinstance(value, dict):
        blockers.append(f"{field} must be a JSON object")
        return None
    return value


def _missing_field_blockers(
    payload: dict[str, Any],
    fields: tuple[str, ...],
    prefix: str,
) -> list[str]:
    return [f"{prefix}.{field} is required" for field in fields if field not in payload]
