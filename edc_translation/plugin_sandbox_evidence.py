"""Offline PHASE-44 plugin sandbox runtime evidence helpers.

These helpers inspect checked-in source files only. They do not launch plugins,
probe containers, call a cluster, verify runtime attestations, or claim
production/live BHS closure.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping


SCHEMA_VERSION = "phase44.plugin_sandbox_runtime.v1"

REQUIRED_SOURCE_FILES = {
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "llm_live": "edc_translation/llm_live.py",
    "phase_criteria": "docs/bhs-phase-criteria-2026-05-23.md",
    "phase_scorecard": "docs/bhs-phase-scorecard-2026-05-23.md",
    "auth_security_roadmap": "docs/auth-security-roadmap.md",
    "production_plan": "docs/production-live-bhs-execution-plan.md",
    "helm_values": "helm/edc-translation/values.yaml",
    "network_policy_template": "helm/edc-translation/templates/networkpolicy.yaml",
    "api_deployment_template": "helm/edc-translation/templates/deployment.yaml",
    "worker_deployment_template": (
        "helm/edc-translation/templates/worker-deployment.yaml"
    ),
    "mcp_deployment_template": "helm/edc-translation/templates/mcp-deployment.yaml",
}

BHS_GATE_TOKENS = {
    "declares_plugin_sandbox_requirement": '"plugin-sandbox": {',
    "uses_plugin_sandbox_env": '"PLUGIN_SANDBOX_RUNTIME_PROOF"',
    "describes_production_plugin_runtime_attestation": (
        '"description": "production plugin runtime attestation"'
    ),
    "requires_sandbox_enabled_control": '"sandbox_enabled"',
    "requires_filesystem_isolated_control": '"filesystem_isolated"',
    "requires_network_policy_enforced_control": '"network_policy_enforced"',
    "production_runtime_security_lane_names_plugin_sandbox": (
        '"plugin sandbox proof"'
    ),
    "typed_artifact_requires_controls": "artifact controls must be a list",
    "typed_artifact_requires_evidence_ref": (
        "artifact controls must include evidence_ref"
    ),
    "typed_artifact_requires_command": "artifact controls must include command",
}

ENV_DISCOVERY_TOKENS = {
    "env_discovery_includes_plugin_sandbox_proof": (
        '"PLUGIN_SANDBOX_RUNTIME_PROOF"'
    ),
}

DOC_TOKENS = {
    "criteria_names_phase_44": "## Phase 44 - Plugin sandbox runtime proof",
    "criteria_requires_filesystem_network_process_runtime": (
        "Filesystem, network, process, and runtime sandbox attestations validate "
        "under BHS."
    ),
    "scorecard_records_blocked_phase": (
        "| PHASE-44 | Plugin sandbox runtime proof |"
    ),
    "roadmap_names_production_plugin_sandbox_attestation": (
        "Production plugin sandbox runtime attestation."
    ),
    "production_plan_lists_plugin_sandbox_env": "`PLUGIN_SANDBOX_RUNTIME_PROOF`",
}

POD_ISOLATION_VALUE_TOKENS = {
    "service_account_token_automount_false": (
        "automountServiceAccountToken: false"
    ),
    "run_as_non_root": "runAsNonRoot: true",
    "run_as_user": "runAsUser: 65532",
    "seccomp_runtime_default": "type: RuntimeDefault",
    "allow_privilege_escalation_false": "allowPrivilegeEscalation: false",
    "read_only_root_filesystem": "readOnlyRootFilesystem: true",
    "drop_all_capabilities": "drop:\n      - ALL",
}

NETWORK_POLICY_TOKENS = {
    "enabled_gate": "{{- if .Values.networkPolicy.enabled }}",
    "network_policy_kind": "kind: NetworkPolicy",
    "declares_ingress": "- Ingress",
    "declares_egress": "- Egress",
    "egress_allow_all_explicitly_gated": (
        "{{- if .Values.networkPolicy.egressAllowAll }}"
    ),
    "dns_udp_53": "protocol: UDP\n          port: 53",
    "dns_tcp_53": "protocol: TCP\n          port: 53",
    "postgres_egress_5432": "port: 5432",
    "kafka_egress_9092": "port: 9092",
    "extra_egress_is_explicit_extension": ".Values.networkPolicy.extraEgress",
}

WORKLOAD_TEMPLATE_TOKENS = {
    "uses_service_account": (
        "serviceAccountName: {{ include "
        '"edc-translation.serviceAccountName" . }}'
    ),
    "sets_service_account_automount": (
        "automountServiceAccountToken: "
        "{{ .Values.serviceAccount.automountServiceAccountToken }}"
    ),
    "applies_pod_security_context": "toYaml .Values.podSecurityContext",
    "applies_container_security_context": "toYaml .Values.securityContext",
}

BHS_GATE_REQUIRED_CONTROLS = (
    "sandbox_enabled",
    "filesystem_isolated",
    "network_policy_enforced",
)

TYPED_RUNTIME_EVIDENCE_REQUIREMENTS = {
    "bhs_gate_binding": {
        "required_fields": (
            "artifact_type",
            "requirement",
            "status",
            "reviewed_by",
            "timestamp",
            "controls",
        ),
        "minimum_expectations": (
            "Artifact mirrors the generic BHS production evidence contract.",
            "Required BHS controls are present and passed with evidence refs.",
            "Evidence is reviewed and bound to the PHASE-44 repository revision.",
        ),
    },
    "filesystem_sandbox": {
        "required_fields": (
            "sandbox_enabled",
            "read_only_root_filesystem",
            "host_filesystem_mounts_blocked",
            "write_paths_constrained",
            "allowed_write_paths",
            "path_escape_probe_result",
            "artifact_ref",
            "command_ref",
        ),
        "minimum_expectations": (
            "Plugin code cannot write outside explicitly allowed paths.",
            "Host filesystem mounts and path traversal probes fail closed.",
            "Read-only root filesystem is observed on the running sandbox.",
        ),
    },
    "network_sandbox": {
        "required_fields": (
            "sandbox_enabled",
            "default_deny_egress",
            "allowed_destinations",
            "denied_egress_probe_result",
            "denied_ingress_probe_result",
            "artifact_ref",
            "command_ref",
        ),
        "minimum_expectations": (
            "Network egress defaults to deny for the plugin runtime.",
            "Allowed destinations are explicit and reviewed.",
            "Denied ingress and egress probes are captured from runtime.",
        ),
    },
    "process_sandbox": {
        "required_fields": (
            "sandbox_enabled",
            "non_root_user",
            "no_privilege_escalation",
            "capabilities_dropped",
            "seccomp_profile",
            "pid_namespace_isolated",
            "process_escape_probe_result",
            "artifact_ref",
            "command_ref",
        ),
        "minimum_expectations": (
            "Plugin process runs as non-root with no privilege escalation.",
            "Linux capabilities are dropped and seccomp is enforced.",
            "PID/process escape probes are captured and denied.",
        ),
    },
    "runtime_sandbox": {
        "required_fields": (
            "sandbox_enabled",
            "runtime_name",
            "runtime_version",
            "sandbox_profile_ref",
            "plugin_runtime_id",
            "plugin_bundle_ref",
            "attestation_ref",
            "attestation_sha256",
            "attestation_verification_command",
            "attestation_verification_result",
        ),
        "minimum_expectations": (
            "Runtime sandbox is named, versioned, and profile-bound.",
            "Attestation is retained by reference and SHA-256 digest.",
            "Attestation verification succeeded under independent review.",
        ),
    },
    "approval_evidence": {
        "required_fields": (
            "review_status",
            "security_reviewed",
            "operator_approved",
            "approved_by",
            "approved_at",
            "approval_ref",
            "scope",
        ),
        "minimum_expectations": (
            "Security and operator reviewers approved the sandbox evidence.",
            "Approval scope covers filesystem, network, process, and runtime.",
            "Approval is an external reviewed artifact, not a local assertion.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "No reviewed filesystem sandbox attestation artifact is captured here.",
    "No reviewed network allow/deny sandbox attestation artifact is captured here.",
    "No reviewed process isolation attestation artifact is captured here.",
    "No reviewed runtime sandbox attestation and verification artifact is captured here.",
    "No reviewed security/operator approval binds plugin sandbox evidence to this commit.",
    "No manual reviewed BHS score artifact ties PHASE-44 evidence to the current commit.",
    "Local source inspection cannot raise production/live BHS to 100.",
)

ALLOWED_REVIEW_STATUSES = {
    "approved",
    "reviewed-approved",
    "approved-with-conditions",
}

DENIED_RESULTS = {"denied", "blocked", "pass-denied"}


def plugin_sandbox_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-44 local evidence contract."""

    return {
        "phase": "PHASE-44",
        "scope": "local_plugin_sandbox_source_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "runtime_attestation_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": [
            "kubectl",
            "helm",
            "docker",
            "podman",
            "crun",
            "runc",
            "curl",
            "ps",
        ],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "local_source_surfaces": {
            "bhs_gate": list(BHS_GATE_TOKENS),
            "env_discovery": list(ENV_DISCOVERY_TOKENS),
            "docs": list(DOC_TOKENS),
            "pod_isolation_values": list(POD_ISOLATION_VALUE_TOKENS),
            "network_policy_chart": list(NETWORK_POLICY_TOKENS),
            "workload_templates": list(WORKLOAD_TEMPLATE_TOKENS),
        },
        "bhs_gate_required_controls": list(BHS_GATE_REQUIRED_CONTROLS),
        "typed_runtime_evidence_requirements": (
            phase44_typed_runtime_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase44_typed_runtime_evidence_requirements() -> dict[str, Any]:
    """Return typed runtime evidence requirements for PHASE-44 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_RUNTIME_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_plugin_sandbox_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-44 source surfaces without invoking runtimes."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "bhs_gate": _token_results(texts["bhs_evidence"], BHS_GATE_TOKENS),
        "env_discovery": _token_results(texts["llm_live"], ENV_DISCOVERY_TOKENS),
        "docs": _inspect_docs(texts),
        "pod_isolation_values": _token_results(
            texts["helm_values"],
            POD_ISOLATION_VALUE_TOKENS,
        ),
        "network_policy_chart": _inspect_network_policy(
            texts["network_policy_template"]
        ),
        "workload_templates": _inspect_workload_templates(texts),
        "known_local_gaps": _known_local_gaps(texts),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-44",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "runtime_attestation_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "typed_runtime_evidence_requirements": (
            phase44_typed_runtime_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_plugin_sandbox_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate local shape for an external PHASE-44 runtime artifact.

    This checks field presence and basic consistency only. It does not execute
    sandbox probes, verify attestation signatures, authenticate reviewers, or
    turn a local artifact into claimable BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []

    required_top_level = (
        "artifact_type",
        "schema_version",
        "environment",
        "repository_revision",
        "captured_at",
        "reviewer_id",
        "review_ref",
        "manual_reviewed",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase44_plugin_sandbox_runtime_evidence":
        rejected.append(
            "artifact_type must be phase44_plugin_sandbox_runtime_evidence"
        )
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-44 closure")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")
    if _truthy(artifact.get("bhs_100_claimed")) or _truthy(
        artifact.get("claimable_bhs_100")
    ):
        rejected.append("BHS 100 cannot be claimed by this local helper")
    if not _parse_timestamp(str(artifact.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")

    sections = artifact.get("sections")
    if not isinstance(sections, Mapping):
        rejected.append("sections must be an object keyed by evidence section")
        sections = {}

    for section, requirement in TYPED_RUNTIME_EVIDENCE_REQUIREMENTS.items():
        section_payload = sections.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(f"sections.{section}")
            continue
        for field in requirement["required_fields"]:
            if _is_blank(section_payload.get(field)):
                missing.append(f"sections.{section}.{field}")

    _validate_bhs_gate_binding(_mapping(sections.get("bhs_gate_binding")), rejected)
    _validate_filesystem_sandbox(
        _mapping(sections.get("filesystem_sandbox")),
        rejected,
    )
    _validate_network_sandbox(_mapping(sections.get("network_sandbox")), rejected)
    _validate_process_sandbox(_mapping(sections.get("process_sandbox")), rejected)
    _validate_runtime_sandbox(_mapping(sections.get("runtime_sandbox")), rejected)
    _validate_approval_evidence(
        _mapping(sections.get("approval_evidence")),
        rejected,
    )

    shape_valid = not missing and not rejected
    return {
        "phase": "PHASE-44",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_runtime_attestation": False,
        "artifact_declares_production_evidence": artifact.get("environment")
        == "production",
        "shape_valid": shape_valid,
        "bhs_100_prerequisites_shape_valid": shape_valid,
        "missing": missing,
        "rejected": rejected,
        "validated_sections": [
            section
            for section in TYPED_RUNTIME_EVIDENCE_REQUIREMENTS
            if isinstance(sections.get(section), Mapping)
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase44_plugin_sandbox_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-44 contract and local source inspection."""

    contract = plugin_sandbox_evidence_contract()
    inspection = inspect_plugin_sandbox_sources(root=root)
    return {
        "phase": "PHASE-44",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "runtime_attestation_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase44_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-44 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_docs(texts: Mapping[str, str]) -> dict[str, bool]:
    return {
        "criteria_names_phase_44": (
            DOC_TOKENS["criteria_names_phase_44"] in texts["phase_criteria"]
        ),
        "criteria_requires_filesystem_network_process_runtime": (
            DOC_TOKENS["criteria_requires_filesystem_network_process_runtime"]
            in texts["phase_criteria"]
        ),
        "scorecard_records_blocked_phase": (
            DOC_TOKENS["scorecard_records_blocked_phase"] in texts["phase_scorecard"]
            and "| blocked |" in texts["phase_scorecard"]
        ),
        "roadmap_names_production_plugin_sandbox_attestation": (
            DOC_TOKENS["roadmap_names_production_plugin_sandbox_attestation"]
            in texts["auth_security_roadmap"]
        ),
        "production_plan_lists_plugin_sandbox_env": (
            DOC_TOKENS["production_plan_lists_plugin_sandbox_env"]
            in texts["production_plan"]
        ),
    }


def _inspect_network_policy(text: str) -> dict[str, bool]:
    results = _token_results(text, NETWORK_POLICY_TOKENS)
    results["does_not_unconditionally_allow_all_egress"] = "- {}\n" not in text or (
        NETWORK_POLICY_TOKENS["egress_allow_all_explicitly_gated"] in text
    )
    results["network_policy_shape_present"] = all(
        results[key]
        for key in (
            "enabled_gate",
            "network_policy_kind",
            "declares_ingress",
            "declares_egress",
            "does_not_unconditionally_allow_all_egress",
        )
    )
    return results


def _inspect_workload_templates(texts: Mapping[str, str]) -> dict[str, Any]:
    workloads = {
        "api": _token_results(
            texts["api_deployment_template"],
            WORKLOAD_TEMPLATE_TOKENS,
        ),
        "worker": _token_results(
            texts["worker_deployment_template"],
            WORKLOAD_TEMPLATE_TOKENS,
        ),
        "mcp": _token_results(
            texts["mcp_deployment_template"],
            WORKLOAD_TEMPLATE_TOKENS,
        ),
    }
    return {
        **workloads,
        "all_workloads_apply_security_contexts": all(
            checks["applies_pod_security_context"]
            and checks["applies_container_security_context"]
            for checks in workloads.values()
        ),
        "all_workloads_disable_service_account_token_by_value": all(
            checks["sets_service_account_automount"]
            for checks in workloads.values()
        ),
    }


def _known_local_gaps(texts: Mapping[str, str]) -> dict[str, bool]:
    runtime_sources = "\n".join(
        texts[name]
        for name in (
            "bhs_evidence",
            "llm_live",
            "api_deployment_template",
            "worker_deployment_template",
            "mcp_deployment_template",
        )
    ).casefold()
    return {
        "no_plugin_runtime_executor_source": not any(
            token in runtime_sources
            for token in ("def run_plugin", "class pluginsandbox", "plugin_runtime")
        ),
        "no_filesystem_escape_probe_capture": "path_escape_probe" not in runtime_sources,
        "no_network_denial_probe_capture": "denied_egress_probe" not in runtime_sources,
        "no_process_escape_probe_capture": "process_escape_probe" not in runtime_sources,
        "no_runtime_attestation_verifier": "attestation_verification" not in runtime_sources,
    }


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    for section in (
        "bhs_gate",
        "env_discovery",
        "docs",
        "pod_isolation_values",
        "network_policy_chart",
    ):
        blockers.extend(_false_checks(section, inspections[section]))

    workload_templates = inspections["workload_templates"]
    for workload in ("api", "worker", "mcp"):
        blockers.extend(
            _false_checks(
                f"workload_templates.{workload}",
                workload_templates[workload],
            )
        )
    for name in (
        "all_workloads_apply_security_contexts",
        "all_workloads_disable_service_account_token_by_value",
    ):
        if workload_templates[name] is not True:
            blockers.append(f"workload_templates.{name} did not pass source inspection")
    return blockers


def _validate_bhs_gate_binding(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("artifact_type") != "edc_translation_production_evidence":
        rejected.append(
            "sections.bhs_gate_binding.artifact_type must be "
            "edc_translation_production_evidence"
        )
    if section.get("requirement") != "plugin-sandbox":
        rejected.append(
            "sections.bhs_gate_binding.requirement must be plugin-sandbox"
        )
    if section.get("status") not in {"passed", "approved"}:
        rejected.append("sections.bhs_gate_binding.status must be passed or approved")
    if not _parse_timestamp(str(section.get("timestamp", ""))):
        rejected.append("sections.bhs_gate_binding.timestamp must be ISO-8601")

    controls = section.get("controls")
    if not isinstance(controls, list):
        rejected.append("sections.bhs_gate_binding.controls must be a list")
        return
    observed: set[str] = set()
    for control in controls:
        if not isinstance(control, Mapping):
            rejected.append(
                "sections.bhs_gate_binding.controls must contain objects"
            )
            continue
        control_id = str(control.get("id", ""))
        observed.add(control_id)
        if control_id in BHS_GATE_REQUIRED_CONTROLS:
            if control.get("passed") is not True:
                rejected.append(
                    f"sections.bhs_gate_binding.controls.{control_id}.passed "
                    "must be true"
                )
            if _is_blank(control.get("evidence_ref")):
                rejected.append(
                    f"sections.bhs_gate_binding.controls.{control_id} "
                    "must include evidence_ref"
                )
            if _is_blank(control.get("command")):
                rejected.append(
                    f"sections.bhs_gate_binding.controls.{control_id} "
                    "must include command"
                )
    missing_controls = sorted(set(BHS_GATE_REQUIRED_CONTROLS) - observed)
    if missing_controls:
        rejected.append(
            "sections.bhs_gate_binding.controls missing: "
            + ", ".join(missing_controls)
        )


def _validate_filesystem_sandbox(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in (
        "sandbox_enabled",
        "read_only_root_filesystem",
        "host_filesystem_mounts_blocked",
        "write_paths_constrained",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.filesystem_sandbox.{field} must be true")
    allowed_paths = section.get("allowed_write_paths")
    if not isinstance(allowed_paths, list) or not allowed_paths:
        rejected.append(
            "sections.filesystem_sandbox.allowed_write_paths must be a non-empty list"
        )
    elif any(not str(path).startswith("/") for path in allowed_paths):
        rejected.append(
            "sections.filesystem_sandbox.allowed_write_paths must be absolute paths"
        )
    if str(section.get("path_escape_probe_result", "")).strip() not in DENIED_RESULTS:
        rejected.append(
            "sections.filesystem_sandbox.path_escape_probe_result must be denied"
        )


def _validate_network_sandbox(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in ("sandbox_enabled", "default_deny_egress"):
        if section.get(field) is not True:
            rejected.append(f"sections.network_sandbox.{field} must be true")
    if not isinstance(section.get("allowed_destinations"), list):
        rejected.append(
            "sections.network_sandbox.allowed_destinations must be a list"
        )
    for field in ("denied_egress_probe_result", "denied_ingress_probe_result"):
        if str(section.get(field, "")).strip() not in DENIED_RESULTS:
            rejected.append(f"sections.network_sandbox.{field} must be denied")


def _validate_process_sandbox(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    for field in (
        "sandbox_enabled",
        "non_root_user",
        "no_privilege_escalation",
        "pid_namespace_isolated",
    ):
        if section.get(field) is not True:
            rejected.append(f"sections.process_sandbox.{field} must be true")
    capabilities = section.get("capabilities_dropped")
    if not isinstance(capabilities, list) or "ALL" not in {
        str(item).upper() for item in capabilities
    }:
        rejected.append("sections.process_sandbox.capabilities_dropped must include ALL")
    seccomp_profile = str(section.get("seccomp_profile", "")).strip().casefold()
    if seccomp_profile not in {"runtimedefault", "runtime/default", "localhost"}:
        rejected.append(
            "sections.process_sandbox.seccomp_profile must be RuntimeDefault or localhost"
        )
    if str(section.get("process_escape_probe_result", "")).strip() not in DENIED_RESULTS:
        rejected.append(
            "sections.process_sandbox.process_escape_probe_result must be denied"
        )


def _validate_runtime_sandbox(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("sandbox_enabled") is not True:
        rejected.append("sections.runtime_sandbox.sandbox_enabled must be true")
    runtime_name = str(section.get("runtime_name", "")).strip().casefold()
    if runtime_name in {"", "none", "local-process", "in-process"}:
        rejected.append("sections.runtime_sandbox.runtime_name must name a sandbox")
    if not _is_sha256_ref(str(section.get("attestation_sha256", ""))):
        rejected.append("sections.runtime_sandbox.attestation_sha256 must be SHA-256")
    if section.get("attestation_verification_result") != "verified":
        rejected.append(
            "sections.runtime_sandbox.attestation_verification_result must be verified"
        )


def _validate_approval_evidence(
    section: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if section.get("review_status") not in ALLOWED_REVIEW_STATUSES:
        rejected.append("sections.approval_evidence.review_status is not approved")
    for field in ("security_reviewed", "operator_approved"):
        if section.get(field) is not True:
            rejected.append(f"sections.approval_evidence.{field} must be true")
    if not _parse_timestamp(str(section.get("approved_at", ""))):
        rejected.append("sections.approval_evidence.approved_at must be ISO-8601")
    scope = str(section.get("scope", "")).casefold()
    for required in ("filesystem", "network", "process", "runtime"):
        if required not in scope:
            rejected.append(
                "sections.approval_evidence.scope must cover filesystem, "
                "network, process, and runtime"
            )
            break


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, ok in checks.items()
        if ok is not True
    ]


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}




def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().casefold() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _is_sha256_ref(value: str) -> bool:
    stripped = value.strip()
    if stripped.startswith("sha256:"):
        stripped = stripped.removeprefix("sha256:")
    return len(stripped) == 64 and all(
        char in "0123456789abcdefABCDEF" for char in stripped
    )


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
