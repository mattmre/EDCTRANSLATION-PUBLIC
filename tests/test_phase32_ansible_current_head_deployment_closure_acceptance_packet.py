from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.ansible_current_head_deployment_closure_acceptance_packet import (
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_CLOSURE_CONTROLS,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase32_ansible_current_head_deployment_closure_acceptance_packet_template,
    phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers,
    phase32_ansible_current_head_deployment_closure_acceptance_packet_contract,
    phase32_ansible_current_head_deployment_closure_acceptance_packet_summary,
    phase32_ansible_current_head_deployment_closure_acceptance_packet_template,
    validate_phase32_ansible_current_head_deployment_closure_acceptance_packet,
    validate_phase32_ansible_current_head_deployment_closure_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "ansible-current-head-deployment-closure-acceptance-packet.template.json"
)
HEAD_SHA = "b" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase32"
FRESHNESS_CHECKED_AT = "2026-05-24T17:30:00Z"


def test_phase32_current_head_closure_contract_is_fail_closed() -> None:
    contract = (
        phase32_ansible_current_head_deployment_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-32"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_base_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_ansible_runtime_refs"] is True
    assert contract["requires_reviewed_ansible_playbook_check_diff"] is True
    assert contract["requires_approved_cluster_context"] is True
    assert contract["requires_inventory_vars_redaction"] is True
    assert contract["requires_post_deploy_evidence_refs"] is True
    assert contract["requires_command_transcripts_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_reviewer_approval"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["rejects_official_bhs_or_bhs100_overclaims"] is True
    assert contract["runs_ansible"] is False
    assert contract["contacts_cluster"] is False
    assert contract["updates_aggregate_or_ledger"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
    )


def test_phase32_current_head_closure_template_is_non_evidence() -> None:
    file_result = (
        load_phase32_ansible_current_head_deployment_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        validate_phase32_ansible_current_head_deployment_closure_acceptance_packet_template(
            phase32_ansible_current_head_deployment_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["current_head_deployment_closure_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
        assert result["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
        assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["helper_runs_ansible"] is False
        assert result["helper_updates_aggregate_or_ledger"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase32_current_head_closure_accepts_complete_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase32_ansible_current_head_deployment_closure_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["ansible_deployment_check_packet_shape_valid"] is True
    assert result["current_head_deployment_closure_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["current_head_closure_refs_complete"] is True
    assert result["validated_closure_controls"] == list(REQUIRED_CLOSURE_CONTROLS)
    assert result["freshness_checked_at"] == FRESHNESS_CHECKED_AT
    assert result["ansible_runtime_ref"] == (
        "evidence://phase32/current-head/ansible/control-machine.json"
    )
    assert result["ansible_version_ref"] == (
        "evidence://phase32/current-head/ansible/ansible-version.txt"
    )
    assert result["redaction_scan_ref"] == (
        "evidence://phase32/current-head/redaction-scan.json"
    )
    assert result["closure_decision_ref"] == (
        "evidence://phase32/current-head/closure-decision.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase32/ansible/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase32/ansible/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/32"
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == (
        "current_head_deployment_closure_refs_supplied_for_external_review"
    )
    assert summary["claimable_bhs_100"] is False


def test_phase32_current_head_closure_rejects_runtime_and_blocker_gaps() -> None:
    packet = _valid_packet()
    packet["ansible_runtime"]["runtime_kind"] = "local_ansible_control_machine"
    packet["ansible_runtime"]["ansible_playbook_on_path"] = False
    packet["ansible_runtime"]["kubernetes_core_collection_present"] = False
    packet["ansible_runtime"]["runtime_reviewed"] = False
    packet["sections"]["ansible_check_diff_artifact"][
        "command_line"
    ] = "ansible-playbook site.yml --check"
    packet["sections"]["approved_cluster_context"]["environment"] = "dev"
    packet["sections"]["approved_cluster_context"]["approved_context"] = False
    packet["sections"]["approved_cluster_context"][
        "cluster_context_ref"
    ] = "local://kind-dev/context.json"
    packet["sections"]["inventory_vars_redaction"]["contains_secret_values"] = True
    packet["sections"]["inventory_vars_redaction"]["secret_like_keys_found"] = [
        "db_password"
    ]
    packet["sections"]["post_deploy_evidence_refs"]["evidence_reviewed"] = False
    packet["sections"]["command_transcripts_digests"]["items"].pop()
    packet["sections"]["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    packet["sections"]["pr_check_refs"]["checks_passed"] = False
    packet["sections"]["reviewer_approval"]["reviewer_id"] = IMPLEMENTER_ID
    packet["closure_decision"]["check_diff_artifact_reviewed"] = False
    packet["closure_decision"]["blockers_targeted"].remove("ansible_runtime")

    result = _validate(packet)

    assert result["current_head_deployment_closure_packet_shape_valid"] is False
    assert (
        "ansible_runtime.runtime_kind must identify an approved Ansible control machine"
        in result["rejected"]
    )
    assert "ansible_runtime.ansible_playbook_on_path must be true" in (
        result["rejected"]
    )
    assert any("--diff" in item for item in result["rejected"])
    assert (
        "sections.approved_cluster_context.approved_context must be true"
        in result["rejected"]
    )
    assert (
        "sections.inventory_vars_redaction.contains_secret_values must be false"
        in result["rejected"]
    )
    assert (
        "sections.post_deploy_evidence_refs.evidence_reviewed must be true"
        in result["rejected"]
    )
    assert any("command_transcripts_digests.items" in item for item in result["missing"])
    assert (
        "sections.aggregate_ledger_refs.refs_bind_current_commit must be true"
        in result["rejected"]
    )
    assert "sections.pr_check_refs.checks_passed must be true" in result["rejected"]
    assert "sections.reviewer_approval.reviewer_id must be independent" in (
        result["rejected"]
    )
    assert "closure_decision.check_diff_artifact_reviewed must be true" in (
        result["rejected"]
    )
    assert "closure_decision.blockers_targeted.ansible_runtime" in result["missing"]
    assert result["official_bhs_score"] == 0


def test_phase32_current_head_closure_rejects_stale_placeholders_secrets_and_overclaims() -> None:
    packet = _valid_packet()
    packet["captured_at"] = "2026-05-20T17:00:00Z"
    packet["redaction_scan"]["captured_at"] = "2026-05-24T17:45:00Z"
    packet["redaction_scan"]["contains_secret_like_values"] = True
    packet["closure_decision"]["decision_ref"] = "<path-to-decision>"
    packet["ansible_runtime"]["transcript_excerpt"] = "password=not-redacted"
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["closure_decision"]["status"] = "complete"
    packet["closure_decision"]["closure_claim"] = "claimable_100"
    packet["closure_decision"]["claimable_100"] = True
    packet["closure_decision"]["decision_summary"] = "BHS 100 claimable"

    result = _validate(packet)

    assert result["current_head_deployment_closure_packet_shape_valid"] is False
    assert any("captured_at is stale" in item for item in result["rejected"])
    assert "redaction_scan.captured_at must not be later than freshness_checked_at" in (
        result["rejected"]
    )
    assert "redaction_scan.contains_secret_like_values must be false" in (
        result["rejected"]
    )
    assert any("decision_ref must be a real reviewed artifact ref" in item for item in result["rejected"])
    assert any("decision_ref must not contain placeholders" in item for item in result["rejected"])
    assert any("transcript_excerpt must not contain raw credentials" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert any("closure_decision.status" in item for item in result["rejected"])
    assert "closure_decision.closure_claim must be not_claimable" in (
        result["rejected"]
    )
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert any("decision_summary must not claim BHS 100" in item for item in result["rejected"])
    assert result["claimable_bhs_100"] is False


def test_phase32_current_head_closure_rejects_stale_head_range_and_self_review() -> None:
    packet = _valid_packet()
    stale_sha = "c" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["current_commit_sha"] = stale_sha
    packet["current_commit_range"] = stale_range
    packet["ansible_runtime"]["current_head_sha"] = stale_sha
    packet["ansible_runtime"]["current_commit_range"] = stale_range
    packet["closure_decision"]["current_head_sha"] = stale_sha
    packet["closure_decision"]["current_commit_range"] = stale_range
    packet["closure_decision"]["reviewer_id"] = IMPLEMENTER_ID

    result = _validate(packet)

    assert result["current_head_deployment_closure_packet_shape_valid"] is False
    assert "top-level.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "ansible_runtime.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "closure_decision.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "closure_decision.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def _validate(packet: dict) -> dict:
    return validate_phase32_ansible_current_head_deployment_closure_acceptance_packet(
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
    packet["evidence_status"] = PACKET_EVIDENCE_STATUS
    packet.pop("template_notice")
    packet["environment"] = "approved-staging"
    packet["current_commit_sha"] = HEAD_SHA
    packet["current_commit_range"] = COMMIT_RANGE
    packet["captured_at"] = "2026-05-24T17:00:00Z"
    packet["freshness_checked_at"] = FRESHNESS_CHECKED_AT
    packet["ansible_runtime"] = _ansible_runtime()
    packet["redaction_scan"] = _redaction_scan()
    packet["closure_decision"] = _closure_decision()
    packet["sections"] = {
        "ansible_check_diff_artifact": _ansible_check_diff_artifact(),
        "approved_cluster_context": _approved_cluster_context(),
        "inventory_vars_redaction": _inventory_vars_redaction(),
        "post_deploy_evidence_refs": _post_deploy_evidence_refs(),
        "command_transcripts_digests": {
            "status": "reviewed_refs_supplied",
            "items": [
                _command_item(name, index)
                for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
            ],
        },
        "current_commit_range": _current_commit_range(),
        "aggregate_ledger_refs": _aggregate_ledger_refs(),
        "pr_check_refs": _pr_check_refs(),
        "reviewer_approval": _reviewer_approval(),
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
        "current_head_closure_claimed": False,
        "fail_closed_on_missing_ansible_runtime": True,
        "fail_closed_on_stale_data": True,
        "fail_closed_on_placeholders": True,
        "fail_closed_on_secret_like_values": True,
        "fail_closed_on_overclaim": True,
        "no_scorecard_update": True,
        "no_aggregate_update": True,
        "no_ledger_update": True,
    }
    packet["remaining_blockers"] = (
        phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
    )
    return packet


def _ansible_runtime() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "runtime_kind": "approved_ansible_control_machine",
        "control_machine_ref": (
            "evidence://phase32/current-head/ansible/control-machine.json"
        ),
        "control_machine_sha256": _digest("1"),
        "ansible_version_ref": (
            "evidence://phase32/current-head/ansible/ansible-version.txt"
        ),
        "ansible_version_sha256": _digest("2"),
        "collections_ref": "evidence://phase32/current-head/ansible/collections.txt",
        "collections_sha256": _digest("3"),
        "python_version_ref": (
            "evidence://phase32/current-head/ansible/python-version.txt"
        ),
        "python_version_sha256": _digest("4"),
        "command_ref": "evidence://phase32/current-head/ansible/runtime-command.json",
        "command_sha256": _digest("5"),
        "transcript_ref": (
            "evidence://phase32/current-head/ansible/runtime-transcript.txt"
        ),
        "transcript_sha256": _digest("6"),
        "ansible_playbook_on_path": True,
        "kubernetes_core_collection_present": True,
        "runtime_reviewed": True,
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T17:06:00Z",
    }


def _redaction_scan() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "scan_ref": "evidence://phase32/current-head/redaction-scan.json",
        "scan_sha256": _digest("7"),
        "contains_secret_like_values": False,
        "reviewed": True,
        "captured_at": "2026-05-24T17:07:00Z",
    }


def _closure_decision() -> dict:
    return {
        "status": "external-review-ready-shape-only",
        "closure_claim": "not_claimable",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "deployment_check_packet_ref": (
            "evidence://phase32/current-head/deployment-check-packet.json"
        ),
        "deployment_check_packet_sha256": _digest("8"),
        "blockers_targeted": list(REQUIRED_CLOSURE_CONTROLS),
        "unresolved_blockers": (
            phase32_ansible_current_head_deployment_closure_acceptance_packet_blockers()
        ),
        "accepted_unresolved_blockers": [],
        "reviewer_id": "phase32-independent-current-head-reviewer",
        "independent_reviewer": True,
        "no_self_review": True,
        "approval_ref": "evidence://phase32/current-head/reviewer-approval.json",
        "approval_sha256": _digest("9"),
        "decision_ref": "evidence://phase32/current-head/closure-decision.json",
        "decision_sha256": _digest("a"),
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "ansible_runtime_reviewed": True,
        "check_diff_artifact_reviewed": True,
        "approved_cluster_context_reviewed": True,
        "inventory_vars_redacted": True,
        "post_deploy_evidence_reviewed": True,
        "command_transcripts_reviewed": True,
        "aggregate_ledger_refs_reviewed": True,
        "pr_check_refs_reviewed": True,
        "current_head_bound": True,
        "stale_data_rejected": True,
        "placeholder_refs_rejected": True,
        "secret_like_values_rejected": True,
        "overclaim_rejected": True,
        "decided_at": "2026-05-24T17:20:00Z",
    }


def _ansible_check_diff_artifact() -> dict:
    return {
        "status": "local_shape_reviewed",
        "playbook_ref": "evidence://phase32/ansible/site.yml",
        "playbook_sha256": _digest("1"),
        "check_diff_artifact_ref": "evidence://phase32/ansible/check-diff.json",
        "check_diff_artifact_sha256": _digest("2"),
        "command_ref": "evidence://phase32/ansible/commands/check-diff.json",
        "command_sha256": _digest("3"),
        "transcript_ref": "evidence://phase32/ansible/transcripts/check-diff.txt",
        "transcript_sha256": _digest("4"),
        "command_line": (
            "ansible-playbook -i inventory/approved.yml site.yml --check --diff"
        ),
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "changed_count_reviewed": True,
        "failed_count": 0,
        "unreachable_count": 0,
        "check_mode": True,
        "diff_mode": True,
        "reviewed": True,
    }


def _approved_cluster_context() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "environment": "approved-staging",
        "approved_context": True,
        "cluster_context_ref": (
            "evidence://phase32/approved-staging-cluster-context.json"
        ),
        "cluster_context_sha256": _digest("5"),
        "cluster_uid_ref": "evidence://phase32/ansible/cluster-uid.json",
        "cluster_uid_sha256": _digest("6"),
        "context_approval_ref": "evidence://phase32/ansible/context-approval.json",
        "context_approval_sha256": _digest("7"),
        "context_reviewed": True,
        "reviewed_at": "2026-05-24T17:01:00Z",
    }


def _inventory_vars_redaction() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "inventory_ref": "evidence://phase32/ansible/inventory.yml",
        "inventory_sha256": _digest("8"),
        "vars_ref": "evidence://phase32/ansible/group-vars.yml",
        "vars_sha256": _digest("9"),
        "redaction_report_ref": "evidence://phase32/ansible/redaction-report.json",
        "redaction_report_sha256": _digest("a"),
        "redacted": True,
        "contains_secret_values": False,
        "secret_like_keys_found": [],
        "reviewed": True,
        "inventory_values": {
            "tenant": "edc",
            "service_account": "edc-translation-runner",
        },
    }


def _post_deploy_evidence_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "smoke_ref": "evidence://phase32/ansible/post-deploy-smoke.json",
        "smoke_sha256": _digest("b"),
        "rollout_status_ref": "evidence://phase32/ansible/rollout-status.json",
        "rollout_status_sha256": _digest("c"),
        "deployment_summary_ref": "evidence://phase32/ansible/deployment-summary.json",
        "deployment_summary_sha256": _digest("d"),
        "rollback_plan_ref": "evidence://phase32/ansible/rollback-plan.md",
        "rollback_plan_sha256": _digest("e"),
        "evidence_reviewed": True,
    }


def _command_item(name: str, index: int) -> dict:
    digest = _digest(format(index % 16, "x"))
    return {
        "name": name,
        "command_ref": f"evidence://phase32/ansible/commands/{name}.json",
        "command_sha256": digest,
        "transcript_ref": f"evidence://phase32/ansible/transcripts/{name}.txt",
        "transcript_sha256": digest,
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
        "git_status_ref": "evidence://phase32/ansible/git-status.txt",
        "git_status_sha256": _digest("f"),
        "range_review_ref": "evidence://phase32/ansible/range-review.json",
        "range_review_sha256": _digest("1"),
        "range_includes_current_commit": True,
        "reviewed_at": "2026-05-24T17:02:00Z",
    }


def _aggregate_ledger_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "aggregate_breakdown_ref": (
            "evidence://phase32/ansible/aggregate-breakdown.json"
        ),
        "aggregate_breakdown_sha256": _digest("2"),
        "bhs_ledger_ref": "evidence://phase32/ansible/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("3"),
        "ledger_entry_ref": "evidence://phase32/ansible/ledger-entry.json",
        "phase_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-32",
        "strict_bhs_run_ref": "evidence://phase32/ansible/strict-bhs-run.json",
        "refs_bind_current_commit": True,
        "reviewed_at": "2026-05-24T17:03:00Z",
    }


def _pr_check_refs() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/32",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "evidence://phase32/ansible/required-checks.json",
        "required_checks_sha256": _digest("4"),
        "check_suite_conclusion": "success",
        "checks_passed": True,
        "checks_reviewed": True,
        "review_ref": "evidence://phase32/ansible/pr-check-review.json",
        "reviewed_at": "2026-05-24T17:04:00Z",
    }


def _reviewer_approval() -> dict:
    return {
        "status": "reviewed_refs_supplied",
        "reviewer_id": "phase32-independent-reviewer-20260524",
        "independent_reviewer": True,
        "no_self_review": True,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "approval_ref": "evidence://phase32/ansible/reviewer-approval.json",
        "approval_sha256": _digest("5"),
        "score_artifact_ref": "evidence://phase32/ansible/nonclaiming-score.json",
        "score_artifact_sha256": _digest("6"),
        "approved_for_local_shape_only": True,
        "blockers_acknowledged": True,
        "reviewed_at": "2026-05-24T17:05:00Z",
    }


def _nonclaimable_boundaries() -> dict:
    return {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "shape_only_validation": True,
        "template_is_not_evidence": True,
        "statement": "Local Ansible shape validation is not production evidence.",
    }


def _digest(seed: str) -> str:
    return seed[0].lower() * 64
