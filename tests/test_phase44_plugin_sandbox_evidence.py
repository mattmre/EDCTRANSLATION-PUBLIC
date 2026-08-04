from __future__ import annotations

from pathlib import Path

from edc_translation.plugin_sandbox_evidence import (
    BHS_100_BLOCKERS,
    SCHEMA_VERSION,
    describe_phase44_bhs_100_blockers,
    inspect_plugin_sandbox_sources,
    phase44_plugin_sandbox_evidence_summary,
    phase44_typed_runtime_evidence_requirements,
    plugin_sandbox_evidence_contract,
    validate_plugin_sandbox_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]
SHA256_A = "a" * 64


def test_phase44_contract_is_dependency_free_and_nonclaiming():
    contract = plugin_sandbox_evidence_contract()

    assert contract["phase"] == "PHASE-44"
    assert contract["scope"] == "local_plugin_sandbox_source_contract"
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["runtime_attestation_claimed"] is False
    assert contract["shells_out"] is False
    assert "kubectl" in contract["forbidden_runtime_commands"]
    assert contract["required_source_files"]["bhs_evidence"] == (
        "edc_translation/bhs_evidence.py"
    )
    assert "uses_plugin_sandbox_env" in contract["local_source_surfaces"]["bhs_gate"]
    assert contract["bhs_gate_required_controls"] == [
        "sandbox_enabled",
        "filesystem_isolated",
        "network_policy_enforced",
    ]
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase44_typed_requirements_cover_sandbox_attestation_lanes():
    requirements = phase44_typed_runtime_evidence_requirements()

    assert set(requirements) == {
        "bhs_gate_binding",
        "filesystem_sandbox",
        "network_sandbox",
        "process_sandbox",
        "runtime_sandbox",
        "approval_evidence",
    }
    assert "controls" in requirements["bhs_gate_binding"]["required_fields"]
    assert "path_escape_probe_result" in (
        requirements["filesystem_sandbox"]["required_fields"]
    )
    assert "denied_egress_probe_result" in (
        requirements["network_sandbox"]["required_fields"]
    )
    assert "process_escape_probe_result" in (
        requirements["process_sandbox"]["required_fields"]
    )
    assert "attestation_sha256" in requirements["runtime_sandbox"]["required_fields"]
    assert all(
        requirement["provided_by_local_helper"] is False
        for requirement in requirements.values()
    )


def test_phase44_source_inspection_finds_bhs_gate_docs_and_env_surfaces():
    inspection = inspect_plugin_sandbox_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["runtime_attestation_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["bhs_gate"].values())
    assert inspection["bhs_gate"]["uses_plugin_sandbox_env"] is True
    assert inspection["bhs_gate"]["requires_filesystem_isolated_control"] is True
    assert all(inspection["env_discovery"].values())
    assert all(inspection["docs"].values())
    assert inspection["docs"]["scorecard_records_blocked_phase"] is True


def test_phase44_source_inspection_finds_adjacent_pod_and_network_boundaries():
    inspection = inspect_plugin_sandbox_sources(root=ROOT)

    assert all(inspection["pod_isolation_values"].values())
    assert inspection["pod_isolation_values"]["read_only_root_filesystem"] is True
    assert inspection["pod_isolation_values"]["seccomp_runtime_default"] is True
    assert inspection["network_policy_chart"]["network_policy_shape_present"] is True
    assert inspection["network_policy_chart"]["dns_udp_53"] is True
    assert inspection["network_policy_chart"]["postgres_egress_5432"] is True
    assert inspection["workload_templates"]["all_workloads_apply_security_contexts"]
    assert inspection["workload_templates"][
        "all_workloads_disable_service_account_token_by_value"
    ]
    assert inspection["source_blockers"] == []


def test_phase44_source_inspection_records_honest_runtime_gaps():
    inspection = inspect_plugin_sandbox_sources(root=ROOT)
    gaps = inspection["known_local_gaps"]

    assert gaps["no_plugin_runtime_executor_source"] is True
    assert gaps["no_filesystem_escape_probe_capture"] is True
    assert gaps["no_network_denial_probe_capture"] is True
    assert gaps["no_process_escape_probe_capture"] is True
    assert gaps["no_runtime_attestation_verifier"] is True
    assert inspection["claimable_bhs_100"] is False


def test_phase44_source_inspection_fail_closes_for_missing_root(tmp_path: Path):
    inspection = inspect_plugin_sandbox_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["bhs_gate"].values())
    assert not any(inspection["pod_isolation_values"].values())
    assert any("missing required source file" in item for item in inspection["source_blockers"])
    assert any(
        "bhs_gate.declares_plugin_sandbox_requirement did not pass source inspection"
        in item
        for item in inspection["source_blockers"]
    )
    assert any(
        "network_policy_chart.network_policy_shape_present did not pass"
        in item
        for item in inspection["source_blockers"]
    )


def test_phase44_typed_artifact_shape_validation_accepts_complete_shape_only():
    result = validate_plugin_sandbox_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["bhs_100_prerequisites_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_runtime_attestation"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "bhs_gate_binding",
        "filesystem_sandbox",
        "network_sandbox",
        "process_sandbox",
        "runtime_sandbox",
        "approval_evidence",
    }


