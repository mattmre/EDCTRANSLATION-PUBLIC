from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.gitops_current_head_sync_health_closure_acceptance_packet import (
    APPROVED_ARGOCD_RUNTIME_KINDS,
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_APPLICATION_NAMES,
    REQUIRED_CLOSURE_CONTROLS,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template,
    phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers,
    phase33_gitops_current_head_sync_health_closure_acceptance_packet_contract,
    phase33_gitops_current_head_sync_health_closure_acceptance_packet_summary,
    phase33_gitops_current_head_sync_health_closure_acceptance_packet_template,
    validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet,
    validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "gitops-current-head-sync-health-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
ROLLBACK_SHA = "b" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase33"
FRESHNESS_CHECKED_AT = "2026-05-24T18:30:00Z"
APP_DESTINATIONS = {
    "edc-translation-platform": "argocd",
    "edc-translation-operators": "argocd",
    "edc-translation-staging": "edc-translation-staging",
    "edc-translation-prod": "edc-translation",
}


def test_phase33_current_head_closure_contract_is_fail_closed() -> None:
    contract = (
        phase33_gitops_current_head_sync_health_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-33"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_applications"] == list(REQUIRED_APPLICATION_NAMES)
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["required_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert contract["requires_argocd_runtime_refs"] is True
    assert contract["requires_application_status_refs"] is True
    assert contract["requires_sync_status_refs"] is True
    assert contract["requires_health_status_refs"] is True
    assert contract["requires_diff_history_rollback_refs"] is True
    assert contract["requires_approved_cluster_context"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_reviewer_acceptance"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_mock_or_non_runtime_evidence"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["runs_argocd_or_kubectl"] is False
    assert contract["updates_aggregate_or_ledger"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
    )


def test_phase33_current_head_closure_template_is_non_evidence() -> None:
    file_result = (
        load_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet_template(
            phase33_gitops_current_head_sync_health_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["current_head_sync_health_closure_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
        assert result["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
        assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["helper_runs_argocd_or_kubectl"] is False
        assert result["helper_updates_aggregate_or_ledger"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase33_current_head_closure_accepts_complete_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase33_gitops_current_head_sync_health_closure_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["runtime_sync_packet_shape_valid"] is True
    assert result["current_head_sync_health_closure_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["current_head_closure_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert result["freshness_checked_at"] == FRESHNESS_CHECKED_AT
    assert result["argocd_runtime_ref"] == (
        "evidence://phase33/current-head/argocd/server.json"
    )
    assert result["argocd_version_ref"] == (
        "evidence://phase33/current-head/argocd/argocd-version.txt"
    )
    assert result["application_status_ref"] == (
        "evidence://phase33/application-status/edc-translation-platform.json"
    )
    assert result["sync_status_ref"] == (
        "evidence://phase33/sync-status/edc-translation-platform.json"
    )
    assert result["health_status_ref"] == (
        "evidence://phase33/health-status/edc-translation-platform.json"
    )
    assert result["diff_ref"] == (
        "evidence://phase33/diff/edc-translation-platform.json"
    )
    assert result["history_ref"] == (
        "evidence://phase33/history/edc-translation-platform.json"
    )
    assert result["rollback_revision_ref"] == (
        "evidence://phase33/rollback/edc-translation-platform-revision.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase33/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase33/bhs-ledger.jsonl"
    assert result["reviewer_acceptance_ref"] == (
        "evidence://phase33/current-head/reviewer-acceptance.json"
    )
    assert result["closure_decision_ref"] == (
        "evidence://phase33/current-head/closure-decision.json"
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == (
        "current_head_sync_health_closure_refs_supplied_for_external_review"
    )
    assert summary["claimable_bhs_100"] is False


def test_phase33_current_head_closure_rejects_missing_required_refs() -> None:
    packet = _valid_packet()
    del packet["application_status_refs"]["items"][0]["application_status_ref"]
    del packet["sync_status_refs"]["items"][0]["sync_status_ref"]
    del packet["health_status_refs"]["items"][0]["health_status_ref"]
    del packet["diff_refs"]["items"][0]["diff_ref"]
    del packet["history_refs"]["items"][0]["history_ref"]
    del packet["rollback_revision_refs"]["items"][0]["rollback_revision_ref"]
    del packet["cluster_identity_refs"]["cluster_context_ref"]
    del packet["aggregate_ledger_refs"]["aggregate_breakdown_ref"]
    del packet["pr_check_refs"]["pr_ref"]
    del packet["reviewer_acceptance"]["acceptance_ref"]
    packet["closure_decision"]["blockers_targeted"].remove("sync_status")

    result = _validate(packet)

    assert result["current_head_sync_health_closure_packet_shape_valid"] is False
    assert "application_status_refs.items[0].application_status_ref" in (
        result["missing"]
    )
    assert "sync_status_refs.items[0].sync_status_ref" in result["missing"]
    assert "health_status_refs.items[0].health_status_ref" in result["missing"]
    assert "diff_refs.items[0].diff_ref" in result["missing"]
    assert "history_refs.items[0].history_ref" in result["missing"]
    assert "rollback_revision_refs.items[0].rollback_revision_ref" in (
        result["missing"]
    )
    assert "cluster_identity_refs.cluster_context_ref" in result["missing"]
    assert "aggregate_ledger_refs.aggregate_breakdown_ref" in result["missing"]
    assert "pr_check_refs.pr_ref" in result["missing"]
    assert "reviewer_acceptance.acceptance_ref" in result["missing"]
    assert "closure_decision.blockers_targeted.sync_status" in result["missing"]
    for family in (
        "application_status",
        "sync_status",
        "health_status",
        "diff",
        "history",
        "rollback_revision",
        "approved_cluster_context",
    ):
        assert f"evidence_family.{family}" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase33_current_head_closure_rejects_stale_placeholder_mock_and_overclaim() -> None:
    packet = _valid_packet()
    packet["argocd_runtime"]["runtime_kind"] = "local_mock_argocd"
    packet["argocd_runtime"]["command_ref"] = "local://kind-dev/argocd-command.json"
    packet["argocd_runtime"]["non_mock_runtime"] = False
    packet["argocd_runtime"]["mock_runtime"] = True
    packet["argocd_runtime"]["captured_at"] = "2026-05-20T18:00:00Z"
    packet["reviewer_acceptance"]["reviewed_at"] = "2026-05-24T18:45:00Z"
    packet["closure_decision"]["decision_ref"] = "<path-to-decision>"
    packet["closure_decision"]["status"] = "complete"
    packet["closure_decision"]["closure_claim"] = "claimable_100"
    packet["closure_decision"]["claimable_100"] = True
    packet["closure_decision"]["decision_summary"] = "BHS 100 claimable"
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True

    result = _validate(packet)

    assert result["current_head_sync_health_closure_packet_shape_valid"] is False
    assert (
        "argocd_runtime.runtime_kind must identify an approved ArgoCD runtime"
        in result["rejected"]
    )
    assert any("argocd_runtime.command_ref must not reference local" in item for item in result["rejected"])
    assert "argocd_runtime.non_mock_runtime must be true" in result["rejected"]
    assert "argocd_runtime.mock_runtime must be false" in result["rejected"]
    assert any("argocd_runtime.captured_at is stale" in item for item in result["rejected"])
    assert (
        "reviewer_acceptance.reviewed_at must not be later than freshness_checked_at"
        in result["rejected"]
    )
    assert any("closure_decision.decision_ref must reference a real" in item for item in result["rejected"])
    assert any("closure_decision.decision_ref must not contain placeholders" in item for item in result["rejected"])
    assert any("closure_decision.status" in item for item in result["rejected"])
    assert "closure_decision.closure_claim must be not_claimable" in result["rejected"]
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert any("decision_summary must not claim BHS 100" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase33_current_head_closure_rejects_stale_head_range_and_self_review() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["runtime_subject"]["current_head_sha"] = stale_sha
    packet["runtime_subject"]["reviewed_commit_range"] = stale_range
    packet["current_commit_range_refs"]["current_head_sha"] = stale_sha
    packet["current_commit_range_refs"]["current_commit_range"] = stale_range
    packet["argocd_runtime"]["current_head_sha"] = stale_sha
    packet["argocd_runtime"]["current_commit_range"] = stale_range
    packet["reviewer_acceptance"]["reviewer_id"] = IMPLEMENTER_ID
    packet["reviewer_acceptance"]["reviewed_commit_sha"] = stale_sha
    packet["reviewer_acceptance"]["reviewed_commit_range"] = stale_range
    packet["closure_decision"]["reviewer_id"] = IMPLEMENTER_ID
    packet["closure_decision"]["current_head_sha"] = stale_sha
    packet["closure_decision"]["current_commit_range"] = stale_range

    result = _validate(packet)

    assert result["current_head_sync_health_closure_packet_shape_valid"] is False
    assert "runtime_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "current_commit_range_refs.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "argocd_runtime.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "reviewer_acceptance.reviewed_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "closure_decision.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "reviewer_acceptance.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "closure_decision.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def _validate(packet: dict) -> dict:
    return validate_phase33_gitops_current_head_sync_health_closure_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        approved_cluster_context_refs=(
            DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS
        ),
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE.read_text(encoding="utf-8")))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = PACKET_EVIDENCE_STATUS
    payload["freshness_checked_at"] = FRESHNESS_CHECKED_AT
    payload.pop("template_notice")
    payload["runtime_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-33-35-39-40-44",
        "environment": "approved-staging",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T18:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["cluster_identity_refs"] = {
        "status": "cluster_refs_supplied",
        "environment": "approved-staging",
        "approved_context": True,
        "cluster_context_ref": (
            "evidence://phase33/approved-staging-cluster-context.json"
        ),
        "cluster_context_sha256": _digest("1"),
        "cluster_uid_ref": "evidence://phase33/cluster-uid.json",
        "cluster_uid_sha256": _digest("2"),
        "argocd_namespace_ref": "evidence://phase33/argocd-namespace.json",
        "argocd_namespace_sha256": _digest("3"),
        "target_cluster_ref": "evidence://phase33/approved-staging-cluster.json",
        "target_cluster_sha256": _digest("4"),
        "context_approval_ref": "evidence://phase33/context-approval.json",
        "context_approval_sha256": _digest("5"),
        "captured_at": "2026-05-24T18:01:00Z",
    }
    payload["git_source_revision_refs"] = {
        "status": "real_ref_supplied",
        "source_repo_url": "https://github.com/acme/edc-translation",
        "source_target_revision": "main",
        "observed_git_revision": HEAD_SHA,
        "git_source_revision_ref": "evidence://phase33/git-source-revision.json",
        "git_source_revision_sha256": _digest("6"),
        "application_source_ref": "evidence://phase33/application-source.json",
        "application_source_sha256": _digest("7"),
        "revision_review_ref": "evidence://phase33/git-source-revision-review.json",
        "revision_review_sha256": _digest("8"),
        "current_head_sha": HEAD_SHA,
        "captured_at": "2026-05-24T18:02:00Z",
    }
    payload["current_commit_range_refs"] = {
        "status": "real_ref_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase33/git-status.txt",
        "git_status_sha256": _digest("9"),
        "evidence_bundle_ref": "evidence://phase33/runtime-sync-bundle.json",
        "evidence_bundle_sha256": _digest("a"),
        "range_review_ref": "evidence://phase33/current-range-review.json",
        "captured_at": "2026-05-24T18:03:00Z",
    }
    payload["application_status_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _application_status_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["sync_status_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _sync_status_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["health_status_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _health_status_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["diff_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _diff_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["history_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _history_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["rollback_revision_refs"] = {
        "status": "runtime_refs_supplied",
        "items": [
            _rollback_item(app, index)
            for index, app in enumerate(REQUIRED_APPLICATION_NAMES, start=1)
        ],
    }
    payload["pr_check_refs"] = {
        "status": "real_ref_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/33",
        "hosted_ci_check_ref": "evidence://phase33/hosted-ci-checks.json",
        "hosted_ci_check_sha256": _digest("b"),
        "pr_body_validation_ref": "evidence://phase33/pr-body-validation.txt",
        "strict_bhk_gate_check_ref": "evidence://phase33/strict-bhk-gate.txt",
        "review_ref": "evidence://phase33/pr-check-review.json",
        "captured_at": "2026-05-24T18:10:00Z",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "evidence://phase33/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("c"),
        "bhs_ledger_ref": "evidence://phase33/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("d"),
        "ledger_integrity_ref": "evidence://phase33/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("e"),
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-33",
        "strict_bhs_run_ref": "evidence://phase33/strict-bhs-run.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "captured_at": "2026-05-24T18:11:00Z",
    }
    payload["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    payload["redaction_scan_refs"] = {
        "status": "redaction_refs_supplied",
        "redaction_scan_ref": "evidence://phase33/redaction-scan.json",
        "redaction_scan_sha256": _digest("f"),
        "scanned_refs": [
            "evidence://phase33/runtime-sync-packet.json",
            "evidence://phase33/runtime-sync-bundle.json",
        ],
        "scan_result": "clean",
        "no_secret_like_keys_found": True,
        "scanner_version": "redaction-scan-2026.05",
        "scanned_at": "2026-05-24T18:12:00Z",
    }
    payload["independent_reviewer_refs"] = {
        "status": "reviewer_refs_supplied",
        "reviewer_id": "phase33-runtime-reviewer-20260524",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase33/reviewer-identity.json",
        "reviewer_independence_ref": "evidence://phase33/reviewer-independence.json",
        "reviewer_separation_ref": "evidence://phase33/reviewer-separation.json",
        "review_artifact_ref": "evidence://phase33/independent-review.json",
        "review_artifact_sha256": _digest("1"),
        "review_transcript_ref": "evidence://phase33/independent-review.txt",
        "review_transcript_sha256": _digest("2"),
        "disproof_attempt_ref": "evidence://phase33/disproof-attempt.json",
        "reviewed_at": "2026-05-24T18:13:00Z",
    }
    payload["argocd_runtime"] = _argocd_runtime()
    payload["reviewer_acceptance"] = _reviewer_acceptance()
    payload["closure_decision"] = _closure_decision()
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_not_evidence": True,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
        "reject_stale_runtime_timestamps": True,
        "reject_local_mock_dev_refs": True,
        "reject_unapproved_cluster_context_refs": True,
        "require_independent_review": True,
        "current_head_closure_claimed": False,
        "fail_closed_on_stale_data": True,
        "fail_closed_on_placeholders": True,
        "fail_closed_on_mock_non_runtime_evidence": True,
        "fail_closed_on_overclaim": True,
        "no_scorecard_update": True,
        "no_aggregate_update": True,
        "no_ledger_update": True,
    }
    payload["remaining_blockers"] = (
        phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
    )
    return payload


def _argocd_runtime() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "runtime_kind": next(iter(APPROVED_ARGOCD_RUNTIME_KINDS)),
        "argocd_server_ref": "evidence://phase33/current-head/argocd/server.json",
        "argocd_server_sha256": _digest("1"),
        "argocd_version_ref": (
            "evidence://phase33/current-head/argocd/argocd-version.txt"
        ),
        "argocd_version_sha256": _digest("2"),
        "argocd_cli_version_ref": (
            "evidence://phase33/current-head/argocd/argocd-cli-version.txt"
        ),
        "argocd_cli_version_sha256": _digest("3"),
        "argocd_namespace_ref": (
            "evidence://phase33/current-head/argocd/namespace.json"
        ),
        "argocd_namespace_sha256": _digest("4"),
        "command_ref": "evidence://phase33/current-head/argocd/runtime-command.json",
        "command_sha256": _digest("5"),
        "transcript_ref": (
            "evidence://phase33/current-head/argocd/runtime-transcript.txt"
        ),
        "transcript_sha256": _digest("6"),
        "argocd_cli_on_path": True,
        "runtime_authenticated": True,
        "runtime_reviewed": True,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T18:20:00Z",
    }


def _reviewer_acceptance() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "reviewer_id": "phase33-independent-current-head-reviewer",
        "independent_reviewer": True,
        "no_self_review": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "acceptance_ref": "evidence://phase33/current-head/reviewer-acceptance.json",
        "acceptance_sha256": _digest("7"),
        "score_artifact_ref": "evidence://phase33/current-head/nonclaiming-score.json",
        "score_artifact_sha256": _digest("8"),
        "accepted_for_local_shape_only": True,
        "blockers_acknowledged": True,
        "reviewed_at": "2026-05-24T18:21:00Z",
    }


def _closure_decision() -> dict:
    return {
        "status": "external-review-ready-shape-only",
        "closure_claim": "not_claimable",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "runtime_sync_packet_ref": (
            "evidence://phase33/current-head/runtime-sync-packet.json"
        ),
        "runtime_sync_packet_sha256": _digest("9"),
        "blockers_targeted": list(REQUIRED_CLOSURE_CONTROLS),
        "unresolved_blockers": (
            phase33_gitops_current_head_sync_health_closure_acceptance_packet_blockers()
        ),
        "accepted_unresolved_blockers": [],
        "reviewer_id": "phase33-independent-current-head-reviewer",
        "independent_reviewer": True,
        "no_self_review": True,
        "approval_ref": "evidence://phase33/current-head/reviewer-approval.json",
        "approval_sha256": _digest("a"),
        "decision_ref": "evidence://phase33/current-head/closure-decision.json",
        "decision_sha256": _digest("b"),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "argocd_runtime_reviewed": True,
        "application_status_reviewed": True,
        "sync_status_reviewed": True,
        "health_status_reviewed": True,
        "diff_reviewed": True,
        "history_reviewed": True,
        "rollback_revision_reviewed": True,
        "approved_cluster_context_reviewed": True,
        "aggregate_ledger_refs_reviewed": True,
        "pr_check_refs_reviewed": True,
        "reviewer_acceptance_reviewed": True,
        "current_head_bound": True,
        "stale_data_rejected": True,
        "placeholder_refs_rejected": True,
        "mock_non_runtime_evidence_rejected": True,
        "overclaim_rejected": True,
        "decided_at": "2026-05-24T18:22:00Z",
    }


def _application_status_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "application_namespace": "argocd",
        "application_status_ref": (
            f"evidence://phase33/application-status/{application_name}.json"
        ),
        "application_status_sha256": _digest_for_index(index),
        "application_metadata_ref": (
            f"evidence://phase33/application-status/{application_name}-metadata.json"
        ),
        "application_metadata_sha256": _digest_for_index(index + 1),
        "observed_revision": HEAD_SHA,
        "destination_namespace": APP_DESTINATIONS[application_name],
        "captured_at": "2026-05-24T18:04:00Z",
    }


def _sync_status_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "sync_status_ref": (
            f"evidence://phase33/sync-status/{application_name}.json"
        ),
        "sync_status_sha256": _digest_for_index(index + 2),
        "sync_operation_ref": (
            f"evidence://phase33/sync-status/{application_name}-operation.json"
        ),
        "sync_operation_sha256": _digest_for_index(index + 3),
        "sync_result_ref": (
            f"evidence://phase33/sync-status/{application_name}-result.json"
        ),
        "sync_result_sha256": _digest_for_index(index + 4),
        "captured_at": "2026-05-24T18:05:00Z",
    }


def _health_status_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "health_status_ref": (
            f"evidence://phase33/health-status/{application_name}.json"
        ),
        "health_status_sha256": _digest_for_index(index + 5),
        "resource_health_tree_ref": (
            f"evidence://phase33/health-status/{application_name}-tree.json"
        ),
        "resource_health_tree_sha256": _digest_for_index(index + 6),
        "captured_at": "2026-05-24T18:06:00Z",
    }


def _diff_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "diff_ref": f"evidence://phase33/diff/{application_name}.json",
        "diff_sha256": _digest_for_index(index + 7),
        "diff_summary_ref": (
            f"evidence://phase33/diff/{application_name}-summary.json"
        ),
        "diff_summary_sha256": _digest_for_index(index + 8),
        "compared_revision": HEAD_SHA,
        "diff_command_ref": (
            f"evidence://phase33/diff/{application_name}-command.json"
        ),
        "diff_command_sha256": _digest_for_index(index + 9),
        "captured_at": "2026-05-24T18:07:00Z",
    }


def _history_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "history_ref": f"evidence://phase33/history/{application_name}.json",
        "history_sha256": _digest_for_index(index + 10),
        "history_id_ref": f"evidence://phase33/history/{application_name}-id.json",
        "history_id_sha256": _digest_for_index(index + 11),
        "operation_state_ref": (
            f"evidence://phase33/history/{application_name}-operation.json"
        ),
        "operation_state_sha256": _digest_for_index(index + 12),
        "deployed_revision": HEAD_SHA,
        "captured_at": "2026-05-24T18:08:00Z",
    }


def _rollback_item(application_name: str, index: int) -> dict:
    return {
        "application_name": application_name,
        "rollback_revision_ref": (
            f"evidence://phase33/rollback/{application_name}-revision.json"
        ),
        "rollback_revision_sha256": _digest_for_index(index + 13),
        "rollback_plan_ref": (
            f"evidence://phase33/rollback/{application_name}-plan.json"
        ),
        "rollback_plan_sha256": _digest_for_index(index + 14),
        "rollback_history_ref": (
            f"evidence://phase33/rollback/{application_name}-history.json"
        ),
        "rollback_history_sha256": _digest_for_index(index + 15),
        "rollback_target_revision": ROLLBACK_SHA,
        "rollback_procedure_ref": (
            f"evidence://phase33/rollback/{application_name}-procedure.json"
        ),
        "rollback_procedure_sha256": _digest_for_index(index + 16),
        "captured_at": "2026-05-24T18:09:00Z",
    }


def _command_item(name: str, index: int) -> dict:
    digit = f"{index % 16:x}"
    return {
        "name": name,
        "command_ref": f"evidence://phase33/commands/{name}.json",
        "command_sha256": _digest(digit),
        "transcript_ref": f"evidence://phase33/transcripts/{name}.txt",
        "transcript_sha256": _digest(digit),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T18:12:00Z",
    }


def _digest_for_index(index: int) -> str:
    return _digest(f"{index % 16:x}")


def _digest(char: str) -> str:
    return char[0].lower() * 64
