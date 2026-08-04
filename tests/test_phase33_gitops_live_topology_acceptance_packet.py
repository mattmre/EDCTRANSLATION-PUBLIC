from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.gitops_live_topology_acceptance_packet import (
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_APPLICATION_NAMES,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase33_gitops_live_topology_acceptance_packet_template,
    phase33_gitops_live_topology_acceptance_packet_blockers,
    phase33_gitops_live_topology_acceptance_packet_contract,
    phase33_gitops_live_topology_acceptance_packet_summary,
    phase33_gitops_live_topology_acceptance_packet_template,
    validate_phase33_gitops_live_topology_acceptance_packet,
    validate_phase33_gitops_live_topology_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "gitops-live-topology-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
ROLLBACK_SHA = "b" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase33"


def test_phase33_topology_contract_is_fail_closed() -> None:
    contract = phase33_gitops_live_topology_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_name"] == "Brutal Honesty Kit"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_applications"] == list(REQUIRED_APPLICATION_NAMES)
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["shells_out"] is False
    assert contract["runs_argocd_or_kubectl"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["authenticates_argocd"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_production_or_live_claims"] is True
    assert contract["rejects_official_bhs_claims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase33_gitops_live_topology_acceptance_packet_blockers()
    )


def test_phase33_topology_template_file_and_helper_are_non_evidence() -> None:
    file_result = load_phase33_gitops_live_topology_acceptance_packet_template(
        TEMPLATE
    )
    helper_result = validate_phase33_gitops_live_topology_acceptance_packet_template(
        phase33_gitops_live_topology_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["topology_acceptance_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_claims_production_or_live_evidence"] is False
        assert result["helper_authenticates_reviewers"] is False
        assert result["helper_authenticates_argocd"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase33_topology_accepts_valid_local_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase33_gitops_live_topology_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["topology_acceptance_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["cluster_context_ref"] == (
        "evidence://phase33/approved-staging-cluster-context.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase33/topology/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase33/topology/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/33"
    assert result["reviewer_acceptance_ref"] == (
        "evidence://phase33/topology/reviewer-acceptance.json"
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "topology_refs_supplied_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["production_or_live_evidence_claimed"] is False


def test_phase33_topology_rejects_template_as_packet_evidence() -> None:
    result = _validate(_template_payload())

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert (
        "GitOps live topology template must not be used as packet evidence"
        in result["rejected"]
    )
    assert "template_only must be false for supplied packets" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase33_topology_rejects_missing_required_application_families() -> None:
    packet = _valid_packet()
    del packet["sections"]["application_status"]["items"][0][
        "application_status_ref"
    ]
    del packet["sections"]["sync_health"]["items"][0]["sync_status_ref"]
    del packet["sections"]["diff_history_rollback"]["items"][0][
        "rollback_revision_ref"
    ]
    packet["sections"]["diff_history_rollback"]["items"].pop()

    result = _validate(packet)

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert (
        "sections.application_status.items[0].application_status_ref"
        in result["missing"]
    )
    assert "sections.sync_health.items[0].sync_status_ref" in result["missing"]
    assert (
        "sections.diff_history_rollback.items[0].rollback_revision_ref"
        in result["missing"]
    )
    assert (
        "sections.diff_history_rollback.application.edc-translation-prod"
        in result["missing"]
    )


def test_phase33_topology_rejects_production_live_and_official_bhs_claims() -> None:
    packet = _valid_packet()
    packet["environment"] = "production"
    packet["evidence_status"] = "production_validated"
    packet["official_bhs_score"] = 100
    packet["claimable_100"] = True
    packet["production_or_live_evidence_claimed"] = True
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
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

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert "environment must not claim production or live evidence" in (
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
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.local_shape_validation_can_raise_official_bhs "
        "must be false"
    ) in result["rejected"]
    assert (
        "sections.nonclaimable_boundaries.official_bhs_score must be 0"
        in result["rejected"]
    )


def test_phase33_topology_rejects_local_and_unapproved_cluster_context() -> None:
    packet = _valid_packet()
    cluster = packet["sections"]["approved_cluster_context"]
    cluster["environment"] = "dev"
    cluster["approved_context"] = False
    cluster["cluster_context_ref"] = "local://kind-dev/cluster-context.json"

    result = _validate(packet)

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert (
        "sections.approved_cluster_context.environment must not be local, dev, "
        "mock, or test"
    ) in result["rejected"]
    assert (
        "sections.approved_cluster_context.approved_context must be true"
        in result["rejected"]
    )
    assert (
        "sections.approved_cluster_context.cluster_context_ref must be approved"
        in result["rejected"]
    )
    assert any(
        "cluster_context_ref must not reference local" in item
        for item in result["rejected"]
    )


def test_phase33_topology_rejects_stale_head_and_range_bindings() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["current_commit_sha"] = stale_sha
    packet["current_commit_range"] = stale_range
    packet["sections"]["current_commit_range"]["current_head_sha"] = stale_sha
    packet["sections"]["current_commit_range"]["current_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_sha
    packet["sections"]["reviewer_acceptance"]["reviewed_commit_sha"] = stale_sha
    packet["sections"]["reviewer_acceptance"]["reviewed_commit_range"] = stale_range
    packet["sections"]["application_status"]["items"][0]["observed_revision"] = (
        stale_sha
    )

    result = _validate(packet)

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert "top-level.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "top-level.current_commit_range does not match current range" in (
        result["rejected"]
    )
    assert (
        "sections.current_commit_range.current_head_sha does not match current HEAD"
        in result["rejected"]
    )
    assert "sections.pr_check_refs.pr_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "sections.reviewer_acceptance.reviewed_commit_sha does not match "
        "current HEAD"
    ) in result["rejected"]
    assert any(
        "application_status.items[0].observed_revision does not match current HEAD"
        in item
        for item in result["rejected"]
    )


def test_phase33_topology_rejects_template_refs_bad_digests_and_secrets() -> None:
    packet = _valid_packet()
    packet["sections"]["application_status"]["items"][0][
        "application_status_ref"
    ] = "docs/evidence-templates/gitops-live-topology-acceptance-packet.template.json"
    packet["sections"]["diff_history_rollback"]["items"][0]["diff_sha256"] = "bad"
    packet["sections"]["reviewer_acceptance"]["authorization_header"] = "redacted"

    result = _validate(packet)

    assert result["topology_acceptance_packet_shape_valid"] is False
    assert any(
        "application_status_ref must be a real reviewed artifact ref" in item
        for item in result["rejected"]
    )
    assert (
        "sections.diff_history_rollback.items[0].diff_sha256 must be a "
        "64-character hex SHA-256"
    ) in result["rejected"]
    assert any(
        "authorization_header must not contain secret-like metadata" in item
        for item in result["rejected"]
    )


def _validate(packet: dict) -> dict:
    return validate_phase33_gitops_live_topology_acceptance_packet(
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
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_gitops_topology_acceptance_shape_only"
    packet.pop("template_notice")
    packet["environment"] = "approved-staging"
    packet["current_commit_sha"] = HEAD_SHA
    packet["current_commit_range"] = COMMIT_RANGE
    packet["captured_at"] = "2026-05-24T16:00:00Z"
    packet["sections"] = {
        "topology_inventory": _topology_inventory(),
        "application_status": {
            "status": "reviewed_refs_supplied",
            "items": [_application_status(app, index) for index, app in _apps()],
        },
        "sync_health": {
            "status": "reviewed_refs_supplied",
            "items": [_sync_health(app, index) for index, app in _apps()],
        },
        "diff_history_rollback": {
            "status": "reviewed_refs_supplied",
            "items": [_diff_history_rollback(app, index) for index, app in _apps()],
        },
        "approved_cluster_context": _approved_cluster_context(),
        "current_commit_range": _current_commit_range(),
        "aggregate_ledger_refs": _aggregate_ledger_refs(),
        "pr_check_refs": _pr_check_refs(),
        "reviewer_acceptance": _reviewer_acceptance(),
        "nonclaimable_boundaries": _nonclaimable_boundaries(),
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "local_shape_validation_only": True,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_not_evidence": True,
    }
    packet["remaining_blockers"] = (
        phase33_gitops_live_topology_acceptance_packet_blockers()
    )
    return packet


def _apps() -> list[tuple[str, int]]:
    return list(enumerate(REQUIRED_APPLICATION_NAMES, start=1))


def _topology_inventory() -> dict:
    return {
        "status": "local_shape_reviewed",
        "topology_ref": "evidence://phase33/topology/topology.json",
        "topology_sha256": _digest("1"),
        "argocd_applications_ref": "evidence://phase33/topology/applications.json",
        "argocd_applications_sha256": _digest("2"),
        "required_application_names": list(REQUIRED_APPLICATION_NAMES),
        "application_names_reviewed": list(REQUIRED_APPLICATION_NAMES),
        "topology_reviewed": True,
        "reviewed_at": "2026-05-24T16:01:00Z",
        "reviewed_by": "gitops-topology-reviewer-20260524",
    }


def _application_status(app: str, index: int) -> dict:
    return {
        "application_name": app,
        "application_namespace": "argocd",
        "destination_namespace": _destination_namespace(app),
        "application_status_ref": f"evidence://phase33/topology/app-{app}.json",
        "application_status_sha256": _digest(str(index)),
        "application_metadata_ref": f"evidence://phase33/topology/meta-{app}.json",
        "application_metadata_sha256": _digest(hex(index + 1)[2:]),
        "observed_revision": HEAD_SHA,
        "sync_status": "Synced",
        "health_status": "Healthy",
        "reviewed": True,
    }


def _sync_health(app: str, index: int) -> dict:
    return {
        "application_name": app,
        "sync_status": "Synced",
        "health_status": "Healthy",
        "sync_status_ref": f"evidence://phase33/topology/sync-{app}.json",
        "sync_status_sha256": _digest(hex(index + 2)[2:]),
        "health_status_ref": f"evidence://phase33/topology/health-{app}.json",
        "health_status_sha256": _digest(hex(index + 3)[2:]),
        "operation_state_ref": f"evidence://phase33/topology/operation-{app}.json",
        "operation_state_sha256": _digest(hex(index + 4)[2:]),
        "reviewed": True,
    }


def _diff_history_rollback(app: str, index: int) -> dict:
    return {
        "application_name": app,
        "diff_ref": f"evidence://phase33/topology/diff-{app}.json",
        "diff_sha256": _digest(hex(index + 5)[2:]),
        "diff_review_ref": f"evidence://phase33/topology/diff-review-{app}.json",
        "diff_review_sha256": _digest(hex(index + 6)[2:]),
        "history_ref": f"evidence://phase33/topology/history-{app}.json",
        "history_sha256": _digest(hex(index + 7)[2:]),
        "deployed_revision": HEAD_SHA,
        "rollback_revision": ROLLBACK_SHA,
        "rollback_revision_ref": f"evidence://phase33/topology/rollback-{app}.json",
        "rollback_revision_sha256": _digest(hex(index + 8)[2:]),
        "rollback_procedure_ref": (
            f"evidence://phase33/topology/rollback-procedure-{app}.json"
        ),
        "rollback_procedure_sha256": _digest(hex(index + 9)[2:]),
        "reviewed": True,
    }


def _approved_cluster_context() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "environment": "approved-staging",
        "approved_context": True,
        "cluster_context_ref": (
            "evidence://phase33/approved-staging-cluster-context.json"
        ),
        "cluster_context_sha256": _digest("a"),
        "cluster_uid_ref": "evidence://phase33/topology/cluster-uid.json",
        "cluster_uid_sha256": _digest("b"),
        "context_approval_ref": "evidence://phase33/topology/context-approval.json",
        "context_approval_sha256": _digest("c"),
        "context_reviewed": True,
        "reviewed_at": "2026-05-24T16:02:00Z",
    }


def _current_commit_range() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase33/topology/git-status.txt",
        "git_status_sha256": _digest("d"),
        "range_includes_current_commit": True,
        "range_review_ref": "evidence://phase33/topology/range-review.json",
        "reviewed_at": "2026-05-24T16:03:00Z",
    }


def _aggregate_ledger_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "aggregate_breakdown_ref": (
            "evidence://phase33/topology/aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("e"),
        "bhs_ledger_ref": "evidence://phase33/topology/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("f"),
        "ledger_entry_ref": "evidence://phase33/topology/ledger-entry.json",
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-33",
        "aggregate_reviewed": True,
        "ledger_reviewed": True,
        "reviewed_at": "2026-05-24T16:04:00Z",
    }


def _pr_check_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/33",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "evidence://phase33/topology/required-checks.json",
        "required_checks_sha256": _digest("1"),
        "check_suite_conclusion": "success",
        "checks_passed": True,
        "review_ref": "evidence://phase33/topology/pr-check-review.json",
        "reviewed_at": "2026-05-24T16:05:00Z",
    }


def _reviewer_acceptance() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "reviewer_id": "phase33-independent-reviewer-20260524",
        "independent_reviewer": True,
        "no_self_review": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "acceptance_ref": "evidence://phase33/topology/reviewer-acceptance.json",
        "acceptance_sha256": _digest("2"),
        "score_artifact_ref": "evidence://phase33/topology/nonclaiming-score.json",
        "score_artifact_sha256": _digest("3"),
        "accepted_for_local_shape_only": True,
        "blockers_acknowledged": True,
        "reviewed_at": "2026-05-24T16:06:00Z",
    }


def _nonclaimable_boundaries() -> dict:
    return {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "shape_only_validation": True,
        "template_is_not_evidence": True,
        "statement": "Local topology shape validation is not production evidence.",
    }


def _destination_namespace(app: str) -> str:
    if app == "edc-translation-prod":
        return "edc-translation"
    if app == "edc-translation-staging":
        return "edc-translation-staging"
    return "argocd"


def _digest(seed: str) -> str:
    return seed[0].lower() * 64
