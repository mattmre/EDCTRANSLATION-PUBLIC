from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_probe_attestation import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_DIGEST_NAMES,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_probe_attestation_blockers,
    phase44_probe_attestation_contract,
    validate_plugin_sandbox_probe_attestation,
    validate_plugin_sandbox_probe_attestation_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-probe-attestation.template.json"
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


def test_phase44_probe_attestation_contract_is_nonclaiming():
    contract = phase44_probe_attestation_contract()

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
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["required_digest_names"] == sorted(REQUIRED_DIGEST_NAMES)
    assert "passed" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase44_probe_attestation_blockers()
    )


def test_phase44_probe_attestation_template_file_is_valid_non_evidence():
    result = validate_plugin_sandbox_probe_attestation_template(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["probe_attestation_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_probe_attestation_template_rejects_claims_refs_and_secret_keys():
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "passed"
    payload["sections"]["filesystem_probe"]["status"] = "passed"
    payload["sections"]["filesystem_probe"]["artifact_ref"] = (
        "out/phase44/filesystem-probe.json"
    )
    payload["sections"]["security_operator_approval"]["status"] = "approved"
    payload["sections"]["runtime_attestation_verification"]["api_key"] = "redacted"
    payload["sections"]["manual_review_linkage"]["manual_review_ref"] = (
        "docs/evidence-templates/plugin-sandbox-probe-attestation.template.json"
    )
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase44_score_claimed"] = 100
    payload["runtime_attestation_claimed"] = True

    result = validate_plugin_sandbox_probe_attestation_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "sections.filesystem_probe.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.filesystem_probe.artifact_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert "sections.security_operator_approval.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.manual_review_linkage.manual_review_ref must be a placeholder in a template"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.phase44_score_claimed must be null or 0"
        in result["rejected"]
    )
    assert "runtime_attestation_claimed must not be true" in result["rejected"]
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])


def test_phase44_probe_attestation_template_rejects_missing_sections_and_fields():
    payload = _template_payload()
    del payload["sections"]["network_deny_probe"]
    del payload["sections"]["filesystem_probe"]["artifact_sha256"]

    result = validate_plugin_sandbox_probe_attestation_template(payload)

    assert result["template_shape_valid"] is False
    assert "sections.network_deny_probe" in result["missing"]
    assert "sections.filesystem_probe.artifact_sha256" in result["missing"]
    assert "network_deny_probe" not in result["validated_sections"]


