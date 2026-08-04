"""PHASE-27 quality benchmark review packet validation.

This module validates a local, typed review packet for quality benchmark
evidence. It does not authenticate external QE providers, execute benchmark
runs, verify PR checks, inspect ledgers, or raise official BHS. A complete
packet can pass local shape validation while remaining nonclaimable.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)


PHASE_ID = "PHASE-27"
ARTIFACT_TYPE = "phase27_quality_benchmark_review_packet"
TEMPLATE_ARTIFACT_TYPE = "phase27_quality_benchmark_review_packet_template"
SCHEMA_VERSION = "phase27.quality_benchmark_review_packet.v1"
TEMPLATE_SCHEMA_VERSION = "phase27.quality_benchmark_review_packet_template.v1"

ACCEPTED_PACKET_EVIDENCE_STATUSES = frozenset(
    {
        "local_quality_benchmark_packet_shape_only",
        "external_quality_benchmark_packet_shape_only",
    }
)
ACCEPTED_REVIEWER_SEPARATIONS = frozenset(
    {"different-model", "different-platform", "human-independent-reviewer"}
)
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder", "template_required"}
)
CLAIMING_STATUSES = frozenset(
    {
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "ready_for_claim",
        "reviewed-approved",
        "score100",
        "validated",
    }
)
NONCLAIMING_FINAL_STATUSES = frozenset(
    {
        "local_shape_only_nonclaiming",
        "external_shape_only_nonclaiming",
        "blocked_pending_real_qe_benchmark_artifacts",
    }
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "phase_id",
    "template_only",
    "evidence_status",
    "brutal_honesty_kit",
    "current_repository_refs",
    "qe_provider_model_refs",
    "benchmark_corpus_refs",
    "dataset_license_refs",
    "threshold_policy_refs",
    "quality_report_artifacts",
    "command_transcripts",
    "reviewer_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "source_tier_refs",
    "claimability_guardrails",
    "final_quality_review",
)
REQUIRED_CURRENT_REPOSITORY_FIELDS = (
    "current_commit",
    "commit_range",
    "branch_ref",
    "git_status_ref",
    "range_review_ref",
)
REQUIRED_QE_PROVIDER_MODEL_FIELDS = (
    "provider_ref",
    "model_ref",
    "model_version_ref",
    "approval_status",
    "approval_ref",
    "approval_authority_ref",
    "calibration_summary_ref",
    "quality_evidence_ref",
    "provider_model_digest",
)
REQUIRED_BENCHMARK_CORPUS_FIELDS = (
    "corpus_id",
    "corpus_version",
    "corpus_ref",
    "corpus_digest",
    "sample_manifest_ref",
    "benchmark_run_ref",
    "metrics_ref",
    "reference_translation_policy_ref",
    "human_review_summary_ref",
)
REQUIRED_DATASET_LICENSE_FIELDS = (
    "dataset_license_ref",
    "license_review_ref",
    "allowed_use_ref",
    "data_origin_ref",
    "redistribution_policy_ref",
    "license_digest",
)
REQUIRED_THRESHOLD_POLICY_FIELDS = (
    "threshold_policy_ref",
    "threshold_policy_digest",
    "document_class_thresholds_ref",
    "acceptance_policy_ref",
    "threshold_review_ref",
    "approved_by_ref",
)
REQUIRED_QUALITY_REPORT_FIELDS = (
    "artifact_ref",
    "digest",
    "provider_model_ref",
    "benchmark_corpus_ref",
    "dataset_license_ref",
    "threshold_policy_ref",
    "report_schema_ref",
    "document_class",
    "language_pair",
    "generated_at",
    "reviewed_by",
)
REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "transcript_ref",
    "digest",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "reviewed_by",
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "phase27_quality_benchmark_packet_tests",
        "quality_report_schema_validation",
        "threshold_policy_validation",
        "source_tier_backing_validation",
    }
)
REQUIRED_REVIEWER_FIELDS = (
    "reviewer_id",
    "identity_ref",
    "authority_ref",
    "review_policy_ref",
    "separation",
    "independent",
    "no_self_review",
    "reviewed_at",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "aggregate_ref",
    "aggregate_digest",
    "ledger_ref",
    "ledger_digest",
    "ledger_line",
    "phase_scorecard_ref",
    "bhs_run_manifest_ref",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "pr_ref",
    "pr_body_ref",
    "required_checks_ref",
    "check_suite_ref",
    "bhs_run_manifest_ref",
)
REQUIRED_SOURCE_TIER_FIELDS = (
    "source_tier_rule_ref",
    "source_tier_rule_digest",
    "research_source_ledger_ref",
    "run_summary_ref",
    "source_tier_backing_ref",
    "public_benchmark_source_ref",
    "authoritative_source_ref",
    "prod_tier_backing",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "score_claimed",
    "bhs_100_claimed",
    "quality_benchmark_approved",
    "helper_claims_official_quality_proof",
    "requires_real_approved_qe_benchmark_artifacts",
    "reject_template_as_evidence",
    "reject_local_mock_dev_final_proof",
)
REQUIRED_FINAL_REVIEW_FIELDS = (
    "status",
    "status_ref",
    "official_bhs_score",
    "claimable_100",
    "score_claimed",
    "quality_benchmark_can_raise_bhs",
)
REQUIRED_TEMPLATE_SECTIONS = (
    "current_repository_refs",
    "qe_provider_model_refs",
    "benchmark_corpus_refs",
    "dataset_license_refs",
    "threshold_policy_refs",
    "quality_report_artifacts",
    "command_transcripts",
    "reviewer_refs",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "source_tier_refs",
    "claimability_guardrails",
    "final_quality_review",
)
REQUIRED_TEMPLATE_SECTION_FIELDS = (
    "slot_type",
    "status",
    "artifact_ref",
    "required_real_artifacts",
    "acceptance_checks",
)

FORBIDDEN_SECRET_KEY_TOKENS = frozenset(
    {
        "access_token",
        "api_key",
        "auth_token",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "id_token",
        "password",
        "private_key",
        "refresh_token",
        "secret",
        "token",
    }
)
SECRET_SAFE_KEYS = frozenset({"contains_secret_values"})
BLOCKED_PLACEHOLDER_VALUES = frozenset(
    {"fake", "placeholder", "sample", "tbd", "todo", "unknown"}
)
BLOCKED_REVIEWER_IDS = frozenset(
    {"fake-reviewer", "placeholder-reviewer", "reviewer", "self", "tbd", "unknown"}
)
FINAL_PROOF_REF_PREFIXES = (
    "qe_provider_model_refs",
    "benchmark_corpus_refs",
    "dataset_license_refs",
    "threshold_policy_refs",
    "quality_report_artifacts",
)

BHS_100_BLOCKERS = (
    "Approved QE provider/model artifacts are only referenced, not authenticated by this helper.",
    "Benchmark corpus, dataset license, threshold policy, and quality report artifacts require real approved evidence.",
    "Command transcripts, current commit/range, reviewer, aggregate, ledger, PR/check, and source-tier refs must be current and reviewed.",
    "Templates, placeholders, local/mock/dev final proof, and fake claimability language are rejected.",
    "Official BHS must remain 0 and claimable_100 false until real approved QE benchmark artifacts exist.",
)


@dataclass(frozen=True)
class Phase27QualityBenchmarkReviewPacketResult:
    """Structured result for PHASE-27 quality benchmark packet validation."""

    phase: str
    scope: str
    artifact_type: str
    schema_version: str
    packet_shape_valid: bool
    template_shape_valid: bool
    shape_only_valid: bool
    real_approved_qe_benchmark_artifacts_authenticated: bool
    reviewed_commit_sha: str
    reviewed_commit_range: str
    reviewer_id: str
    quality_report_artifact_refs: list[str]
    command_transcript_names: list[str]
    missing: list[str]
    rejected: list[str]
    helper_claims_official_quality_proof: bool
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase27_quality_benchmark_review_packet_contract() -> dict[str, Any]:
    """Return the PHASE-27 quality benchmark review packet contract."""

    return {
        "phase": PHASE_ID,
        "artifact_type": ARTIFACT_TYPE,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "quality_benchmark_review_packet_shape_validation",
        "shells_out": False,
        "uses_or_records_credentials": False,
        "authenticates_real_qe_provider_or_benchmark": False,
        "official_bhs_without_real_qe_benchmark_artifacts": 0,
        "claimable_100_without_real_qe_benchmark_artifacts": False,
        "accepted_packet_evidence_statuses": sorted(
            ACCEPTED_PACKET_EVIDENCE_STATUSES
        ),
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "current_repository_refs": list(REQUIRED_CURRENT_REPOSITORY_FIELDS),
            "qe_provider_model_refs": list(REQUIRED_QE_PROVIDER_MODEL_FIELDS),
            "benchmark_corpus_refs": list(REQUIRED_BENCHMARK_CORPUS_FIELDS),
            "dataset_license_refs": list(REQUIRED_DATASET_LICENSE_FIELDS),
            "threshold_policy_refs": list(REQUIRED_THRESHOLD_POLICY_FIELDS),
            "quality_report_artifact": list(REQUIRED_QUALITY_REPORT_FIELDS),
            "command_transcript": list(REQUIRED_COMMAND_FIELDS),
            "reviewer_refs": list(REQUIRED_REVIEWER_FIELDS),
            "aggregate_ledger_refs": list(REQUIRED_AGGREGATE_LEDGER_FIELDS),
            "pr_check_refs": list(REQUIRED_PR_CHECK_FIELDS),
            "source_tier_refs": list(REQUIRED_SOURCE_TIER_FIELDS),
            "claimability_guardrails": list(REQUIRED_GUARDRAIL_FIELDS),
            "final_quality_review": list(REQUIRED_FINAL_REVIEW_FIELDS),
        },
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "rejections": [
            "templates as evidence",
            "placeholders, TBD, and fake refs",
            "fake passed/approved/score100/claimable language",
            "local/mock/dev refs as final quality proof",
            "missing benchmark, threshold, or report artifacts",
            "invalid SHA-256 digests",
            "secret-like keys",
        ],
        "remaining_blockers_for_bhs_100": (
            phase27_quality_benchmark_review_packet_blockers()
        ),
    }


def load_quality_benchmark_review_packet(
    path: str | Path,
    **kwargs: Any,
) -> dict[str, Any]:
    """Load and validate a PHASE-27 quality benchmark review packet."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_quality_benchmark_review_packet(payload, **kwargs)


