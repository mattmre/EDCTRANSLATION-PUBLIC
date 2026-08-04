from __future__ import annotations

import json
from pathlib import Path

from edc_translation.rollout_current_head_cluster_drill_closure_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_CLOSURE_CONTROLS,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template,
    phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_blockers,
    phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_contract,
    phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_summary,
    phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template,
    validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet,
    validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "rollout-current-head-cluster-drill-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase40"
CAPTURED_AT = "2026-05-24T17:00:00Z"
FRESHNESS_CHECKED_AT = "2026-05-24T17:30:00Z"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64
IMAGE_DIGEST = "sha256:" + "1" * 64


def test_phase40_current_head_closure_contract_is_fail_closed() -> None:
    contract = (
        phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-40"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_base_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == list(REQUIRED_COMMAND_NAMES)
    assert contract["required_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert contract["requires_external_cluster_identity"] is True
    assert contract["requires_rollout_status"] is True
    assert contract["requires_in_cluster_smoke"] is True
    assert contract["requires_rollback_proof"] is True
    assert contract["requires_backup_recovery_point"] is True
    assert contract["requires_restore_drill"] is True
    assert contract["requires_command_transcripts_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_reviewer_approval"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["runs_kubectl"] is False
    assert contract["runs_helm"] is False
    assert contract["contacts_cluster"] is False
    assert contract["updates_aggregate_or_ledger"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_blockers()
    )


def test_phase40_current_head_closure_template_is_non_evidence() -> None:
    file_result = (
        load_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template(
            phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["current_head_cluster_drill_closure_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_runs_kubectl"] is False
        assert result["helper_runs_helm"] is False
        assert result["helper_updates_aggregate_or_ledger"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase40_current_head_closure_accepts_complete_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = (
        phase40_rollout_current_head_cluster_drill_closure_acceptance_packet_summary(
            packet,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["rollout_backup_restore_packet_shape_valid"] is True
    assert result["current_head_cluster_drill_closure_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["current_head_closure_refs_complete"] is True
    assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["cluster_context"] == "edc-preprod-east-1"
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase40/aggregate/bhs-aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase40/aggregate/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/40"
    assert result["closure_decision_ref"] == (
        "evidence://phase40/current-head/closure-decision.json"
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == (
        "current_head_cluster_drill_closure_refs_supplied_for_external_review"
    )
    assert summary["claimable_bhs_100"] is False


def test_phase40_current_head_closure_rejects_missing_cluster_drill_families() -> None:
    packet = _valid_packet()
    del packet["sections"]["cluster_identity"]
    packet["sections"]["rollout_evidence"]["rollout_reviewed"] = False
    packet["sections"]["in_cluster_smoke"]["ran_inside_cluster"] = False
    packet["sections"]["rollback_proof"]["rollback_verified"] = False
    packet["sections"]["backup_recovery_point"]["backup_completed"] = False
    packet["sections"]["restore_drill"]["restore_completed"] = False
    packet["sections"]["command_transcripts_digests"]["commands"].pop()
    packet["sections"]["aggregate_ledger_refs"]["aggregate_reviewed"] = False
    packet["sections"]["pr_check_refs"]["checks_passed"] = False
    packet["sections"]["reviewer_approval"]["independent_reviewer"] = False
    packet["closure_decision"]["external_cluster_identity_reviewed"] = False
    packet["closure_decision"]["restore_drill_reviewed"] = False
    packet["closure_decision"]["blockers_targeted"].remove("restore_drill")

    result = _validate(packet)

    assert result["current_head_cluster_drill_closure_packet_shape_valid"] is False
    assert "sections.cluster_identity" in result["missing"]
    assert "sections.rollout_evidence.rollout_reviewed must be true" in (
        result["rejected"]
    )
    assert "sections.in_cluster_smoke.ran_inside_cluster must be true" in (
        result["rejected"]
    )
    assert "sections.rollback_proof.rollback_verified must be true" in (
        result["rejected"]
    )
    assert "sections.backup_recovery_point.backup_completed must be true" in (
        result["rejected"]
    )
    assert "sections.restore_drill.restore_completed must be true" in (
        result["rejected"]
    )
    assert any("command_transcripts_digests.commands" in item for item in result["missing"])
    assert "sections.aggregate_ledger_refs.aggregate_reviewed must be true" in (
        result["rejected"]
    )
    assert "sections.pr_check_refs.checks_passed must be true" in result["rejected"]
    assert "sections.reviewer_approval.independent_reviewer must be true" in (
        result["rejected"]
    )
    assert "closure_decision.external_cluster_identity_reviewed must be true" in (
        result["rejected"]
    )
    assert "closure_decision.blockers_targeted.restore_drill" in result["missing"]


def test_phase40_current_head_closure_rejects_stale_placeholders_and_overclaims() -> None:
    packet = _valid_packet()
    packet["captured_at"] = "2026-05-20T17:00:00Z"
    packet["sections"]["restore_drill"]["restore_artifact_ref"] = (
        "docs/evidence-templates/rollout-current-head-cluster-drill-closure-"
        "acceptance-packet.template.json"
    )
    packet["closure_decision"]["decision_ref"] = "<path-to-decision>"
    packet["closure_decision"]["status"] = "complete"
    packet["closure_decision"]["closure_claim"] = "claimable_100"
    packet["closure_decision"]["claimable_100"] = True
    packet["closure_decision"]["official_bhs_score"] = 100
    packet["closure_decision"]["decision_summary"] = "BHS 100 claimable"
    packet["claimability_guardrails"]["claimable_100"] = True

    result = _validate(packet)

    assert result["current_head_cluster_drill_closure_packet_shape_valid"] is False
    assert any("captured_at is stale" in item for item in result["rejected"])
    assert any("restore_artifact_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("decision_ref must be a real reviewed artifact ref" in item for item in result["rejected"])
    assert any("decision_ref must not contain placeholders" in item for item in result["rejected"])
    assert "closure_decision.status must not use claiming language" in (
        result["rejected"]
    )
    assert "closure_decision.closure_claim must be not_claimable" in (
        result["rejected"]
    )
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert "closure_decision.official_bhs_score must be 0" in result["rejected"]
    assert any("decision_summary must not claim BHS 100" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase40_current_head_closure_rejects_stale_head_range_and_self_review() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["current_commit_sha"] = stale_sha
    packet["current_commit_range"] = stale_range
    packet["sections"]["current_commit_range"]["current_head_sha"] = stale_sha
    packet["sections"]["current_commit_range"]["current_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_sha
    packet["sections"]["reviewer_approval"]["reviewed_commit_sha"] = stale_sha
    packet["sections"]["reviewer_approval"]["reviewed_commit_range"] = stale_range
    packet["closure_decision"]["current_head_sha"] = stale_sha
    packet["closure_decision"]["current_commit_range"] = stale_range
    packet["closure_decision"]["reviewer_id"] = IMPLEMENTER_ID

    result = _validate(packet)

    assert result["current_head_cluster_drill_closure_packet_shape_valid"] is False
    assert "current_commit_sha does not match current revision" in result["rejected"]
    assert (
        "sections.current_commit_range.current_head_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "sections.pr_check_refs.pr_head_sha does not match current revision"
        in result["rejected"]
    )
    assert "closure_decision.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "closure_decision.current_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "closure_decision.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )


def test_phase40_current_head_closure_rejects_template_as_packet() -> None:
    template = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = _validate(template)

    assert result["template_shape_valid"] is False
    assert result["current_head_cluster_drill_closure_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert "closure template must not be packet evidence" in result["rejected"]


def _validate(packet: dict) -> dict:
    return validate_phase40_rollout_current_head_cluster_drill_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _valid_packet() -> dict:
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": "PHASE-40",
        "template_only": False,
        "evidence_status": PACKET_EVIDENCE_STATUS,
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "approved_external_staging",
        "current_commit_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "captured_at": CAPTURED_AT,
        "freshness_checked_at": FRESHNESS_CHECKED_AT,
        "sections": {
            "cluster_identity": _cluster_identity(),
            "rollout_evidence": _rollout_evidence(),
            "in_cluster_smoke": _in_cluster_smoke(),
            "rollback_proof": _rollback_proof(),
            "backup_recovery_point": _backup_recovery_point(),
            "restore_drill": _restore_drill(),
            "command_transcripts_digests": {
                "status": "reviewed_refs_supplied",
                "commands": [_command(name) for name in REQUIRED_COMMAND_NAMES],
            },
            "current_commit_range": _current_commit_range(),
            "aggregate_ledger_refs": _aggregate_ledger_refs(),
            "pr_check_refs": _pr_check_refs(),
            "reviewer_approval": _reviewer_approval(),
            "nonclaimable_boundaries": _nonclaimable_boundaries(),
        },
        "closure_decision": _closure_decision(),
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase40_claimable_100": False,
            "production_or_live_evidence_claimed": False,
            "local_shape_validation_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "template_is_not_evidence": True,
        },
        "remaining_blockers": [
            "real reviewed PHASE-40 closure evidence remains external",
            "local current-head closure shape cannot raise official BHS",
        ],
    }


def _cluster_identity() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "environment": "approved_external_staging",
        "kube_context": "edc-preprod-east-1",
        "kubeconfig_ref": "evidence://phase40/cluster/redacted-kubeconfig.json",
        "kubeconfig_sha256": SHA_A,
        "kubeconfig_content_sha256": SHA_B,
        "cluster_uid_ref": "evidence://phase40/cluster/cluster-uid.json",
        "cluster_uid_sha256": SHA_C,
        "cluster_server_ref": "evidence://phase40/cluster/server.json",
        "cluster_server_sha256": SHA_D,
        "approved_external_cluster": True,
        "cluster_identity_reviewed": True,
        "reviewed_by": "platform-reviewer-a",
        "reviewed_at": CAPTURED_AT,
    }


def _rollout_evidence() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "namespace": "edc-translation",
        "deployment_name": "edc-translation-api",
        "rollout_revision": "17",
        "rollout_status_ref": "evidence://phase40/rollout/status.json",
        "rollout_status_sha256": SHA_A,
        "manifest_ref": "evidence://phase40/rollout/rendered-manifest.yaml",
        "manifest_sha256": SHA_B,
        "image_digest": IMAGE_DIGEST,
        "observed_generation": 19,
        "desired_replicas": 3,
        "ready_replicas": 3,
        "rollout_reviewed": True,
    }


def _in_cluster_smoke() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "smoke_result_ref": "evidence://phase40/smoke/in-cluster-smoke.json",
        "smoke_result_sha256": SHA_C,
        "smoke_pod_ref": "evidence://phase40/smoke/pod.json",
        "smoke_pod_sha256": SHA_D,
        "service_endpoint_ref": "evidence://phase40/smoke/service-endpoint.json",
        "service_endpoint_sha256": SHA_E,
        "non_mock_dataset_ref": "evidence://phase40/smoke/non-mock-dataset.json",
        "non_mock_dataset_sha256": SHA_F,
        "ran_inside_cluster": True,
        "exit_code": 0,
        "smoke_reviewed": True,
    }


def _rollback_proof() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "rollback_plan_ref": "evidence://phase40/rollback/plan.md",
        "rollback_plan_sha256": SHA_A,
        "rollback_command_ref": "evidence://phase40/rollback/command.json",
        "rollback_command_sha256": SHA_B,
        "pre_rollback_revision": "17",
        "post_rollback_revision": "16",
        "rollback_status_ref": "evidence://phase40/rollback/status.json",
        "rollback_status_sha256": SHA_C,
        "rollback_verified": True,
        "rollback_reviewed": True,
    }


def _backup_recovery_point() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "backup_ref": "evidence://phase40/backup/cnpg-backup.json",
        "backup_sha256": SHA_D,
        "backup_tool": "cnpg-barman",
        "recovery_point_id": "phase40-rpo-20260524-001",
        "recovery_point_time": CAPTURED_AT,
        "storage_backend_ref": "evidence://phase40/backup/object-store.json",
        "storage_backend_sha256": SHA_E,
        "backup_completed": True,
        "backup_verified": True,
        "backup_reviewed": True,
    }


def _restore_drill() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "restore_artifact_ref": "evidence://phase40/restore/restore-drill.json",
        "restore_artifact_sha256": SHA_F,
        "restore_target_cluster_ref": "evidence://phase40/restore/target-cluster.json",
        "restore_target_cluster_sha256": SHA_A,
        "restored_revision": "16",
        "restore_command_ref": "evidence://phase40/restore/command.json",
        "restore_command_sha256": SHA_B,
        "restore_completed": True,
        "smoke_after_restore_ref": "evidence://phase40/restore/smoke.json",
        "smoke_after_restore_sha256": SHA_C,
        "smoke_after_restore_passed": True,
        "restore_reviewed": True,
    }


def _command(name: str) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase40/commands/{name}.command.json",
        "command_sha256": SHA_D,
        "transcript_ref": f"evidence://phase40/commands/{name}.transcript.txt",
        "transcript_sha256": SHA_E,
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
    }


def _current_commit_range() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase40/git/status.txt",
        "git_status_sha256": SHA_F,
        "range_includes_current_commit": True,
        "range_review_ref": "evidence://phase40/git/range-review.json",
        "reviewed_at": CAPTURED_AT,
    }


def _aggregate_ledger_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "aggregate_breakdown_ref": (
            "evidence://phase40/aggregate/bhs-aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_A,
        "bhs_ledger_ref": "evidence://phase40/aggregate/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_B,
        "ledger_entry_ref": "evidence://phase40/aggregate/ledger-entry.json",
        "phase_scorecard_ref": "evidence://phase40/aggregate/phase-scorecard.md",
        "aggregate_reviewed": True,
        "ledger_reviewed": True,
        "reviewed_at": CAPTURED_AT,
    }


def _pr_check_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/40",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "evidence://phase40/pr/checks.json",
        "required_checks_sha256": SHA_C,
        "check_suite_conclusion": "success",
        "checks_passed": True,
        "reviewed_at": CAPTURED_AT,
    }


def _reviewer_approval() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "reviewer_id": "platform-reviewer-a",
        "independent_reviewer": True,
        "reviewer_not_author": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "approval_ref": "evidence://phase40/review/reviewer-approval.json",
        "approval_sha256": SHA_D,
        "score_artifact_ref": "evidence://phase40/review/nonclaiming-score.json",
        "score_artifact_sha256": SHA_E,
        "blockers_acknowledged": True,
        "reviewed_at": CAPTURED_AT,
    }


def _nonclaimable_boundaries() -> dict:
    return {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "shape_only_validation": True,
        "template_is_not_evidence": True,
        "statement": (
            "Local PHASE-40 current-head cluster drill closure shape cannot "
            "claim production/live evidence, official BHS movement, or BHS 100."
        ),
    }


def _closure_decision() -> dict:
    return {
        "status": "not-claimable-reviewed",
        "closure_claim": "not_claimable",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "rollout_backup_restore_packet_ref": (
            "evidence://phase40/current-head/rollout-backup-restore-packet.json"
        ),
        "rollout_backup_restore_packet_sha256": SHA_F,
        "blockers_targeted": list(REQUIRED_CLOSURE_CONTROLS),
        "unresolved_blockers": [],
        "accepted_unresolved_blockers": [],
        "reviewer_id": "platform-reviewer-a",
        "independent_reviewer": True,
        "reviewer_not_author": True,
        "approval_ref": "evidence://phase40/current-head/closure-approval.json",
        "approval_sha256": SHA_A,
        "decision_ref": "evidence://phase40/current-head/closure-decision.json",
        "decision_sha256": SHA_B,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "external_cluster_identity_reviewed": True,
        "rollout_status_reviewed": True,
        "in_cluster_smoke_reviewed": True,
        "rollback_proof_reviewed": True,
        "backup_recovery_point_reviewed": True,
        "restore_drill_reviewed": True,
        "command_transcripts_reviewed": True,
        "aggregate_ledger_refs_reviewed": True,
        "pr_check_refs_reviewed": True,
        "current_head_bound": True,
        "stale_data_rejected": True,
        "placeholder_refs_rejected": True,
        "overclaim_rejected": True,
        "decided_at": FRESHNESS_CHECKED_AT,
    }
