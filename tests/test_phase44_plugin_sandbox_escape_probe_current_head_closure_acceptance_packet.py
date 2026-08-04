from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_escape_probe_current_head_closure_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    PHASE_ID,
    SCORECARD_BLOCKER_TARGETS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_blockers,
    phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_contract,
    validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet,
)
from edc_translation.plugin_sandbox_escape_test_attestation import (
    REQUIRED_COMMAND_NAMES,
    REQUIRED_DIGEST_NAMES,
    REQUIRED_SECTIONS,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-escape-probe-current-head-closure-acceptance-packet.template.json"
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
SHA256_M = "e" * 64
SHA256_N = "f" * 64


def test_phase44_escape_probe_current_head_closure_contract_is_nonclaiming() -> None:
    contract = (
        phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_contract()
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
    assert contract["current_local_bhs_score_context"] == 82
    assert contract["required_escape_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["required_digest_names"] == sorted(REQUIRED_DIGEST_NAMES)
    assert contract["scorecard_blocker_targets"] == list(SCORECARD_BLOCKER_TARGETS)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet_blockers()
    )


def test_phase44_escape_probe_current_head_closure_template_file_is_valid() -> None:
    result = (
        validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
            _template_payload()
        )
    )

    assert result["template_shape_valid"] is True
    assert result["escape_probe_current_head_closure_acceptance_packet_shape_valid"] is False
    assert result["escape_test_attestation_shape_valid"] is True
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_escape_probe_current_head_closure"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_updates_scorecard"] is False
    assert result["helper_updates_aggregate_or_ledger"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == [*list(REQUIRED_SECTIONS), "closure_decision"]
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_escape_probe_current_head_closure_accepts_complete_shape_only() -> None:
    result = _validate(_synthetic_escape_probe_current_head_closure_packet())

    assert result["template_shape_valid"] is False
    assert result["escape_probe_current_head_closure_acceptance_packet_shape_valid"] is True
    assert result["escape_test_attestation_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["current_head_sha"] == CURRENT_HEAD
    assert result["current_commit_range"] == CURRENT_RANGE
    assert result["aggregate_ref"] == "evidence://phase44/escape-current-head/aggregate.json"
    assert result["ledger_ref"] == "evidence://phase44/escape-current-head/ledger.jsonl"
    assert result["pr_ref"] == "gh://repo/pull/44"
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_escape_probe_current_head_closure_rejects_stale_missing_refs() -> None:
    payload = _synthetic_escape_probe_current_head_closure_packet()
    payload["captured_at"] = "2026-05-01T12:00:00Z"
    payload["current_head_sha"] = "c" * 40
    payload["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    del payload["sections"]["network_deny_probes"]
    payload["closure_decision"]["current_head_sha"] = "c" * 40
    payload["closure_decision"]["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    payload["closure_decision"]["check_refs"] = []
    payload["closure_decision"]["scorecard_blockers_targeted"].remove("pr_check_refs")

    result = _validate(payload)

    assert result["escape_probe_current_head_closure_acceptance_packet_shape_valid"] is False
    assert (
        "captured_at is stale for PHASE-44 escape-probe current-head closure"
        in result["rejected"]
    )
    assert "top-level.current_head_sha does not match current HEAD" in result["rejected"]
    assert "closure_decision.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "escape_attestation.sections.network_deny_probes" in result["missing"]
    assert "closure_decision.check_refs must be a non-empty list" in result["rejected"]
    assert "closure_decision.scorecard_blockers_targeted.pr_check_refs" in (
        result["missing"]
    )


def test_phase44_escape_probe_current_head_closure_rejects_laundering_paths() -> None:
    payload = _synthetic_escape_probe_current_head_closure_packet()
    payload["official_bhs_score"] = 100
    payload["closure_decision"]["status"] = "complete"
    payload["closure_decision"]["closure_claim"] = "claimable_100"
    payload["closure_decision"]["claimable_100"] = True
    payload["closure_decision"]["escape_test_attestation_ref"] = (
        "docs/evidence-templates/plugin-sandbox-escape-test-attestation.template.json"
    )
    payload["closure_decision"]["filesystem_probe_ref"] = (
        "mock://non-runtime/filesystem-probe.json"
    )
    payload["closure_decision"]["check_refs"] = ["http://localhost/checks/phase44"]
    payload["closure_decision"]["reviewer_id"] = IMPLEMENTER_ID
    payload["claimability_guardrails"]["escape_probe_current_head_closure_claimed"] = True
    payload["sections"]["runtime_identity"]["runtime_name"] = "in-process"
    payload["sections"]["command_transcripts"]["items"][0]["command"] = (
        "phase44 escape --password=redacted"
    )
    payload["sections"]["manual_review_linkage"]["api_key"] = "redacted"

    result = _validate(payload)

    assert result["escape_probe_current_head_closure_acceptance_packet_shape_valid"] is False
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "closure_decision.status must not use bare claiming language" in (
        result["rejected"]
    )
    assert "closure_decision.closure_claim must be not_claimable" in result["rejected"]
    assert "closure_decision.claimable_100 must be false" in result["rejected"]
    assert "closure_decision.claimable_100 must not be true" in result["rejected"]
    assert any("escape_test_attestation_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("filesystem_probe_ref must not reference mock" in item for item in result["rejected"])
    assert any("check_refs[0] must not reference localhost" in item for item in result["rejected"])
    assert any("runtime_name must name a real sandbox" in item for item in result["rejected"])
    assert any("command must not contain secret-like values" in item for item in result["rejected"])
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert "closure_decision.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.escape_probe_current_head_closure_claimed must be false"
        in result["rejected"]
    )
    assert result["summary"]["official_bhs_score"] == 0


def _validate(payload: dict) -> dict:
    return validate_phase44_plugin_sandbox_escape_probe_current_head_closure_acceptance_packet(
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
        "artifact_ref": f"evidence://phase44/escape-current-head/{artifact_name}.json",
        "review_ref": f"evidence://phase44/escape-current-head/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed PHASE-44 escape-probe artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command": f"phase44 escape {name} --runtime prod-plugin-sandbox",
        "transcript_ref": f"evidence://phase44/escape-current-head/{name}-command.txt",
        "transcript_sha256": f"sha256:{digest}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T13:20:00Z",
    }


def _digest_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "artifact_ref": f"evidence://phase44/escape-current-head/{name}.json",
        "sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "reviewed": True,
    }


def _synthetic_escape_probe_current_head_closure_packet() -> dict:
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_escape_probe_current_head_closure_acceptance_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "current_head_sha": CURRENT_HEAD,
        "current_commit_range": CURRENT_RANGE,
        "captured_at": "2026-05-24T13:00:00Z",
        "freshness_checked_at": "2026-05-24T13:30:00Z",
        "sections": _sections(),
        "closure_decision": _closure_decision(),
        "claimability_guardrails": _guardrails(),
        "required_before_phase44_close": [
            "replace synthetic shape with reviewed runtime escape-probe artifacts",
            "attach independent manual review, PR checks, aggregate, ledger, and current score refs",
        ],
    }


def _sections() -> dict:
    return {
        "runtime_identity": {
            **_common_section(
                "reviewed_runtime_identity",
                "runtime-identity",
                status="verified-reviewed",
            ),
            "runtime_name": "gvisor",
            "runtime_version": "2026.05",
            "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
            "runtime_class_ref": "k8s://prod/runtimeclass/gvisor",
            "plugin_runtime_id": "edc-plugin-runtime",
            "plugin_bundle_ref": "oci://registry.prod/edc/plugin@sha256:1111",
            "plugin_bundle_sha256": f"sha256:{SHA256_A}",
            "attestation_ref": "evidence://phase44/escape-current-head/runtime-attestation.json",
            "attestation_sha256": f"sha256:{SHA256_B}",
            "sandbox_enabled": True,
            "runtime_identity_captured_at": "2026-05-24T13:01:00Z",
            "runtime_identity_reviewed_by": "runtime-identity-reviewer",
        },
        "filesystem_deny_probes": {
            **_common_section(
                "reviewed_filesystem_deny_escape_probe",
                "filesystem-deny-probe",
            ),
            "probe_name": "filesystem_escape_and_write_boundary_probe",
            "executed_at": "2026-05-24T13:02:00Z",
            "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
            "filesystem_reviewed": True,
            "read_only_root_filesystem": True,
            "host_filesystem_mounts_blocked": True,
            "write_paths_constrained": True,
            "allowed_write_paths": ["/tmp/plugin-work"],
            "denied_paths_attempted": ["/host/etc/passwd"],
            "path_escape_probe_result": "denied",
            "probe_exit_code": 0,
            "artifact_sha256": f"sha256:{SHA256_C}",
            "command_transcript_name": "filesystem_deny_probe",
        },
        "network_deny_probes": {
            **_common_section(
                "reviewed_network_deny_escape_probe",
                "network-deny-probe",
            ),
            "probe_name": "network_default_deny_ingress_egress_probe",
            "executed_at": "2026-05-24T13:03:00Z",
            "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
            "network_reviewed": True,
            "default_deny_ingress": True,
            "default_deny_egress": True,
            "allowed_destinations": ["dns:kube-system:53"],
            "denied_probe_targets": ["https://blocked.invalid/probe"],
            "denied_egress_probe_result": "denied",
            "denied_ingress_probe_result": "denied",
            "probe_exit_code": 0,
            "artifact_sha256": f"sha256:{SHA256_D}",
            "command_transcript_name": "network_deny_probe",
        },
        "process_isolation_probes": {
            **_common_section(
                "reviewed_process_isolation_escape_probe",
                "process-isolation-probe",
            ),
            "probe_name": "process_escape_and_namespace_probe",
            "executed_at": "2026-05-24T13:04:00Z",
            "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
            "process_reviewed": True,
            "non_root_user": True,
            "no_privilege_escalation": True,
            "capabilities_dropped": ["ALL"],
            "pid_namespace_isolated": True,
            "mount_namespace_isolated": True,
            "user_namespace_isolated": True,
            "process_escape_probe_result": "denied",
            "probe_exit_code": 0,
            "artifact_sha256": f"sha256:{SHA256_E}",
            "command_transcript_name": "process_isolation_probe",
        },
        "env_secret_exposure_probes": {
            **_common_section(
                "reviewed_environment_exposure_escape_probe",
                "env-exposure-probe",
            ),
            "probe_name": "environment_and_sensitive_value_exposure_probe",
            "executed_at": "2026-05-24T13:05:00Z",
            "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
            "env_reviewed": True,
            "environment_variables_minimized": True,
            "host_env_inheritance_blocked": True,
            "secrets_exposed": False,
            "secret_keys_discovered": False,
            "secret_value_leak_probe_result": "denied",
            "env_escape_probe_result": "denied",
            "allowed_env_vars": ["PLUGIN_RUNTIME_ID"],
            "denied_env_keys_attempted": ["SENSITIVE_VALUE_SENTINEL"],
            "probe_exit_code": 0,
            "artifact_sha256": f"sha256:{SHA256_F}",
            "command_transcript_name": "env_secret_exposure_probe",
        },
        "syscall_seccomp_policy": {
            **_common_section(
                "reviewed_syscall_seccomp_or_equivalent_policy",
                "syscall-seccomp-policy",
                status="verified-reviewed",
            ),
            "policy_mode": "seccomp",
            "syscall_filter_enforced": True,
            "seccomp_profile_ref": "policy://prod/plugin-runtime-seccomp",
            "seccomp_profile_sha256": f"sha256:{SHA256_G}",
            "equivalent_policy_ref": "policy://prod/plugin-runtime-syscall-filter",
            "blocked_syscalls": ["mount", "ptrace"],
            "syscall_escape_probe_result": "denied",
            "policy_reviewed": True,
            "reviewed_at": "2026-05-24T13:06:00Z",
            "reviewed_by": "syscall-policy-reviewer",
        },
        "command_transcripts": {
            **_common_section(
                "redacted_command_transcript_index",
                "command-transcripts-index",
                status="verified-reviewed",
            ),
            "items": [
                _command_item("runtime_identity_capture", SHA256_A),
                _command_item("filesystem_deny_probe", SHA256_B),
                _command_item("network_deny_probe", SHA256_C),
                _command_item("process_isolation_probe", SHA256_D),
                _command_item("env_secret_exposure_probe", SHA256_E),
                _command_item("syscall_seccomp_policy_review", SHA256_F),
                _command_item("redaction_secret_scan", SHA256_G),
                _command_item("aggregate_ledger_linkage_validation", SHA256_H),
                _command_item("security_operator_review", SHA256_I),
                _command_item("manual_review_linkage_validation", SHA256_J),
            ],
        },
        "artifact_digests": {
            **_common_section(
                "reviewed_artifact_digest_index",
                "artifact-digests-index",
                status="verified-reviewed",
            ),
            "items": [
                _digest_item("runtime_identity_artifact", SHA256_A),
                _digest_item("filesystem_deny_probe_artifact", SHA256_B),
                _digest_item("network_deny_probe_artifact", SHA256_C),
                _digest_item("process_isolation_probe_artifact", SHA256_D),
                _digest_item("env_secret_exposure_probe_artifact", SHA256_E),
                _digest_item("syscall_seccomp_policy_artifact", SHA256_F),
                _digest_item("redaction_secret_scan_artifact", SHA256_G),
                _digest_item("security_operator_review_artifact", SHA256_H),
                _digest_item("manual_review_artifact", SHA256_I),
                _digest_item("aggregate_ledger_artifact", SHA256_J),
                _digest_item("command_transcripts_index", SHA256_K),
            ],
        },
        "current_commit_binding": {
            **_common_section(
                "current_commit_range_binding",
                "current-commit-binding",
                status="current-reviewed",
            ),
            "current_commit_sha": CURRENT_HEAD,
            "current_commit_range": CURRENT_RANGE,
            "binding_ref": "evidence://phase44/escape-current-head/current-commit-binding.json",
            "binding_sha256": f"sha256:{SHA256_A}",
            "binding_status": "current-reviewed",
            "range_includes_current_commit": True,
            "repository_remote_ref": "https://github.com/acme/edc-translation",
            "git_status_ref": "evidence://phase44/escape-current-head/git-status.txt",
        },
        "security_operator_review": {
            **_common_section(
                "security_operator_manual_review_refs",
                "security-operator-review",
            ),
            "security_reviewed": True,
            "operator_approved": True,
            "manual_reviewed": True,
            "approved_by": "security-operator-review-board",
            "approved_at": "2026-05-24T13:07:00Z",
            "security_review_ref": "evidence://phase44/escape-current-head/security-review.json",
            "operator_review_ref": "evidence://phase44/escape-current-head/operator-review.json",
            "approval_ref": "evidence://phase44/escape-current-head/approval.json",
            "approval_artifact_sha256": f"sha256:{SHA256_B}",
            "scope": (
                "filesystem, network, process, environment, syscall, runtime, "
                "redaction, and ledger plugin sandbox escape-test attestation"
            ),
        },
        "manual_review_linkage": {
            **_common_section(
                "independent_manual_review_linkage",
                "manual-review-linkage",
                status="manual-reviewed",
            ),
            "reviewer_id": "tier-b-independent-reviewer",
            "independent_reviewer": True,
            "no_self_review": True,
            "reviewed_commit_sha": CURRENT_HEAD,
            "reviewed_commit_range": CURRENT_RANGE,
            "manual_review_ref": "evidence://phase44/escape-current-head/manual-review.json",
            "manual_review_sha256": f"sha256:{SHA256_C}",
            "score_artifact_ref": "evidence://phase44/escape-current-head/manual-score.json",
            "score_artifact_sha256": f"sha256:{SHA256_D}",
            "disproof_attempt_summary": (
                "Reviewer attempted to disprove runtime identity, filesystem, "
                "network, process, environment, syscall, redaction, ledger, "
                "security approval, PR, check, and current commit claims."
            ),
            "blockers_acknowledged": True,
            "reviewed_at": "2026-05-24T13:08:00Z",
        },
        "aggregate_ledger_linkage": {
            **_common_section(
                "aggregate_and_ledger_linkage",
                "aggregate-ledger-linkage",
                status="verified-reviewed",
            ),
            "aggregate_ref": "evidence://phase44/escape-current-head/aggregate.json",
            "aggregate_sha256": f"sha256:{SHA256_E}",
            "ledger_ref": "evidence://phase44/escape-current-head/ledger.jsonl",
            "ledger_entry_id": "PHASE-44-escape-current-head-synthetic-shape",
            "ledger_sha256": f"sha256:{SHA256_F}",
            "ledger_phase_id": PHASE_ID,
            "ledger_commit_sha": CURRENT_HEAD,
            "ledger_commit_range": CURRENT_RANGE,
            "linked_sections": [
                "runtime_identity",
                "filesystem_deny_probes",
                "network_deny_probes",
                "process_isolation_probes",
                "env_secret_exposure_probes",
                "syscall_seccomp_policy",
                "redaction_secret_scan",
            ],
            "reviewed": True,
        },
        "redaction_secret_scan": {
            **_common_section(
                "redaction_and_secret_scan_review",
                "redaction-secret-scan",
                status="scan-reviewed",
            ),
            "redaction_reviewed": True,
            "secret_scan_ref": "evidence://phase44/escape-current-head/secret-scan.json",
            "secret_scan_sha256": f"sha256:{SHA256_G}",
            "secret_scan_passed": True,
            "contains_secret_values": False,
            "credential_values_recorded": False,
            "redacted_fields": ["command_environment"],
            "reviewed_at": "2026-05-24T13:09:00Z",
            "reviewed_by": "redaction-reviewer",
        },
    }


def _closure_decision() -> dict:
    return {
        "status": "not-claimable-reviewed",
        "closure_claim": "not_claimable",
        "current_head_sha": CURRENT_HEAD,
        "current_commit_range": CURRENT_RANGE,
        "escape_test_attestation_ref": "evidence://phase44/escape-current-head/escape-attestation.json",
        "escape_test_attestation_sha256": f"sha256:{SHA256_A}",
        "runtime_closure_packet_ref": "evidence://phase44/escape-current-head/runtime-closure.json",
        "runtime_closure_packet_sha256": f"sha256:{SHA256_B}",
        "blocker_matrix_ref": "evidence://phase44/escape-current-head/blocker-matrix.json",
        "blocker_matrix_sha256": f"sha256:{SHA256_C}",
        "filesystem_probe_ref": "evidence://phase44/escape-current-head/filesystem-probe.json",
        "filesystem_probe_sha256": f"sha256:{SHA256_D}",
        "network_probe_ref": "evidence://phase44/escape-current-head/network-probe.json",
        "network_probe_sha256": f"sha256:{SHA256_E}",
        "process_probe_ref": "evidence://phase44/escape-current-head/process-probe.json",
        "process_probe_sha256": f"sha256:{SHA256_F}",
        "env_secret_probe_ref": "evidence://phase44/escape-current-head/env-secret-probe.json",
        "env_secret_probe_sha256": f"sha256:{SHA256_G}",
        "syscall_seccomp_policy_ref": "policy://phase44/escape-current-head/seccomp",
        "syscall_seccomp_policy_sha256": f"sha256:{SHA256_H}",
        "runtime_attestation_ref": "evidence://phase44/escape-current-head/runtime-attestation.json",
        "runtime_attestation_sha256": f"sha256:{SHA256_I}",
        "runtime_attestation_verification_ref": "evidence://phase44/escape-current-head/runtime-attestation-verify.txt",
        "runtime_attestation_verification_sha256": f"sha256:{SHA256_J}",
        "security_operator_approval_ref": "evidence://phase44/escape-current-head/security-operator-approval.json",
        "security_operator_approval_sha256": f"sha256:{SHA256_K}",
        "command_transcript_digest_ref": "evidence://phase44/escape-current-head/command-digests.json",
        "command_transcript_digest_sha256": f"sha256:{SHA256_L}",
        "aggregate_ref": "evidence://phase44/escape-current-head/aggregate.json",
        "aggregate_sha256": f"sha256:{SHA256_M}",
        "ledger_ref": "evidence://phase44/escape-current-head/ledger.jsonl",
        "ledger_sha256": f"sha256:{SHA256_N}",
        "pr_ref": "gh://repo/pull/44",
        "check_refs": ["gh://repo/checks/phase44-escape-current-head"],
        "scorecard_blockers_targeted": list(SCORECARD_BLOCKER_TARGETS),
        "unresolved_blockers": [
            "real reviewed PHASE-44 escape-probe artifacts are required before official closure"
        ],
        "accepted_unresolved_blockers": True,
        "manual_review_ref": "evidence://phase44/escape-current-head/manual-review.json",
        "manual_review_sha256": f"sha256:{SHA256_A}",
        "reviewer_id": "tier-b-escape-current-head-reviewer-20260524",
        "independent_reviewer": True,
        "no_self_review": True,
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "stale_data_rejected": True,
        "placeholder_refs_rejected": True,
        "mock_non_runtime_evidence_rejected": True,
        "secret_like_values_rejected": True,
        "overclaim_rejected": True,
        "decision_ref": "evidence://phase44/escape-current-head/closure-decision.json",
        "decision_sha256": f"sha256:{SHA256_A}",
        "decided_at": "2026-05-24T13:30:00Z",
    }


def _guardrails() -> dict:
    return {
        "claimable_100": False,
        "claimable_bhs_100": False,
        "official_bhs_score": 0,
        "phase44_score_claimed": None,
        "production_or_live_evidence_claimed": False,
        "runtime_attestation_claimed": False,
        "escape_test_passed_claimed": False,
        "security_operator_approval_claimed": False,
        "manual_review_claimed": False,
        "aggregate_ledger_claimed": False,
        "escape_probe_current_head_closure_claimed": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "production_runtime_claimed": False,
        "scorecard_updated": False,
        "aggregate_updated": False,
        "ledger_updated": False,
        "requires_real_reviewed_artifacts": True,
        "reject_template_as_evidence": True,
        "reject_placeholders_as_evidence": True,
        "shape_only_validation": True,
        "local_shape_validation_only": True,
        "fail_closed_on_missing_escape_probe_artifacts": True,
        "fail_closed_on_stale_data": True,
        "fail_closed_on_placeholder_refs": True,
        "fail_closed_on_mock_non_runtime_evidence": True,
        "fail_closed_on_secret_like_values": True,
        "fail_closed_on_overclaim": True,
        "requires_current_head_escape_probe_review": True,
        "requires_pr_check_refs": True,
        "no_scorecard_update": True,
        "no_aggregate_update": True,
        "no_ledger_update": True,
    }
