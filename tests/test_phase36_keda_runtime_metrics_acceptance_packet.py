from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.keda_runtime_metrics_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    RUNTIME_METRIC_EVIDENCE_FAMILIES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    keda_runtime_metrics_acceptance_packet_contract,
    keda_runtime_metrics_acceptance_packet_template,
    phase36_keda_runtime_metrics_acceptance_packet_blockers,
    phase36_keda_runtime_metrics_acceptance_packet_contract,
    phase36_keda_runtime_metrics_acceptance_packet_template,
    summarize_keda_runtime_metrics_acceptance_packet,
    validate_keda_runtime_metrics_acceptance_packet,
    validate_phase36_keda_runtime_metrics_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "keda-runtime-metrics-acceptance-packet.template.json"
)
HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def test_contract_metadata_is_fail_closed_and_bhk_371() -> None:
    contract = phase36_keda_runtime_metrics_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-36"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["keda_runtime_metrics_acceptance_verified"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["rejects_local_mock_dev_proof"] is True
    assert contract["rejects_missing_event_families"] is True
    assert contract["rejects_invalid_keda_trigger_metric_values"] is True
    assert contract["rejects_missing_digests"] is True
    assert contract["rejects_secret_looking_values"] is True
    assert contract["rejects_self_review"] is True
    assert contract["required_runtime_metric_evidence_families"] == list(
        RUNTIME_METRIC_EVIDENCE_FAMILIES
    )
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase36_keda_runtime_metrics_acceptance_packet_blockers()
    )


def test_public_aliases_delegate_to_canonical_functions() -> None:
    # The phase-prefixed and non-prefixed public names form an intentional
    # dual API; assert each alias returns exactly what its canonical twin does
    # so the duplicate naming convention stays behavior-locked.
    assert (
        keda_runtime_metrics_acceptance_packet_contract()
        == phase36_keda_runtime_metrics_acceptance_packet_contract()
    )
    assert (
        phase36_keda_runtime_metrics_acceptance_packet_template()
        == keda_runtime_metrics_acceptance_packet_template()
    )

    template_payload = _template_payload()
    assert validate_phase36_keda_runtime_metrics_acceptance_packet(
        template_payload
    ) == validate_keda_runtime_metrics_acceptance_packet(template_payload)

    packet_payload = _packet()
    assert validate_phase36_keda_runtime_metrics_acceptance_packet(
        packet_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        require_supplied_packet=True,
    ) == validate_keda_runtime_metrics_acceptance_packet(
        packet_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        require_supplied_packet=True,
    )


