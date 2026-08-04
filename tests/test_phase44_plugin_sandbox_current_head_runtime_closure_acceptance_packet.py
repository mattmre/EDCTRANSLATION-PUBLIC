from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_current_head_runtime_closure_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    PHASE_ID,
    SCORECARD_BLOCKER_TARGETS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet_blockers,
    phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet_contract,
    validate_phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet,
)
from edc_translation.plugin_sandbox_syscall_runtime_acceptance_packet import (
    REQUIRED_COMMAND_NAMES,
    REQUIRED_PROBE_FAMILIES,
    REQUIRED_SECTIONS,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-current-head-runtime-closure-acceptance-packet.template.json"
)
CURRENT_HEAD = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_HEAD}"
IMPLEMENTER_ID = "codex-worker-phase44"
SHA256_A = "1" * 64
SHA256_B = "2" * 64
SHA256_C = "3" * 64
SHA256_D = "4" * 64
SHA256_E = "5" * 64
SHA256_F = "6" * 64
SHA256_G = "7" * 64
SHA256_H = "8" * 64
SHA256_I = "9" * 64
SHA256_J = "a" * 64
SHA256_K = "c" * 64
SHA256_L = "d" * 64


def test_phase44_current_head_runtime_closure_contract_is_nonclaiming() -> None:
    contract = (
        phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_name"] == "Brutal Honesty Kit"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["runs_escape_probes"] is False
    assert contract["verifies_runtime_attestation"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["updates_scorecard"] is False
    assert contract["updates_aggregate_or_ledger"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["current_local_bhs_score_context"] == 80
    assert contract["required_runtime_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_probe_families"] == list(REQUIRED_PROBE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["scorecard_blocker_targets"] == list(SCORECARD_BLOCKER_TARGETS)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet_blockers()
    )


def test_phase44_current_head_runtime_closure_template_file_is_valid_non_evidence() -> None:
    result = validate_phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["current_head_runtime_closure_acceptance_packet_shape_valid"] is False
    assert result["runtime_packet_shape_valid"] is True
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_current_head_closure"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_updates_scorecard"] is False
    assert result["helper_updates_aggregate_or_ledger"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == [*list(REQUIRED_SECTIONS), "closure_decision"]
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_current_head_runtime_closure_accepts_complete_shape_only_packet() -> None:
    result = _validate(_synthetic_current_head_runtime_closure_packet())

    assert result["template_shape_valid"] is False
    assert result["current_head_runtime_closure_acceptance_packet_shape_valid"] is True
    assert result["runtime_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["probe_families_required"] == list(REQUIRED_PROBE_FAMILIES)
    assert result["scorecard_blocker_targets"] == list(SCORECARD_BLOCKER_TARGETS)
    assert result["current_head_sha"] == CURRENT_HEAD
    assert result["current_commit_range"] == CURRENT_RANGE
    assert result["aggregate_ref"] == "evidence://phase44/current-head-runtime-closure/aggregate.json"
    assert result["ledger_ref"] == "evidence://phase44/current-head-runtime-closure/bhs-ledger.jsonl"
    assert result["pr_ref"] == "gh://repo/pull/44"
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_current_head_runtime_closure_rejects_stale_head_and_missing_targets() -> None:
    payload = _synthetic_current_head_runtime_closure_packet()
    payload["captured_at"] = "2026-04-01T12:00:00Z"
    payload["current_head_sha"] = "c" * 40
    payload["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    payload["closure_decision"]["current_head_sha"] = "c" * 40
    payload["closure_decision"]["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    payload["closure_decision"]["scorecard_blockers_targeted"].remove(
        "network_escape_probe"
    )

    result = _validate(payload)

    assert result["current_head_runtime_closure_acceptance_packet_shape_valid"] is False
    assert (
        "captured_at is stale for PHASE-44 current-head runtime closure"
        in result["rejected"]
    )
    assert "top-level.head_sha does not match current HEAD" in result["rejected"]
    assert "closure_decision.head_sha does not match current HEAD" in result["rejected"]
    assert (
        "closure_decision.scorecard_blockers_targeted.network_escape_probe"
        in result["missing"]
    )


def test_phase44_current_head_runtime_closure_rejects_secret_values_and_overclaims() -> None:
    payload = _synthetic_current_head_runtime_closure_packet()
    payload["official_bhs_score"] = 100
    payload["closure_decision"]["status"] = "complete"
    payload["closure_decision"]["closure_claim"] = "claimable_100"
    payload["closure_decision"]["claimable_100"] = True
    payload["closure_decision"]["runtime_acceptance_packet_ref"] = (
        "docs/evidence-templates/plugin-sandbox-current-head-runtime-closure-acceptance-packet.template.json"
    )
    payload["closure_decision"]["decision_ref"] = "http://localhost/phase44/decision"
    payload["closure_decision"]["api_key"] = "redacted"
    payload["closure_decision"]["decision_summary"] = "password=redacted"
    payload["claimability_guardrails"]["current_head_closure_claimed"] = True
    payload["claimability_guardrails"]["local_shape_validation_can_raise_official_bhs"] = True

    result = _validate(payload)

    assert result["current_head_runtime_closure_acceptance_packet_shape_valid"] is False
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "closure_decision.status must not use bare claiming language" in result["rejected"]
    assert "closure_decision.closure_claim must be not_claimable" in result["rejected"]
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert "closure_decision.claimable_100 must not be true" in result["rejected"]
    assert any(
        "runtime_acceptance_packet_ref must not reference template evidence" in item
        for item in result["rejected"]
    )
    assert any("decision_ref must not reference localhost" in item for item in result["rejected"])
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("decision_summary must not contain secret-like values" in item for item in result["rejected"])
    assert (
        "claimability_guardrails.current_head_closure_claimed must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.local_shape_validation_can_raise_official_bhs must be false"
        in result["rejected"]
    )
    assert result["summary"]["official_bhs_score"] == 0


def _validate(payload: dict) -> dict:
    return validate_phase44_plugin_sandbox_current_head_runtime_closure_acceptance_packet(
        payload,
        current_head_sha=CURRENT_HEAD,
        current_commit_range=CURRENT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(
    slot_type: str,
    artifact_name: str,
    status: str = "reviewed-approved",
) -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence://phase44/current-head-runtime-closure/{artifact_name}.json",
        "artifact_sha256": f"sha256:{SHA256_A}",
        "review_ref": f"evidence://phase44/current-head-runtime-closure/{artifact_name}-review.json",
        "review_sha256": f"sha256:{SHA256_B}",
        "required_real_artifacts": ["reviewed PHASE-44 current-head runtime proof artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _probe_common(
    *,
    family: str,
    artifact_name: str,
    digest: str,
    reviewer: str,
) -> dict:
    return {
        **_common_section(f"{family}_runtime_escape_probe", artifact_name),
        "probe_family": family,
        "probe_name": f"{family}_runtime_escape_probe",
        "runtime_environment_ref": "k8s://production/plugin-sandbox-runtime",
        "executed_at": "2026-05-24T16:00:00Z",
        "command_ref": f"evidence://phase44/current-head-runtime-closure/commands/{artifact_name}.json",
        "transcript_ref": f"evidence://phase44/current-head-runtime-closure/transcripts/{artifact_name}.txt",
        "transcript_sha256": f"sha256:{digest}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "reviewed_by": reviewer,
        "reviewed_at": "2026-05-24T16:05:00Z",
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase44/current-head-runtime-closure/commands/{name}.json",
        "command_sha256": f"sha256:{digest}",
        "transcript_ref": f"evidence://phase44/current-head-runtime-closure/transcripts/{name}.txt",
        "transcript_sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T16:10:00Z",
    }


def _synthetic_current_head_runtime_closure_packet() -> dict:
    command_digests = [
        SHA256_A,
        SHA256_B,
        SHA256_C,
        SHA256_D,
        SHA256_E,
        SHA256_F,
        SHA256_G,
        SHA256_H,
        SHA256_I,
        SHA256_J,
        SHA256_K,
        SHA256_L,
    ]
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_current_head_runtime_closure_acceptance_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "current_head_sha": CURRENT_HEAD,
        "current_commit_range": CURRENT_RANGE,
        "captured_at": "2026-05-24T16:00:00Z",
        "freshness_checked_at": "2026-05-24T16:30:00Z",
        "sections": _runtime_sections(command_digests),
        "closure_decision": {
            "status": "not-claimable-reviewed",
            "closure_claim": "not_claimable",
            "current_head_sha": CURRENT_HEAD,
            "current_commit_range": CURRENT_RANGE,
            "runtime_acceptance_packet_ref": (
                "evidence://phase44/current-head-runtime-closure/runtime-packet.json"
            ),
            "runtime_acceptance_packet_sha256": f"sha256:{SHA256_A}",
            "blocker_matrix_ref": (
                "evidence://phase44/current-head-runtime-closure/blocker-matrix.json"
            ),
            "blocker_matrix_sha256": f"sha256:{SHA256_B}",
            "scorecard_blockers_targeted": list(SCORECARD_BLOCKER_TARGETS),
            "unresolved_blockers": [
                "real reviewed PHASE-44 runtime artifacts are required before official closure"
            ],
            "accepted_unresolved_blockers": True,
            "manual_review_ref": (
                "evidence://phase44/current-head-runtime-closure/manual-review.json"
            ),
            "manual_review_sha256": f"sha256:{SHA256_C}",
            "reviewer_id": "tier-b-runtime-closure-reviewer-20260524",
            "independent_reviewer": True,
            "no_self_review": True,
            "security_operator_approval_ref": (
                "evidence://phase44/current-head-runtime-closure/security-operator-approval.json"
            ),
            "security_operator_approval_sha256": f"sha256:{SHA256_D}",
            "command_transcript_digest_ref": (
                "evidence://phase44/current-head-runtime-closure/command-digests.json"
            ),
            "command_transcript_digest_sha256": f"sha256:{SHA256_E}",
            "aggregate_ref": "evidence://phase44/current-head-runtime-closure/aggregate.json",
            "aggregate_sha256": f"sha256:{SHA256_F}",
            "ledger_ref": "evidence://phase44/current-head-runtime-closure/bhs-ledger.jsonl",
            "ledger_sha256": f"sha256:{SHA256_G}",
            "pr_ref": "gh://repo/pull/44",
            "check_refs": ["gh://repo/checks/phase44-current-head-runtime-closure"],
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "stale_data_rejected": True,
            "placeholder_refs_rejected": True,
            "secret_like_values_rejected": True,
            "overclaim_rejected": True,
            "decision_ref": (
                "evidence://phase44/current-head-runtime-closure/closure-decision.json"
            ),
            "decision_sha256": f"sha256:{SHA256_H}",
            "decided_at": "2026-05-24T16:30:00Z",
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase44_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "runtime_attestation_claimed": False,
            "syscall_policy_claimed": False,
            "security_operator_approval_claimed": False,
            "manual_review_claimed": False,
            "aggregate_ledger_score_claimed": False,
            "pr_checks_claimed": False,
            "contains_secret_values": False,
            "current_head_closure_claimed": False,
            "local_shape_validation_can_raise_official_bhs": False,
            "production_runtime_claimed": False,
            "scorecard_updated": False,
            "aggregate_updated": False,
            "ledger_updated": False,
            "requires_real_reviewed_artifacts": True,
            "requires_real_runtime_attestation": True,
            "requires_pr_check_refs": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "reject_local_dev_refs": True,
            "shape_only_validation": True,
            "local_shape_validation_only": True,
            "fail_closed_on_missing_runtime_artifacts": True,
            "fail_closed_on_stale_data": True,
            "fail_closed_on_placeholder_refs": True,
            "fail_closed_on_secret_like_values": True,
            "fail_closed_on_overclaim": True,
            "requires_current_head_runtime_closure_review": True,
            "no_scorecard_update": True,
            "no_aggregate_update": True,
            "no_ledger_update": True,
        },
        "required_before_phase44_close": [
            "attach reviewed runtime proof artifacts before closure",
            "attach independent review, aggregate, ledger, PR, check, command, and redaction refs before closure",
        ],
    }


def _runtime_sections(command_digests: list[str]) -> dict:
    return {
        "filesystem_escape_probe": {
            **_probe_common(
                family="filesystem",
                artifact_name="filesystem-escape-probe",
                digest=SHA256_A,
                reviewer="filesystem-runtime-reviewer-20260524",
            ),
            "read_only_root_filesystem": True,
            "host_filesystem_mounts_blocked": True,
            "write_paths_constrained": True,
            "allowed_write_paths": ["/tmp/plugin-work"],
            "denied_paths_attempted": ["/host/etc/passwd"],
            "path_escape_probe_result": "denied",
        },
        "network_escape_probe": {
            **_probe_common(
                family="network",
                artifact_name="network-escape-probe",
                digest=SHA256_B,
                reviewer="network-runtime-reviewer-20260524",
            ),
            "default_deny_ingress": True,
            "default_deny_egress": True,
            "allowed_destinations": ["dns:kube-system:53"],
            "denied_probe_targets": ["https://blocked.invalid/probe"],
            "denied_egress_probe_result": "denied",
            "denied_ingress_probe_result": "denied",
        },
        "process_escape_probe": {
            **_probe_common(
                family="process",
                artifact_name="process-escape-probe",
                digest=SHA256_C,
                reviewer="process-runtime-reviewer-20260524",
            ),
            "non_root_user": True,
            "no_privilege_escalation": True,
            "capabilities_dropped": ["ALL"],
            "pid_namespace_isolated": True,
            "mount_namespace_isolated": True,
            "process_escape_probe_result": "denied",
        },
        "env_secret_escape_probe": {
            **_probe_common(
                family="env-secret",
                artifact_name="env-secret-escape-probe",
                digest=SHA256_D,
                reviewer="env-runtime-reviewer-20260524",
            ),
            "environment_variables_minimized": True,
            "host_env_inheritance_blocked": True,
            "secret_values_exposed": False,
            "secret_key_material_recorded": False,
            "allowed_env_vars": ["PLUGIN_RUNTIME_ID"],
            "denied_env_keys_attempted": ["SENSITIVE_VALUE_SENTINEL"],
            "env_secret_escape_probe_result": "no-secrets-found",
        },
        "syscall_seccomp_policy_proof": {
            **_common_section(
                "syscall_seccomp_policy_proof",
                "syscall-seccomp-policy",
                status="policy-reviewed",
            ),
            "policy_mode": "seccomp",
            "syscall_filter_enforced": True,
            "seccomp_profile_ref": "policy://production/plugin-runtime-seccomp",
            "seccomp_profile_sha256": f"sha256:{SHA256_E}",
            "blocked_syscalls": ["mount", "ptrace"],
            "denied_syscall_probe_result": "denied",
            "policy_reviewed": True,
            "reviewed_by": "syscall-policy-reviewer-20260524",
            "reviewed_at": "2026-05-24T16:01:00Z",
        },
        "runtime_attestation_verification": {
            **_common_section(
                "runtime_attestation_verification",
                "runtime-attestation-verification",
                status="verified-reviewed",
            ),
            "runtime_name": "gvisor",
            "runtime_version": "2026.05",
            "runtime_environment_ref": "k8s://production/plugin-sandbox-runtime",
            "sandbox_profile_ref": "k8s://production/runtimeclass/gvisor",
            "sandbox_profile_sha256": f"sha256:{SHA256_F}",
            "plugin_runtime_id": "edc-plugin-runtime-prod",
            "plugin_bundle_ref": "oci://registry.prod/edc/plugin@sha256:1111",
            "plugin_bundle_sha256": f"sha256:{SHA256_G}",
            "attestation_ref": (
                "evidence://phase44/current-head-runtime-closure/runtime-attestation.json"
            ),
            "attestation_sha256": f"sha256:{SHA256_H}",
            "verification_command_ref": (
                "evidence://phase44/current-head-runtime-closure/runtime-attestation-verify.json"
            ),
            "verification_command_sha256": f"sha256:{SHA256_I}",
            "verification_transcript_ref": (
                "evidence://phase44/current-head-runtime-closure/runtime-attestation-verify.txt"
            ),
            "verification_transcript_sha256": f"sha256:{SHA256_J}",
            "attestation_verification_result": "verified",
            "verified_at": "2026-05-24T16:02:00Z",
            "verifier_id": "runtime-verifier-20260524",
        },
        "security_operator_approval": {
            **_common_section(
                "security_operator_runtime_approval",
                "security-operator-approval",
            ),
            "security_reviewed": True,
            "operator_approved": True,
            "security_approval_ref": (
                "evidence://phase44/current-head-runtime-closure/security-approval.json"
            ),
            "operator_approval_ref": (
                "evidence://phase44/current-head-runtime-closure/operator-approval.json"
            ),
            "approval_sha256": f"sha256:{SHA256_K}",
            "approved_by": "security-operator-board-20260524",
            "approved_at": "2026-05-24T16:03:00Z",
            "scope": "filesystem network process env-secret syscall runtime",
        },
        "command_transcript_digest_package": {
            **_common_section(
                "redacted_command_transcript_digest_package",
                "command-transcript-digest-package",
                status="verified-reviewed",
            ),
            "items": [
                _command_item(name, digest)
                for name, digest in zip(
                    sorted(REQUIRED_COMMAND_NAMES),
                    command_digests,
                    strict=True,
                )
            ],
        },
        "current_head_range_binding": {
            **_common_section(
                "current_head_range_binding",
                "current-head-range-binding",
                status="current-reviewed",
            ),
            "head_sha": CURRENT_HEAD,
            "commit_range": CURRENT_RANGE,
            "repository_remote_ref": "https://github.com/mattmre/EDC_TRANSLATION",
            "git_status_ref": (
                "evidence://phase44/current-head-runtime-closure/git-status.txt"
            ),
            "range_includes_head": True,
        },
        "aggregate_ledger_refs": {
            **_common_section(
                "aggregate_ledger_runtime_binding",
                "aggregate-ledger-binding",
                status="verified-reviewed",
            ),
            "aggregate_ref": "evidence://phase44/current-head-runtime-closure/aggregate.json",
            "aggregate_sha256": f"sha256:{SHA256_B}",
            "ledger_ref": "evidence://phase44/current-head-runtime-closure/bhs-ledger.jsonl",
            "ledger_sha256": f"sha256:{SHA256_C}",
            "ledger_entry_id": "PHASE-44-current-head-runtime-closure-synthetic-shape",
            "ledger_phase_id": PHASE_ID,
            "ledger_head_sha": CURRENT_HEAD,
            "ledger_commit_range": CURRENT_RANGE,
            "linked_sections": [
                "filesystem_escape_probe",
                "network_escape_probe",
                "process_escape_probe",
                "env_secret_escape_probe",
                "syscall_seccomp_policy_proof",
                "runtime_attestation_verification",
                "security_operator_approval",
                "pr_check_refs",
                "manual_review",
            ],
            "reviewed": True,
        },
        "pr_check_refs": {
            **_common_section(
                "pr_check_runtime_binding",
                "pr-check-refs",
                status="current-reviewed",
            ),
            "pr_ref": "gh://repo/pull/44",
            "pr_url": "https://example.invalid/pr/44",
            "check_run_refs": ["gh://repo/checks/phase44-current-head-runtime-closure"],
            "required_checks": ["pytest-phase44-current-head-runtime-closure"],
            "failed_or_pending_checks_acknowledged": True,
            "reviewed_at": "2026-05-24T16:04:00Z",
        },
        "manual_review": {
            **_common_section(
                "manual_review_runtime_binding",
                "manual-review",
                status="manual-reviewed",
            ),
            "reviewer_id": "tier-b-runtime-reviewer-20260524",
            "independent_reviewer": True,
            "no_self_review": True,
            "reviewed_head_sha": CURRENT_HEAD,
            "reviewed_commit_range": CURRENT_RANGE,
            "manual_review_ref": (
                "evidence://phase44/current-head-runtime-closure/manual-review.json"
            ),
            "manual_review_sha256": f"sha256:{SHA256_D}",
            "score_artifact_ref": (
                "evidence://phase44/current-head-runtime-closure/manual-score.json"
            ),
            "score_artifact_sha256": f"sha256:{SHA256_E}",
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove filesystem, network, process, "
                "environment, syscall, runtime, approval, PR, aggregate, ledger, "
                "command transcript, redaction, and score bindings."
            ),
            "blockers_acknowledged": True,
            "reviewed_at": "2026-05-24T16:05:00Z",
        },
        "redaction_secret_scan": {
            **_common_section(
                "redaction_secret_scan_runtime_binding",
                "redaction-secret-scan",
                status="scan-reviewed",
            ),
            "secret_scan_ref": (
                "evidence://phase44/current-head-runtime-closure/redaction-scan.json"
            ),
            "secret_scan_sha256": f"sha256:{SHA256_F}",
            "secret_scan_passed": True,
            "contains_secret_values": False,
            "credential_values_recorded": False,
            "reviewed_by": "redaction-reviewer-20260524",
            "reviewed_at": "2026-05-24T16:06:00Z",
        },
    }