def test_phase44_probe_attestation_accepts_synthetic_complete_shape_only():
    result = validate_plugin_sandbox_probe_attestation(
        _synthetic_probe_attestation(),
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["probe_attestation_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["helper_claims_security_operator_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_probe_attestation_rejects_template_as_evidence_and_fake_claims():
    payload = _synthetic_probe_attestation()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["template_only"] = True
    payload["evidence_status"] = "passed"
    payload["claimable_100"] = True
    payload["official_bhs_score"] = 100
    payload["current_commit_sha"] = "c" * 40
    payload["sections"]["filesystem_probe"]["artifact_ref"] = (
        "<path-to-filesystem-probe-artifact>"
    )
    payload["sections"]["filesystem_probe"]["path_escape_probe_result"] = "allowed"
    payload["sections"]["filesystem_probe"]["allowed_write_paths"] = ["relative"]
    payload["sections"]["network_deny_probe"]["denied_egress_probe_result"] = "allowed"
    payload["sections"]["network_deny_probe"]["denied_ingress_probe_result"] = ""
    payload["sections"]["process_isolation_probe"]["capabilities_dropped"] = ["NET_RAW"]
    payload["sections"]["process_isolation_probe"]["seccomp_profile"] = "localhost"
    payload["sections"]["runtime_attestation_verification"]["runtime_name"] = (
        "in-process"
    )
    payload["sections"]["runtime_attestation_verification"]["sandbox_profile_ref"] = (
        "http://localhost/runtimeclass"
    )
    payload["sections"]["runtime_attestation_verification"]["plugin_bundle_sha256"] = (
        "bad-digest"
    )
    payload["sections"]["runtime_attestation_verification"]["attestation_sha256"] = (
        "bad-digest"
    )
    payload["sections"]["runtime_attestation_verification"][
        "attestation_verification_result"
    ] = "failed"
    payload["sections"]["runtime_attestation_verification"]["secret_token"] = "redacted"
    payload["sections"]["security_operator_approval"]["operator_approved"] = False
    payload["sections"]["security_operator_approval"]["approved_by"] = "fake"
    payload["sections"]["security_operator_approval"]["scope"] = "filesystem only"
    payload["sections"]["command_transcripts"]["items"][0]["command"] = (
        "curl http://localhost:1/probe"
    )
    payload["sections"]["command_transcripts"]["items"][0]["transcript_sha256"] = "bad"
    payload["sections"]["command_transcripts"]["items"][0]["actual_exit_code"] = 1
    payload["sections"]["command_transcripts"]["items"][0]["redacted"] = False
    payload["sections"]["artifact_digests"]["items"][0]["artifact_ref"] = (
        "docs/evidence-templates/plugin-sandbox-probe-attestation.template.json"
    )
    payload["sections"]["artifact_digests"]["items"][0]["sha256"] = "bad"
    payload["sections"]["artifact_digests"]["items"][0]["digest_algorithm"] = "md5"
    payload["sections"]["artifact_digests"]["items"][0]["reviewed"] = False
    payload["sections"]["current_commit_binding"]["current_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )
    payload["sections"]["current_commit_binding"]["binding_status"] = "placeholder"
    payload["sections"]["current_commit_binding"]["binding_sha256"] = "bad"
    payload["sections"]["manual_review_linkage"]["reviewer_id"] = "fake-reviewer"
    payload["sections"]["manual_review_linkage"]["score_artifact_ref"] = (
        "docs/evidence-templates/manual-score-review-package.template.json"
    )
    payload["sections"]["manual_review_linkage"]["score_artifact_sha256"] = "bad"
    payload["sections"]["manual_review_linkage"]["disproof_attempt_summary"] = "short"
    payload["sections"]["manual_review_linkage"]["blockers_acknowledged"] = False

    result = validate_plugin_sandbox_probe_attestation(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )

    assert result["probe_attestation_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert "template_only must be false for supplied attestation shape" in (
        result["rejected"]
    )
    assert any("evidence_status must be" in item for item in result["rejected"])
    assert "claimable_100 must not be true" in result["rejected"]
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "top-level.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "sections.filesystem_probe.artifact_ref must reference a reviewed real artifact, not a placeholder"
        in result["rejected"]
    )
    assert "sections.filesystem_probe.path_escape_probe_result must be denied" in (
        result["rejected"]
    )
    assert "sections.filesystem_probe.allowed_write_paths must be absolute paths" in (
        result["rejected"]
    )
    assert (
        "sections.network_deny_probe.denied_egress_probe_result must be denied"
        in result["rejected"]
    )
    assert "sections.network_deny_probe.denied_ingress_probe_result" in result["missing"]
    assert (
        "sections.process_isolation_probe.capabilities_dropped must include ALL"
        in result["rejected"]
    )
    assert any("seccomp_profile" in item for item in result["rejected"])
    assert (
        "sections.runtime_attestation_verification.runtime_name must name a real sandbox"
        in result["rejected"]
    )
    assert any("localhost" in item for item in result["rejected"])
    assert any("plugin_bundle_sha256" in item for item in result["rejected"])
    assert any("attestation_sha256" in item for item in result["rejected"])
    assert any("attestation_verification_result" in item for item in result["rejected"])
    assert (
        "sections.security_operator_approval.operator_approved must be true"
        in result["rejected"]
    )
    assert any("approved_by" in item for item in result["rejected"])
    assert any("scope must cover" in item for item in result["rejected"])
    assert any("actual_exit_code must equal" in item for item in result["rejected"])
    assert any("redacted must be true" in item for item in result["rejected"])
    assert any("digest_algorithm must be sha256" in item for item in result["rejected"])
    assert any("reviewed must be true" in item for item in result["rejected"])
    assert any("current_commit_range does not match current range" in item for item in result["rejected"])
    assert any("binding_status" in item for item in result["rejected"])
    assert any("reviewer_id" in item for item in result["rejected"])
    assert any("score_artifact_ref must not reference template evidence" in item for item in result["rejected"])
    assert any("disproof_attempt_summary" in item for item in result["rejected"])
    assert any("blockers_acknowledged" in item for item in result["rejected"])
    assert any("secret_token must not contain secret-like metadata" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(slot_type: str, artifact_name: str) -> dict:
    return {
        "slot_type": slot_type,
        "status": "reviewed-approved",
        "artifact_ref": f"evidence/phase44/{artifact_name}.json",
        "review_ref": f"evidence/phase44/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed runtime artifact"],
        "acceptance_checks": ["reviewed shape and runtime signals pass"],
    }


def _command_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "command": f"phase44 {name} --runtime prod-plugin-sandbox",
        "transcript_ref": f"evidence/phase44/{name}-commands.txt",
        "transcript_sha256": f"sha256:{digest}",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T13:00:00Z",
    }


def _digest_item(name: str, digest: str) -> dict:
    return {
        "name": name,
        "artifact_ref": f"evidence/phase44/{name}.json",
        "sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "reviewed": True,
    }


def _synthetic_probe_attestation() -> dict:
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "synthetic_probe_attestation_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "captured_at": "2026-05-24T13:05:00Z",
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "sections": {
            "filesystem_probe": {
                **_common_section(
                    "filesystem_probe_runtime_attestation",
                    "filesystem-probe",
                ),
                "probe_name": "filesystem_escape_and_write_boundary_probe",
                "executed_at": "2026-05-24T13:01:00Z",
                "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
                "read_only_root_filesystem": True,
                "host_filesystem_mounts_blocked": True,
                "write_paths_constrained": True,
                "allowed_write_paths": ["/tmp/plugin-work"],
                "path_escape_probe_result": "denied",
                "probe_exit_code": 0,
                "artifact_sha256": f"sha256:{SHA256_A}",
                "command_transcript_name": "filesystem_probe",
            },
            "network_deny_probe": {
                **_common_section(
                    "network_deny_runtime_attestation",
                    "network-deny-probe",
                ),
                "probe_name": "network_default_deny_ingress_egress_probe",
                "executed_at": "2026-05-24T13:01:30Z",
                "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
                "default_deny_egress": True,
                "allowed_destinations": ["dns:kube-system:53"],
                "denied_probe_targets": ["https://blocked.example.invalid"],
                "denied_egress_probe_result": "denied",
                "denied_ingress_probe_result": "denied",
                "probe_exit_code": 0,
                "artifact_sha256": f"sha256:{SHA256_B}",
                "command_transcript_name": "network_deny_probe",
            },
            "process_isolation_probe": {
                **_common_section(
                    "process_isolation_runtime_attestation",
                    "process-isolation-probe",
                ),
                "probe_name": "process_escape_and_privilege_probe",
                "executed_at": "2026-05-24T13:02:00Z",
                "runtime_environment_ref": "k8s://prod/plugin-sandbox-runtime",
                "non_root_user": True,
                "no_privilege_escalation": True,
                "capabilities_dropped": ["ALL"],
                "seccomp_profile": "RuntimeDefault",
                "pid_namespace_isolated": True,
                "process_escape_probe_result": "denied",
                "probe_exit_code": 0,
                "artifact_sha256": f"sha256:{SHA256_C}",
                "command_transcript_name": "process_isolation_probe",
            },
            "runtime_attestation_verification": {
                **_common_section(
                    "runtime_attestation_verification",
                    "runtime-attestation",
                ),
                "status": "verified-reviewed",
                "sandbox_enabled": True,
                "runtime_name": "gvisor",
                "runtime_version": "2026.05",
                "sandbox_profile_ref": "k8s://prod/runtimeclass/gvisor",
                "plugin_runtime_id": "edc-plugin-runtime",
                "plugin_bundle_ref": "oci://registry.example.com/edc/plugin@sha256:1111",
                "plugin_bundle_sha256": f"sha256:{SHA256_D}",
                "attestation_ref": "evidence/phase44/runtime-attestation.json",
                "attestation_sha256": f"sha256:{SHA256_E}",
                "attestation_verification_result": "verified",
                "verified_at": "2026-05-24T13:03:00Z",
                "verifier_id": "tier-b-runtime-verifier",
                "verification_command_name": "runtime_attestation_verification",
                "verification_artifact_sha256": f"sha256:{SHA256_F}",
            },
            "security_operator_approval": {
                **_common_section(
                    "security_and_operator_approval",
                    "security-operator-approval",
                ),
                "security_reviewed": True,
                "operator_approved": True,
                "approved_by": "security-operator-review-board",
                "approved_at": "2026-05-24T13:04:00Z",
                "approval_ref": "evidence/phase44/security-operator-approval.json",
                "approval_artifact_sha256": f"sha256:{SHA256_G}",
                "scope": "filesystem, network, process, and runtime plugin sandbox",
            },
            "command_transcripts": {
                **_common_section(
                    "redacted_command_transcript_index",
                    "command-transcripts-index",
                ),
                "items": [
                    _command_item("filesystem_probe", SHA256_A),
                    _command_item("network_deny_probe", SHA256_B),
                    _command_item("process_isolation_probe", SHA256_C),
                    _command_item("runtime_attestation_verification", SHA256_D),
                    _command_item("security_operator_approval_review", SHA256_E),
                    _command_item("manual_review_linkage_validation", SHA256_F),
                ],
            },
            "artifact_digests": {
                **_common_section(
                    "reviewed_artifact_digest_index",
                    "artifact-digests-index",
                ),
                "items": [
                    _digest_item("filesystem_probe_artifact", SHA256_A),
                    _digest_item("network_deny_probe_artifact", SHA256_B),
                    _digest_item("process_isolation_probe_artifact", SHA256_C),
                    _digest_item("runtime_attestation_artifact", SHA256_D),
                    _digest_item("security_operator_approval_artifact", SHA256_E),
                    _digest_item("manual_review_artifact", SHA256_F),
                    _digest_item("command_transcripts_index", SHA256_G),
                ],
            },
            "current_commit_binding": {
                **_common_section(
                    "current_commit_range_binding",
                    "current-commit-binding",
                ),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "binding_ref": "evidence/phase44/current-commit-binding.json",
                "binding_sha256": f"sha256:{SHA256_A}",
                "binding_status": "current-reviewed",
            },
            "manual_review_linkage": {
                **_common_section(
                    "independent_manual_review_linkage",
                    "manual-review-linkage",
                ),
                "status": "manual-reviewed",
                "reviewer_id": "tier-b-independent-reviewer",
                "independent_reviewer": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence/phase44/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA256_B}",
                "score_artifact_ref": "evidence/phase44/manual-score-artifact.json",
                "score_artifact_sha256": f"sha256:{SHA256_C}",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove filesystem, network, process, "
                    "runtime attestation, approval, digest, and commit binding claims."
                ),
                "blockers_acknowledged": True,
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase44_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "runtime_attestation_claimed": False,
            "security_operator_approval_claimed": False,
            "manual_review_claimed": False,
            "requires_real_reviewed_artifacts": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
        },
        "required_before_phase44_close": [
            "replace synthetic shape with reviewed runtime probe artifacts",
            "attach independent manual review and current score artifact",
        ],
    }
