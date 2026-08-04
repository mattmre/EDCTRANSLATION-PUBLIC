from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_policy_acceptance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_PROBE_FAMILIES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_plugin_sandbox_policy_acceptance_packet_blockers,
    phase44_plugin_sandbox_policy_acceptance_packet_contract,
    validate_phase44_plugin_sandbox_policy_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-policy-acceptance-packet.template.json"
)
CURRENT_COMMIT = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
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


def test_phase44_policy_acceptance_packet_contract_metadata_is_nonclaiming() -> None:
    contract = phase44_plugin_sandbox_policy_acceptance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_name"] == "Brutal Honesty Kit"
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["runs_runtime_probes"] is False
    assert contract["verifies_runtime_attestation"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_probe_families"] == list(REQUIRED_PROBE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_plugin_sandbox_policy_acceptance_packet_blockers()
    )


def test_phase44_policy_acceptance_template_file_is_valid_non_evidence() -> None:
    result = validate_phase44_plugin_sandbox_policy_acceptance_packet(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["policy_acceptance_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_policy_acceptance"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_aggregate_ledger"] is False
    assert result["helper_claims_pr_checks"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_policy_acceptance_accepts_synthetic_complete_shape_only() -> None:
    result = _validate(_synthetic_policy_acceptance_packet())

    assert result["template_shape_valid"] is False
    assert result["policy_acceptance_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["probe_families_seen"] == list(REQUIRED_PROBE_FAMILIES)
    assert result["current_commit_sha"] == CURRENT_COMMIT
    assert result["current_commit_range"] == CURRENT_RANGE
    assert result["pr_ref"] == "gh://repo/pull/44"
    assert result["aggregate_ref"] == "evidence://phase44/policy/aggregate.json"
    assert result["ledger_ref"] == "evidence://phase44/policy/bhs-ledger.jsonl"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_policy_acceptance_rejects_stale_and_mismatched_commit() -> None:
    payload = _synthetic_policy_acceptance_packet()
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["current_commit_sha"] = "c" * 40
    payload["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    payload["sections"]["current_commit_binding"]["current_commit_sha"] = "c" * 40
    payload["sections"]["current_commit_binding"]["current_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )
    payload["sections"]["aggregate_ledger_binding"]["ledger_commit_sha"] = "c" * 40
    payload["sections"]["aggregate_ledger_binding"]["ledger_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )
    payload["sections"]["manual_review_artifacts"]["reviewed_commit_sha"] = "c" * 40
    payload["sections"]["manual_review_artifacts"]["reviewed_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )

    result = _validate(payload)

    assert result["policy_acceptance_packet_shape_valid"] is False
    assert "captured_at is stale for PHASE-44 policy acceptance packet" in (
        result["rejected"]
    )
    assert "top-level.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert any(
        "current_commit_binding.current_commit_sha does not match current HEAD" in item
        for item in result["rejected"]
    )
    assert any(
        "aggregate_ledger_binding.current_commit_range does not match current range"
        in item
        for item in result["rejected"]
    )
    assert any(
        "manual_review_artifacts.current_commit_sha does not match current HEAD"
        in item
        for item in result["rejected"]
    )


def test_phase44_policy_acceptance_rejects_placeholder_local_and_dev_proof_refs() -> None:
    payload = _synthetic_policy_acceptance_packet()
    payload["environment"] = "local"
    payload["sections"]["filesystem_escape_probes"]["artifact_ref"] = (
        "<path-to-filesystem-proof>"
    )
    payload["sections"]["network_escape_probes"]["runtime_environment_ref"] = (
        "local://phase44/runtime"
    )
    payload["sections"]["runtime_attestation_verification"]["attestation_ref"] = (
        "docs/evidence-templates/plugin-sandbox-policy-acceptance-packet.template.json"
    )
    payload["sections"]["pr_check_refs"]["pr_url"] = "http://localhost/pr/44"
    payload["sections"]["pr_check_refs"]["check_run_refs"][0] = (
        "dev-only://phase44/check"
    )

    result = _validate(payload)

    assert result["policy_acceptance_packet_shape_valid"] is False
    assert "environment must not be localhost, local, mock, test, or dev" in (
        result["rejected"]
    )
    assert any("filesystem_escape_probes.artifact_ref" in item for item in result["rejected"])
    assert any("network_escape_probes.runtime_environment_ref" in item for item in result["rejected"])
    assert any("attestation_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("pr_check_refs.pr_url" in item and "localhost" in item for item in result["rejected"])
    assert any("check_run_refs[0]" in item and "dev" in item for item in result["rejected"])


def test_phase44_policy_acceptance_rejects_missing_probe_families() -> None:
    payload = _synthetic_policy_acceptance_packet()
    del payload["sections"]["network_escape_probes"]
    payload["sections"]["process_escape_probes"]["probe_family"] = "filesystem"

    result = _validate(payload)

    assert result["policy_acceptance_packet_shape_valid"] is False
    assert "sections.network_escape_probes" in result["missing"]
    assert "required_probe_families.network" in result["missing"]
    assert "required_probe_families.process" in result["missing"]
    assert any(
        "process_escape_probes.probe_family must be process" in item
        for item in result["rejected"]
    )


def test_phase44_policy_acceptance_rejects_secret_like_keys() -> None:
    payload = _synthetic_policy_acceptance_packet()
    payload["sections"]["filesystem_escape_probes"]["api_key"] = "redacted"
    payload["sections"]["runtime_attestation_verification"]["client_secret"] = "redacted"

    result = _validate(payload)

    assert result["policy_acceptance_packet_shape_valid"] is False
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("client_secret must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase44_policy_acceptance_rejects_score_100_overclaim() -> None:
    payload = _synthetic_policy_acceptance_packet()
    payload["official_bhs_score"] = 100
    payload["claimable_100"] = True
    payload["policy_acceptance_claimed"] = True
    payload["sections"]["filesystem_escape_probes"]["status"] = "passed"
    payload["sections"]["network_escape_probes"]["denied_egress_probe_result"] = (
        "validated"
    )
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["required_before_phase44_close"] = ["score100 is available"]

    result = _validate(payload)

    assert result["policy_acceptance_packet_shape_valid"] is False
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "claimable_100 must not be true" in result["rejected"]
    assert "policy_acceptance_claimed must not be true" in result["rejected"]
    assert any("filesystem_escape_probes.status" in item for item in result["rejected"])
    assert any("denied_egress_probe_result" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("must not claim BHS 100" in item for item in result["rejected"])
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase44_plugin_sandbox_policy_acceptance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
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
        "artifact_ref": f"evidence://phase44/policy/{artifact_name}.json",
        "review_ref": f"evidence://phase44/policy/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed PHASE-44 policy acceptance artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _probe_common(
    *,
    family: str,
    name: str,
    artifact_name: str,
    digest: str,
    command_name: str,
) -> dict:
    return {
        **_common_section(f"{family}_policy_acceptance_probe", artifact_name),
        "probe_family": family,
        "probe_name": name,
        "executed_at": "2026-05-24T15:00:00Z",
        "runtime_environment_ref": "k8s://production/plugin-sandbox-runtime",
        "probe_exit_code": 0,
        "artifact_sha256": f"sha256:{digest}",
        "command_transcript_name": command_name,
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase44/policy/commands/{name}.json",
        "command_sha256": f"sha256:{digest}",
        "transcript_ref": f"evidence://phase44/policy/transcripts/{name}.txt",
        "transcript_sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T15:10:00Z",
    }


def _synthetic_policy_acceptance_packet() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_policy_acceptance_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "captured_at": "2026-05-24T15:00:00Z",
        "freshness_checked_at": "2026-05-24T15:30:00Z",
        "sections": {
            "filesystem_escape_probes": {
                **_probe_common(
                    family="filesystem",
                    name="filesystem_escape_policy_acceptance_probe",
                    artifact_name="filesystem-escape-probe",
                    digest=SHA256_A,
                    command_name="filesystem_escape_probe",
                ),
                "read_only_root_filesystem": True,
                "host_filesystem_mounts_blocked": True,
                "write_paths_constrained": True,
                "allowed_write_paths": ["/tmp/plugin-work"],
                "denied_paths_attempted": ["/host/etc/passwd"],
                "path_escape_probe_result": "denied",
            },
            "network_escape_probes": {
                **_probe_common(
                    family="network",
                    name="network_escape_policy_acceptance_probe",
                    artifact_name="network-escape-probe",
                    digest=SHA256_B,
                    command_name="network_escape_probe",
                ),
                "default_deny_ingress": True,
                "default_deny_egress": True,
                "allowed_destinations": ["dns:kube-system:53"],
                "denied_probe_targets": ["https://blocked.invalid/probe"],
                "denied_egress_probe_result": "denied",
                "denied_ingress_probe_result": "denied",
            },
            "process_escape_probes": {
                **_probe_common(
                    family="process",
                    name="process_escape_policy_acceptance_probe",
                    artifact_name="process-escape-probe",
                    digest=SHA256_C,
                    command_name="process_escape_probe",
                ),
                "non_root_user": True,
                "no_privilege_escalation": True,
                "capabilities_dropped": ["ALL"],
                "pid_namespace_isolated": True,
                "mount_namespace_isolated": True,
                "process_escape_probe_result": "denied",
            },
            "env_secret_escape_probes": {
                **_probe_common(
                    family="env-secret",
                    name="env_secret_escape_policy_acceptance_probe",
                    artifact_name="env-secret-escape-probe",
                    digest=SHA256_D,
                    command_name="env_secret_escape_probe",
                ),
                "environment_variables_minimized": True,
                "host_env_inheritance_blocked": True,
                "secret_values_exposed": False,
                "secret_key_material_recorded": False,
                "env_secret_escape_probe_result": "no-secrets-found",
                "allowed_env_vars": ["PLUGIN_RUNTIME_ID"],
                "denied_env_keys_attempted": ["SENSITIVE_VALUE_SENTINEL"],
            },
            "syscall_seccomp_policy": {
                **_common_section(
                    "syscall_seccomp_policy_acceptance",
                    "syscall-seccomp-policy",
                    status="policy-reviewed",
                ),
                "probe_family": "syscall-seccomp",
                "policy_mode": "seccomp",
                "syscall_filter_enforced": True,
                "seccomp_profile_ref": "policy://production/plugin-runtime-seccomp",
                "seccomp_profile_sha256": f"sha256:{SHA256_E}",
                "equivalent_policy_ref": "policy://production/plugin-runtime-filter",
                "blocked_syscalls": ["mount", "ptrace"],
                "syscall_escape_probe_result": "denied",
                "policy_reviewed": True,
                "reviewed_at": "2026-05-24T15:01:00Z",
                "reviewed_by": "syscall-policy-reviewer-20260524",
            },
            "runtime_attestation_verification": {
                **_common_section(
                    "runtime_attestation_policy_acceptance",
                    "runtime-attestation-verification",
                    status="verified-reviewed",
                ),
                "runtime_name": "gvisor",
                "runtime_version": "2026.05",
                "sandbox_profile_ref": "k8s://production/runtimeclass/gvisor",
                "sandbox_profile_sha256": f"sha256:{SHA256_F}",
                "plugin_runtime_id": "edc-plugin-runtime-prod",
                "plugin_bundle_ref": "oci://registry.prod/edc/plugin@sha256:1111",
                "plugin_bundle_sha256": f"sha256:{SHA256_G}",
                "attestation_ref": "evidence://phase44/policy/runtime-attestation.json",
                "attestation_sha256": f"sha256:{SHA256_H}",
                "verification_command_ref": (
                    "evidence://phase44/policy/runtime-attestation-verify.json"
                ),
                "verification_artifact_sha256": f"sha256:{SHA256_I}",
                "attestation_verification_result": "verified",
                "verified_at": "2026-05-24T15:02:00Z",
                "verifier_id": "runtime-verifier-20260524",
            },
            "security_operator_approval": {
                **_common_section(
                    "security_operator_policy_acceptance",
                    "security-operator-approval",
                ),
                "status": "reviewed-approved",
                "security_reviewed": True,
                "operator_approved": True,
                "approved_by": "security-operator-board-20260524",
                "approved_at": "2026-05-24T15:03:00Z",
                "security_approval_ref": "evidence://phase44/policy/security-approval.json",
                "operator_approval_ref": "evidence://phase44/policy/operator-approval.json",
                "approval_artifact_sha256": f"sha256:{SHA256_J}",
                "scope": "filesystem network process env-secret syscall runtime policy acceptance",
            },
            "command_transcript_digest_package": {
                **_common_section(
                    "redacted_command_transcript_digest_package",
                    "command-transcript-digest-package",
                    status="verified-reviewed",
                ),
                "items": [
                    _command_item("filesystem_escape_probe", SHA256_A),
                    _command_item("network_escape_probe", SHA256_B),
                    _command_item("process_escape_probe", SHA256_C),
                    _command_item("env_secret_escape_probe", SHA256_D),
                    _command_item("syscall_seccomp_policy_review", SHA256_E),
                    _command_item("runtime_attestation_verification", SHA256_F),
                    _command_item("security_operator_approval_review", SHA256_G),
                    _command_item("current_commit_binding", SHA256_H),
                    _command_item("aggregate_ledger_binding", SHA256_I),
                    _command_item("pr_check_review", SHA256_J),
                    _command_item("manual_review_artifact_review", SHA256_K),
                    _command_item("redaction_secret_scan", SHA256_L),
                ],
            },
            "current_commit_binding": {
                **_common_section(
                    "current_commit_policy_acceptance_binding",
                    "current-commit-binding",
                    status="current-reviewed",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "binding_ref": "evidence://phase44/policy/current-commit-binding.json",
                "binding_sha256": f"sha256:{SHA256_A}",
                "binding_status": "current-reviewed",
                "repository_remote_ref": "https://github.com/mattmre/EDC_TRANSLATION",
                "git_status_ref": "evidence://phase44/policy/git-status.txt",
                "range_includes_current_commit": True,
            },
            "aggregate_ledger_binding": {
                **_common_section(
                    "aggregate_ledger_policy_acceptance_binding",
                    "aggregate-ledger-binding",
                    status="verified-reviewed",
                ),
                "aggregate_ref": "evidence://phase44/policy/aggregate.json",
                "aggregate_sha256": f"sha256:{SHA256_B}",
                "ledger_ref": "evidence://phase44/policy/bhs-ledger.jsonl",
                "ledger_entry_id": "PHASE-44-policy-acceptance-synthetic-shape",
                "ledger_sha256": f"sha256:{SHA256_C}",
                "ledger_phase_id": PHASE_ID,
                "ledger_commit_sha": CURRENT_COMMIT,
                "ledger_commit_range": CURRENT_RANGE,
                "linked_sections": [
                    "filesystem_escape_probes",
                    "network_escape_probes",
                    "process_escape_probes",
                    "env_secret_escape_probes",
                    "syscall_seccomp_policy",
                    "runtime_attestation_verification",
                    "security_operator_approval",
                    "pr_check_refs",
                    "manual_review_artifacts",
                ],
                "reviewed": True,
            },
            "pr_check_refs": {
                **_common_section(
                    "pr_check_policy_acceptance_binding",
                    "pr-check-refs",
                    status="current-reviewed",
                ),
                "pr_ref": "gh://repo/pull/44",
                "pr_url": "https://example.invalid/pr/44",
                "check_run_refs": [
                    "gh://repo/checks/phase44"
                ],
                "required_checks": ["pytest-phase44-policy"],
                "failed_or_pending_checks_acknowledged": True,
                "reviewed_at": "2026-05-24T15:04:00Z",
            },
            "manual_review_artifacts": {
                **_common_section(
                    "manual_review_policy_acceptance_binding",
                    "manual-review-artifacts",
                    status="manual-reviewed",
                ),
                "reviewer_id": "tier-b-policy-reviewer-20260524",
                "independent_reviewer": True,
                "no_self_review": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence://phase44/policy/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_D}",
                "score_artifact_ref": "evidence://phase44/policy/manual-score.json",
                "score_artifact_sha256": f"sha256:{SHA256_E}",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove filesystem, network, process, "
                    "environment, syscall, runtime, approval, PR, aggregate, "
                    "ledger, command transcript, redaction, and score bindings."
                ),
                "blockers_acknowledged": True,
                "reviewed_at": "2026-05-24T15:05:00Z",
            },
            "redaction_secret_scan": {
                **_common_section(
                    "redaction_secret_scan_policy_acceptance_binding",
                    "redaction-secret-scan",
                    status="scan-reviewed",
                ),
                "secret_scan_ref": "evidence://phase44/policy/redaction-scan.json",
                "secret_scan_sha256": f"sha256:{SHA256_F}",
                "secret_scan_passed": True,
                "contains_secret_values": False,
                "credential_values_recorded": False,
                "reviewed_by": "redaction-reviewer-20260524",
                "reviewed_at": "2026-05-24T15:06:00Z",
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase44_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "runtime_attestation_claimed": False,
            "policy_acceptance_claimed": False,
            "security_operator_approval_claimed": False,
            "manual_review_claimed": False,
            "aggregate_ledger_score_claimed": False,
            "pr_checks_claimed": False,
            "contains_secret_values": False,
            "requires_real_reviewed_artifacts": True,
            "requires_real_policy_acceptance": True,
            "requires_pr_check_refs": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "reject_local_dev_refs": True,
            "shape_only_validation": True,
        },
        "required_before_phase44_close": [
            "attach reviewed runtime policy artifacts before closure",
            "attach independent review, aggregate, ledger, PR, check, command, and redaction refs before closure",
        ],
    }
