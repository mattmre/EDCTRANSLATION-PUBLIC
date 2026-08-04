from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.ansible_deployment_check_acceptance_packet import (
    DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase32_ansible_deployment_check_acceptance_packet,
    load_phase32_ansible_deployment_check_acceptance_packet_template,
    phase32_ansible_deployment_check_acceptance_packet_blockers,
    phase32_ansible_deployment_check_acceptance_packet_contract,
    phase32_ansible_deployment_check_acceptance_packet_summary,
    phase32_ansible_deployment_check_acceptance_packet_template,
    validate_phase32_ansible_deployment_check_acceptance_packet,
    validate_phase32_ansible_deployment_check_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "ansible-deployment-check-acceptance-packet.template.json"
)
HEAD_SHA = "b" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase32"


def test_phase32_ansible_contract_is_fail_closed() -> None:
    contract = phase32_ansible_deployment_check_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-32"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_name"] == "Brutal Honesty Kit"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["shells_out"] is False
    assert contract["runs_ansible"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_local_dev_cluster_contexts"] is True
    assert contract["rejects_secret_bearing_inventory_values"] is True
    assert contract["rejects_official_bhs_claims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase32_ansible_deployment_check_acceptance_packet_blockers()
    )


def test_phase32_template_file_and_helper_are_non_evidence() -> None:
    file_result = load_phase32_ansible_deployment_check_acceptance_packet_template(
        TEMPLATE
    )
    helper_result = (
        validate_phase32_ansible_deployment_check_acceptance_packet_template(
            phase32_ansible_deployment_check_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["ansible_deployment_check_packet_shape_valid"] is False
        assert result["shape_only_valid"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["helper_runs_ansible"] is False
        assert result["helper_authenticates_reviewers"] is False
        assert result["validated_sections"] == list(REQUIRED_SECTIONS)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase32_packet_loader_round_trips_valid_packet(tmp_path: Path) -> None:
    packet = _valid_packet()
    packet_path = tmp_path / "ansible-deployment-check-acceptance-packet.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    loaded = load_phase32_ansible_deployment_check_acceptance_packet(
        packet_path,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        approved_cluster_context_refs=DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS,
    )

    # The file loader is a thin JSON-read+validate wrapper, so loading the
    # written JSON must produce the same validated dict as validating the
    # in-memory payload directly.
    assert loaded == _validate(packet)
    assert loaded["ansible_deployment_check_packet_shape_valid"] is True
    assert loaded["shape_only_valid"] is True
    assert loaded["current_commit_sha"] == HEAD_SHA
    assert loaded["current_commit_range"] == COMMIT_RANGE
    assert loaded["missing"] == []
    assert loaded["rejected"] == []
    assert loaded["official_bhs_score"] == 0
    assert loaded["claimable_100"] is False


def test_phase32_packet_loader_is_fail_closed_and_str_path(tmp_path: Path) -> None:
    # A template written to a packet path must be rejected as packet evidence,
    # and the loader must accept a ``str`` path (not just ``Path``).
    template_path = tmp_path / "template-as-packet.json"
    template_path.write_text(json.dumps(_template_payload()), encoding="utf-8")

    loaded = load_phase32_ansible_deployment_check_acceptance_packet(
        str(template_path),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert loaded["ansible_deployment_check_packet_shape_valid"] is False
    assert loaded["shape_only_valid"] is False
    assert (
        "Ansible deployment check template must not be packet evidence"
        in loaded["rejected"]
    )
    assert loaded["official_bhs_score"] == 0
    assert loaded["claimable_100"] is False


def test_phase32_accepts_valid_local_shape_only_packet() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase32_ansible_deployment_check_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["ansible_deployment_check_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["current_commit_sha"] == HEAD_SHA
    assert result["current_commit_range"] == COMMIT_RANGE
    assert result["cluster_context_ref"] == (
        "evidence://phase32/approved-staging-cluster-context.json"
    )
    assert result["inventory_ref"] == "evidence://phase32/ansible/inventory.yml"
    assert result["vars_ref"] == "evidence://phase32/ansible/group-vars.yml"
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase32/ansible/aggregate-breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase32/ansible/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/32"
    assert result["reviewer_approval_ref"] == (
        "evidence://phase32/ansible/reviewer-approval.json"
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "ansible_check_refs_supplied_for_external_review"
    assert summary["production_or_live_evidence_claimed"] is False


def test_phase32_rejects_template_as_packet_evidence() -> None:
    result = _validate(_template_payload())

    assert result["ansible_deployment_check_packet_shape_valid"] is False
    assert (
        "Ansible deployment check template must not be packet evidence"
        in result["rejected"]
    )
    assert "template_only must be false for supplied packets" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase32_rejects_missing_check_diff_command_shape() -> None:
    packet = _valid_packet()
    section = packet["sections"]["ansible_check_diff_artifact"]
    section["command_line"] = "ansible-playbook site.yml"
    section["actual_exit_code"] = 1
    section["failed_count"] = 1
    section["check_mode"] = False
    packet["sections"]["command_transcripts_digests"]["items"].pop()

    result = _validate(packet)

    assert result["ansible_deployment_check_packet_shape_valid"] is False
    assert any("--check" in item for item in result["rejected"])
    assert any("--diff" in item for item in result["rejected"])
    assert (
        "sections.ansible_check_diff_artifact.actual_exit_code must equal "
        "expected_exit_code"
    ) in result["rejected"]
    assert "sections.ansible_check_diff_artifact.failed_count must be 0" in (
        result["rejected"]
    )
    assert "sections.ansible_check_diff_artifact.check_mode must be true" in (
        result["rejected"]
    )
    assert any("command_transcripts_digests.items" in item for item in result["missing"])


def test_phase32_rejects_local_dev_and_unapproved_cluster_context() -> None:
    packet = _valid_packet()
    cluster = packet["sections"]["approved_cluster_context"]
    cluster["environment"] = "dev"
    cluster["approved_context"] = False
    cluster["cluster_context_ref"] = "local://kind-dev/cluster-context.json"

    result = _validate(packet)

    assert result["ansible_deployment_check_packet_shape_valid"] is False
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
    assert any("cluster_context_ref must not reference local" in item for item in result["rejected"])


def test_phase32_rejects_secret_bearing_inventory_values() -> None:
    packet = _valid_packet()
    inventory = packet["sections"]["inventory_vars_redaction"]
    inventory["contains_secret_values"] = True
    inventory["secret_like_keys_found"] = ["db_password"]
    inventory["inventory_values"] = {
        "db_password": "correct-horse-battery-staple",
        "api_token": "not-redacted",
        "safe_value": "tenant-a",
    }

    result = _validate(packet)

    assert result["ansible_deployment_check_packet_shape_valid"] is False
    assert (
        "sections.inventory_vars_redaction.contains_secret_values must be false"
        in result["rejected"]
    )
    assert (
        "sections.inventory_vars_redaction.secret_like_keys_found must be empty"
        in result["rejected"]
    )
    assert any("db_password must be redacted or absent" in item for item in result["rejected"])
    assert any("api_token must be redacted or absent" in item for item in result["rejected"])


def test_phase32_rejects_production_live_and_official_bhs_overclaims() -> None:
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

    assert result["ansible_deployment_check_packet_shape_valid"] is False
    assert "environment must not claim production or live evidence" in (
        result["rejected"]
    )
    assert "evidence_status must be local_ansible_deployment_check_shape_only" in (
        result["rejected"]
    )
    assert "official_bhs_score must be null or 0" in result["rejected"]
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


def test_phase32_rejects_stale_head_range_and_self_review() -> None:
    packet = _valid_packet()
    stale_sha = "c" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["current_commit_sha"] = stale_sha
    packet["current_commit_range"] = stale_range
    packet["sections"]["current_commit_range"]["current_head_sha"] = stale_sha
    packet["sections"]["current_commit_range"]["current_commit_range"] = stale_range
    packet["sections"]["pr_check_refs"]["pr_head_sha"] = stale_sha
    packet["sections"]["reviewer_approval"]["reviewer_id"] = IMPLEMENTER_ID
    packet["sections"]["reviewer_approval"]["independent_reviewer"] = False
    packet["sections"]["reviewer_approval"]["reviewed_commit_sha"] = stale_sha
    packet["sections"]["reviewer_approval"]["reviewed_commit_range"] = stale_range

    result = _validate(packet)

    assert result["ansible_deployment_check_packet_shape_valid"] is False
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
    assert "sections.reviewer_approval.reviewer_id must be independent" in (
        result["rejected"]
    )
    assert "sections.reviewer_approval.independent_reviewer must be true" in (
        result["rejected"]
    )


def test_phase32_rejects_template_refs_and_bad_digests() -> None:
    packet = _valid_packet()
    packet["sections"]["ansible_check_diff_artifact"][
        "check_diff_artifact_ref"
    ] = "docs/evidence-templates/ansible-deployment-check.template.json"
    packet["sections"]["post_deploy_evidence_refs"]["smoke_sha256"] = "bad"

    result = _validate(packet)

    assert result["ansible_deployment_check_packet_shape_valid"] is False
    assert any(
        "check_diff_artifact_ref must be a real reviewed artifact ref" in item
        for item in result["rejected"]
    )
    assert (
        "sections.post_deploy_evidence_refs.smoke_sha256 must be a "
        "64-character hex SHA-256"
    ) in result["rejected"]


def _validate(packet: dict) -> dict:
    return validate_phase32_ansible_deployment_check_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
        **{"approved_cluster_context_refs": DEFAULT_APPROVED_CLUSTER_CONTEXT_REFS},
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE.read_text(encoding="utf-8")))


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_ansible_deployment_check_shape_only"
    packet.pop("template_notice")
    packet["environment"] = "approved-staging"
    packet["current_commit_sha"] = HEAD_SHA
    packet["current_commit_range"] = COMMIT_RANGE
    packet["captured_at"] = "2026-05-24T17:00:00Z"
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
    }
    packet["remaining_blockers"] = (
        phase32_ansible_deployment_check_acceptance_packet_blockers()
    )
    return packet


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
