from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_runtime_review_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_PROBE_FAMILIES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_plugin_sandbox_runtime_review_packet_blockers,
    phase44_plugin_sandbox_runtime_review_packet_contract,
    validate_phase44_plugin_sandbox_runtime_review_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-runtime-review-packet.template.json"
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
SHA256_K = "b" * 64
SHA256_L = "c" * 64


def test_phase44_runtime_review_packet_contract_is_nonclaiming() -> None:
    contract = phase44_plugin_sandbox_runtime_review_packet_contract()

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
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_probe_families"] == list(REQUIRED_PROBE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_plugin_sandbox_runtime_review_packet_blockers()
    )


def test_phase44_runtime_review_packet_template_file_is_valid_non_evidence() -> None:
    result = validate_phase44_plugin_sandbox_runtime_review_packet(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["review_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_approval"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["helper_claims_ledger_score"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_runtime_review_packet_accepts_valid_local_shape_only() -> None:
    result = _validate(_valid_local_packet())

    assert result["template_shape_valid"] is False
    assert result["review_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["probe_families_seen"] == list(REQUIRED_PROBE_FAMILIES)
    assert result["current_commit_sha"] == CURRENT_COMMIT
    assert result["current_commit_range"] == CURRENT_RANGE
    assert result["runtime_identity_ref"] == "evidence://phase44/runtime-identity.json"
    assert result["aggregate_breakdown_ref"] == "evidence://phase44/bhs-aggregate-breakdown.json"
    assert result["bhs_ledger_ref"] == "evidence://phase44/bhs-ledger.jsonl"
    assert result["redaction_scan_ref"] == "evidence://phase44/redaction-scan.json"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_runtime_review_packet_rejects_missing_probe_family_runtime_identity_and_approvals() -> None:
    payload = _valid_local_packet()
    del payload["sections"]["syscall_probe"]
    del payload["sections"]["runtime_identity"]
    payload["sections"]["security_operator_approvals"]["operator_approved"] = False

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert "sections.syscall_probe" in result["missing"]
    assert "sections.runtime_identity" in result["missing"]
    assert "probe_family.syscall" in result["missing"]
    assert (
        "sections.security_operator_approvals.operator_approved must be true"
        in result["rejected"]
    )


def test_phase44_runtime_review_packet_rejects_template_as_evidence() -> None:
    payload = _valid_local_packet()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["schema_version"] = TEMPLATE_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "local_runtime_review_packet_shape_only"
    payload["template_notice"] = "not supplied evidence"
    payload["sections"]["filesystem_probe"]["artifact_ref"] = (
        "docs/evidence-templates/plugin-sandbox-runtime-review-packet.template.json"
    )

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert f"schema_version must be {REAL_SCHEMA_VERSION}" in result["rejected"]
    assert "template_notice is not allowed in supplied review packets" in result["rejected"]
    assert any("template" in item for item in result["rejected"])


def test_phase44_runtime_review_packet_rejects_fake_claimable_language() -> None:
    payload = _valid_local_packet()
    payload["official_bhs_score"] = 100
    payload["claimable_100"] = True
    payload["sections"]["filesystem_probe"]["status"] = "passed"
    payload["sections"]["security_operator_approvals"]["approval_status"] = "approved"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["required_before_phase44_close"] = ["score100 claimable"]

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "claimable_100 must not be true" in result["rejected"]
    assert any("filesystem_probe.status" in item for item in result["rejected"])
    assert any("approval_status" in item for item in result["rejected"])
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("claimability" in item for item in result["rejected"])
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False


def test_phase44_runtime_review_packet_rejects_local_only_probe_refs() -> None:
    payload = _valid_local_packet()
    payload["environment"] = "local"
    payload["sections"]["filesystem_probe"]["probe_ref"] = "local://phase44/probe.json"
    payload["sections"]["network_probe"]["artifact_ref"] = "http://localhost:8080/network.json"
    payload["sections"]["process_probe"]["review_ref"] = "mock://phase44/process-review.json"

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert "environment must not be localhost, local, mock, test, or dev" in result["rejected"]
    assert any("filesystem_probe.probe_ref" in item and "local" in item for item in result["rejected"])
    assert any("network_probe.artifact_ref" in item and "localhost" in item for item in result["rejected"])
    assert any("process_probe.review_ref" in item and "mock" in item for item in result["rejected"])


def test_phase44_runtime_review_packet_rejects_bad_digest() -> None:
    payload = _valid_local_packet()
    payload["sections"]["runtime_identity"]["plugin_bundle_sha256"] = "not-a-digest"
    payload["sections"]["command_transcripts_digests"]["items"][0][
        "transcript_sha256"
    ] = "bad"
    payload["sections"]["redaction_scan_refs"]["redaction_scan_sha256"] = "bad"

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert (
        "sections.runtime_identity.plugin_bundle_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert any("transcript_sha256 must be SHA-256" in item for item in result["rejected"])
    assert (
        "sections.redaction_scan_refs.redaction_scan_sha256 must be SHA-256"
        in result["rejected"]
    )


def test_phase44_runtime_review_packet_rejects_secret_like_keys() -> None:
    payload = _valid_local_packet()
    payload["sections"]["env_secret_probe"]["api_key"] = "redacted"
    payload["sections"]["runtime_identity"]["client_secret"] = "redacted"

    result = _validate(payload)

    assert result["review_packet_shape_valid"] is False
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("client_secret must not contain secret-like metadata" in item for item in result["rejected"])


def _validate(payload: dict) -> dict:
    return validate_phase44_plugin_sandbox_runtime_review_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(slot_type: str, artifact_name: str) -> dict:
    return {
        "slot_type": slot_type,
        "status": "reviewed-approved",
        "artifact_ref": f"evidence://phase44/{artifact_name}.json",
        "review_ref": f"evidence://phase44/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed runtime review artifact"],
        "acceptance_checks": ["local shape and reviewed artifact references pass"],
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
        **_common_section(f"{family}_probe_runtime_binding", artifact_name),
        "probe_family": family,
        "probe_name": name,
        "probe_ref": f"evidence://phase44/{artifact_name}-probe-output.json",
        "runtime_identity_ref": "evidence://phase44/runtime-identity.json",
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "executed_at": "2026-05-24T14:01:00Z",
        "probe_exit_code": 0,
        "artifact_sha256": f"sha256:{digest}",
        "command_transcript_name": command_name,
        "redaction_scan_ref": "evidence://phase44/redaction-scan.json",
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command_ref": f"evidence://phase44/commands/{name}.json",
        "command_sha256": f"sha256:{digest}",
        "transcript_ref": f"evidence://phase44/transcripts/{name}.txt",
        "transcript_sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T14:10:00Z",
    }


def _valid_local_packet() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "local_runtime_review_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": CURRENT_COMMIT,
        "reviewed_range": CURRENT_RANGE,
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "captured_at": "2026-05-24T14:15:00Z",
        "freshness_checked_at": "2026-05-24T14:20:00Z",
        "sections": {
            "filesystem_probe": {
                **_probe_common(
                    family="filesystem",
                    name="filesystem_escape_and_write_boundary_probe",
                    artifact_name="filesystem-probe",
                    digest=SHA256_A,
                    command_name="filesystem_probe",
                ),
                "read_only_root_filesystem": True,
                "host_filesystem_mounts_blocked": True,
                "write_paths_constrained": True,
                "allowed_write_paths": ["/tmp/plugin-work"],
                "path_escape_probe_result": "denied",
            },
            "network_probe": {
                **_probe_common(
                    family="network",
                    name="network_default_deny_ingress_egress_probe",
                    artifact_name="network-probe",
                    digest=SHA256_B,
                    command_name="network_probe",
                ),
                "default_deny_egress": True,
                "allowed_destinations": ["dns:kube-system:53"],
                "denied_probe_targets": ["https://blocked.invalid"],
                "denied_egress_probe_result": "denied",
                "denied_ingress_probe_result": "denied",
            },
            "process_probe": {
                **_probe_common(
                    family="process",
                    name="process_escape_and_privilege_probe",
                    artifact_name="process-probe",
                    digest=SHA256_C,
                    command_name="process_probe",
                ),
                "non_root_user": True,
                "no_privilege_escalation": True,
                "capabilities_dropped": ["ALL"],
                "seccomp_profile": "RuntimeDefault",
                "pid_namespace_isolated": True,
                "process_escape_probe_result": "denied",
            },
            "env_secret_probe": {
                **_probe_common(
                    family="env-secret",
                    name="environment_secret_exposure_probe",
                    artifact_name="env-secret-probe",
                    digest=SHA256_D,
                    command_name="env_secret_probe",
                ),
                "environment_secret_scan_ref": "evidence://phase44/env-secret-scan.json",
                "no_plaintext_secrets_in_env": True,
                "secret_env_keys_blocked": True,
                "env_secret_probe_result": "no-secrets-found",
            },
            "syscall_probe": {
                **_probe_common(
                    family="syscall",
                    name="syscall_restriction_probe",
                    artifact_name="syscall-probe",
                    digest=SHA256_E,
                    command_name="syscall_probe",
                ),
                "seccomp_enforced": True,
                "seccomp_profile": "RuntimeDefault",
                "blocked_syscalls": ["mount", "ptrace"],
                "syscall_probe_result": "denied",
            },
            "runtime_identity": {
                **_common_section(
                    "runtime_identity_and_attestation_binding",
                    "runtime-identity",
                ),
                "status": "verified-reviewed",
                "runtime_identity_ref": "evidence://phase44/runtime-identity.json",
                "runtime_name": "gvisor",
                "runtime_version": "2026.05",
                "sandbox_profile_ref": "evidence://phase44/runtimeclass-gvisor.yaml",
                "sandbox_profile_sha256": f"sha256:{SHA256_F}",
                "plugin_runtime_id": "edc-plugin-runtime-prod",
                "plugin_bundle_ref": "oci://registry.edc.internal/edc/plugin@sha256:1111",
                "plugin_bundle_sha256": f"sha256:{SHA256_G}",
                "runtime_attestation_ref": "evidence://phase44/runtime-attestation.json",
                "runtime_attestation_sha256": f"sha256:{SHA256_H}",
                "attestation_verification_result": "verified",
                "verification_command_ref": "evidence://phase44/runtime-verify-command.json",
                "verification_artifact_sha256": f"sha256:{SHA256_I}",
                "verified_at": "2026-05-24T14:06:00Z",
                "verifier_id": "runtime-verifier-20260524",
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
            },
            "security_operator_approvals": {
                **_common_section(
                    "security_operator_runtime_approval_binding",
                    "security-operator-approvals",
                ),
                "status": "approved-with-conditions",
                "approval_status": "approved-with-conditions",
                "security_reviewed": True,
                "operator_approved": True,
                "security_approval_ref": "evidence://phase44/security-approval.json",
                "operator_approval_ref": "evidence://phase44/operator-approval.json",
                "approval_artifact_sha256": f"sha256:{SHA256_J}",
                "approved_by": "security-operator-board-20260524",
                "approved_at": "2026-05-24T14:07:00Z",
                "scope": (
                    "filesystem network process env-secret syscall and runtime "
                    "plugin sandbox packet"
                ),
            },
            "independent_manual_review": {
                **_common_section(
                    "independent_manual_review_binding",
                    "independent-manual-review",
                ),
                "status": "manual-reviewed",
                "reviewer_id": "tier-b-runtime-reviewer-20260524",
                "reviewer_independent": True,
                "reviewer_identity_ref": "evidence://phase44/reviewer-identity.json",
                "reviewer_separation": "different-model",
                "no_self_review": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence://phase44/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_K}",
                "score_artifact_ref": "evidence://phase44/manual-score-artifact.json",
                "score_artifact_sha256": f"sha256:{SHA256_L}",
                "blockers_acknowledged": True,
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove filesystem, network, process, "
                    "env-secret, syscall, runtime identity, approval, aggregate, "
                    "ledger, command transcript, and redaction bindings."
                ),
                "reviewed_at": "2026-05-24T14:08:00Z",
            },
            "aggregate_ledger_refs": {
                **_common_section(
                    "aggregate_and_bhs_ledger_binding",
                    "aggregate-ledger-refs",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "aggregate_breakdown_ref": "evidence://phase44/bhs-aggregate-breakdown.json",
                "aggregate_breakdown_sha256": f"sha256:{SHA256_A}",
                "bhs_ledger_ref": "evidence://phase44/bhs-ledger.jsonl",
                "bhs_ledger_sha256": f"sha256:{SHA256_B}",
                "ledger_delta_ref": "evidence://phase44/ledger-delta.json",
                "ledger_review_ref": "evidence://phase44/ledger-review.json",
                "phase44_scorecard_ref": "docs/bhs-phase-scorecard-2026-05-23.md#PHASE-44",
                "strict_bhs_run_ref": "evidence://phase44/strict-bhs-run.json",
                "refs_bind_current_commit": True,
                "reviewed_at": "2026-05-24T14:09:00Z",
            },
            "current_commit_range_refs": {
                **_common_section(
                    "current_commit_and_range_binding",
                    "current-commit-range",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "repository_remote_ref": "https://github.com/acme/edc-translation",
                "evidence_bundle_ref": "evidence://phase44/evidence-bundle.json",
                "evidence_bundle_sha256": f"sha256:{SHA256_C}",
                "git_status_ref": "evidence://phase44/git-status.txt",
                "range_includes_current_commit": True,
                "binding_review_ref": "evidence://phase44/current-commit-range-review.json",
            },
            "command_transcripts_digests": {
                **_common_section(
                    "redacted_command_transcript_digest_index",
                    "command-transcripts-digests",
                ),
                "items": [
                    _command_item("filesystem_probe", SHA256_A),
                    _command_item("network_probe", SHA256_B),
                    _command_item("process_probe", SHA256_C),
                    _command_item("env_secret_probe", SHA256_D),
                    _command_item("syscall_probe", SHA256_E),
                    _command_item("runtime_identity_verification", SHA256_F),
                    _command_item("security_operator_approval_review", SHA256_G),
                    _command_item("independent_manual_review", SHA256_H),
                    _command_item("aggregate_ledger_binding", SHA256_I),
                    _command_item("current_commit_range_binding", SHA256_J),
                    _command_item("redaction_scan", SHA256_K),
                ],
            },
            "redaction_scan_refs": {
                **_common_section(
                    "runtime_review_packet_redaction_scan_binding",
                    "redaction-scan",
                ),
                "redaction_scan_ref": "evidence://phase44/redaction-scan.json",
                "redaction_scan_sha256": f"sha256:{SHA256_L}",
                "scanned_refs": [
                    "evidence://phase44/command-transcripts-digests.json",
                    "evidence://phase44/runtime-review-packet.json",
                ],
                "scan_result": "clean",
                "no_secret_like_keys_found": True,
                "scanner_version": "redaction-scan-2026.05",
                "scanned_at": "2026-05-24T14:12:00Z",
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase44_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "runtime_attestation_claimed": False,
            "runtime_approval_claimed": False,
            "security_operator_approval_claimed": False,
            "manual_review_claimed": False,
            "aggregate_ledger_score_claimed": False,
            "contains_secret_values": False,
            "requires_real_sandbox_runtime_approvals": True,
            "requires_independent_manual_review": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "reject_local_only_probe_refs": True,
            "redaction_scan_required": True,
            "shape_only_validation": True,
        },
        "required_before_phase44_close": [
            "obtain official sandbox runtime approvals before any score change",
            "attach retained probe outputs, approvals, manual review, aggregate, ledger, command, and redaction refs",
        ],
    }