def load_quality_benchmark_review_packet_template(path: str | Path) -> dict[str, Any]:
    """Load and validate the PHASE-27 non-evidence packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_quality_benchmark_review_packet_template(payload)


def validate_quality_benchmark_review_packet(
    payload: Any,
    *,
    current_commit_sha: str = "",
    current_commit_range: str = "",
    implementer_id: str = "",
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate PHASE-27 quality benchmark review packet shape.

    A passing result proves only that the local packet is complete and guarded.
    It does not prove that referenced QE benchmark artifacts are real or
    official, and it never makes BHS 100 claimable.
    """

    if not isinstance(payload, Mapping):
        return _packet_result(
            packet_shape_valid=False,
            template_shape_valid=False,
            payload={},
            missing=[],
            rejected=["quality benchmark review packet must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    _validate_top_level(
        payload,
        expected_bhk_version=expected_bhk_version,
        missing=missing,
        rejected=rejected,
    )

    reviewer_refs = _mapping(payload.get("reviewer_refs"))
    reviewer_id = str(reviewer_refs.get("reviewer_id", "")).strip()

    _validate_current_repository_refs(
        _mapping(payload.get("current_repository_refs")),
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    )
    _validate_qe_provider_model_refs(
        _mapping(payload.get("qe_provider_model_refs")),
        missing=missing,
        rejected=rejected,
    )
    _validate_required_ref_block(
        _mapping(payload.get("benchmark_corpus_refs")),
        REQUIRED_BENCHMARK_CORPUS_FIELDS,
        "benchmark_corpus_refs",
        final_quality_proof=True,
        missing=missing,
        rejected=rejected,
    )
    _validate_required_ref_block(
        _mapping(payload.get("dataset_license_refs")),
        REQUIRED_DATASET_LICENSE_FIELDS,
        "dataset_license_refs",
        final_quality_proof=True,
        missing=missing,
        rejected=rejected,
    )
    _validate_required_ref_block(
        _mapping(payload.get("threshold_policy_refs")),
        REQUIRED_THRESHOLD_POLICY_FIELDS,
        "threshold_policy_refs",
        final_quality_proof=True,
        missing=missing,
        rejected=rejected,
    )
    _validate_quality_report_artifacts(
        payload.get("quality_report_artifacts"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_command_transcripts(
        payload.get("command_transcripts"),
        reviewer_id=reviewer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_reviewer_refs(
        reviewer_refs,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    )
    _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        missing=missing,
        rejected=rejected,
    )
    _validate_required_ref_block(
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_FIELDS,
        "pr_check_refs",
        final_quality_proof=False,
        missing=missing,
        rejected=rejected,
    )
    _validate_source_tier_refs(
        _mapping(payload.get("source_tier_refs")),
        missing=missing,
        rejected=rejected,
    )
    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    _validate_final_quality_review(
        _mapping(payload.get("final_quality_review")),
        missing=missing,
        rejected=rejected,
    )
    _reject_recursive_template_refs(payload, rejected=rejected)
    _reject_recursive_placeholder_text(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    packet_shape_valid = not missing and not rejected
    return _packet_result(
        packet_shape_valid=packet_shape_valid,
        template_shape_valid=False,
        payload=payload,
        missing=missing,
        rejected=rejected,
    )


def validate_quality_benchmark_review_packet_template(
    payload: Any,
    *,
    expected_bhk_version: str = BRUTAL_HONESTY_KIT_VERSION,
) -> dict[str, Any]:
    """Validate the non-evidence PHASE-27 packet template."""

    missing: list[str] = []
    rejected: list[str] = []
    validated_sections: list[str] = []

    if not isinstance(payload, Mapping):
        return {
            "phase": PHASE_ID,
            "scope": "quality_benchmark_review_packet_template_validation",
            "artifact_type": TEMPLATE_ARTIFACT_TYPE,
            "schema_version": TEMPLATE_SCHEMA_VERSION,
            "template_shape_valid": False,
            "validated_sections": [],
            "missing": [],
            "rejected": [
                "quality benchmark review packet template must be a JSON object"
            ],
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
        }

    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "template_only",
        "evidence_status",
        "template_notice",
        "brutal_honesty_kit",
        "sections",
        "claimability_guardrails",
        "required_before_phase27_close",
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
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    sections = _mapping(payload.get("sections"))
    for section_name in REQUIRED_TEMPLATE_SECTIONS:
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

    _validate_guardrails(
        _mapping(payload.get("claimability_guardrails")),
        missing=missing,
        rejected=rejected,
    )
    if not _string_list(payload.get("required_before_phase27_close")):
        rejected.append("required_before_phase27_close must be a non-empty list")
    _reject_recursive_template_overclaims(payload, rejected=rejected)
    _reject_secret_like_keys(payload, rejected=rejected)

    return {
        "phase": PHASE_ID,
        "scope": "quality_benchmark_review_packet_template_validation",
        "artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "schema_version": TEMPLATE_SCHEMA_VERSION,
        "template_shape_valid": not missing and not rejected,
        "validated_sections": validated_sections,
        "missing": missing,
        "rejected": rejected,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase27_quality_benchmark_review_packet_summary(
    payload: Any,
    **kwargs: Any,
) -> dict[str, Any]:
    """Summarize PHASE-27 packet validation without making official claims."""

    validation = validate_quality_benchmark_review_packet(payload, **kwargs)
    return {
        "phase": PHASE_ID,
        "status": (
            "shape_only_valid"
            if validation["packet_shape_valid"]
            else "shape_validation_failed"
        ),
        "quality_benchmark_review_packet_validation": validation,
        "real_approved_qe_benchmark_artifacts_authenticated": False,
        "helper_claims_official_quality_proof": False,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase27_quality_benchmark_review_packet_blockers() -> list[str]:
    """Return blockers that remain until real approved QE benchmark evidence exists."""

    return list(BHS_100_BLOCKERS)


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    expected_bhk_version: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if payload.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not False:
        rejected.append("template files must not be used as quality benchmark evidence")
    if payload.get("evidence_status") not in ACCEPTED_PACKET_EVIDENCE_STATUSES:
        rejected.append(
            "evidence_status must be local_quality_benchmark_packet_shape_only "
            "or external_quality_benchmark_packet_shape_only"
        )
    if payload.get("evidence_status") == "template_non_evidence":
        rejected.append("template_non_evidence must not be used as packet evidence")
    if "template_notice" in payload:
        rejected.append("template_notice is not allowed in supplied review packets")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != expected_bhk_version:
        rejected.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    if payload.get("official_bhs_score") == 100:
        rejected.append("official_bhs_score must not be 100")
    if payload.get("claimable_100") is True:
        rejected.append("claimable_100 must not be true")


def _validate_current_repository_refs(
    refs: Mapping[str, Any],
    *,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_ref_block(
        refs,
        REQUIRED_CURRENT_REPOSITORY_FIELDS,
        "current_repository_refs",
        final_quality_proof=False,
        missing=missing,
        rejected=rejected,
    )
    current_commit = str(refs.get("current_commit", "")).strip()
    commit_range = str(refs.get("commit_range", "")).strip()
    if current_commit and not _is_full_sha(current_commit):
        rejected.append("current_repository_refs.current_commit must be a 40-char SHA")
    if current_commit_sha and current_commit != current_commit_sha:
        rejected.append("current_repository_refs.current_commit does not match current HEAD")
    if current_commit_range and commit_range != current_commit_range:
        rejected.append("current_repository_refs.commit_range does not match reviewed range")
    if current_commit and commit_range and current_commit not in commit_range:
        rejected.append("current_repository_refs.commit_range must include current_commit")


def _validate_qe_provider_model_refs(
    refs: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_ref_block(
        refs,
        REQUIRED_QE_PROVIDER_MODEL_FIELDS,
        "qe_provider_model_refs",
        final_quality_proof=True,
        missing=missing,
        rejected=rejected,
    )
    if refs.get("approval_status") != "approved":
        rejected.append("qe_provider_model_refs.approval_status must be approved")


def _validate_quality_report_artifacts(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(value, list) or not value:
        missing.append("quality_report_artifacts")
        rejected.append("quality_report_artifacts must include at least one report")
        return

    for index, artifact in enumerate(value):
        prefix = f"quality_report_artifacts[{index}]"
        if not isinstance(artifact, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        _validate_required_ref_block(
            artifact,
            REQUIRED_QUALITY_REPORT_FIELDS,
            prefix,
            final_quality_proof=True,
            missing=missing,
            rejected=rejected,
        )
        reviewed_by = str(artifact.get("reviewed_by", "")).strip()
        if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
            rejected.append(f"{prefix}.reviewed_by must match reviewer_refs.reviewer_id")


def _validate_command_transcripts(
    value: Any,
    *,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(value, list) or not value:
        missing.append("command_transcripts")
        rejected.append("command_transcripts must include required command runs")
        return

    seen_names: set[str] = set()
    for index, command in enumerate(value):
        prefix = f"command_transcripts[{index}]"
        if not isinstance(command, Mapping):
            rejected.append(f"{prefix} must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(command.get(field)):
                missing.append(f"{prefix}.{field}")
        name = str(command.get("name", "")).strip()
        if name:
            seen_names.add(name)
        _validate_ref(
            f"{prefix}.transcript_ref",
            command.get("transcript_ref"),
            final_quality_proof=False,
            rejected=rejected,
        )
        _validate_digest(f"{prefix}.digest", command.get("digest"), rejected=rejected)
        for field in ("expected_exit_code", "actual_exit_code"):
            if _int_value(command.get(field)) is None:
                rejected.append(f"{prefix}.{field} must be an integer")
        if command.get("expected_exit_code") != command.get("actual_exit_code"):
            rejected.append(f"{prefix}.actual_exit_code must match expected_exit_code")
        if command.get("redacted") is not True:
            rejected.append(f"{prefix}.redacted must be true")
        reviewed_by = str(command.get("reviewed_by", "")).strip()
        if reviewer_id and reviewed_by and reviewed_by != reviewer_id:
            rejected.append(f"{prefix}.reviewed_by must match reviewer_refs.reviewer_id")

    for missing_name in sorted(REQUIRED_COMMAND_NAMES - seen_names):
        missing.append(f"command_transcripts.{missing_name}")


def _validate_reviewer_refs(
    refs: Mapping[str, Any],
    *,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_ref_block(
        refs,
        REQUIRED_REVIEWER_FIELDS,
        "reviewer_refs",
        final_quality_proof=False,
        missing=missing,
        rejected=rejected,
    )
    reviewer_id = str(refs.get("reviewer_id", "")).strip()
    if _is_placeholder_or_fake_reviewer_id(reviewer_id):
        rejected.append("reviewer_refs.reviewer_id must be a real reviewer identity")
    if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
        rejected.append("reviewer_refs.reviewer_id must differ from implementer_id")
    if refs.get("independent") is not True:
        rejected.append("reviewer_refs.independent must be true")
    if refs.get("no_self_review") is not True:
        rejected.append("reviewer_refs.no_self_review must be true")
    separation = str(refs.get("separation", "")).strip()
    if separation and separation not in ACCEPTED_REVIEWER_SEPARATIONS:
        rejected.append(
            "reviewer_refs.separation must be different-model, "
            "different-platform, or human-independent-reviewer"
        )


def _validate_aggregate_ledger_refs(
    refs: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_ref_block(
        refs,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        "aggregate_ledger_refs",
        final_quality_proof=False,
        missing=missing,
        rejected=rejected,
    )
    line = _int_value(refs.get("ledger_line"))
    if line is None or line < 1:
        rejected.append("aggregate_ledger_refs.ledger_line must be a positive integer")
    if refs.get("refs_bind_current_commit") is not True:
        rejected.append("aggregate_ledger_refs.refs_bind_current_commit must be true")


def _validate_source_tier_refs(
    refs: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    _validate_required_ref_block(
        refs,
        REQUIRED_SOURCE_TIER_FIELDS,
        "source_tier_refs",
        final_quality_proof=False,
        missing=missing,
        rejected=rejected,
    )
    if refs.get("prod_tier_backing") is not True:
        rejected.append("source_tier_refs.prod_tier_backing must be true")


def _validate_guardrails(
    guardrails: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in guardrails:
            missing.append(f"claimability_guardrails.{field}")

    for field in (
        "claimable_100",
        "claimable_bhs_100",
        "score_claimed",
        "bhs_100_claimed",
        "quality_benchmark_approved",
        "helper_claims_official_quality_proof",
    ):
        if guardrails.get(field) is not False:
            rejected.append(f"claimability_guardrails.{field} must be false")
    if guardrails.get("official_bhs_score") != 0:
        rejected.append("claimability_guardrails.official_bhs_score must be 0")
    for field in (
        "requires_real_approved_qe_benchmark_artifacts",
        "reject_template_as_evidence",
        "reject_local_mock_dev_final_proof",
    ):
        if guardrails.get(field) is not True:
            rejected.append(f"claimability_guardrails.{field} must be true")


def _validate_final_quality_review(
    review: Mapping[str, Any],
    *,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in REQUIRED_FINAL_REVIEW_FIELDS:
        if _is_blank(review.get(field)):
            missing.append(f"final_quality_review.{field}")

    status = str(review.get("status", "")).strip()
    if status and status not in NONCLAIMING_FINAL_STATUSES:
        rejected.append("final_quality_review.status must be a nonclaiming status")
    if _is_claiming_status(status):
        rejected.append("final_quality_review.status must not claim current evidence")
    if review.get("official_bhs_score") != 0:
        rejected.append("final_quality_review.official_bhs_score must be 0")
    for field in ("claimable_100", "score_claimed", "quality_benchmark_can_raise_bhs"):
        if review.get(field) is not False:
            rejected.append(f"final_quality_review.{field} must be false")
    _validate_ref(
        "final_quality_review.status_ref",
        review.get("status_ref"),
        final_quality_proof=False,
        rejected=rejected,
    )


def _validate_required_ref_block(
    refs: Mapping[str, Any],
    required_fields: tuple[str, ...],
    prefix: str,
    *,
    final_quality_proof: bool,
    missing: list[str],
    rejected: list[str],
) -> None:
    for field in required_fields:
        value = refs.get(field)
        path = f"{prefix}.{field}"
        if _is_blank(value):
            missing.append(path)
            continue
        lowered = field.casefold()
        if lowered.endswith("digest") or lowered.endswith("sha256"):
            _validate_digest(path, value, rejected=rejected)
        elif lowered.endswith("_ref") or lowered == "artifact_ref":
            _validate_ref(
                path,
                value,
                final_quality_proof=final_quality_proof,
                rejected=rejected,
            )


def _validate_ref(
    path: str,
    value: Any,
    *,
    final_quality_proof: bool,
    rejected: list[str],
) -> None:
    text = str(value or "").strip()
    if not text:
        return
    if _is_placeholder_text(text):
        _add_rejection(rejected, f"{path} must be a real reference, not a placeholder")
    if _looks_like_template_ref(text):
        _add_rejection(rejected, f"{path} must not reference template evidence")
    if final_quality_proof and _is_local_mock_dev_final_ref(text):
        _add_rejection(
            rejected,
            f"{path} must not use local/mock/dev refs as final quality proof",
        )


def _validate_digest(path: str, value: Any, *, rejected: list[str]) -> None:
    if not _is_sha256_digest(str(value or "")):
        rejected.append(f"{path} must be sha256:<64 hex> or 64 hex")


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
    if _is_claiming_status(status):
        rejected.append(f"sections.{section_name}.status must not claim evidence")

    artifact_ref = str(section.get("artifact_ref", "")).strip()
    if artifact_ref and not _is_placeholder_text(artifact_ref):
        rejected.append(
            f"sections.{section_name}.artifact_ref must be a placeholder, not evidence"
        )
    if not _string_list(section.get("required_real_artifacts")):
        rejected.append(
            f"sections.{section_name}.required_real_artifacts must be non-empty"
        )
    if not _string_list(section.get("acceptance_checks")):
        rejected.append(f"sections.{section_name}.acceptance_checks must be non-empty")


def _reject_recursive_template_refs(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            nested_path = f"{path}.{key_text}" if path else key_text
            if isinstance(nested, str) and (
                key_text.casefold().endswith("_ref")
                or key_text.casefold() == "artifact_ref"
            ):
                final_quality_proof = _is_final_quality_proof_path(nested_path)
                _validate_ref(
                    nested_path,
                    nested,
                    final_quality_proof=final_quality_proof,
                    rejected=rejected,
                )
            _reject_recursive_template_refs(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_refs(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_placeholder_text(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            if isinstance(nested, str) and _is_placeholder_text(nested):
                _add_rejection(rejected, f"{nested_path} must not be placeholder/TBD")
            _reject_recursive_placeholder_text(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_placeholder_text(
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
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in {
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "helper_claims_official_quality_proof",
                "quality_benchmark_can_raise_bhs",
                "score_claimed",
            } and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true")
            if lowered in {"official_bhs_score", "official_score"} and _int_value(nested) == 100:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if lowered in {"status", "evidence_status", "review_status"}:
                if _is_claiming_status(nested):
                    _add_rejection(
                        rejected,
                        f"{nested_path} must not claim current evidence",
                    )
            if isinstance(nested, str) and _has_fake_claim_language(nested):
                _add_rejection(rejected, f"{nested_path} must not contain fake claim language")
            _reject_recursive_overclaims(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_recursive_template_overclaims(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in {
                "bhs_100_claimed",
                "claimable_100",
                "claimable_bhs_100",
                "helper_claims_official_quality_proof",
                "quality_benchmark_can_raise_bhs",
                "score_claimed",
            } and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true in a template")
            if lowered in {"official_bhs_score", "official_score"} and _int_value(nested) == 100:
                _add_rejection(rejected, f"{nested_path} must not be 100 in a template")
            if lowered in {"status", "evidence_status", "review_status"}:
                if _is_claiming_status(nested):
                    _add_rejection(
                        rejected,
                        f"{nested_path} must not claim evidence in a template",
                    )
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_template_overclaims(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_like_keys(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered not in SECRET_SAFE_KEYS and (
                lowered in FORBIDDEN_SECRET_KEY_TOKENS
                or any(token in lowered for token in FORBIDDEN_SECRET_KEY_TOKENS)
            ):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not contain secret-like metadata",
                )
            _reject_secret_like_keys(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_like_keys(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _packet_result(
    *,
    packet_shape_valid: bool,
    template_shape_valid: bool,
    payload: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    repository = _mapping(payload.get("current_repository_refs"))
    reviewer = _mapping(payload.get("reviewer_refs"))
    return Phase27QualityBenchmarkReviewPacketResult(
        phase=PHASE_ID,
        scope="quality_benchmark_review_packet_shape_validation",
        artifact_type=ARTIFACT_TYPE,
        schema_version=SCHEMA_VERSION,
        packet_shape_valid=packet_shape_valid,
        template_shape_valid=template_shape_valid,
        shape_only_valid=packet_shape_valid,
        real_approved_qe_benchmark_artifacts_authenticated=False,
        reviewed_commit_sha=str(repository.get("current_commit", "")),
        reviewed_commit_range=str(repository.get("commit_range", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        quality_report_artifact_refs=_quality_report_artifact_refs(
            payload.get("quality_report_artifacts")
        ),
        command_transcript_names=_command_transcript_names(
            payload.get("command_transcripts")
        ),
        missing=missing,
        rejected=rejected,
        helper_claims_official_quality_proof=False,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _quality_report_artifact_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = str(item.get("artifact_ref", "")).strip()
            if ref:
                refs.append(ref)
    return refs


def _command_transcript_names(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    names: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            name = str(item.get("name", "")).strip()
            if name:
                names.append(name)
    return names




def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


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


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_full_sha(value: str) -> bool:
    stripped = value.strip()
    return len(stripped) == 40 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_sha256_digest(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _is_placeholder_text(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if not stripped:
        return True
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return (
        lowered in BLOCKED_PLACEHOLDER_VALUES
        or lowered.startswith("placeholder://")
        or lowered.startswith("example://")
        or lowered.startswith("todo")
        or lowered.startswith("tbd")
        or "placeholder" in lowered
    )


def _is_placeholder_or_fake_reviewer_id(value: str) -> bool:
    lowered = value.strip().casefold()
    if _is_placeholder_text(value):
        return True
    return (
        lowered in BLOCKED_REVIEWER_IDS
        or lowered.startswith("fake-")
        or "placeholder" in lowered
        or "example" in lowered
    )


def _looks_like_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        "docs/evidence-templates" in lowered
        or ".template.json" in lowered
        or lowered.startswith("template://")
        or lowered == "template_non_evidence"
    )


def _is_local_mock_dev_final_ref(value: str) -> bool:
    text = value.strip()
    lowered = text.casefold()
    parsed = urlparse(text)
    if not parsed.scheme:
        return True
    if parsed.scheme in {"file", "local", "mock", "dev"}:
        return True
    hostname = (parsed.hostname or "").casefold()
    if hostname in {"localhost", "127.0.0.1", "::1"} or hostname.endswith(".local"):
        return True
    separators = "/\\:#?&="
    segment = ""
    segments: list[str] = []
    for char in lowered:
        if char in separators:
            if segment:
                segments.append(segment)
                segment = ""
        else:
            segment += char
    if segment:
        segments.append(segment)
    return any(segment in {"local", "mock", "mocks", "dev"} for segment in segments)


def _has_fake_claim_language(value: str) -> bool:
    lowered = value.strip().casefold().replace("-", "_")
    if any(token in lowered for token in ("score100", "bhs100", "claimable_100")):
        return True
    return lowered.startswith("fake_") and any(
        token in lowered for token in ("approved", "passed", "claimable")
    )


def _is_claiming_status(value: Any) -> bool:
    return str(value).strip().casefold() in CLAIMING_STATUSES


def _is_final_quality_proof_path(path: str) -> bool:
    return path.startswith(FINAL_PROOF_REF_PREFIXES)


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
