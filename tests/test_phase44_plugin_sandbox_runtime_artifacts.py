from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.plugin_sandbox_runtime_artifacts import (
    PHASE_ID,
    REQUIRED_SECTIONS,
    RUNTIME_ARTIFACT_TYPE,
    RUNTIME_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase44_runtime_artifact_blockers,
    phase44_runtime_artifact_template_contract,
    validate_plugin_sandbox_runtime_artifact,
    validate_plugin_sandbox_runtime_artifact_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "plugin-sandbox-runtime-artifacts.template.json"
)
SHA256_A = "a" * 64


def test_phase44_runtime_artifact_contract_is_template_only_and_nonclaiming():
    contract = phase44_runtime_artifact_template_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["template_only"] is True
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["security_approval_claimed"] is False
    assert contract["manual_review_claimed"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "passed" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == phase44_runtime_artifact_blockers()


def test_phase44_runtime_artifact_template_file_has_valid_non_evidence_shape():
    result = validate_plugin_sandbox_runtime_artifact_template(_template_payload())

    assert result["template_shape_valid"] is True
    assert result["runtime_artifact_shape_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_security_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_runtime_artifact_template_rejects_missing_sections_and_fields():
    payload = _template_payload()
    del payload["sections"]["network_sandbox"]
    del payload["sections"]["runtime_sandbox"]["command_ref"]

    result = validate_plugin_sandbox_runtime_artifact_template(payload)

    assert result["template_shape_valid"] is False
    assert "sections.network_sandbox" in result["missing"]
    assert "sections.runtime_sandbox.command_ref" in result["missing"]
    assert "network_sandbox" not in result["validated_sections"]


def test_phase44_runtime_artifact_template_rejects_fake_current_claims():
    payload = _template_payload()
    payload["template_only"] = False
    payload["evidence_status"] = "current"
    payload["sections"]["filesystem_sandbox"]["status"] = "passed"
    payload["sections"]["filesystem_sandbox"]["artifact_ref"] = (
        "out/phase44/filesystem.json"
    )
    payload["sections"]["security_operator_approval"]["status"] = "approved"
    payload["sections"]["manual_review_linkage"]["review_ref"] = (
        "out/phase44/manual-review.json"
    )
    payload["sections"]["runtime_sandbox"]["credentials"] = "redacted"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["phase44_score_claimed"] = 100
    payload["security_approval_claimed"] = True

    result = validate_plugin_sandbox_runtime_artifact_template(payload)

    assert result["template_shape_valid"] is False
    assert "template_only must be true" in result["rejected"]
    assert "evidence_status must be template_non_evidence" in result["rejected"]
    assert "sections.filesystem_sandbox.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.filesystem_sandbox.artifact_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "sections.security_operator_approval.status must not claim evidence" in (
        result["rejected"]
    )
    assert (
        "sections.manual_review_linkage.review_ref must be a placeholder, not a real evidence ref"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.phase44_score_claimed must be null or 0"
        in result["rejected"]
    )
    assert "security_approval_claimed must not be true in a template" in (
        result["rejected"]
    )
    assert any("credentials must not appear" in item for item in result["rejected"])


def test_phase44_runtime_artifact_validator_accepts_synthetic_reviewed_shape_only():
    result = validate_plugin_sandbox_runtime_artifact(_synthetic_real_artifact())

    assert result["template_shape_valid"] is False
    assert result["runtime_artifact_shape_valid"] is True
    assert result["claimable_bhs_100"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_security_approval"] is False
    assert result["helper_claims_manual_review"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase44_runtime_artifact_validator_rejects_fake_refs_and_approval_claims():
    payload = _synthetic_real_artifact()
    payload["artifact_type"] = TEMPLATE_ARTIFACT_TYPE
    payload["template_only"] = True
    payload["evidence_status"] = "passed"
    payload["claimable_100"] = True
    payload["sections"]["filesystem_sandbox"]["artifact_ref"] = (
        "<path-to-reviewed-filesystem-sandbox-artifact>"
    )
    payload["sections"]["filesystem_sandbox"]["path_escape_probe_result"] = "allowed"
    payload["sections"]["network_sandbox"]["default_deny_egress"] = False
    payload["sections"]["process_sandbox"]["capabilities_dropped"] = ["NET_RAW"]
    payload["sections"]["process_sandbox"]["seccomp_profile"] = "unconfined"
    payload["sections"]["runtime_sandbox"]["runtime_name"] = "in-process"
    payload["sections"]["runtime_sandbox"]["attestation_sha256"] = "not-sha"
    payload["sections"]["runtime_sandbox"]["attestation_verification_result"] = (
        "failed"
    )
    payload["sections"]["security_operator_approval"]["operator_approved"] = False
    payload["sections"]["security_operator_approval"]["scope"] = "filesystem only"
    payload["sections"]["manual_review_linkage"]["disproof_attempt_summary"] = "short"

    result = validate_plugin_sandbox_runtime_artifact(payload)

    assert result["runtime_artifact_shape_valid"] is False
    assert f"artifact_type must be {RUNTIME_ARTIFACT_TYPE}" in result["rejected"]
    assert "template_only must be false for a real artifact shape" in result["rejected"]
    assert "evidence_status must be reviewed_runtime_artifact" in result["rejected"]
    assert "claimable_100 must not be true in this local validator" in (
        result["rejected"]
    )
    assert (
        "sections.filesystem_sandbox.artifact_ref must reference a reviewed real artifact"
        in result["rejected"]
    )
    assert (
        "sections.filesystem_sandbox.path_escape_probe_result must be denied"
        in result["rejected"]
    )
    assert "sections.network_sandbox.default_deny_egress must be true" in (
        result["rejected"]
    )
    assert "sections.process_sandbox.capabilities_dropped must include ALL" in (
        result["rejected"]
    )
    assert any("seccomp_profile" in item for item in result["rejected"])
    assert "sections.runtime_sandbox.runtime_name must name a sandbox" in (
        result["rejected"]
    )
    assert "sections.runtime_sandbox.attestation_sha256 must be SHA-256" in (
        result["rejected"]
    )
    assert any("attestation_verification_result" in item for item in result["rejected"])
    assert (
        "sections.security_operator_approval.operator_approved must be true"
        in result["rejected"]
    )
    assert any("scope must cover" in item for item in result["rejected"])
    assert any("disproof_attempt_summary" in item for item in result["rejected"])


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _section(
    *,
    slot_type: str,
    artifact_ref: str,
    review_ref: str,
    command_ref: str,
) -> dict:
    return {
        "slot_type": slot_type,
        "status": "reviewed-approved",
        "artifact_ref": artifact_ref,
        "review_ref": review_ref,
        "command_ref": command_ref,
        "required_real_artifacts": ["reviewed runtime artifact"],
        "acceptance_checks": ["reviewed shape and runtime signals pass"],
    }


def _synthetic_real_artifact() -> dict:
    return {
        "artifact_type": RUNTIME_ARTIFACT_TYPE,
        "schema_version": RUNTIME_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "reviewed_runtime_artifact",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": "abcdef1234567890",
        "captured_at": "2026-05-24T12:00:00Z",
        "sections": {
            "filesystem_sandbox": {
                **_section(
                    slot_type="reviewed_filesystem_sandbox_runtime_proof",
                    artifact_ref="out/phase44/filesystem-sandbox.json",
                    review_ref="out/phase44/filesystem-review.json",
                    command_ref="out/phase44/filesystem-commands.txt",
                ),
                "read_only_root_filesystem": True,
                "host_filesystem_mounts_blocked": True,
                "write_paths_constrained": True,
                "path_escape_probe_result": "denied",
            },
            "network_sandbox": {
                **_section(
                    slot_type="reviewed_network_sandbox_runtime_proof",
                    artifact_ref="out/phase44/network-sandbox.json",
                    review_ref="out/phase44/network-review.json",
                    command_ref="out/phase44/network-commands.txt",
                ),
                "default_deny_egress": True,
                "allowed_destinations": ["dns:kube-system:53"],
                "denied_egress_probe_result": "denied",
                "denied_ingress_probe_result": "denied",
            },
            "process_sandbox": {
                **_section(
                    slot_type="reviewed_process_sandbox_runtime_proof",
                    artifact_ref="out/phase44/process-sandbox.json",
                    review_ref="out/phase44/process-review.json",
                    command_ref="out/phase44/process-commands.txt",
                ),
                "non_root_user": True,
                "no_privilege_escalation": True,
                "capabilities_dropped": ["ALL"],
                "seccomp_profile": "RuntimeDefault",
                "pid_namespace_isolated": True,
                "process_escape_probe_result": "denied",
            },
            "runtime_sandbox": {
                **_section(
                    slot_type="reviewed_runtime_sandbox_attestation",
                    artifact_ref="out/phase44/runtime-attestation.json",
                    review_ref="out/phase44/runtime-review.json",
                    command_ref="out/phase44/runtime-verification.txt",
                ),
                "runtime_name": "gvisor",
                "runtime_version": "2026.05",
                "sandbox_profile_ref": "runtimeclass:gvisor",
                "plugin_runtime_id": "edc-plugin-runtime",
                "plugin_bundle_ref": "sha256:plugin-bundle-digest-ref",
                "attestation_ref": "out/phase44/runtime-attestation.json",
                "attestation_sha256": f"sha256:{SHA256_A}",
                "attestation_verification_result": "verified",
            },
            "security_operator_approval": {
                **_section(
                    slot_type="security_and_operator_approval",
                    artifact_ref="out/phase44/security-operator-approval.json",
                    review_ref="out/phase44/approval-review.json",
                    command_ref="out/phase44/approval-validation.txt",
                ),
                "security_reviewed": True,
                "operator_approved": True,
                "approved_by": "security-operator-review-board",
                "approved_at": "2026-05-24T12:05:00Z",
                "approval_ref": "out/phase44/security-operator-approval.json",
                "scope": "filesystem, network, process, and runtime sandbox",
            },
            "manual_review_linkage": {
                **_section(
                    slot_type="independent_manual_review_linkage",
                    artifact_ref="out/phase44/manual-review-linkage.json",
                    review_ref="out/phase44/manual-review.json",
                    command_ref="out/phase44/validation-commands.txt",
                ),
                "reviewer_id": "tier-b-independent-reviewer",
                "reviewed_commit": "abcdef1234567890",
                "reviewed_range": "main..abcdef1234567890",
                "manual_review_ref": "out/phase44/manual-review.json",
                "score_artifact_ref": "out/phase44/manual-score-artifact.json",
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove filesystem, network, process, "
                    "and runtime sandbox claims against retained artifacts."
                ),
            },
        },
    }
