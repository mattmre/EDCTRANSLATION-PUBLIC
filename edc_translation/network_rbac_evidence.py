"""Offline PHASE-37 NetworkPolicy, RBAC, and pod security evidence helpers.

These helpers inspect checked-in Helm chart source files only. They do not
execute helm, kubectl, CNI probes, or cluster runtime commands, and they do not
claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


HELM_CHART_DIR = "helm/edc-translation"

REQUIRED_HELM_FILES = {
    "values": "helm/edc-translation/values.yaml",
    "production_values": "helm/edc-translation/values-production.yaml",
    "staging_values": "helm/edc-translation/values-staging.yaml",
    "kind_local_values": "helm/edc-translation/values-kind-local.yaml",
    "kind_overnight_values": "helm/edc-translation/values-kind-overnight.yaml",
    "network_policy_template": "helm/edc-translation/templates/networkpolicy.yaml",
    "rbac_template": "helm/edc-translation/templates/rbac.yaml",
    "service_account_template": "helm/edc-translation/templates/serviceaccount.yaml",
    "api_deployment_template": "helm/edc-translation/templates/deployment.yaml",
    "worker_deployment_template": (
        "helm/edc-translation/templates/worker-deployment.yaml"
    ),
    "mcp_deployment_template": "helm/edc-translation/templates/mcp-deployment.yaml",
    "production_guard_template": "helm/edc-translation/templates/prod-required.yaml",
}

NETWORK_POLICY_EXPECTATIONS = {
    "enabled_gate": "{{- if .Values.networkPolicy.enabled }}",
    "kind_network_policy": "kind: NetworkPolicy",
    "selects_chart_pods": "podSelector:",
    "declares_ingress_policy_type": "- Ingress",
    "declares_egress_policy_type": "- Egress",
    "has_ingress_rules": "ingress:",
    "has_egress_rules": "egress:",
    "egress_allow_all_is_explicitly_gated": (
        "{{- if .Values.networkPolicy.egressAllowAll }}"
    ),
    "dns_namespace_selector": "kubernetes.io/metadata.name: kube-system",
    "dns_udp_53": "protocol: UDP\n          port: 53",
    "dns_tcp_53": "protocol: TCP\n          port: 53",
    "postgres_enabled_gate": "{{- if .Values.cnpg.enabled }}",
    "postgres_selector_override": ".Values.networkPolicy.postgresPodSelectorLabels",
    "postgres_cluster_default": "cnpg.io/cluster",
    "postgres_port_5432": "port: 5432",
    "kafka_enabled_gate": "{{- if .Values.strimzi.enabled }}",
    "kafka_selector_override": ".Values.networkPolicy.kafkaPodSelectorLabels",
    "kafka_cluster_default": "strimzi.io/cluster",
    "kafka_port_9092": "port: 9092",
    "api_component_selector": '"component" "api"',
    "worker_component_selector": '"component" "worker"',
    "mcp_component_selector": '"component" "mcp"',
    "api_service_port": "port: {{ .Values.service.port }}",
    "mcp_service_port": "port: {{ .Values.mcp.service.port }}",
    "extra_egress_is_explicit_extension": ".Values.networkPolicy.extraEgress",
}

RBAC_EXPECTATIONS = {
    "rbac_create_gate": "{{- if .Values.rbac.create }}",
    "role_kind": "kind: Role",
    "role_binding_kind": "kind: RoleBinding",
    "namespace_scoped_api_group": "apiVersion: rbac.authorization.k8s.io/v1",
    "configmap_get_only_resource": 'resources: ["configmaps"]',
    "configmap_get_only_verb": 'verbs: ["get"]',
    "service_account_subject": "kind: ServiceAccount",
    "service_account_name_binding": 'include "edc-translation.serviceAccountName"',
    "role_ref_is_role": "kind: Role",
}

SERVICE_ACCOUNT_EXPECTATIONS = {
    "service_account_create_gate": "{{- if .Values.serviceAccount.create }}",
    "service_account_kind": "kind: ServiceAccount",
    "uses_chart_service_account_name": 'include "edc-translation.serviceAccountName"',
    "automount_token_controlled_by_values": (
        "automountServiceAccountToken: "
        "{{ .Values.serviceAccount.automountServiceAccountToken }}"
    ),
}

POD_SECURITY_VALUE_EXPECTATIONS = {
    "run_as_non_root": "runAsNonRoot: true",
    "run_as_user": "runAsUser: 65532",
    "seccomp_runtime_default": "type: RuntimeDefault",
    "allow_privilege_escalation_false": "allowPrivilegeEscalation: false",
    "read_only_root_filesystem": "readOnlyRootFilesystem: true",
    "drop_all_capabilities": "drop:\n      - ALL",
}

DEPLOYMENT_SECURITY_EXPECTATIONS = {
    "uses_service_account": 'serviceAccountName: {{ include "edc-translation.serviceAccountName" . }}',
    "sets_automount_token": (
        "automountServiceAccountToken: "
        "{{ .Values.serviceAccount.automountServiceAccountToken }}"
    ),
    "uses_pod_security_context": "toYaml .Values.podSecurityContext",
    "uses_container_security_context": "toYaml .Values.securityContext",
}

PRODUCTION_GUARD_EXPECTATIONS = {
    "requires_network_policy": (
        'fail "production profile requires networkPolicy.enabled=true"'
    ),
}

PRODUCTION_EVIDENCE_REQUIREMENTS = (
    {
        "type": "rendered_manifest_review",
        "required_artifact": (
            "reviewed helm template output for the production values profile "
            "tied to the current commit"
        ),
        "must_prove": [
            "NetworkPolicy, Role, RoleBinding, ServiceAccount, and all workloads render",
            "production values do not set networkPolicy.egressAllowAll=true",
            "service account token automount remains false unless formally approved",
        ],
    },
    {
        "type": "cni_network_policy_controller",
        "required_artifact": (
            "approved cluster evidence identifying the CNI/network-policy "
            "controller enforcing the namespace"
        ),
        "must_prove": [
            "NetworkPolicy resources are enforced by the target cluster",
            "the target namespace is covered by the enforcing CNI",
        ],
    },
    {
        "type": "cni_allow_probe",
        "required_artifact": (
            "reviewed kubectl exec probe transcript from API, worker, and MCP "
            "pods for allowed DNS/Postgres/Kafka/API/MCP paths"
        ),
        "must_prove": [
            "DNS UDP/TCP 53 to kube-system succeeds",
            "Postgres TCP 5432 succeeds only to the approved CNPG selector",
            "Kafka TCP 9092 succeeds only to the approved Strimzi selector",
            "API and MCP service ports succeed only for chart-selected pods",
        ],
    },
    {
        "type": "cni_deny_probe",
        "required_artifact": (
            "reviewed kubectl exec probe transcript proving denied egress and "
            "denied ingress paths fail closed"
        ),
        "must_prove": [
            "unlisted external egress is denied",
            "unlisted same-namespace pod egress is denied",
            "cross-namespace ingress outside approved selectors is denied",
            "Kubernetes API access from application pods is denied by network path",
        ],
    },
    {
        "type": "kubectl_auth_can_i",
        "required_artifact": (
            "reviewed kubectl auth can-i transcript using the rendered service "
            "account identity"
        ),
        "must_prove": [
            "get configmaps is allowed only where the Role grants it",
            "list/watch secrets, pods, deployments, jobs, and events are denied",
            "cluster-scoped permissions are denied",
        ],
    },
    {
        "type": "pod_security_runtime",
        "required_artifact": (
            "reviewed kubectl get pod JSON or admission report for API, worker, "
            "and MCP pods"
        ),
        "must_prove": [
            "runAsNonRoot=true and seccompProfile=RuntimeDefault are applied",
            "allowPrivilegeEscalation=false is applied",
            "capabilities.drop includes ALL",
            "service account token automount is false on running pods",
        ],
    },
)

BHS_100_BLOCKERS = (
    "No reviewed rendered production manifest artifact is captured here.",
    "No approved CNI/network-policy controller enforcement evidence is captured here.",
    "No reviewed allow/deny network probe transcript from running pods is captured here.",
    "No reviewed kubectl auth can-i transcript for the rendered service account is captured here.",
    "No runtime pod security admission or kubectl pod JSON evidence is captured here.",
    "Local Helm source inspection cannot raise production/live BHS to 100.",
)


def network_rbac_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-37 local NetworkPolicy/RBAC evidence contract."""

    return {
        "phase": "PHASE-37",
        "scope": "local_offline_network_rbac_pod_security_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "required_files": dict(REQUIRED_HELM_FILES),
        "source_surfaces": {
            "network_policy": list(NETWORK_POLICY_EXPECTATIONS),
            "rbac": list(RBAC_EXPECTATIONS),
            "service_account": list(SERVICE_ACCOUNT_EXPECTATIONS),
            "pod_security_values": list(POD_SECURITY_VALUE_EXPECTATIONS),
            "deployment_templates": list(DEPLOYMENT_SECURITY_EXPECTATIONS),
        },
        "typed_production_evidence_requirements": [
            dict(requirement) for requirement in PRODUCTION_EVIDENCE_REQUIREMENTS
        ],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_network_rbac_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in Helm source text without invoking Helm or kubectl."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_HELM_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}
    file_existence = {key: path.is_file() for key, path in paths.items()}

    inspections = {
        "network_policy": _inspect_network_policy_template(
            texts["network_policy_template"]
        ),
        "rbac": _inspect_rbac_template(texts["rbac_template"]),
        "service_account": _inspect_service_account_template(
            texts["service_account_template"]
        ),
        "pod_security_values": _inspect_pod_security_values(texts["values"]),
        "deployment_templates": _inspect_deployment_templates(texts),
        "profile_values": _inspect_profile_values(texts),
        "production_guards": _token_results(
            texts["production_guard_template"],
            PRODUCTION_GUARD_EXPECTATIONS,
        ),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-37",
        "scope": "helm_network_rbac_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "typed_production_evidence_requirements": [
            dict(requirement) for requirement in PRODUCTION_EVIDENCE_REQUIREMENTS
        ],
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase37_network_rbac_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-37 contract and local source inspection."""

    contract = network_rbac_evidence_contract()
    inspection = inspect_network_rbac_sources(root=root)
    return {
        "phase": "PHASE-37",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": contract,
        "network_rbac_source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": contract["remaining_blockers_for_bhs_100"],
    }


def _inspect_network_policy_template(text: str) -> dict[str, bool]:
    results = _token_results(text, NETWORK_POLICY_EXPECTATIONS)
    results["does_not_unconditionally_allow_all_egress"] = "- {}\n" not in text or (
        NETWORK_POLICY_EXPECTATIONS["egress_allow_all_is_explicitly_gated"] in text
    )
    results["has_namespace_or_pod_scoped_boundaries"] = (
        "namespaceSelector:" in text and "podSelector:" in text
    )
    results["has_default_denyish_policy_shape"] = (
        results["kind_network_policy"]
        and results["selects_chart_pods"]
        and results["declares_ingress_policy_type"]
        and results["declares_egress_policy_type"]
        and results["has_ingress_rules"]
        and results["has_egress_rules"]
        and results["does_not_unconditionally_allow_all_egress"]
    )
    results["has_required_egress_paths"] = all(
        results[key]
        for key in (
            "dns_namespace_selector",
            "dns_udp_53",
            "dns_tcp_53",
            "postgres_port_5432",
            "kafka_port_9092",
            "api_service_port",
            "mcp_service_port",
        )
    )
    return results


def _inspect_rbac_template(text: str) -> dict[str, bool]:
    results = _token_results(text, RBAC_EXPECTATIONS)
    results["does_not_declare_cluster_role"] = "kind: ClusterRole" not in text
    results["does_not_bind_cluster_role"] = "kind: ClusterRoleBinding" not in text
    results["avoids_secret_access"] = "secrets" not in text.casefold()
    results["minimal_namespace_role_shape"] = (
        results["role_kind"]
        and results["role_binding_kind"]
        and results["configmap_get_only_resource"]
        and results["configmap_get_only_verb"]
        and results["does_not_declare_cluster_role"]
        and results["does_not_bind_cluster_role"]
        and results["avoids_secret_access"]
    )
    return results


def _inspect_service_account_template(text: str) -> dict[str, bool]:
    results = _token_results(text, SERVICE_ACCOUNT_EXPECTATIONS)
    results["has_automount_token_boundary"] = results[
        "automount_token_controlled_by_values"
    ]
    return results


def _inspect_pod_security_values(text: str) -> dict[str, bool]:
    results = _token_results(text, POD_SECURITY_VALUE_EXPECTATIONS)
    results["pod_security_defaults_hardened"] = all(
        results[key]
        for key in (
            "run_as_non_root",
            "run_as_user",
            "seccomp_runtime_default",
            "allow_privilege_escalation_false",
            "read_only_root_filesystem",
            "drop_all_capabilities",
        )
    )
    return results


def _inspect_deployment_templates(texts: dict[str, str]) -> dict[str, dict[str, bool]]:
    template_keys = {
        "api": "api_deployment_template",
        "worker": "worker_deployment_template",
        "mcp": "mcp_deployment_template",
    }
    inspections: dict[str, dict[str, bool]] = {}
    for component, template_key in template_keys.items():
        results = _token_results(
            texts[template_key],
            DEPLOYMENT_SECURITY_EXPECTATIONS,
        )
        results["security_contexts_applied"] = all(
            results[key]
            for key in (
                "uses_service_account",
                "sets_automount_token",
                "uses_pod_security_context",
                "uses_container_security_context",
            )
        )
        inspections[component] = results
    return inspections


def _inspect_profile_values(texts: dict[str, str]) -> dict[str, dict[str, bool]]:
    values_text = texts["values"]
    production_text = texts["production_values"]
    staging_text = texts["staging_values"]
    kind_local_text = texts["kind_local_values"]
    kind_overnight_text = texts["kind_overnight_values"]

    return {
        "default": {
            "network_policy_disabled_by_default": "networkPolicy:\n  enabled: false"
            in values_text,
            "egress_allow_all_false_by_default": "egressAllowAll: false" in values_text,
            "service_account_automount_false_by_default": (
                "automountServiceAccountToken: false" in values_text
            ),
            "rbac_create_true_by_default": "rbac:\n  create: true" in values_text,
            "extra_egress_empty_by_default": "extraEgress: []" in values_text,
        },
        "production": {
            "network_policy_enabled": "networkPolicy:\n  enabled: true"
            in production_text,
            "rbac_create_enabled": "rbac:\n  create: true" in production_text,
            "service_account_create_enabled": "serviceAccount:\n  create: true"
            in production_text,
            "does_not_override_automount_to_true": (
                "automountServiceAccountToken: true" not in production_text
            ),
            "does_not_enable_egress_allow_all": (
                "egressAllowAll: true" not in production_text
            ),
            "declares_postgres_selector": "postgresPodSelectorLabels:"
            in production_text,
            "declares_kafka_selector": "kafkaPodSelectorLabels:" in production_text,
            "declares_ingress_namespace_selector": "ingressNamespaceSelector:"
            in production_text,
            "declares_monitoring_namespace_selector": (
                "monitoringNamespaceSelector:" in production_text
            ),
        },
        "staging": {
            "network_policy_enabled": "networkPolicy:\n  enabled: true"
            in staging_text,
            "does_not_enable_egress_allow_all": (
                "egressAllowAll: true" not in staging_text
            ),
        },
        "kind_local": {
            "automount_token_false": "automountServiceAccountToken: false"
            in kind_local_text,
            "rbac_create_enabled": "rbac:\n  create: true" in kind_local_text,
            "does_not_enable_egress_allow_all": (
                "egressAllowAll: true" not in kind_local_text
            ),
        },
        "kind_overnight": {
            "network_policy_enabled": "networkPolicy:\n  enabled: true"
            in kind_overnight_text,
            "automount_token_false": "automountServiceAccountToken: false"
            in kind_overnight_text,
            "rbac_create_enabled": "rbac:\n  create: true" in kind_overnight_text,
            "does_not_enable_egress_allow_all": (
                "egressAllowAll: true" not in kind_overnight_text
            ),
        },
    }


def _source_blockers(
    file_existence: dict[str, bool],
    inspections: dict[str, Any],
) -> list[str]:
    blockers: list[str] = [
        f"missing required Helm file: {key}"
        for key, exists in file_existence.items()
        if not exists
    ]

    blockers.extend(
        _false_paths(
            "network_policy",
            inspections["network_policy"],
            required_keys=(
                "has_default_denyish_policy_shape",
                "has_namespace_or_pod_scoped_boundaries",
                "has_required_egress_paths",
                "postgres_enabled_gate",
                "kafka_enabled_gate",
                "extra_egress_is_explicit_extension",
            ),
        )
    )
    blockers.extend(
        _false_paths(
            "rbac",
            inspections["rbac"],
            required_keys=(
                "minimal_namespace_role_shape",
                "rbac_create_gate",
                "service_account_subject",
                "service_account_name_binding",
            ),
        )
    )
    blockers.extend(
        _false_paths(
            "service_account",
            inspections["service_account"],
            required_keys=(
                "service_account_create_gate",
                "service_account_kind",
                "has_automount_token_boundary",
            ),
        )
    )
    blockers.extend(
        _false_paths(
            "pod_security_values",
            inspections["pod_security_values"],
            required_keys=("pod_security_defaults_hardened",),
        )
    )

    for component, values in inspections["deployment_templates"].items():
        blockers.extend(
            _false_paths(
                f"deployment_templates.{component}",
                values,
                required_keys=("security_contexts_applied",),
            )
        )

    profile_requirements = {
        "default": (
            "egress_allow_all_false_by_default",
            "service_account_automount_false_by_default",
            "rbac_create_true_by_default",
        ),
        "production": (
            "network_policy_enabled",
            "rbac_create_enabled",
            "service_account_create_enabled",
            "does_not_override_automount_to_true",
            "does_not_enable_egress_allow_all",
            "declares_postgres_selector",
            "declares_kafka_selector",
        ),
        "staging": ("network_policy_enabled", "does_not_enable_egress_allow_all"),
        "kind_overnight": (
            "network_policy_enabled",
            "automount_token_false",
            "rbac_create_enabled",
            "does_not_enable_egress_allow_all",
        ),
    }
    for profile, required_keys in profile_requirements.items():
        blockers.extend(
            _false_paths(
                f"profile_values.{profile}",
                inspections["profile_values"][profile],
                required_keys=required_keys,
            )
        )

    blockers.extend(
        _false_paths(
            "production_guards",
            inspections["production_guards"],
            required_keys=("requires_network_policy",),
        )
    )
    return blockers


def _false_paths(
    prefix: str,
    results: dict[str, bool],
    *,
    required_keys: tuple[str, ...],
) -> list[str]:
    return [
        f"{prefix}.{key} did not pass source inspection"
        for key in required_keys
        if results.get(key) is not True
    ]


def _token_results(text: str, tokens: dict[str, str]) -> dict[str, bool]:
    return {key: token in text for key, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
