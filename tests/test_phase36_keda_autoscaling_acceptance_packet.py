from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.keda_autoscaling_acceptance_packet import (
    AUTOSCALING_EVIDENCE_FAMILIES,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    keda_autoscaling_acceptance_packet_template,
    load_keda_autoscaling_acceptance_packet,
    phase36_keda_autoscaling_acceptance_packet_blockers,
    phase36_keda_autoscaling_acceptance_packet_contract,
    validate_keda_autoscaling_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "keda-autoscaling-acceptance-packet.template.json"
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
    contract = phase36_keda_autoscaling_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-36"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["keda_autoscaling_acceptance_verified"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["rejects_score_100_overclaims"] is True
    assert contract["rejects_local_mock_dev_proof"] is True
    assert contract["rejects_missing_event_families"] is True
    assert contract["rejects_invalid_replica_and_lag_values"] is True
    assert contract["required_autoscaling_evidence_families"] == list(
        AUTOSCALING_EVIDENCE_FAMILIES
    )
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase36_keda_autoscaling_acceptance_packet_blockers()
    )


def test_template_file_and_helper_are_valid_non_evidence_shapes() -> None:
    file_result = validate_keda_autoscaling_acceptance_packet(_template_payload())
    helper_result = validate_keda_autoscaling_acceptance_packet(
        keda_autoscaling_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["supplied_keda_autoscaling_acceptance_shape_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing_event_families"] == []
        assert result["missing"] == []
        assert result["rejected"] == []


def test_synthetic_complete_packet_shape_stays_score_zero() -> None:
    result = _validate(_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_keda_autoscaling_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing_event_families"] == []
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["keda_autoscaling_acceptance_verified"] is False


def test_rejects_stale_or_mismatched_commit_binding() -> None:
    result = validate_keda_autoscaling_acceptance_packet(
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
        "autoscaling_evidence_families.applied_scaledobject.reviewed_commit_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "pr_check_refs.pr_head_sha does not match current revision"
        in result["rejected"]
    )


def test_rejects_placeholder_local_mock_and_dev_proof() -> None:
    payload = _packet()
    payload["autoscaling_evidence_families"]["applied_scaledobject"][
        "proof_ref"
    ] = "http://localhost:8080/dev-cluster/scaledobject.json"
    payload["autoscaling_evidence_families"]["lag_metric_threshold_drain"][
        "metric_source"
    ] = "http://127.0.0.1:9090/metrics"
    payload["autoscaling_evidence_families"]["scale_out_event"][
        "command_transcript_ref"
    ] = "<reviewed-command-transcript>"
    payload["autoscaling_evidence_families"]["keda_operator_status"][
        "source_environment"
    ] = "dev-cluster"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "autoscaling_evidence_families.applied_scaledobject.proof_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.lag_metric_threshold_drain.metric_source must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.scale_out_event.command_transcript_ref must not contain template placeholders"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.keda_operator_status.source_environment must be approved_staging_cluster or production_cluster"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.keda_operator_status.source_environment must not reference local/mock/dev proof"
        in result["rejected"]
    )


def test_rejects_missing_scale_event_families() -> None:
    payload = _packet()
    del payload["autoscaling_evidence_families"]["scale_out_event"]
    del payload["autoscaling_evidence_families"]["scale_in_event"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert result["missing_event_families"] == [
        "scale_out_event",
        "scale_in_event",
    ]
    assert "autoscaling_evidence_families.scale_out_event" in result["missing"]
    assert "autoscaling_evidence_families.scale_in_event" in result["missing"]


def test_rejects_invalid_replica_lag_and_operator_values() -> None:
    payload = _packet()
    families = payload["autoscaling_evidence_families"]
    families["applied_scaledobject"]["ready_condition"] = False
    families["applied_scaledobject"]["min_replica_count"] = 5
    families["applied_scaledobject"]["max_replica_count"] = 5
    families["applied_scaledobject"]["trigger_types"] = ["postgresql"]
    families["lag_metric_threshold_drain"]["lag_threshold"] = 20
    families["lag_metric_threshold_drain"]["lag_during_backlog"] = 20
    families["lag_metric_threshold_drain"]["lag_after_drain"] = 20
    families["lag_metric_threshold_drain"]["threshold_crossed"] = False
    families["scale_out_event"]["replicas_before"] = 4
    families["scale_out_event"]["replicas_after"] = 4
    families["scale_out_event"]["scale_out_observed"] = False
    families["scale_in_event"]["replicas_before"] = 2
    families["scale_in_event"]["replicas_after"] = 2
    families["scale_in_event"]["scale_in_observed"] = False
    families["keda_operator_status"]["operator_ready"] = False
    families["keda_operator_status"]["metrics_api_ready"] = False
    families["keda_operator_status"]["observed_scaled_objects_count"] = 0

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "autoscaling_evidence_families.applied_scaledobject.ready_condition must be true"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.applied_scaledobject.max_replica_count must be greater than min_replica_count"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.applied_scaledobject.trigger_types must include kafka"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.lag_metric_threshold_drain.lag_during_backlog must exceed lag_threshold"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.lag_metric_threshold_drain.lag_after_drain must be below lag_threshold"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.lag_metric_threshold_drain.threshold_crossed must be true"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.scale_out_event.replicas_after must be greater than replicas_before"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.scale_in_event.replicas_after must be less than replicas_before"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.keda_operator_status.operator_ready must be true"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.keda_operator_status.observed_scaled_objects_count must be an integer >= 1"
        in result["rejected"]
    )


def test_rejects_score_100_and_claimable_overclaims() -> None:
    payload = _packet()
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase36_claimable_100"] = True
    payload["claimability_guardrails"]["synthetic_packet_is_evidence"] = True
    payload["autoscaling_evidence_families"]["scale_out_event"]["status"] = "accepted"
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
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.phase36_claimable_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.synthetic_packet_is_evidence must be false"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.scale_out_event.status must not claim acceptance"
        in result["rejected"]
    )
    assert (
        "autoscaling_evidence_families.scale_out_event.status must not claim accepted"
        in result["rejected"]
    )
    assert "evidence_status must not claim score100" in result["rejected"]
    assert "score100 must not claim BHS 100" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_template_file_from_path_validates_as_non_evidence_shape(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "keda-autoscaling-acceptance-template.json"
    packet_path.write_text(
        json.dumps(keda_autoscaling_acceptance_packet_template()),
        encoding="utf-8",
    )

    result = load_keda_autoscaling_acceptance_packet(packet_path)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_packet_file_passes_commit_bindings_through(tmp_path: Path) -> None:
    packet_path = tmp_path / "keda-autoscaling-acceptance-packet.json"
    packet_path.write_text(json.dumps(_packet()), encoding="utf-8")

    result = load_keda_autoscaling_acceptance_packet(
        str(packet_path),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_keda_autoscaling_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_packet_file_surfaces_mismatched_commit_binding(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "keda-autoscaling-acceptance-packet.json"
    packet_path.write_text(json.dumps(_packet()), encoding="utf-8")

    result = load_keda_autoscaling_acceptance_packet(
        packet_path,
        current_commit_sha="a" * 40,
        current_commit_range=f"{'b' * 40}..{'a' * 40}",
    )

    assert result["packet_shape_valid"] is False
    assert (
        "current_commit_binding.commit_sha does not match current revision"
        in result["rejected"]
    )


def test_load_template_file_is_rejected_when_supplied_packet_required(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "keda-autoscaling-acceptance-template.json"
    packet_path.write_text(
        json.dumps(keda_autoscaling_acceptance_packet_template()),
        encoding="utf-8",
    )

    result = load_keda_autoscaling_acceptance_packet(
        packet_path,
        require_supplied_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is False
    assert (
        "a supplied PHASE-36 KEDA acceptance packet is required"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(payload: dict) -> dict:
    return validate_keda_autoscaling_acceptance_packet(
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
        "evidence_status": "local_keda_autoscaling_acceptance_shape_only",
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
            "autoscaling_acceptance_scope": (
                "requires_real_keda_runtime_artifacts"
            ),
        },
        "autoscaling_evidence_families": {
            "applied_scaledobject": _family(
                "applied_scaledobject",
                cluster_context=(
                    "arn:aws:eks:us-east-1:123456789012:cluster/edc-prod"
                ),
                namespace="edc-translation-prod",
                scaled_object_name="edc-translation-worker-keda",
                scale_target_ref="deployment/edc-translation-worker",
                trigger_types=["kafka"],
                observed_generation=7,
                ready_condition=True,
                min_replica_count=1,
                max_replica_count=8,
                polling_interval_seconds=30,
                cooldown_period_seconds=300,
            ),
            "lag_metric_threshold_drain": _family(
                "lag_metric_threshold_drain",
                metric_source="prometheus://keda-metrics/translation-worker-lag",
                topic="translation-segments",
                consumer_group="edc-translation-workers",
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
                trigger_lag=55,
                scaling_activity_ref="evidence://phase36/scale-out-activity.json",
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
                scaling_activity_ref="evidence://phase36/scale-in-activity.json",
                scale_in_observed=True,
            ),
            "keda_operator_status": _family(
                "keda_operator_status",
                operator_namespace="keda",
                operator_version="2.17.1",
                operator_ready=True,
                metrics_api_ready=True,
                scaled_object_ready_condition=True,
                observed_scaled_objects_count=1,
            ),
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "codex/bhs-lowest-36-31-32-34-35",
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
            "reviewer_identity_ref": "review://phase36/reviewer-identity.json",
            "reviewer_identity_sha256": SHA_B,
            "autoscaling_acceptance_review_ref": (
                "review://phase36/autoscaling-review.json"
            ),
            "autoscaling_acceptance_review_sha256": SHA_C,
            "review_notes_ref": "review://phase36/review-notes.md",
            "review_notes_sha256": SHA_D,
            "reviewed_at": "2026-05-24T12:05:00Z",
            "review_status": "shape_only_reviewed",
            "independent_reviewer": True,
            "reviewer_not_author": True,
            "accepted_for_shape_only": True,
        },
        "acceptance_rules": {
            "requires_applied_scaledobject": True,
            "requires_lag_metric_threshold_drain_proof": True,
            "requires_scale_out_event": True,
            "requires_scale_in_event": True,
            "requires_keda_operator_status": True,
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
            "production_or_live_bhs_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "synthetic_packet_is_evidence": False,
            "requires_real_keda_autoscaling_acceptance": True,
        },
        "remaining_blockers": [
            "shape-only validation does not verify referenced KEDA artifacts",
            "real reviewed KEDA autoscaling acceptance remains required",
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
