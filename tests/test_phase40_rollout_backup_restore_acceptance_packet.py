from __future__ import annotations

import json
from pathlib import Path

from edc_translation.rollout_backup_restore_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase40_rollout_backup_restore_acceptance_packet_template,
    phase40_rollout_backup_restore_acceptance_packet_blockers,
    phase40_rollout_backup_restore_acceptance_packet_contract,
    phase40_rollout_backup_restore_acceptance_packet_summary,
    phase40_rollout_backup_restore_acceptance_packet_template,
    validate_phase40_rollout_backup_restore_acceptance_packet,
    validate_phase40_rollout_backup_restore_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "rollout-backup-restore-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase40"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64
IMAGE_DIGEST = "sha256:" + "1" * 64


def test_phase40_contract_is_fail_closed() -> None:
    contract = phase40_rollout_backup_restore_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-40"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == list(REQUIRED_COMMAND_NAMES)
    assert contract["shells_out"] is False
    assert contract["reads_kubeconfig"] is False
    assert contract["contacts_cluster"] is False
    assert contract["restores_data"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_local_or_dev_cluster_contexts"] is True
    assert contract["rejects_secret_bearing_kubeconfig_content"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase40_rollout_backup_restore_acceptance_packet_blockers()
    )


def test_phase40_template_file_and_helper_are_non_evidence() -> None:
    file_result = load_phase40_rollout_backup_restore_acceptance_packet_template(
        TEMPLATE
    )
    helper_result = validate_phase40_rollout_backup_restore_acceptance_packet_template(
        phase40_rollout_backup_restore_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["local_shape_validation_can_raise_official_bhs"] is False
        assert result["helper_shells_out"] is False
        assert result["helper_reads_kubeconfig"] is False
        assert result["helper_contacts_cluster"] is False
        assert result["helper_authenticates_reviewers"] is False
        assert result["missing"] == ()
        assert result["rejected"] == ()


def test_phase40_accepts_valid_local_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase40_rollout_backup_restore_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["cluster_context"] == "edc-preprod-east-1"
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase40/aggregate/bhs-aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase40/aggregate/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/40"
    assert result["reviewer_approval_ref"] == (
        "evidence://phase40/review/reviewer-approval.json"
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == ()
    assert result["rejected"] == ()
    assert summary["status"] == "rollout_backup_restore_refs_shape_supplied"
    assert summary["production_or_live_evidence_claimed"] is False


def test_phase40_rejects_template_file_and_template_refs_as_evidence() -> None:
    template_result = _validate(json.loads(TEMPLATE.read_text(encoding="utf-8")))
    packet = _valid_packet()
    packet["sections"]["restore_drill"]["restore_artifact_ref"] = (
        "docs/evidence-templates/rollout-backup-restore-acceptance-packet.template.json"
    )

    result = _validate(packet)

    assert template_result["template_shape_valid"] is True
    assert template_result["packet_shape_valid"] is False
    assert result["packet_shape_valid"] is False
    assert any(
        "restore_artifact_ref must not reference template evidence" in item
        for item in result["rejected"]
    )


def test_phase40_rejects_local_cluster_context_and_raw_kubeconfig() -> None:
    packet = _valid_packet()
    cluster = packet["sections"]["cluster_identity"]
    cluster["environment"] = "dev-kind"
    cluster["kube_context"] = "kind-local"
    cluster["kubeconfig_ref"] = "local://kind/kubeconfig"
    cluster["kubeconfig_content"] = (
        "apiVersion: v1\nclusters: []\nusers:\n- token: not-real"
    )
    cluster["approved_external_cluster"] = False
    cluster["cluster_identity_reviewed"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.cluster_identity.environment must not be local/dev" in (
        result["rejected"]
    )
    assert "sections.cluster_identity.kube_context must be external" in (
        result["rejected"]
    )
    assert "sections.cluster_identity.approved_external_cluster must be true" in (
        result["rejected"]
    )
    assert "sections.cluster_identity.cluster_identity_reviewed must be true" in (
        result["rejected"]
    )
    assert any("kubeconfig_ref must not reference local" in item for item in result["rejected"])
    assert any(
        "must not contain raw or secret kubeconfig material" in item
        for item in result["rejected"]
    )


def test_phase40_rejects_production_live_and_official_bhs_claims() -> None:
    packet = _valid_packet()
    packet["environment"] = "production"
    packet["evidence_status"] = "production_validated"
    packet["official_bhs_score"] = 100
    packet["claimable_100"] = True
    packet["production_or_live_evidence_claimed"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["phase40_claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_evidence_claimed"] = True
    packet["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = True
    packet["sections"]["nonclaimable_boundaries"]["official_bhs_score"] = 100
    packet["sections"]["nonclaimable_boundaries"]["claimable_100"] = True
    packet["sections"]["nonclaimable_boundaries"][
        "production_or_live_evidence_claimed"
    ] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "environment must not claim production or live evidence" in result["rejected"]
    assert "evidence_status must be local shape-only PHASE-40 status" in (
        result["rejected"]
    )
    assert "evidence_status must not claim production/live/BHS closure" in (
        result["rejected"]
    )
    assert "official_bhs_score must be null or 0" in result["rejected"]
    assert "claimable_100 must not be true" in result["rejected"]
    assert "production_or_live_evidence_claimed must not be true" in (
        result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.phase40_claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "sections.nonclaimable_boundaries.official_bhs_score must be 0"
        in result["rejected"]
    )


def test_phase40_rejects_stale_current_commit_and_review_bindings() -> None:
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

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "current_commit_sha does not match current revision" in result["rejected"]
    assert "current_commit_range does not match reviewed range" in result["rejected"]
    assert (
        "sections.current_commit_range.current_head_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "sections.pr_check_refs.pr_head_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "sections.reviewer_approval.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )


def test_phase40_rejects_incomplete_unredacted_command_transcripts() -> None:
    packet = _valid_packet()
    commands = packet["sections"]["command_transcripts_digests"]["commands"]
    commands[0]["actual_exit_code"] = 1
    commands[0]["redacted"] = False
    commands[0]["digest_algorithm"] = "md5"
    commands.pop()

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "sections.command_transcripts_digests.commands.reviewer_approval"
        in result["missing"]
    )
    assert (
        "sections.command_transcripts_digests.commands[0].actual_exit_code must be 0"
        in result["rejected"]
    )
    assert (
        "sections.command_transcripts_digests.commands[0].redacted must be true"
        in result["rejected"]
    )
    assert (
        "sections.command_transcripts_digests.commands[0].digest_algorithm must be sha256"
        in result["rejected"]
    )


def test_phase40_rejects_incomplete_rollout_backup_restore_evidence() -> None:
    packet = _valid_packet()
    packet["sections"]["rollout_evidence"]["ready_replicas"] = 1
    packet["sections"]["rollback_proof"]["post_rollback_revision"] = (
        packet["sections"]["rollback_proof"]["pre_rollback_revision"]
    )
    packet["sections"]["rollback_proof"]["rollback_verified"] = False
    packet["sections"]["backup_recovery_point"]["backup_completed"] = False
    packet["sections"]["restore_drill"]["restore_completed"] = False
    packet["sections"]["restore_drill"]["smoke_after_restore_passed"] = False
    packet["sections"]["reviewer_approval"]["reviewer_id"] = IMPLEMENTER_ID

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "sections.rollout_evidence.ready_replicas must match desired" in (
        result["rejected"]
    )
    assert "sections.rollback_proof rollback revisions must differ" in (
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
    assert "sections.restore_drill.smoke_after_restore_passed must be true" in (
        result["rejected"]
    )
    assert "sections.reviewer_approval.reviewer_id must not be author" in (
        result["rejected"]
    )


def _validate(packet: dict) -> dict:
    return validate_phase40_rollout_backup_restore_acceptance_packet(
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
        "evidence_status": "local_rollout_backup_restore_acceptance_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "approved_external_staging",
        "current_commit_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T00:00:00Z",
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
            "real external kubeconfig and cluster identity artifacts must be reviewed",
            "strict BHS run must close production/live gates before BHS 100",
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
        "reviewed_at": "2026-05-24T00:00:00Z",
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
        "recovery_point_time": "2026-05-24T00:00:00Z",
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
        "reviewed_at": "2026-05-24T00:00:00Z",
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
        "reviewed_at": "2026-05-24T00:00:00Z",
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
        "reviewed_at": "2026-05-24T00:00:00Z",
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
        "reviewed_at": "2026-05-24T00:00:00Z",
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
            "Local PHASE-40 packet shape cannot claim production/live evidence, "
            "official BHS movement, or BHS 100."
        ),
    }