def test_phase44_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    artifact["bhs_100_claimed"] = True
    artifact["sections"]["bhs_gate_binding"]["requirement"] = "network-rbac"
    artifact["sections"]["bhs_gate_binding"]["controls"][0]["passed"] = False
    artifact["sections"]["filesystem_sandbox"]["path_escape_probe_result"] = "allowed"
    artifact["sections"]["filesystem_sandbox"]["allowed_write_paths"] = ["relative"]
    artifact["sections"]["network_sandbox"]["default_deny_egress"] = False
    artifact["sections"]["network_sandbox"]["denied_egress_probe_result"] = "allowed"
    artifact["sections"]["process_sandbox"]["capabilities_dropped"] = ["NET_RAW"]
    artifact["sections"]["process_sandbox"]["seccomp_profile"] = "unconfined"
    artifact["sections"]["runtime_sandbox"]["runtime_name"] = "in-process"
    artifact["sections"]["runtime_sandbox"]["attestation_sha256"] = "bad"
    artifact["sections"]["runtime_sandbox"]["attestation_verification_result"] = (
        "failed"
    )
    artifact["sections"]["approval_evidence"]["security_reviewed"] = False
    artifact["sections"]["approval_evidence"]["scope"] = "filesystem only"
    del artifact["sections"]["approval_evidence"]["approval_ref"]

    result = validate_plugin_sandbox_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.approval_evidence.approval_ref" in result["missing"]
    assert "environment must be production for PHASE-44 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert "BHS 100 cannot be claimed by this local helper" in result["rejected"]
    assert "sections.bhs_gate_binding.requirement must be plugin-sandbox" in (
        result["rejected"]
    )
    assert any(".sandbox_enabled.passed must be true" in item for item in result["rejected"])
    assert (
        "sections.filesystem_sandbox.path_escape_probe_result must be denied"
        in result["rejected"]
    )
    assert (
        "sections.filesystem_sandbox.allowed_write_paths must be absolute paths"
        in result["rejected"]
    )
    assert "sections.network_sandbox.default_deny_egress must be true" in (
        result["rejected"]
    )
    assert "sections.network_sandbox.denied_egress_probe_result must be denied" in (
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
    assert "sections.approval_evidence.security_reviewed must be true" in (
        result["rejected"]
    )
    assert any("scope must cover" in item for item in result["rejected"])


def test_phase44_summary_remains_partial_and_nonclaimable():
    summary = phase44_plugin_sandbox_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-44"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["runtime_attestation_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase44_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    return {
        "artifact_type": "phase44_plugin_sandbox_runtime_evidence",
        "schema_version": SCHEMA_VERSION,
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:05:00Z",
        "reviewer_id": "tier-b-runtime-reviewer",
        "review_ref": "REV-PHASE-44",
        "manual_reviewed": True,
        "sections": {
            "bhs_gate_binding": {
                "artifact_type": "edc_translation_production_evidence",
                "requirement": "plugin-sandbox",
                "status": "approved",
                "reviewed_by": "tier-b-runtime-reviewer",
                "timestamp": "2026-05-24T12:04:00Z",
                "controls": [
                    {
                        "id": "sandbox_enabled",
                        "passed": True,
                        "evidence_ref": "out/phase44/runtime-attestation.json",
                        "command": "kubectl get pod sandbox-runtime -o json",
                    },
                    {
                        "id": "filesystem_isolated",
                        "passed": True,
                        "evidence_ref": "out/phase44/filesystem-probes.jsonl",
                        "command": "phase44 filesystem probe transcript",
                    },
                    {
                        "id": "network_policy_enforced",
                        "passed": True,
                        "evidence_ref": "out/phase44/network-probes.jsonl",
                        "command": "phase44 network deny probe transcript",
                    },
                ],
            },
            "filesystem_sandbox": {
                "sandbox_enabled": True,
                "read_only_root_filesystem": True,
                "host_filesystem_mounts_blocked": True,
                "write_paths_constrained": True,
                "allowed_write_paths": ["/tmp/plugin-work"],
                "path_escape_probe_result": "denied",
                "artifact_ref": "out/phase44/filesystem-probes.jsonl",
                "command_ref": "phase44 filesystem probe transcript",
            },
            "network_sandbox": {
                "sandbox_enabled": True,
                "default_deny_egress": True,
                "allowed_destinations": ["dns:kube-system:53"],
                "denied_egress_probe_result": "denied",
                "denied_ingress_probe_result": "denied",
                "artifact_ref": "out/phase44/network-probes.jsonl",
                "command_ref": "phase44 network probe transcript",
            },
            "process_sandbox": {
                "sandbox_enabled": True,
                "non_root_user": True,
                "no_privilege_escalation": True,
                "capabilities_dropped": ["ALL"],
                "seccomp_profile": "RuntimeDefault",
                "pid_namespace_isolated": True,
                "process_escape_probe_result": "denied",
                "artifact_ref": "out/phase44/process-probes.jsonl",
                "command_ref": "phase44 process probe transcript",
            },
            "runtime_sandbox": {
                "sandbox_enabled": True,
                "runtime_name": "gvisor",
                "runtime_version": "2026.05",
                "sandbox_profile_ref": "runtimeclass:gvisor",
                "plugin_runtime_id": "edc-plugin-runtime",
                "plugin_bundle_ref": "sha256:plugin-bundle",
                "attestation_ref": "out/phase44/runtime-attestation.json",
                "attestation_sha256": f"sha256:{SHA256_A}",
                "attestation_verification_command": (
                    "phase44 verify runtime attestation"
                ),
                "attestation_verification_result": "verified",
            },
            "approval_evidence": {
                "review_status": "reviewed-approved",
                "security_reviewed": True,
                "operator_approved": True,
                "approved_by": "security-operator-review-board",
                "approved_at": "2026-05-24T12:04:00Z",
                "approval_ref": "security-approval:PHASE-44",
                "scope": "filesystem, network, process, and runtime sandbox",
            },
        },
    }