def test_template_file_and_helper_are_valid_non_evidence_shapes() -> None:
    file_result = validate_keda_runtime_metrics_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_keda_runtime_metrics_acceptance_packet(
        keda_runtime_metrics_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert (
            result["supplied_keda_runtime_metrics_acceptance_shape_valid"]
            is False
        )
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing_event_families"] == []
        assert result["missing"] == []
        assert result["rejected"] == []


def test_template_is_rejected_when_supplied_packet_is_required() -> None:
    result = validate_keda_runtime_metrics_acceptance_packet(
        _template_payload(),
        require_supplied_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert (
        "a supplied PHASE-36 KEDA runtime metrics packet is required"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_synthetic_complete_packet_shape_stays_score_zero() -> None:
    result = _validate(_packet())
    summary = summarize_keda_runtime_metrics_acceptance_packet(
        _packet(),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_keda_runtime_metrics_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing_event_families"] == []
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["keda_runtime_metrics_acceptance_verified"] is False
    assert summary["packet_shape_valid"] is True
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_stale_or_mismatched_commit_binding() -> None:
    result = validate_keda_runtime_metrics_acceptance_packet(
        _packet(),
        current_commit_sha="a" * 40,
        current_commit_range=f"{'b' * 40}..{'a' * 40}",
    )

    assert result["packet_shape_valid"] is False
    assert (
        "current_commit_binding.commit_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "current_commit_binding.commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.applied_scaledobject_refs.reviewed_commit_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "pr_check_refs.pr_head_sha does not match current revision"
        in result["rejected"]
    )


def test_rejects_missing_required_runtime_metric_families() -> None:
    payload = _packet()
    del payload["runtime_metric_evidence_families"][
        "metrics_api_scaler_metric_refs"
    ]
    del payload["runtime_metric_evidence_families"][
        "worker_replica_observations"
    ]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert result["missing_event_families"] == [
        "metrics_api_scaler_metric_refs",
        "worker_replica_observations",
    ]
    assert (
        "runtime_metric_evidence_families.metrics_api_scaler_metric_refs"
        in result["missing"]
    )
    assert (
        "runtime_metric_evidence_families.worker_replica_observations"
        in result["missing"]
    )


def test_rejects_placeholders_local_dev_refs_and_missing_digests() -> None:
    payload = _packet()
    families = payload["runtime_metric_evidence_families"]
    families["applied_scaledobject_refs"][
        "proof_ref"
    ] = "http://localhost:8080/dev-cluster/scaledobject.json"
    families["metrics_api_scaler_metric_refs"][
        "metrics_api_ref"
    ] = "http://127.0.0.1:6443/apis/external.metrics.k8s.io"
    families["scale_out_event"][
        "command_transcript_ref"
    ] = "<reviewed-command-transcript>"
    families["scale_in_event"]["event_sha256"] = "not-a-sha256"
    families["keda_operator_status"]["source_environment"] = "dev-cluster"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_metric_evidence_families.applied_scaledobject_refs.proof_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.metrics_api_scaler_metric_refs.metrics_api_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_out_event.command_transcript_ref must not contain template placeholders"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_in_event.event_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.keda_operator_status.source_environment must be approved_staging_cluster or production_cluster"
        in result["rejected"]
    )


def test_rejects_invalid_keda_trigger_metric_lag_and_replica_values() -> None:
    payload = _packet()
    families = payload["runtime_metric_evidence_families"]
    families["applied_scaledobject_refs"]["trigger_type"] = "postgresql"
    families["applied_scaledobject_refs"]["min_replica_count"] = 3
    families["applied_scaledobject_refs"]["max_replica_count"] = 3
    families["keda_operator_status"]["operator_ready"] = False
    families["keda_operator_status"]["metrics_api_service_ready"] = False
    families["metrics_api_scaler_metric_refs"]["metric_value_numeric"] = 5
    families["metrics_api_scaler_metric_refs"]["metric_threshold_numeric"] = 20
    families["metrics_api_scaler_metric_refs"]["scaler_error_count"] = 1
    families["metrics_api_scaler_metric_refs"][
        "scaler_metric_matches_trigger"
    ] = False
    families["kafka_lag_threshold_drain"]["lag_threshold"] = 20
    families["kafka_lag_threshold_drain"]["lag_before_backlog"] = 21
    families["kafka_lag_threshold_drain"]["lag_during_backlog"] = 20
    families["kafka_lag_threshold_drain"]["lag_after_drain"] = 20
    families["kafka_lag_threshold_drain"]["threshold_crossed"] = False
    families["scale_out_event"]["replicas_before"] = 4
    families["scale_out_event"]["replicas_after"] = 4
    families["scale_in_event"]["replicas_before"] = 2
    families["scale_in_event"]["replicas_after"] = 2
    families["worker_replica_observations"]["min_observed_replicas"] = 3
    families["worker_replica_observations"]["max_observed_replicas"] = 3
    families["worker_replica_observations"][
        "ready_replicas_after_scale_in"
    ] = 5
    families["worker_replica_observations"]["pods_ready"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "runtime_metric_evidence_families.applied_scaledobject_refs.trigger_type must be kafka"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.applied_scaledobject_refs.max_replica_count must be greater than min_replica_count"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.keda_operator_status.operator_ready must be true"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.metrics_api_scaler_metric_refs.metric_value_numeric must meet or exceed metric_threshold_numeric"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.metrics_api_scaler_metric_refs.scaler_error_count must be integer 0"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.metrics_api_scaler_metric_refs.scaler_metric_matches_trigger must be true"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.kafka_lag_threshold_drain.lag_before_backlog must be below lag_threshold"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.kafka_lag_threshold_drain.lag_during_backlog must exceed lag_threshold"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.kafka_lag_threshold_drain.lag_after_drain must be below lag_threshold"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.kafka_lag_threshold_drain.threshold_crossed must be true"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_out_event.replicas_after must be greater than replicas_before"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_in_event.replicas_after must be less than replicas_before"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.worker_replica_observations.max_observed_replicas must be greater than min_observed_replicas"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.worker_replica_observations.ready_replicas_after_scale_in must be less than ready_replicas_after_scale_out"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.worker_replica_observations.pods_ready must be true"
        in result["rejected"]
    )


def test_rejects_self_review_and_secret_looking_content() -> None:
    payload = _packet()
    review = payload["independent_review_artifacts"]
    review["reviewer_id"] = "same-person"
    review["evidence_author_id"] = "same-person"
    review["independent_reviewer"] = False
    payload["runtime_metric_evidence_families"]["keda_operator_status"][
        "review_ref"
    ] = "review://phase36/operator?token=super-secret-value"
    payload["runtime_metric_evidence_families"]["scale_out_event"][
        "password"
    ] = "not-allowed"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "independent_review_artifacts.reviewer_id must differ from evidence_author_id"
        in result["rejected"]
    )
    assert (
        "independent_review_artifacts.independent_reviewer must be true"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.keda_operator_status.review_ref must not contain secret-looking values"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_out_event.password must not contain secret-like keys"
        in result["rejected"]
    )


def test_rejects_official_score_and_bhs_100_overclaims() -> None:
    payload = _packet()
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase36_claimable_100"] = True
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = True
    payload["claimability_guardrails"]["synthetic_packet_is_evidence"] = True
    payload["runtime_metric_evidence_families"]["scale_out_event"][
        "status"
    ] = "accepted"
    payload["evidence_status"] = "score100"
    payload["score100"] = True

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        f"evidence_status must be {PACKET_EVIDENCE_STATUS}"
        in result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.official_bhs_score must not claim official BHS > 0"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.phase36_claimable_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.local_shape_validation_can_raise_official_bhs must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.synthetic_packet_is_evidence must be false"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_out_event.status must be shape_only_reviewed"
        in result["rejected"]
    )
    assert (
        "runtime_metric_evidence_families.scale_out_event.status must not claim accepted"
        in result["rejected"]
    )
    assert "evidence_status must not claim score100" in result["rejected"]
    assert "score100 must not claim BHS 100" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(payload: dict) -> dict:
    return validate_keda_runtime_metrics_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _packet() -> dict:
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": "PHASE-36",
        "template_only": False,
        "evidence_status": PACKET_EVIDENCE_STATUS,
        "generated_at": "2026-05-24T12:00:00Z",
        "template_notice": (
            "Supplied packet; local validator checks required refs only."
        ),
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": "PHASE-36",
            "packet_scope": "local_shape_only",
            "runtime_metrics_acceptance_scope": (
                "requires_real_keda_runtime_metrics_artifacts"
            ),
        },
        "runtime_metric_evidence_families": {
            "applied_scaledobject_refs": _family(
                "applied_scaledobject_refs",
                cluster_context=(
                    "arn:aws:eks:us-east-1:123456789012:cluster/edc-prod"
                ),
                namespace="edc-translation-prod",
                scaled_object_name="edc-translation-worker-keda",
                scale_target_ref="deployment/edc-translation-worker",
                scaled_object_uid="79025091-0e58-4ea6-aa0f-48d5afbf2b1d",
                applied_manifest_ref="evidence://phase36/scaledobject.yaml",
                applied_manifest_sha256=SHA_D,
                trigger_type="kafka",
                trigger_metadata_ref=(
                    "evidence://phase36/scaledobject-trigger-metadata.json"
                ),
                trigger_metadata_sha256=SHA_E,
                min_replica_count=1,
                max_replica_count=8,
                polling_interval_seconds=30,
                cooldown_period_seconds=300,
            ),
            "keda_operator_status": _family(
                "keda_operator_status",
                operator_namespace="keda",
                operator_version="2.17.1",
                operator_ready=True,
                operator_metrics_adapter_ready=True,
                metrics_api_service_ready=True,
                scaled_object_ready_condition=True,
                hpa_name="keda-hpa-edc-translation-worker-keda",
                hpa_ready_condition=True,
            ),
            "metrics_api_scaler_metric_refs": _family(
                "metrics_api_scaler_metric_refs",
                metrics_api_ref="evidence://phase36/external-metrics-api.json",
                metrics_api_sha256=SHA_D,
                scaler_metric_name="kafka-edc-translation-workers-lag",
                external_metric_name="s0-kafka-edc-translation-workers-lag",
                metric_value_raw="55",
                metric_value_numeric=55,
                metric_threshold_numeric=20,
                metric_timestamp="2026-05-24T12:02:00Z",
                scaler_error_count=0,
                scaler_metric_matches_trigger=True,
            ),
            "kafka_lag_threshold_drain": _family(
                "kafka_lag_threshold_drain",
                topic="translation-segments",
                consumer_group="edc-translation-workers",
                lag_metric_ref="evidence://phase36/kafka-lag.json",
                lag_metric_sha256=SHA_E,
                lag_threshold=20,
                lag_before_backlog=0,
                lag_during_backlog=55,
                lag_after_drain=0,
                threshold_crossed=True,
                drain_observed=True,
            ),
            "scale_out_event": _family(
                "scale_out_event",
                deployment_name="edc-translation-worker",
                replicas_before=1,
                replicas_after=5,
                event_reason="KEDAScaleTargetActivated",
                event_ref="evidence://phase36/scale-out-event.json",
                event_sha256=SHA_D,
                trigger_metric_value=55,
                scaling_activity_ref="evidence://phase36/scale-out-activity.json",
                scaling_activity_sha256=SHA_E,
                scale_out_observed=True,
            ),
            "scale_in_event": _family(
                "scale_in_event",
                deployment_name="edc-translation-worker",
                replicas_before=5,
                replicas_after=1,
                cooldown_period_seconds=300,
                lag_after_drain=0,
                event_reason="KEDAScaleTargetDeactivated",
                event_ref="evidence://phase36/scale-in-event.json",
                event_sha256=SHA_D,
                scaling_activity_ref="evidence://phase36/scale-in-activity.json",
                scaling_activity_sha256=SHA_E,
                scale_in_observed=True,
            ),
            "worker_replica_observations": _family(
                "worker_replica_observations",
                deployment_name="edc-translation-worker",
                replica_observation_ref=(
                    "evidence://phase36/worker-replica-history.json"
                ),
                replica_observation_sha256=SHA_D,
                min_observed_replicas=1,
                max_observed_replicas=5,
                ready_replicas_after_scale_out=5,
                ready_replicas_after_scale_in=1,
                pods_ready=True,
                observations_match_events=True,
            ),
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "codex/bhs-lowest-45-49-36-41-17",
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "git_status_ref": "evidence://phase36/git-status.txt",
            "git_status_sha256": SHA_A,
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "evidence://phase36/aggregate-breakdown.json",
            "aggregate_breakdown_sha256": SHA_B,
            "bhs_ledger_ref": "evidence://phase36/bhs-ledger.jsonl",
            "bhs_ledger_sha256": SHA_C,
            "phase36_ledger_entry_ref": "evidence://phase36/ledger-entry.json",
            "phase36_ledger_entry_sha256": SHA_D,
            "refs_bind_current_commit": True,
        },
        "pr_check_refs": {
            "pr_ref": "gh://EDC_TRANSLATION/pull/phase36",
            "pr_head_sha": HEAD_SHA,
            "required_checks_ref": "evidence://phase36/required-checks.json",
            "required_checks_sha256": SHA_E,
            "hosted_checks_ref": "evidence://phase36/hosted-checks.json",
            "hosted_checks_sha256": SHA_F,
            "focused_test_result_ref": "evidence://phase36/focused-pytest.txt",
            "focused_test_result_sha256": SHA_A,
        },
        "independent_review_artifacts": {
            "reviewer_id": "phase36-independent-keda-reviewer",
            "evidence_author_id": "phase36-runtime-metrics-author",
            "reviewer_identity_ref": "review://phase36/reviewer-identity.json",
            "reviewer_identity_sha256": SHA_B,
            "runtime_metrics_acceptance_review_ref": (
                "review://phase36/runtime-metrics-review.json"
            ),
            "runtime_metrics_acceptance_review_sha256": SHA_C,
            "review_notes_ref": "review://phase36/review-notes.md",
            "review_notes_sha256": SHA_D,
            "reviewed_at": "2026-05-24T12:05:00Z",
            "review_status": "shape_only_reviewed",
            "independent_reviewer": True,
            "reviewer_not_author": True,
            "accepted_for_shape_only": True,
        },
        "acceptance_rules": {
            "requires_applied_scaledobject_refs": True,
            "requires_keda_operator_status": True,
            "requires_metrics_api_scaler_metric_refs": True,
            "requires_kafka_lag_threshold_drain_refs": True,
            "requires_scale_out_event": True,
            "requires_scale_in_event": True,
            "requires_worker_replica_observations": True,
            "requires_command_transcripts_and_digests": True,
            "requires_current_commit_binding": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_review_acceptance": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase36_claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "synthetic_packet_is_evidence": False,
            "requires_real_keda_runtime_metrics_acceptance": True,
        },
        "remaining_blockers": [
            "shape-only validation does not verify referenced KEDA artifacts",
            "real reviewed KEDA runtime metrics acceptance remains required",
        ],
    }


def _family(family: str, **extra: object) -> dict:
    item = {
        "family": family,
        "status": "shape_only_reviewed",
        "source_environment": "approved_staging_cluster",
        "proof_ref": f"evidence://phase36/{family}/proof.json",
        "proof_sha256": SHA_A,
        "review_ref": f"review://phase36/{family}/review.json",
        "review_sha256": SHA_B,
        "command_transcript_ref": f"evidence://phase36/{family}/command.txt",
        "command_transcript_sha256": SHA_C,
        "observed_at": "2026-05-24T12:00:00Z",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    item.update(deepcopy(extra))
    return item
