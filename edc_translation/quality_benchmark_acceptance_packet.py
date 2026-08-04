"""PHASE-27 quality benchmark acceptance packet validators.

This module validates a local-only PHASE-27 acceptance packet for quality
benchmark evidence. It can check packet shape, current commit/range binding,
approved QE provider/model references, representative corpus metadata, dataset
license proof, threshold-policy approval, quality report artifact shape,
aggregate/ledger refs, PR/check refs, and independent reviewer acceptance.

It deliberately cannot authenticate external artifacts or raise official BHS.
Every valid result remains nonclaimable with ``official_bhs_score=0`` and
``claimable_100=false``.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_NAME,
    BRUTAL_HONESTY_KIT_VERSION,
)
from edc_translation.quality import (
    DOCUMENT_CLASS_THRESHOLDS,
    QUALITY_REPORT_SCHEMA_FIELDS,
)


PHASE_ID = "PHASE-27"
TEMPLATE_ARTIFACT_TYPE = "phase27_quality_benchmark_acceptance_packet_template"
PACKET_ARTIFACT_TYPE = "phase27_quality_benchmark_acceptance_packet"
TEMPLATE_SCHEMA_VERSION = "phase27.quality_benchmark_acceptance_packet_template.v1"
PACKET_SCHEMA_VERSION = "phase27.quality_benchmark_acceptance_packet.v1"

MIN_REPRESENTATIVE_SAMPLE_COUNT = 100
REQUIRED_METRICS = frozenset(
    {
        "segment_score_distribution",
        "below_threshold_count",
        "document_class_breakdown",
        "human_review_disagreement_rate",
    }
)
REQUIRED_COMMAND_NAMES = frozenset(
    {
        "phase27_quality_benchmark_acceptance_packet_tests",
        "quality_report_schema_validation",
        "threshold_policy_validation",
        "benchmark_metric_validation",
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
    "review_subject",
    "qe_provider_model_evidence",
    "representative_benchmark_corpus",
    "dataset_license_proof",
    "threshold_policy_approval",
    "quality_report_artifacts",
    "aggregate_ledger_refs",
    "pr_check_refs",
    "independent_reviewer_acceptance",
    "command_transcripts",
    "nonclaimable_guardrails",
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
REQUIRED_QE_PROVIDER_MODEL_FIELDS = (
    "status",
    "provider_ref",
    "model_ref",
    "model_version_ref",
    "approval_status",
    "approval_ref",
    "approval_authority_ref",
    "calibration_summary_ref",
    "quality_evidence_ref",
    "provider_model_sha256",
)
REQUIRED_BENCHMARK_CORPUS_FIELDS = (
    "status",
    "corpus_id",
    "corpus_version",
    "corpus_ref",
    "corpus_sha256",
    "manifest_ref",
    "benchmark_run_ref",
    "metric_report_ref",
    "human_reference_policy_ref",
    "representative_sample_count",
    "language_pairs",
    "document_classes",
    "metric_set",
)
REQUIRED_DATASET_LICENSE_FIELDS = (
    "status",
    "dataset_license_ref",
    "license_review_ref",
    "allowed_use_ref",
    "data_origin_ref",
    "redistribution_policy_ref",
    "license_sha256",
    "commercial_or_internal_use_allowed",
    "contains_restricted_phi",
)
REQUIRED_THRESHOLD_POLICY_FIELDS = (
    "status",
    "policy_ref",
    "policy_sha256",
    "document_class_thresholds",
    "approval_ref",
    "approval_authority_ref",
    "threshold_review_ref",
    "threshold_policy_approved",
)
REQUIRED_QUALITY_REPORT_FIELDS = (
    "artifact_ref",
    "artifact_sha256",
    "report_schema_ref",
    "provider_model_ref",
    "benchmark_corpus_ref",
    "dataset_license_ref",
    "threshold_policy_ref",
    "document_class",
    "language_pair",
    "metric_set",
    "required_schema_fields",
    "score",
    "segment_count",
    "below_threshold_count",
    "generated_at",
    "reviewed_by",
)
REQUIRED_AGGREGATE_LEDGER_FIELDS = (
    "status",
    "aggregate_ref",
    "aggregate_sha256",
    "ledger_ref",
    "ledger_sha256",
    "ledger_line",
    "phase_scorecard_ref",
    "bhs_manifest_ref",
    "refs_bind_current_commit",
)
REQUIRED_PR_CHECK_FIELDS = (
    "status",
    "pr_ref",
    "pr_body_ref",
    "required_checks_ref",
    "check_suite_ref",
    "quality_gate_ref",
    "hosted_ci_ref",
)
REQUIRED_REVIEWER_ACCEPTANCE_FIELDS = (
    "status",
    "reviewer_id",
    "candidate_implementer_id",
    "identity_ref",
    "authority_ref",
    "independence_ref",
    "acceptance_ref",
    "acceptance_scope_ref",
    "reviewed_at",
    "independent",
    "no_self_review",
    "decision_claims_official_bhs",
    "decision_claims_claimable_100",
)
REQUIRED_COMMAND_TRANSCRIPT_FIELDS = (
    "name",
    "command_ref",
    "command_sha256",
    "expected_exit_code",
    "actual_exit_code",
    "redacted",
    "reviewed_by",
)
REQUIRED_GUARDRAIL_FIELDS = (
    "official_bhs_score",
    "claimable_100",
    "claimable_bhs_100",
    "helper_claims_official_quality_proof",
    "helper_claims_external_artifact_authentication",
    "local_shape_validation_only",
    "local_shape_validation_can_raise_official_bhs",
    "requires_approved_qe_provider_model_evidence",
    "requires_representative_benchmark_corpus",
    "requires_dataset_license_proof",
    "requires_threshold_policy_approval",
    "requires_conforming_quality_report_artifacts",
    "requires_aggregate_ledger_refs",
    "requires_pr_check_refs",
    "requires_current_commit_range",
    "requires_independent_reviewer_acceptance",
    "no_official_bhs_movement",
    "no_global_scorecard_update",
    "no_aggregate_json_update",
    "no_ledger_update",
    "no_pr_body_update",
    "template_is_not_evidence",
    "synthetic_packet_only",
)

TEMPLATE_EVIDENCE_STATUSES = frozenset({"template_non_evidence"})
PACKET_EVIDENCE_STATUSES = frozenset({"local_shape_only_not_official"})
TEMPLATE_STATUSES = frozenset(
    {"missing_real_evidence", "placeholder_non_evidence", "template_required"}
)
PACKET_SECTION_STATUSES = frozenset(
    {
        "aggregate_ledger_refs_supplied",
        "benchmark_corpus_refs_supplied",
        "command_transcripts_supplied",
        "dataset_license_refs_supplied",
        "nonclaiming_reviewer_acceptance_supplied",
        "pr_check_refs_supplied",
        "qe_provider_model_refs_supplied",
        "quality_report_artifacts_supplied",
        "threshold_policy_refs_supplied",
    }
)
CLAIMING_STATUSES = frozenset(
    {
        "accepted",
        "approved",
        "bhs100",
        "claimable",
        "claimable_100",
        "complete",
        "passed",
        "ready_for_claim",
        "reviewed-approved",
        "score100",
        "score_100",
        "validated",
    }
)
FORBIDDEN_SECRET_KEYS = frozenset(
    {
        "access_key",
        "api_key",
        "authorization",
        "bearer",
        "client_secret",
        "credential",
        "credentials",
        "password",
        "private_key",
        "secret",
        "token",
    }
)

LOCAL_MOCK_REF_PATTERN = re.compile(
    r"(^|[/\\_.:@-])(localhost|127\.0\.0\.1|::1|0\.0\.0\.0|"
    r"local|mock|mocks|dev|development|fixture|fixtures|sample|samples|fake)"
    r"($|[/\\_.:@-])",
    re.IGNORECASE,
)

BHS_100_BLOCKERS = (
    "PHASE-27 quality benchmark acceptance validation is local shape-only and "
    "cannot raise official BHS.",
    "A real approved QE provider/model evidence artifact must be authenticated "
    "outside this helper.",
    "A representative benchmark corpus and dataset license proof must be "
    "reviewed and accepted outside this helper.",
    "Threshold policy approval and conforming quality report artifacts must be "
    "externally reviewed for the exact current commit range.",
    "Aggregate/ledger refs, PR/check refs, current commit/range binding, and "
    "independent reviewer acceptance must be attached before completeness.",
    "This helper must not update scorecard, aggregate JSON, ledger, PR body, "
    "official BHS score, or claimable_100.",
)


@dataclass(frozen=True)
class Phase27QualityBenchmarkAcceptancePacketResult:
    """Structured result for PHASE-27 quality benchmark acceptance validation."""

    phase: str
    scope: str
    template_artifact_type: str
    packet_artifact_type: str
    template_shape_valid: bool
    packet_shape_valid: bool
    acceptance_refs_complete: bool
    current_head_sha: str
    reviewed_commit_range: str
    qe_provider_model_ref: str
    benchmark_corpus_ref: str
    dataset_license_ref: str
    threshold_policy_ref: str
    quality_report_artifact_refs: list[str]
    aggregate_ref: str
    ledger_ref: str
    pr_ref: str
    reviewer_id: str
    missing: list[str]
    rejected: list[str]
    blockers: list[str]
    official_bhs_score: int
    claimable_100: bool
    claimable_bhs_100: bool
    local_shape_validation_can_raise_official_bhs: bool
    remaining_blockers_for_bhs_100: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase27_quality_benchmark_acceptance_packet_contract() -> dict[str, Any]:
    """Return the PHASE-27 quality benchmark acceptance packet contract."""

    return {
        "phase": PHASE_ID,
        "template_artifact_type": TEMPLATE_ARTIFACT_TYPE,
        "packet_artifact_type": PACKET_ARTIFACT_TYPE,
        "template_schema_version": TEMPLATE_SCHEMA_VERSION,
        "packet_schema_version": PACKET_SCHEMA_VERSION,
        "required_bhk_version": BRUTAL_HONESTY_KIT_VERSION,
        "scope": "quality_benchmark_acceptance_packet_shape_only",
        "required_top_level_fields": list(REQUIRED_TOP_LEVEL_FIELDS),
        "required_metrics": sorted(REQUIRED_METRICS),
        "required_command_names": sorted(REQUIRED_COMMAND_NAMES),
        "required_quality_report_schema_fields": list(QUALITY_REPORT_SCHEMA_FIELDS),
        "document_class_thresholds": DOCUMENT_CLASS_THRESHOLDS,
        "minimum_representative_sample_count": MIN_REPRESENTATIVE_SAMPLE_COUNT,
        "requires_approved_qe_provider_model_evidence": True,
        "requires_representative_benchmark_corpus": True,
        "requires_dataset_license_proof": True,
        "requires_threshold_policy_approval": True,
        "requires_conforming_quality_report_artifacts": True,
        "requires_aggregate_ledger_refs": True,
        "requires_pr_check_refs": True,
        "requires_current_commit_range": True,
        "requires_independent_reviewer_acceptance": True,
        "rejects_template_as_evidence": True,
        "rejects_placeholders_tbd": True,
        "rejects_stale_commit_or_range": True,
        "rejects_invalid_thresholds_or_metrics": True,
        "rejects_missing_corpus_or_license": True,
        "rejects_local_mock_dev_final_quality_proof": True,
        "rejects_score_100_overclaim": True,
        "rejects_secret_like_keys": True,
        "official_bhs_without_external_authentication": 0,
        "claimable_100_without_external_authentication": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "remaining_blockers_for_bhs_100": (
            phase27_quality_benchmark_acceptance_packet_blockers()
        ),
    }


def load_phase27_quality_benchmark_acceptance_packet_template(
    path: str | Path,
) -> dict[str, Any]:
    """Load and validate the checked-in PHASE-27 acceptance packet template."""

    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_phase27_quality_benchmark_acceptance_packet_template(payload)


def validate_phase27_quality_benchmark_acceptance_packet_template(
    payload: Any,
) -> dict[str, Any]:
    """Validate the checked-in template as non-evidence."""

    return _validate(
        payload,
        mode="template",
        current_commit_sha="",
        current_commit_range="",
        implementer_id="",
    )


def validate_phase27_quality_benchmark_acceptance_packet(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase27",
) -> dict[str, Any]:
    """Validate a supplied PHASE-27 quality benchmark acceptance packet.

    A valid packet proves only local shape completeness. It does not authenticate
    the referenced provider, corpus, license, policy, reports, checks, ledger, or
    reviewer acceptance and therefore always returns official BHS 0.
    """

    return _validate(
        payload,
        mode="packet",
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )


def phase27_quality_benchmark_acceptance_packet_summary(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str = "codex-worker-phase27",
) -> dict[str, Any]:
    """Return a fail-closed summary for a PHASE-27 acceptance packet."""

    result = validate_phase27_quality_benchmark_acceptance_packet(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
    )
    return {
        "phase": PHASE_ID,
        "status": "acceptance_refs_shape_supplied"
        if result["packet_shape_valid"]
        else "blocked",
        "acceptance_refs_complete": result["acceptance_refs_complete"],
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "quality_benchmark_acceptance_packet_validation": result,
        "remaining_blockers_for_bhs_100": (
            phase27_quality_benchmark_acceptance_packet_blockers()
        ),
    }


def phase27_quality_benchmark_acceptance_packet_blockers() -> list[str]:
    """Return blockers that remain after local acceptance packet validation."""

    return list(BHS_100_BLOCKERS)


def _validate(
    payload: Any,
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
) -> dict[str, Any]:
    missing: list[str] = []
    rejected: list[str] = []
    refs_complete = True

    if not isinstance(payload, Mapping):
        return _result(
            template_shape_valid=False,
            packet_shape_valid=False,
            acceptance_refs_complete=False,
            missing=[],
            rejected=["quality benchmark acceptance packet must be a JSON object"],
            packet={},
            scope=_scope(mode),
        )

    for field in REQUIRED_TOP_LEVEL_FIELDS:
        if _is_blank(payload.get(field)):
            missing.append(field)

    _validate_top_level(payload, mode=mode, missing=missing, rejected=rejected)
    refs_complete = _validate_review_subject(
        _mapping(payload.get("review_subject")),
        mode=mode,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_qe_provider_model(
        _mapping(payload.get("qe_provider_model_evidence")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_benchmark_corpus(
        _mapping(payload.get("representative_benchmark_corpus")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_dataset_license(
        _mapping(payload.get("dataset_license_proof")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_threshold_policy(
        _mapping(payload.get("threshold_policy_approval")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_quality_reports(
        payload.get("quality_report_artifacts"),
        mode=mode,
        reviewer_id=str(
            _mapping(payload.get("independent_reviewer_acceptance")).get(
                "reviewer_id",
                "",
            )
        ),
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_aggregate_ledger_refs(
        _mapping(payload.get("aggregate_ledger_refs")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_simple_ref_section(
        "pr_check_refs",
        _mapping(payload.get("pr_check_refs")),
        REQUIRED_PR_CHECK_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_reviewer_acceptance(
        _mapping(payload.get("independent_reviewer_acceptance")),
        mode=mode,
        implementer_id=implementer_id,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    refs_complete = _validate_command_transcripts(
        payload.get("command_transcripts"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    _validate_nonclaimable_guardrails(
        _mapping(payload.get("nonclaimable_guardrails")),
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    _validate_remaining_blockers(payload.get("remaining_blockers"), rejected=rejected)

    if mode == "packet":
        _reject_placeholders_recursive(payload, rejected=rejected)
    _reject_recursive_overclaims(payload, mode=mode, rejected=rejected)
    _reject_secret_fields(payload, rejected=rejected)

    template_shape_valid = mode == "template" and not missing and not rejected
    packet_shape_valid = mode == "packet" and not missing and not rejected
    return _result(
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=packet_shape_valid and refs_complete,
        missing=missing,
        rejected=rejected,
        packet=payload,
        scope=_scope(mode),
    )


def _validate_top_level(
    payload: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    expected_artifact = (
        TEMPLATE_ARTIFACT_TYPE if mode == "template" else PACKET_ARTIFACT_TYPE
    )
    expected_schema = (
        TEMPLATE_SCHEMA_VERSION if mode == "template" else PACKET_SCHEMA_VERSION
    )
    expected_template_only = mode == "template"
    expected_evidence_status = (
        "template_non_evidence"
        if mode == "template"
        else "local_shape_only_not_official"
    )

    if payload.get("artifact_type") != expected_artifact:
        rejected.append(f"artifact_type must be {expected_artifact}")
    if payload.get("schema_version") != expected_schema:
        rejected.append(f"schema_version must be {expected_schema}")
    if payload.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")
    if payload.get("template_only") is not expected_template_only:
        rejected.append(f"template_only must be {str(expected_template_only).lower()}")
    if payload.get("evidence_status") != expected_evidence_status:
        rejected.append(f"evidence_status must be {expected_evidence_status}")

    kit = _mapping(payload.get("brutal_honesty_kit"))
    if not kit:
        missing.append("brutal_honesty_kit")
        return
    if kit.get("name") != BRUTAL_HONESTY_KIT_NAME:
        rejected.append(f"brutal_honesty_kit.name must be {BRUTAL_HONESTY_KIT_NAME}")
    if kit.get("version") != BRUTAL_HONESTY_KIT_VERSION:
        rejected.append(
            f"brutal_honesty_kit.version must be {BRUTAL_HONESTY_KIT_VERSION}"
        )


def _validate_review_subject(
    section: Mapping[str, Any],
    *,
    mode: str,
    current_commit_sha: str,
    current_commit_range: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "review_subject"
    refs_complete = _require_fields(section, REQUIRED_REVIEW_SUBJECT_FIELDS, prefix, missing)
    _validate_status(prefix, section.get("binding_status"), mode=mode, rejected=rejected)
    if mode == "template":
        return refs_complete

    current_head_sha = str(section.get("current_head_sha", "")).strip()
    reviewed_range = str(section.get("reviewed_commit_range", "")).strip()
    if not _is_full_sha(current_head_sha):
        rejected.append("review_subject.current_head_sha must be a 40-character SHA")
    elif current_head_sha != current_commit_sha:
        rejected.append("review_subject.current_head_sha does not match current HEAD")
    if reviewed_range != current_commit_range:
        rejected.append(
            "review_subject.reviewed_commit_range does not match reviewed range"
        )
    if _range_head(reviewed_range) != current_head_sha:
        rejected.append("review_subject.reviewed_commit_range must end at current HEAD")
    return refs_complete


def _validate_qe_provider_model(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "qe_provider_model_evidence"
    refs_complete = _require_fields(
        section,
        REQUIRED_QE_PROVIDER_MODEL_FIELDS,
        prefix,
        missing,
    )
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    if mode == "packet" and section.get("approval_status") != "approved":
        rejected.append("qe_provider_model_evidence.approval_status must be approved")
    for field in (
        "provider_ref",
        "model_ref",
        "model_version_ref",
        "approval_ref",
        "approval_authority_ref",
        "calibration_summary_ref",
        "quality_evidence_ref",
    ):
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    refs_complete = _validate_digest(
        prefix,
        "provider_model_sha256",
        section.get("provider_model_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    return refs_complete


def _validate_benchmark_corpus(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "representative_benchmark_corpus"
    refs_complete = _require_fields(
        section,
        REQUIRED_BENCHMARK_CORPUS_FIELDS,
        prefix,
        missing,
    )
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in (
        "corpus_ref",
        "manifest_ref",
        "benchmark_run_ref",
        "metric_report_ref",
        "human_reference_policy_ref",
    ):
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    refs_complete = _validate_digest(
        prefix,
        "corpus_sha256",
        section.get("corpus_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    if mode == "packet":
        sample_count = _int_value(section.get("representative_sample_count"))
        if sample_count is None or sample_count < MIN_REPRESENTATIVE_SAMPLE_COUNT:
            rejected.append(
                "representative_benchmark_corpus.representative_sample_count "
                f"must be at least {MIN_REPRESENTATIVE_SAMPLE_COUNT}"
            )
        _require_nonempty_list(
            section,
            "language_pairs",
            "representative_benchmark_corpus.language_pairs",
            rejected,
        )
        document_classes = _require_nonempty_list(
            section,
            "document_classes",
            "representative_benchmark_corpus.document_classes",
            rejected,
        )
        if len(document_classes) < 2:
            rejected.append(
                "representative_benchmark_corpus.document_classes must cover "
                "multiple document classes"
            )
        metrics = set(
            _require_nonempty_list(
                section,
                "metric_set",
                "representative_benchmark_corpus.metric_set",
                rejected,
            )
        )
        missing_metrics = sorted(REQUIRED_METRICS - metrics)
        if missing_metrics:
            rejected.append(
                "representative_benchmark_corpus.metric_set missing required "
                f"metrics: {', '.join(missing_metrics)}"
            )
    return refs_complete


def _validate_dataset_license(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "dataset_license_proof"
    refs_complete = _require_fields(
        section,
        REQUIRED_DATASET_LICENSE_FIELDS,
        prefix,
        missing,
    )
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in (
        "dataset_license_ref",
        "license_review_ref",
        "allowed_use_ref",
        "data_origin_ref",
        "redistribution_policy_ref",
    ):
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    refs_complete = _validate_digest(
        prefix,
        "license_sha256",
        section.get("license_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    if mode == "packet":
        if section.get("commercial_or_internal_use_allowed") is not True:
            rejected.append(
                "dataset_license_proof.commercial_or_internal_use_allowed "
                "must be true"
            )
        if section.get("contains_restricted_phi") is not False:
            rejected.append("dataset_license_proof.contains_restricted_phi must be false")
    return refs_complete


def _validate_threshold_policy(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "threshold_policy_approval"
    refs_complete = _require_fields(
        section,
        REQUIRED_THRESHOLD_POLICY_FIELDS,
        prefix,
        missing,
    )
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in (
        "policy_ref",
        "approval_ref",
        "approval_authority_ref",
        "threshold_review_ref",
    ):
        refs_complete = _validate_ref(
            prefix,
            field,
            section.get(field),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
    refs_complete = _validate_digest(
        prefix,
        "policy_sha256",
        section.get("policy_sha256"),
        mode=mode,
        missing=missing,
        rejected=rejected,
    ) and refs_complete
    if mode == "packet":
        if section.get("threshold_policy_approved") is not True:
            rejected.append(
                "threshold_policy_approval.threshold_policy_approved must be true"
            )
        _validate_document_class_thresholds(
            section.get("document_class_thresholds"),
            rejected=rejected,
        )
    return refs_complete


def _validate_quality_reports(
    value: Any,
    *,
    mode: str,
    reviewer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "quality_report_artifacts"
    if not isinstance(value, list) or not value:
        missing.append(prefix)
        return False

    refs_complete = True
    for index, item in enumerate(value):
        item_prefix = f"{prefix}[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be an object")
            refs_complete = False
            continue
        refs_complete = _require_fields(
            item,
            REQUIRED_QUALITY_REPORT_FIELDS,
            item_prefix,
            missing,
        ) and refs_complete
        for field in (
            "artifact_ref",
            "report_schema_ref",
            "provider_model_ref",
            "benchmark_corpus_ref",
            "dataset_license_ref",
            "threshold_policy_ref",
        ):
            refs_complete = _validate_ref(
                item_prefix,
                field,
                item.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete
        refs_complete = _validate_digest(
            item_prefix,
            "artifact_sha256",
            item.get("artifact_sha256"),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
        if mode == "packet":
            document_class = str(item.get("document_class", "")).strip()
            if document_class not in DOCUMENT_CLASS_THRESHOLDS:
                rejected.append(f"{item_prefix}.document_class is not recognized")
            metrics = set(_string_list(item.get("metric_set")))
            missing_metrics = sorted(REQUIRED_METRICS - metrics)
            if missing_metrics:
                rejected.append(
                    f"{item_prefix}.metric_set missing required metrics: "
                    f"{', '.join(missing_metrics)}"
                )
            schema_fields = set(_string_list(item.get("required_schema_fields")))
            missing_schema = sorted(set(QUALITY_REPORT_SCHEMA_FIELDS) - schema_fields)
            if missing_schema:
                rejected.append(
                    f"{item_prefix}.required_schema_fields missing required fields: "
                    f"{', '.join(missing_schema)}"
                )
            score = _float_value(item.get("score"))
            if score is None or not 0.0 <= score <= 1.0:
                rejected.append(f"{item_prefix}.score must be between 0.0 and 1.0")
            segment_count = _int_value(item.get("segment_count"))
            below_count = _int_value(item.get("below_threshold_count"))
            if segment_count is None or segment_count < 1:
                rejected.append(f"{item_prefix}.segment_count must be positive")
            if below_count is None or below_count < 0:
                rejected.append(f"{item_prefix}.below_threshold_count must be >= 0")
            elif segment_count is not None and below_count > segment_count:
                rejected.append(
                    f"{item_prefix}.below_threshold_count must not exceed segment_count"
                )
            if reviewer_id and item.get("reviewed_by") != reviewer_id:
                rejected.append(f"{item_prefix}.reviewed_by must match reviewer_id")
    return refs_complete


def _validate_aggregate_ledger_refs(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "aggregate_ledger_refs"
    refs_complete = _validate_simple_ref_section(
        prefix,
        section,
        REQUIRED_AGGREGATE_LEDGER_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        line = _int_value(section.get("ledger_line"))
        if line is None or line < 1:
            rejected.append("aggregate_ledger_refs.ledger_line must be positive")
        if section.get("refs_bind_current_commit") is not True:
            rejected.append(
                "aggregate_ledger_refs.refs_bind_current_commit must be true"
            )
    return refs_complete


def _validate_reviewer_acceptance(
    section: Mapping[str, Any],
    *,
    mode: str,
    implementer_id: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "independent_reviewer_acceptance"
    refs_complete = _validate_simple_ref_section(
        prefix,
        section,
        REQUIRED_REVIEWER_ACCEPTANCE_FIELDS,
        mode=mode,
        missing=missing,
        rejected=rejected,
    )
    if mode == "packet":
        reviewer_id = str(section.get("reviewer_id", "")).strip()
        candidate_id = str(section.get("candidate_implementer_id", "")).strip()
        if not reviewer_id or _is_placeholder(reviewer_id):
            rejected.append(
                "independent_reviewer_acceptance.reviewer_id must identify a reviewer"
            )
        if reviewer_id.casefold() == candidate_id.casefold():
            rejected.append(
                "independent_reviewer_acceptance.reviewer_id must not match "
                "candidate_implementer_id"
            )
        if implementer_id and reviewer_id.casefold() == implementer_id.casefold():
            rejected.append(
                "independent_reviewer_acceptance.reviewer_id must not match "
                "implementer_id"
            )
        if section.get("independent") is not True:
            rejected.append("independent_reviewer_acceptance.independent must be true")
        if section.get("no_self_review") is not True:
            rejected.append("independent_reviewer_acceptance.no_self_review must be true")
        if section.get("decision_claims_official_bhs") is not False:
            rejected.append(
                "independent_reviewer_acceptance.decision_claims_official_bhs "
                "must be false"
            )
        if section.get("decision_claims_claimable_100") is not False:
            rejected.append(
                "independent_reviewer_acceptance.decision_claims_claimable_100 "
                "must be false"
            )
    return refs_complete


def _validate_command_transcripts(
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    prefix = "command_transcripts"
    if not isinstance(value, list) or not value:
        missing.append(prefix)
        return False

    refs_complete = True
    names: set[str] = set()
    for index, item in enumerate(value):
        item_prefix = f"{prefix}[{index}]"
        if not isinstance(item, Mapping):
            rejected.append(f"{item_prefix} must be an object")
            refs_complete = False
            continue
        refs_complete = _require_fields(
            item,
            REQUIRED_COMMAND_TRANSCRIPT_FIELDS,
            item_prefix,
            missing,
        ) and refs_complete
        name = str(item.get("name", "")).strip()
        if name:
            names.add(name)
        refs_complete = _validate_ref(
            item_prefix,
            "command_ref",
            item.get("command_ref"),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
        refs_complete = _validate_digest(
            item_prefix,
            "command_sha256",
            item.get("command_sha256"),
            mode=mode,
            missing=missing,
            rejected=rejected,
        ) and refs_complete
        if mode == "packet":
            if name and name not in REQUIRED_COMMAND_NAMES:
                rejected.append(f"{item_prefix}.name is not a required command")
            expected = _int_value(item.get("expected_exit_code"))
            actual = _int_value(item.get("actual_exit_code"))
            if expected is None or actual is None or expected != actual:
                rejected.append(
                    f"{item_prefix}.expected_exit_code must match actual_exit_code"
                )
            if item.get("redacted") is not True:
                rejected.append(f"{item_prefix}.redacted must be true")
    if mode == "packet":
        missing_commands = sorted(REQUIRED_COMMAND_NAMES - names)
        if missing_commands:
            rejected.append(
                "command_transcripts missing required commands: "
                f"{', '.join(missing_commands)}"
            )
    return refs_complete


def _validate_simple_ref_section(
    prefix: str,
    section: Mapping[str, Any],
    required_fields: tuple[str, ...],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    refs_complete = _require_fields(section, required_fields, prefix, missing)
    _validate_status(prefix, section.get("status"), mode=mode, rejected=rejected)
    for field in required_fields:
        if field.endswith("_ref"):
            refs_complete = _validate_ref(
                prefix,
                field,
                section.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete
        elif field.endswith("_sha256"):
            refs_complete = _validate_digest(
                prefix,
                field,
                section.get(field),
                mode=mode,
                missing=missing,
                rejected=rejected,
            ) and refs_complete
    return refs_complete


def _validate_nonclaimable_guardrails(
    section: Mapping[str, Any],
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> None:
    prefix = "nonclaimable_guardrails"
    for field in REQUIRED_GUARDRAIL_FIELDS:
        if field not in section:
            missing.append(f"{prefix}.{field}")

    false_fields = (
        "claimable_100",
        "claimable_bhs_100",
        "helper_claims_official_quality_proof",
        "helper_claims_external_artifact_authentication",
        "local_shape_validation_can_raise_official_bhs",
    )
    for field in false_fields:
        if section.get(field) is not False:
            rejected.append(f"{prefix}.{field} must be false")

    if section.get("official_bhs_score") not in (None, 0):
        rejected.append(f"{prefix}.official_bhs_score must be null or 0")
    if mode == "packet" and section.get("official_bhs_score") != 0:
        rejected.append(f"{prefix}.official_bhs_score must be 0")

    true_fields = (
        "local_shape_validation_only",
        "requires_approved_qe_provider_model_evidence",
        "requires_representative_benchmark_corpus",
        "requires_dataset_license_proof",
        "requires_threshold_policy_approval",
        "requires_conforming_quality_report_artifacts",
        "requires_aggregate_ledger_refs",
        "requires_pr_check_refs",
        "requires_current_commit_range",
        "requires_independent_reviewer_acceptance",
        "no_official_bhs_movement",
        "no_global_scorecard_update",
        "no_aggregate_json_update",
        "no_ledger_update",
        "no_pr_body_update",
        "template_is_not_evidence",
        "synthetic_packet_only",
    )
    for field in true_fields:
        if section.get(field) is not True:
            rejected.append(f"{prefix}.{field} must be true")


def _validate_document_class_thresholds(value: Any, *, rejected: list[str]) -> None:
    if not isinstance(value, Mapping):
        rejected.append(
            "threshold_policy_approval.document_class_thresholds must be an object"
        )
        return

    missing_classes = sorted(set(DOCUMENT_CLASS_THRESHOLDS) - set(value))
    if missing_classes:
        rejected.append(
            "threshold_policy_approval.document_class_thresholds missing classes: "
            f"{', '.join(missing_classes)}"
        )
    for document_class, thresholds in value.items():
        if document_class not in DOCUMENT_CLASS_THRESHOLDS:
            rejected.append(
                "threshold_policy_approval.document_class_thresholds contains "
                f"unknown class {document_class}"
            )
            continue
        if not isinstance(thresholds, Mapping):
            rejected.append(
                "threshold_policy_approval.document_class_thresholds."
                f"{document_class} must be an object"
            )
            continue
        minimum = _float_value(thresholds.get("minimum_score"))
        review_below = _float_value(thresholds.get("review_below"))
        block_below = _float_value(thresholds.get("block_below"))
        if minimum is None or review_below is None or block_below is None:
            rejected.append(
                "threshold_policy_approval.document_class_thresholds."
                f"{document_class} values must be numeric"
            )
            continue
        if not (
            0.0 <= block_below <= minimum <= review_below <= 1.0
        ):
            rejected.append(
                "threshold_policy_approval.document_class_thresholds."
                f"{document_class} must satisfy "
                "0 <= block_below <= minimum_score <= review_below <= 1"
            )


def _validate_remaining_blockers(value: Any, *, rejected: list[str]) -> None:
    if not _string_list(value):
        rejected.append("remaining_blockers must be a non-empty list")


def _validate_status(
    prefix: str,
    value: Any,
    *,
    mode: str,
    rejected: list[str],
) -> None:
    status = str(value or "").strip()
    if not status:
        return
    allowed = TEMPLATE_STATUSES if mode == "template" else PACKET_SECTION_STATUSES
    if status not in allowed:
        rejected.append(f"{prefix}.status must be one of {sorted(allowed)}")
    if mode == "packet" and _is_claiming_status(status):
        rejected.append(f"{prefix}.status must not claim acceptance or score100")


def _validate_ref(
    prefix: str,
    field: str,
    value: Any,
    *,
    mode: str,
    missing: list[str],
    rejected: list[str],
) -> bool:
    ref = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not ref:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(ref):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if _is_placeholder(ref):
        rejected.append(f"{path} must reference a real artifact, not a placeholder")
        return False
    if _is_template_ref(ref):
        rejected.append(f"{path} must not reference a template")
        return False
    if _is_local_mock_ref(ref):
        rejected.append(
            f"{path} must not reference local, localhost, mock, dev, fixture, "
            "sample, or fake evidence"
        )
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
    digest = str(value or "").strip()
    path = f"{prefix}.{field}"
    if not digest:
        missing.append(path)
        return False
    if mode == "template":
        if not _is_placeholder(digest):
            rejected.append(f"{path} must be a placeholder in the template")
            return False
        return True
    if not _is_sha256(digest):
        rejected.append(f"{path} must be a 64-character hex SHA-256")
        return False
    return True


def _require_fields(
    section: Mapping[str, Any],
    fields: tuple[str, ...],
    prefix: str,
    missing: list[str],
) -> bool:
    complete = True
    for field in fields:
        value = section.get(field)
        if _is_blank(value):
            missing.append(f"{prefix}.{field}")
            complete = False
    return complete


def _require_nonempty_list(
    section: Mapping[str, Any],
    field: str,
    path: str,
    rejected: list[str],
) -> list[str]:
    values = _string_list(section.get(field))
    if not values:
        rejected.append(f"{path} must be a non-empty list")
    return values


def _reject_placeholders_recursive(
    value: Any,
    *,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            nested_path = f"{path}.{key}" if path else str(key)
            _reject_placeholders_recursive(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_placeholders_recursive(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )
    elif isinstance(value, str) and _is_placeholder(value):
        _add_rejection(rejected, f"{path} must not contain placeholder/TBD text")


def _reject_recursive_overclaims(
    value: Any,
    *,
    mode: str,
    rejected: list[str],
    path: str = "",
) -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if lowered in _boolean_claim_keys() and nested is True:
                _add_rejection(rejected, f"{nested_path} must not be true")
            if lowered in _score_claim_keys() and _int_value(nested) == 100:
                _add_rejection(rejected, f"{nested_path} must not be 100")
            if mode == "packet" and lowered in _status_claim_keys():
                if _is_claiming_status(nested):
                    _add_rejection(
                        rejected,
                        f"{nested_path} must not claim completion or score100",
                    )
            _reject_recursive_overclaims(
                nested,
                mode=mode,
                rejected=rejected,
                path=nested_path,
            )
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_recursive_overclaims(
                nested,
                mode=mode,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _reject_secret_fields(value: Any, *, rejected: list[str], path: str = "") -> None:
    if isinstance(value, Mapping):
        for key, nested in value.items():
            key_text = str(key)
            lowered = key_text.casefold()
            nested_path = f"{path}.{key_text}" if path else key_text
            if any(secret_key in lowered for secret_key in FORBIDDEN_SECRET_KEYS):
                _add_rejection(
                    rejected,
                    f"{nested_path} must not contain secret-like metadata",
                )
            _reject_secret_fields(nested, rejected=rejected, path=nested_path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _reject_secret_fields(
                nested,
                rejected=rejected,
                path=f"{path}[{index}]",
            )


def _result(
    *,
    template_shape_valid: bool,
    packet_shape_valid: bool,
    acceptance_refs_complete: bool,
    missing: list[str],
    rejected: list[str],
    packet: Mapping[str, Any],
    scope: str,
) -> dict[str, Any]:
    review_subject = _mapping(packet.get("review_subject"))
    provider = _mapping(packet.get("qe_provider_model_evidence"))
    corpus = _mapping(packet.get("representative_benchmark_corpus"))
    license_proof = _mapping(packet.get("dataset_license_proof"))
    threshold = _mapping(packet.get("threshold_policy_approval"))
    aggregate = _mapping(packet.get("aggregate_ledger_refs"))
    pr_checks = _mapping(packet.get("pr_check_refs"))
    reviewer = _mapping(packet.get("independent_reviewer_acceptance"))
    blockers = [*missing, *rejected]
    return Phase27QualityBenchmarkAcceptancePacketResult(
        phase=PHASE_ID,
        scope=scope,
        template_artifact_type=TEMPLATE_ARTIFACT_TYPE,
        packet_artifact_type=PACKET_ARTIFACT_TYPE,
        template_shape_valid=template_shape_valid,
        packet_shape_valid=packet_shape_valid,
        acceptance_refs_complete=acceptance_refs_complete,
        current_head_sha=str(review_subject.get("current_head_sha", "")),
        reviewed_commit_range=str(review_subject.get("reviewed_commit_range", "")),
        qe_provider_model_ref=str(provider.get("model_ref", "")),
        benchmark_corpus_ref=str(corpus.get("corpus_ref", "")),
        dataset_license_ref=str(license_proof.get("dataset_license_ref", "")),
        threshold_policy_ref=str(threshold.get("policy_ref", "")),
        quality_report_artifact_refs=_quality_report_refs(
            packet.get("quality_report_artifacts")
        ),
        aggregate_ref=str(aggregate.get("aggregate_ref", "")),
        ledger_ref=str(aggregate.get("ledger_ref", "")),
        pr_ref=str(pr_checks.get("pr_ref", "")),
        reviewer_id=str(reviewer.get("reviewer_id", "")),
        missing=missing,
        rejected=rejected,
        blockers=blockers,
        official_bhs_score=0,
        claimable_100=False,
        claimable_bhs_100=False,
        local_shape_validation_can_raise_official_bhs=False,
        remaining_blockers_for_bhs_100=list(BHS_100_BLOCKERS),
    ).to_dict()


def _quality_report_refs(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    refs: list[str] = []
    for item in value:
        if isinstance(item, Mapping):
            ref = str(item.get("artifact_ref", "")).strip()
            if ref:
                refs.append(ref)
    return refs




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
    if isinstance(value, (list, tuple, set)):
        return not value
    return False


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _is_sha256(value: str) -> bool:
    if len(value) != 64:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _float_value(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _range_head(value: str) -> str:
    return value.rsplit("..", maxsplit=1)[-1].strip()


def _scope(mode: str) -> str:
    if mode == "template":
        return "quality_benchmark_acceptance_packet_template_validation"
    return "quality_benchmark_acceptance_packet_shape_only"


def _is_placeholder(value: str) -> bool:
    stripped = value.strip()
    lowered = stripped.casefold()
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return (
        "placeholder" in lowered
        or "replace-me" in lowered
        or lowered.startswith("todo")
        or lowered.startswith("tbd")
    )


def _is_template_ref(value: str) -> bool:
    lowered = value.strip().casefold()
    return (
        ".template." in lowered
        or lowered.endswith(".template.json")
        or "/evidence-templates/" in lowered
        or "\\evidence-templates\\" in lowered
        or lowered.startswith("template://")
    )


def _is_local_mock_ref(value: str) -> bool:
    return LOCAL_MOCK_REF_PATTERN.search(value.strip()) is not None


def _is_claiming_status(value: Any) -> bool:
    return str(value or "").strip().casefold() in CLAIMING_STATUSES


def _boolean_claim_keys() -> set[str]:
    return {
        "claimable_100",
        "claimable_bhs_100",
        "decision_claims_claimable_100",
        "decision_claims_official_bhs",
        "helper_claims_external_artifact_authentication",
        "helper_claims_official_quality_proof",
        "local_shape_validation_can_raise_official_bhs",
        "score_claimed",
        "bhs_100_claimed",
    }


def _score_claim_keys() -> set[str]:
    return {"official_bhs_score", "official_score", "reviewed_official_score"}


def _status_claim_keys() -> set[str]:
    return {"acceptance_status", "evidence_status", "review_status", "status"}


def _add_rejection(rejected: list[str], message: str) -> None:
    if message not in rejected:
        rejected.append(message)
