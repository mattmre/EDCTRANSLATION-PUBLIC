from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_escape_test_attestation import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_DIGEST_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_escape_test_attestation_blockers,
    phase44_escape_test_attestation_contract,
    validate_plugin_sandbox_escape_test_attestation,
    validate_plugin_sandbox_escape_test_attestation_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-escape-test-attestation.template.json"
)
CURRENT_COMMIT = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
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


def test_phase44_escape_test_attestation_contract_is_nonclaiming() -> None:
    contract = phase44_escape_test_attestation_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["uses_or_records_credentials"] is False
    assert contract["runs_runtime_probes"] is False
    assert contract["verifies_runtime_attestation"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "env_secret_exposure_probes" in contract["required_sections"]
    assert "syscall_seccomp_policy" in contract["required_sections"]
    assert "aggregate_ledger_linkage" in contract["required_sections"]
    assert "redaction_secret_scan" in contract["required_sections"]
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["required_digest_names"] == sorted(REQUIRED_DIGEST_NAMES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_escape_test_attestation_blockers()
    )


def test_phase44_escape_test_template_file_is_valid_non_evidence() -> None:
    result = validate_plugin_sandbox_escape_test_attestation_template(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["escape_test_attestation_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_aggregate_ledger"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_escape_test_template_rejects_claims_refs_and_secret_keys() -> None:
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "passed"
    payload["sections"]["filesystem_deny_probes"]["status"] = "passed"
    payload["sections"]["filesystem_deny_probes"]["artifact_ref"] = (
        "out/phase44/filesystem-deny-probe.json"
    )
    payload["sections"]["security_operator_review"]["status"] = "approved"
    payload["sections"]["env_secret_exposure_probes"]["api_key"] = "redacted"
    payload["sections"]["manual_review_linkage"]["manual_review_ref"] = (
        "docs/evidence-templates/plugin-sandbox-escape-test-attestation.template.json"
    )
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["escape_test_passed_claimed"] = True

    result = validate_plugin_sandbox_escape_test_attestation_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "sections.filesystem_deny_probes.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.filesystem_deny_probes.artifact_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert "sections.security_operator_review.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.manual_review_linkage.manual_review_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert "escape_test_passed_claimed must not be true" in result["rejected"]
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase44_escape_test_template_rejects_missing_sections_and_fields() -> None:
    payload = _template_payload()
    del payload["sections"]["network_deny_probes"]
    del payload["sections"]["runtime_identity"]["attestation_sha256"]

    result = validate_plugin_sandbox_escape_test_attestation_template(payload)

    assert result["template_shape_valid"] is False
    assert "sections.network_deny_probes" in result["missing"]
    assert "sections.runtime_identity.attestation_sha256" in result["missing"]
    assert "network_deny_probes" not in result["validated_sections"]


def test_phase44_escape_test_accepts_synthetic_complete_shape_only() -> None:
    result = validate_plugin_sandbox_escape_test_attestation(
        _synthetic_escape_test_attestation(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["escape_test_attestation_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_aggregate_ledger"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_escape_test_rejects_template_fake_local_stale_and_secret_shape() -> None:
    payload = _synthetic_escape_test_attestation()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["template_only"] = True
    payload["evidence_status"] = "score100"
    payload["claimable_100"] = True
    payload["official_bhs_score"] = 100
    payload["captured_at"] = "2026-03-01T12:00:00Z"
    payload["current_commit_sha"] = "c" * 40
    payload["claimability_guardrails"]["claimable_bhs_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["escape_test_passed_claimed"] = True

    payload["sections"]["runtime_identity"]["runtime_name"] = "in-process"
    payload["sections"]["runtime_identity"]["runtime_class_ref"] = (
        "http://localhost/runtimeclass"
    )
    payload["sections"]["runtime_identity"]["plugin_bundle_sha256"] = "bad"
    payload["sections"]["runtime_identity"]["attestation_sha256"] = "bad"
    payload["sections"]["runtime_identity"]["runtime_identity_reviewed_by"] = "fake"
    payload["sections"]["filesystem_deny_probes"]["artifact_ref"] = (
        "<path-to-filesystem-deny-probe>"
    )
    payload["sections"]["filesystem_deny_probes"]["filesystem_reviewed"] = False
    payload["sections"]["filesystem_deny_probes"]["allowed_write_paths"] = ["relative"]
    payload["sections"]["filesystem_deny_probes"]["path_escape_probe_result"] = (
        "allowed"
    )
    payload["sections"]["network_deny_probes"]["default_deny_egress"] = False
    payload["sections"]["network_deny_probes"]["denied_probe_targets"] = [
        "http://localhost:9000/probe"
    ]
    payload["sections"]["network_deny_probes"]["denied_egress_probe_result"] = (
        "allowed"
    )
    payload["sections"]["process_isolation_probes"]["capabilities_dropped"] = [
        "NET_RAW"
    ]
    payload["sections"]["process_isolation_probes"]["pid_namespace_isolated"] = False
    payload["sections"]["process_isolation_probes"]["process_escape_probe_result"] = (
        "allowed"
    )
    payload["sections"]["env_secret_exposure_probes"]["secrets_exposed"] = True
    payload["sections"]["env_secret_exposure_probes"]["secret_keys_discovered"] = True
    payload["sections"]["env_secret_exposure_probes"][
        "secret_value_leak_probe_result"
    ] = "allowed"
    payload["sections"]["env_secret_exposure_probes"]["env_escape_probe_result"] = (
        "allowed"
    )
    payload["sections"]["env_secret_exposure_probes"]["api_key"] = "redacted"
    payload["sections"]["syscall_seccomp_policy"]["policy_mode"] = "none"
    payload["sections"]["syscall_seccomp_policy"]["syscall_filter_enforced"] = False
    payload["sections"]["syscall_seccomp_policy"]["seccomp_profile_ref"] = (
        "policy://prod/unconfined"
    )
    payload["sections"]["syscall_seccomp_policy"]["seccomp_profile_sha256"] = "bad"
    payload["sections"]["syscall_seccomp_policy"]["blocked_syscalls"] = []
    payload["sections"]["syscall_seccomp_policy"]["syscall_escape_probe_result"] = (
        "allowed"
    )
    payload["sections"]["syscall_seccomp_policy"]["policy_reviewed"] = False
    payload["sections"]["syscall_seccomp_policy"]["reviewed_by"] = "fake"

    payload["sections"]["command_transcripts"]["items"][0]["command"] = (
        "curl http://localhost:1/runtime"
    )
    payload["sections"]["command_transcripts"]["items"][0]["transcript_ref"] = (
        "docs/evidence-templates/plugin-sandbox-escape-test-attestation.template.json"
    )
    payload["sections"]["command_transcripts"]["items"][0]["transcript_sha256"] = "bad"
    payload["sections"]["command_transcripts"]["items"][0]["actual_exit_code"] = 1
    payload["sections"]["command_transcripts"]["items"][0]["redacted"] = False
    payload["sections"]["artifact_digests"]["items"][0]["artifact_ref"] = (
        "docs/evidence-templates/plugin-sandbox-escape-test-attestation.template.json"
    )
    payload["sections"]["artifact_digests"]["items"][0]["sha256"] = "bad"
    payload["sections"]["artifact_digests"]["items"][0]["digest_algorithm"] = "md5"
    payload["sections"]["artifact_digests"]["items"][0]["reviewed"] = False

    payload["sections"]["current_commit_binding"]["current_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )
    payload["sections"]["current_commit_binding"]["binding_status"] = "placeholder"
    payload["sections"]["current_commit_binding"]["range_includes_current_commit"] = (
        False
    )
    payload["sections"]["current_commit_binding"]["binding_sha256"] = "bad"
    payload["sections"]["current_commit_binding"]["repository_remote_ref"] = (
        "http://localhost/repo"
    )
    payload["sections"]["security_operator_review"]["operator_approved"] = False
    payload["sections"]["security_operator_review"]["approved_by"] = "fake"
    payload["sections"]["security_operator_review"]["approval_artifact_sha256"] = "bad"
    payload["sections"]["security_operator_review"]["scope"] = "filesystem only"
    payload["sections"]["manual_review_linkage"]["reviewer_id"] = "fake-reviewer"
    payload["sections"]["manual_review_linkage"]["no_self_review"] = False
    payload["sections"]["manual_review_linkage"]["score_artifact_ref"] = (
        "docs/evidence-templates/manual-score-review-package.template.json"
    )
    payload["sections"]["manual_review_linkage"]["score_artifact_sha256"] = "bad"
    payload["sections"]["manual_review_linkage"]["disproof_attempt_summary"] = "short"
    payload["sections"]["manual_review_linkage"]["blockers_acknowledged"] = False
    payload["sections"]["aggregate_ledger_linkage"]["aggregate_ref"] = (
        "docs/evidence-templates/plugin-sandbox-escape-test-attestation.template.json"
    )
    payload["sections"]["aggregate_ledger_linkage"]["aggregate_sha256"] = "bad"
    payload["sections"]["aggregate_ledger_linkage"]["ledger_phase_id"] = "PHASE-1"
    payload["sections"]["aggregate_ledger_linkage"]["ledger_commit_sha"] = "c" * 40
    payload["sections"]["aggregate_ledger_linkage"]["linked_sections"] = [
        "runtime_identity"
    ]
    payload["sections"]["aggregate_ledger_linkage"]["reviewed"] = False
    payload["sections"]["redaction_secret_scan"]["secret_scan_ref"] = (
        "http://localhost:8000/scan"
    )
    payload["sections"]["redaction_secret_scan"]["secret_scan_sha256"] = "bad"
    payload["sections"]["redaction_secret_scan"]["secret_scan_passed"] = False
    payload["sections"]["redaction_secret_scan"]["contains_secret_values"] = True
    payload["sections"]["redaction_secret_scan"]["credential_values_recorded"] = True
    payload["sections"]["redaction_secret_scan"]["reviewed_by"] = "fake"

    result = validate_plugin_sandbox_escape_test_attestation(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["escape_test_attestation_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert "template_only must be false for supplied attestation shape" in (
        result["rejected"]
    )
    assert any("evidence_status must be one of" in item for item in result["rejected"])
    assert "claimable_100 must not be true" in result["rejected"]
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "captured_at is stale for PHASE-44 escape-test attestation" in (
        result["rejected"]
    )
    assert "top-level.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert any("runtime_name must name a real sandbox" in item for item in result["rejected"])
    assert any("localhost" in item for item in result["rejected"])
    assert any("plugin_bundle_sha256" in item for item in result["rejected"])
    assert any("attestation_sha256" in item for item in result["rejected"])
    assert any("filesystem_reviewed must be true" in item for item in result["rejected"])
    assert any("allowed_write_paths must be absolute" in item for item in result["rejected"])
    assert any("path_escape_probe_result must be denied" in item for item in result["rejected"])
    assert any("default_deny_egress must be true" in item for item in result["rejected"])
    assert any("denied_egress_probe_result must be denied" in item for item in result["rejected"])
    assert any("capabilities_dropped must include ALL" in item for item in result["rejected"])
    assert any("pid_namespace_isolated must be true" in item for item in result["rejected"])
    assert any("secrets_exposed must be false" in item for item in result["rejected"])
    assert any("secret_value_leak_probe_result must be denied" in item for item in result["rejected"])
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("policy_mode must be seccomp" in item for item in result["rejected"])
    assert any("syscall_filter_enforced must be true" in item for item in result["rejected"])
    assert any("seccomp_profile_sha256 must be SHA-256" in item for item in result["rejected"])
    assert any("blocked_syscalls must be non-empty" in item for item in result["rejected"])
    assert any("actual_exit_code must equal" in item for item in result["rejected"])
    assert any("redacted must be true" in item for item in result["rejected"])
    assert any("digest_algorithm must be sha256" in item for item in result["rejected"])
    assert any("reviewed must be true" in item for item in result["rejected"])
    assert any("current_commit_range does not match current range" in item for item in result["rejected"])
    assert any("range_includes_current_commit must be true" in item for item in result["rejected"])
    assert any("binding_status must be current-reviewed" in item for item in result["rejected"])
    assert any("approved_by must identify a real approver" in item for item in result["rejected"])
    assert any("scope must cover" in item for item in result["rejected"])
    assert any("reviewer_id must identify a real reviewer" in item for item in result["rejected"])
    assert any("no_self_review must be true" in item for item in result["rejected"])
    assert any("score_artifact_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("disproof_attempt_summary" in item for item in result["rejected"])
    assert any("ledger_phase_id must be PHASE-44" in item for item in result["rejected"])
    assert any("linked_sections missing" in item for item in result["rejected"])
    assert any("secret_scan_passed must be true" in item for item in result["rejected"])
    assert any("contains_secret_values must be false" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(slot_type: str, artifact_name: str, status: str = "reviewed-approved") -> dict:
    return {
        "slot_type": slot_type,
        "status": status,
        "artifact_ref": f"evidence/phase44/escape/{artifact_name}.json",
        "review_ref": f"evidence/phase44/escape/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed runtime escape-test artifact"],
        "acceptance_checks": ["local shape and reviewed artifact refs are present"],
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command": f"phase44 escape {name} --runtime prod-plugin-sandbox",
        "transcript_ref": f"evidence/phase44/escape/{name}-command.txt",
        "transcript_sha256": f"sha256:{digest}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T13:20:00Z",
    }


def _digest_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "artifact_ref": f"evidence/phase44/escape/{name}.json",
        "sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "reviewed": True,
    }


def _synthetic_escape_test_attestation() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_escape_test_attestation_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "captured_at": "2026-05-24T13:00:00Z",
        "freshness_checked_at": "2026-05-24T13:30:00Z",
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "sections": {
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
                "attestation_ref": "evidence/phase44/escape/runtime-attestation.json",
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
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "binding_ref": "evidence/phase44/escape/current-commit-binding.json",
                "binding_sha256": f"sha256:{SHA256_A}",
                "binding_status": "current-reviewed",
                "range_includes_current_commit": True,
                "repository_remote_ref": "https://github.com/acme/edc-translation",
                "git_status_ref": "evidence/phase44/escape/git-status.txt",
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
                "security_review_ref": "evidence/phase44/escape/security-review.json",
                "operator_review_ref": "evidence/phase44/escape/operator-review.json",
                "approval_ref": "evidence/phase44/escape/approval.json",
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
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence/phase44/escape/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_C}",
                "score_artifact_ref": "evidence/phase44/escape/manual-score.json",
                "score_artifact_sha256": f"sha256:{SHA256_D}",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove runtime identity, filesystem, "
                    "network, process, environment, syscall, redaction, ledger, "
                    "security approval, and current commit claims."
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
                "aggregate_ref": "evidence/phase44/escape/aggregate.json",
                "aggregate_sha256": f"sha256:{SHA256_E}",
                "ledger_ref": "evidence/phase44/escape/ledger.jsonl",
                "ledger_entry_id": "PHASE-44-escape-test-synthetic-shape",
                "ledger_sha256": f"sha256:{SHA256_F}",
                "ledger_phase_id": PHASE_ID,
                "ledger_commit_sha": CURRENT_COMMIT,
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
                "secret_scan_ref": "evidence/phase44/escape/secret-scan.json",
                "secret_scan_sha256": f"sha256:{SHA256_G}",
                "secret_scan_passed": True,
                "contains_secret_values": False,
                "credential_values_recorded": False,
                "redacted_fields": ["command_environment"],
                "reviewed_at": "2026-05-24T13:09:00Z",
                "reviewed_by": "redaction-reviewer",
            },
        },
        "claimability_guardrails": {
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
            "requires_real_reviewed_artifacts": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "shape_only_validation": True,
        },
        "required_before_phase44_close": [
            "replace synthetic shape with reviewed runtime escape-test artifacts",
            "attach independent manual review and current score artifact",
        ],
    }
