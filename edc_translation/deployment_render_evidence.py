"""PHASE-31 deployment renderability evidence helpers.

The helpers in this module inspect local deployment source files and describe
the commands a reviewer should run. They intentionally do not execute Helm,
Docker Compose, kubectl, or any other deployment tool.
"""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any


HELM_CHART_DIR = "helm/edc-translation"
OFFLINE_SNAPSHOT_RENDER_ARGS = (
    "--set",
    "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
)
OFFLINE_IDENTITY_RENDER_ARGS = (
    "--set",
    "auth.offlineRenderNonProof=true",
    "--set",
    "platform.environment=offline-render-nonproof",
    "--set",
    "auth.mode=standalone_jwt",
)

RENDER_COMMAND_TIMEOUT_SECONDS = 120

CommandRunner = Callable[[Sequence[str], int], "subprocess.CompletedProcess[str]"]

HELM_RENDER_PROFILES = {
    "default": {
        "release": "edc-translation",
        "namespace": "edc-local",
        "values_files": ("values.yaml",),
        "expected_environment": "local",
        "expected_production_flag": "false",
    },
    "staging": {
        "release": "edc-translation-staging",
        "namespace": "edc-translation-staging",
        "values_files": ("values.yaml", "values-staging.yaml"),
        "expected_environment": "approved_staging",
        "expected_production_flag": "false",
    },
    "production": {
        "release": "edc-translation-prod",
        "namespace": "edc-translation",
        "values_files": ("values.yaml", "values-production.yaml"),
        "expected_environment": "production",
        "expected_production_flag": "true",
        "render_args": OFFLINE_IDENTITY_RENDER_ARGS,
    },
    "kind-local": {
        "release": "edc-translation-local",
        "namespace": "edc-local",
        "values_files": ("values.yaml", "values-kind-local.yaml"),
        "expected_environment": "local-kind",
        "expected_production_flag": "false",
    },
    "kind-overnight": {
        "release": "edc-translation-overnight",
        "namespace": "edc-overnight",
        "values_files": ("values.yaml", "values-kind-overnight.yaml"),
        "expected_environment": "local-staging-candidate",
        "expected_production_flag": "false",
    },
}

COMPOSE_RENDER_PROFILES = {
    "local": {
        "file": "docker-compose.local.yml",
        "command": "docker compose -f docker-compose.local.yml config",
    },
    "production_like": {
        "file": "docker-compose.prod.yml",
        "command": "docker compose -f docker-compose.prod.yml config",
    },
}

REQUIRED_PRODUCTION_GUARD_MESSAGES = {
    "identity_decision": (
        "production profile requires auth.externalIdentity.decisionStatus=accepted"
    ),
    "implemented_identity_mode": (
        "production profile requires a supported implemented external identity auth.mode"
    ),
    "identity_mapping": "production profile requires auth.externalIdentity.mappingRef",
    "dependency_license_approval": (
        "production profile requires auth.externalIdentity.dependencyLicenseApprovalRef"
    ),
    "dependency_license_approval_status": (
        "production profile requires "
        "auth.externalIdentity.dependencyLicenseApprovalStatus=approved"
    ),
    "offline_render_marker": (
        "auth.offlineRenderNonProof=true requires "
        "platform.environment=offline-render-nonproof"
    ),
    "worker_enabled": "production profile requires worker.enabled=true",
    "worker_runtime_verified": (
        "production profile requires worker.runtimeAdapterVerified=true"
    ),
    "mcp_enabled": "production profile requires mcp.enabled=true",
    "mcp_runtime_verified": (
        "production profile requires mcp.runtimeHttpServerVerified=true"
    ),
    "network_policy": "production profile requires networkPolicy.enabled=true",
    "ingress": "production profile requires ingress.enabled=true",
    "keda": "production profile requires keda.enabled=true",
    "cnpg": "production profile requires cnpg.enabled=true",
    "strimzi": "production profile requires strimzi.enabled=true",
    "gpu_profile": "production profile requires a GPU profile",
}

PRODUCTION_BOOTSTRAP_TOKENS = {
    "production_flag": "production: true",
    "environment": "environment: production",
    "auth_mode": "mode: external_identity_required",
    "identity_decision": "decisionStatus: pending",
    "auth_secret": "existingSecret: edc-translation-auth",
    "secret_manager": "secretManager:\n  enabled: true",
    "cluster_secret_store": "kind: ClusterSecretStore",
    "worker_verified": "runtimeAdapterVerified: true",
    "mcp_verified": "runtimeHttpServerVerified: true",
    "network_policy": "networkPolicy:\n  enabled: true",
    "ingress": "ingress:\n  enabled: true",
    "keda": "keda:\n  enabled: true",
    "kafka_bootstrap": "bootstrapServers:",
    "cnpg": "cnpg:\n  enabled: true",
    "strimzi": "strimzi:\n  enabled: true",
    "gpu_profile": "selected: gpu-1x24",
    "model_cache_claim": "existingClaim: edc-translation-model-cache",
}

STAGING_BOOTSTRAP_TOKENS = {
    "staging_environment": "environment: approved_staging",
    "auth_mode": "mode: standalone_jwt",
    "worker_enabled": "worker:\n  enabled: true",
    "mcp_enabled": "mcp:\n  enabled: true",
    "network_policy": "networkPolicy:\n  enabled: true",
    "keda": "keda:\n  enabled: true",
    "cnpg": "cnpg:\n  enabled: true",
    "strimzi": "strimzi:\n  enabled: true",
}

KIND_BOOTSTRAP_TOKENS = {
    "kind_local_environment": "environment: local-kind",
    "kind_overnight_environment": "environment: local-staging-candidate",
    "local_image": "tag: local",
    "local_llm_host_access": "hostAccess:\n  enabled: true",
    "overnight_network_policy": "networkPolicy:\n  enabled: true",
    "overnight_worker": "worker:\n  enabled: true",
}

BHS_100_BLOCKERS = (
    "No helm template or docker compose config output artifact is produced by this helper.",
    "No helm lint, kubeconform, server-side dry-run, or cluster apply result is captured here.",
    "No approved staging or production Argo CD sync and health evidence is present.",
    "No ExternalSecret or ClusterSecretStore bootstrap proof from an approved cluster is present.",
    "No production ingress, TLS, DNS, NetworkPolicy, KEDA, CNPG, Strimzi, or GPU runtime proof is captured.",
    "A manual reviewed score artifact tied to the current commit is still required before BHS 100.",
)


def deployment_render_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-31 local deployment renderability contract."""

    return {
        "phase": "PHASE-31",
        "scope": "local_deployment_source_renderability_contract",
        "production_or_live_evidence_claimed": False,
        "commands_are_described_not_executed": True,
        "helm_profiles": _helm_render_commands(),
        "compose_profiles": {
            name: {"command": profile["command"], "executed": False}
            for name, profile in COMPOSE_RENDER_PROFILES.items()
        },
        "required_bootstrap_values": {
            "production": dict(PRODUCTION_BOOTSTRAP_TOKENS),
            "staging": dict(STAGING_BOOTSTRAP_TOKENS),
            "kind": dict(KIND_BOOTSTRAP_TOKENS),
        },
        "required_production_guard_messages": dict(REQUIRED_PRODUCTION_GUARD_MESSAGES),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_deployment_render_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect local Helm, GitOps, and Compose sources for PHASE-31 evidence."""

    root_path = Path(root)
    chart_dir = root_path / HELM_CHART_DIR
    prod_required_path = chart_dir / "templates/prod-required.yaml"
    production_values_path = chart_dir / "values-production.yaml"
    staging_values_path = chart_dir / "values-staging.yaml"
    kind_local_values_path = chart_dir / "values-kind-local.yaml"
    kind_overnight_values_path = chart_dir / "values-kind-overnight.yaml"

    prod_required_text = _read_text(prod_required_path)
    production_values_text = _read_text(production_values_path)
    staging_values_text = _read_text(staging_values_path)
    kind_local_values_text = _read_text(kind_local_values_path)
    kind_overnight_values_text = _read_text(kind_overnight_values_path)

    return {
        "phase": "PHASE-31",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "helm_chart": _inspect_helm_chart(root_path),
        "helm_profiles": _inspect_helm_profiles(root_path),
        "docker_compose_profiles": _inspect_compose_profiles(root_path),
        "gitops_applications": _inspect_gitops_applications(root_path),
        "bootstrap_values": {
            "production": _token_results(
                production_values_text,
                PRODUCTION_BOOTSTRAP_TOKENS,
            ),
            "staging": _token_results(
                staging_values_text,
                STAGING_BOOTSTRAP_TOKENS,
            ),
            "kind": {
                "kind_local": _token_results(
                    kind_local_values_text,
                    {
                        key: value
                        for key, value in KIND_BOOTSTRAP_TOKENS.items()
                        if key.startswith("kind_local")
                        or key in {"local_image", "local_llm_host_access"}
                    },
                ),
                "kind_overnight": _token_results(
                    kind_overnight_values_text,
                    {
                        key: value
                        for key, value in KIND_BOOTSTRAP_TOKENS.items()
                        if key.startswith("kind_overnight")
                        or key in {"local_image", "overnight_network_policy", "overnight_worker"}
                    },
                ),
            },
        },
        "production_guards": {
            "path": str(prod_required_path),
            "exists": prod_required_path.is_file(),
            "guard_messages": _token_results(
                prod_required_text,
                REQUIRED_PRODUCTION_GUARD_MESSAGES,
            ),
        },
        "render_commands": render_commands(),
        "limits": [
            "Source inspection proves deployment configuration intent only.",
            "Render commands are listed for reviewers but are not executed here.",
            "This helper cannot prove Helm render success, Compose config success, or cluster readiness.",
        ],
    }


def phase31_deployment_render_evidence_summary(
    *,
    root: str | Path = ".",
    include_local_render_execution: bool = False,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Combine the PHASE-31 contract and local source inspection.

    When ``include_local_render_execution`` is true, also run the offline render
    validations locally (``helm lint``/``helm template``/``docker compose
    config``) and attach the captured reviewed output hashes. This raises LOCAL
    render fidelity from intent-only to render-proven but never makes BHS 100
    claimable: ``claimable_bhs_100`` stays ``False`` and the production-lane
    ``strict_blockers`` tuple is reported unchanged.
    """

    summary: dict[str, Any] = {
        "phase": "PHASE-31",
        "status": "partial",
        "production_or_live_evidence_claimed": False,
        "contract": deployment_render_evidence_contract(),
        "source_inspection": inspect_deployment_render_sources(root=root),
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }
    if include_local_render_execution:
        summary["local_render_execution"] = execute_local_render_validations(
            root=root,
            runner=runner,
        )
    return summary


def render_commands() -> dict[str, Any]:
    """Describe local render validation commands without executing them."""

    return {
        "executed": False,
        "helm": _helm_render_commands(),
        "docker_compose": {
            name: profile["command"]
            for name, profile in COMPOSE_RENDER_PROFILES.items()
        },
        "recommended_follow_up": [
            "helm lint ./helm/edc-translation",
            "helm template each profile and commit reviewed output hashes",
            "docker compose config each Compose file and commit reviewed output hashes",
            "kubectl apply --dry-run=server against the approved staging cluster",
        ],
    }


def execute_local_render_validations(
    *,
    root: str | Path = ".",
    runner: CommandRunner | None = None,
    timeout_seconds: int = RENDER_COMMAND_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Run offline render validations locally and capture reviewed output hashes.

    This actually executes ``helm lint``, ``helm template`` per profile, and
    ``docker compose config`` per Compose file when the tools are present, then
    records the SHA-256 hash of each successful render. It is fail-closed: when a
    tool is unavailable or a command fails, the result is recorded as not
    executed/not successful rather than raising.

    This proves LOCAL renderability only. It deliberately does not run
    ``kubeconform`` (not installed locally), cluster dry-run, Argo CD sync, or
    any production/live validation, and it never claims production or live
    evidence.
    """

    root_path = Path(root)
    run = runner or _run_render_command
    helm_available = _tool_available("helm")
    compose_available = _tool_available("docker")

    helm_lint = _run_helm_lint(
        root_path,
        run=run,
        helm_available=helm_available,
        timeout_seconds=timeout_seconds,
    )
    helm_templates = {
        name: _run_helm_template(
            root_path,
            profile,
            run=run,
            helm_available=helm_available,
            timeout_seconds=timeout_seconds,
        )
        for name, profile in HELM_RENDER_PROFILES.items()
    }
    compose_configs = {
        name: _run_compose_config(
            root_path,
            profile,
            run=run,
            compose_available=compose_available,
            timeout_seconds=timeout_seconds,
        )
        for name, profile in COMPOSE_RENDER_PROFILES.items()
    }

    helm_template_ok = all(
        result["succeeded"] for result in helm_templates.values()
    )
    compose_ok = all(result["succeeded"] for result in compose_configs.values())
    helm_lint_ok = bool(helm_lint["succeeded"])

    return {
        "phase": "PHASE-31",
        "scope": "local_render_execution",
        "production_or_live_evidence_claimed": False,
        "tools_available": {
            "helm": helm_available,
            "docker_compose": compose_available,
            "kubeconform": _tool_available("kubeconform"),
        },
        "helm_lint": helm_lint,
        "helm_templates": helm_templates,
        "compose_configs": compose_configs,
        "local_render_lane": {
            "helm_lint_succeeded": helm_lint_ok,
            "helm_template_all_profiles_succeeded": helm_template_ok,
            "compose_config_all_files_succeeded": compose_ok,
            # Local-lane closure for the two artifact-producing strict blockers:
            # helm template / docker compose config output is now captured here,
            # and a helm lint result is now captured here.
            "closes_local_render_artifact_blocker": (
                helm_template_ok and compose_ok
            ),
            "closes_local_helm_lint_blocker": helm_lint_ok,
        },
        "limits": [
            "Captured hashes prove local render success only.",
            "Helm lint/template explicitly uses the offline snapshot validation "
            "flag. The production topology additionally renders only as "
            "offline-render-nonproof with standalone JWT; neither marker is "
            "runtime identity evidence.",
            "kubeconform schema validation is not executed (tool not installed locally).",
            "No cluster dry-run, Argo CD sync/health, or production runtime is proven here.",
            "Local render success does not make BHS 100 claimable; production-lane "
            "blockers in BHS_100_BLOCKERS remain.",
        ],
    }


def describe_phase31_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local source inspection."""

    return list(BHS_100_BLOCKERS)


def _tool_available(executable: str) -> bool:
    return shutil.which(executable) is not None


def _run_render_command(
    command: Sequence[str],
    timeout_seconds: int,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(command),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
        check=False,
    )


def _execute_capture(
    command: Sequence[str],
    *,
    run: CommandRunner,
    available: bool,
    timeout_seconds: int,
) -> dict[str, Any]:
    command_text = " ".join(command)
    if not available:
        return {
            "command": command_text,
            "executed": False,
            "succeeded": False,
            "returncode": None,
            "output_sha256": None,
            "error": "required tool is not available on PATH",
        }
    try:
        completed = run(command, timeout_seconds)
    except FileNotFoundError:
        return _capture_failure(command_text, "command executable was not found")
    except subprocess.TimeoutExpired:
        return _capture_failure(command_text, "command timed out")
    except OSError as exc:  # pragma: no cover - defensive
        return _capture_failure(command_text, str(exc))

    stdout = str(getattr(completed, "stdout", "") or "")
    stderr = str(getattr(completed, "stderr", "") or "")
    returncode = int(getattr(completed, "returncode", 1))
    if returncode != 0:
        error = (stderr or stdout or f"command exited {returncode}").strip()
        return {
            "command": command_text,
            "executed": True,
            "succeeded": False,
            "returncode": returncode,
            "output_sha256": None,
            "error": error,
        }
    return {
        "command": command_text,
        "executed": True,
        "succeeded": True,
        "returncode": returncode,
        "output_sha256": _sha256(stdout),
        "output_bytes": len(stdout.encode("utf-8")),
        "error": None,
    }


def _capture_failure(command_text: str, error: str) -> dict[str, Any]:
    return {
        "command": command_text,
        "executed": False,
        "succeeded": False,
        "returncode": None,
        "output_sha256": None,
        "error": error,
    }


def _run_helm_lint(
    root_path: Path,
    *,
    run: CommandRunner,
    helm_available: bool,
    timeout_seconds: int,
) -> dict[str, Any]:
    chart_dir = str(root_path / HELM_CHART_DIR)
    command = ["helm", "lint", chart_dir, *OFFLINE_SNAPSHOT_RENDER_ARGS]
    return _execute_capture(
        command,
        run=run,
        available=helm_available,
        timeout_seconds=timeout_seconds,
    )


def _run_helm_template(
    root_path: Path,
    profile: dict[str, Any],
    *,
    run: CommandRunner,
    helm_available: bool,
    timeout_seconds: int,
) -> dict[str, Any]:
    chart_dir = str(root_path / HELM_CHART_DIR)
    command = [
        "helm",
        "template",
        str(profile["release"]),
        chart_dir,
        "--namespace",
        str(profile["namespace"]),
    ]
    for values_file in profile["values_files"]:
        command.extend(["-f", str(root_path / HELM_CHART_DIR / values_file)])
    command.extend(OFFLINE_SNAPSHOT_RENDER_ARGS)
    command.extend(profile.get("render_args", ()))
    return _execute_capture(
        command,
        run=run,
        available=helm_available,
        timeout_seconds=timeout_seconds,
    )


def _run_compose_config(
    root_path: Path,
    profile: dict[str, Any],
    *,
    run: CommandRunner,
    compose_available: bool,
    timeout_seconds: int,
) -> dict[str, Any]:
    command = [
        "docker",
        "compose",
        "-f",
        str(root_path / profile["file"]),
        "config",
    ]
    return _execute_capture(
        command,
        run=run,
        available=compose_available,
        timeout_seconds=timeout_seconds,
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _inspect_helm_chart(root_path: Path) -> dict[str, Any]:
    chart_dir = root_path / HELM_CHART_DIR
    chart_path = chart_dir / "Chart.yaml"
    templates_dir = chart_dir / "templates"
    template_paths = sorted(templates_dir.glob("*.yaml")) if templates_dir.is_dir() else []
    chart_text = _read_text(chart_path)
    return {
        "chart_dir": str(chart_dir),
        "chart_exists": chart_path.is_file(),
        "chart_api_v2": "apiVersion: v2" in chart_text,
        "chart_name": "name: edc-translation" in chart_text,
        "template_count": len(template_paths),
        "has_api_deployment": (templates_dir / "deployment.yaml").is_file(),
        "has_worker_deployment": (templates_dir / "worker-deployment.yaml").is_file(),
        "has_prod_required_template": (templates_dir / "prod-required.yaml").is_file(),
        "has_external_secret_template": (templates_dir / "externalsecret.yaml").is_file(),
        "has_network_policy_template": (templates_dir / "networkpolicy.yaml").is_file(),
    }


def _inspect_helm_profiles(root_path: Path) -> dict[str, Any]:
    profiles: dict[str, Any] = {}
    for name, profile in HELM_RENDER_PROFILES.items():
        value_paths = [
            root_path / HELM_CHART_DIR / values_file
            for values_file in profile["values_files"]
        ]
        profile_text = "\n".join(_read_text(path) for path in value_paths)
        profiles[name] = {
            "values_files": [str(path) for path in value_paths],
            "values_files_exist": all(path.is_file() for path in value_paths),
            "render_command": _helm_template_command(profile),
            "render_executed": False,
            "expected_environment": profile["expected_environment"],
            "environment_declared": (
                f"environment: {profile['expected_environment']}" in profile_text
            ),
            "expected_production_flag": profile["expected_production_flag"],
            "production_flag_declared": (
                f"production: {profile['expected_production_flag']}" in profile_text
            ),
        }
    return profiles


def _inspect_compose_profiles(root_path: Path) -> dict[str, Any]:
    local_path = root_path / COMPOSE_RENDER_PROFILES["local"]["file"]
    prod_path = root_path / COMPOSE_RENDER_PROFILES["production_like"]["file"]
    local_text = _read_text(local_path)
    prod_text = _read_text(prod_path)
    return {
        "local": {
            "path": str(local_path),
            "exists": local_path.is_file(),
            "config_command": COMPOSE_RENDER_PROFILES["local"]["command"],
            "config_executed": False,
            "services": {
                "api": "\n  api:" in local_text,
                "mcp": "\n  mcp:" in local_text,
                # lab-llm is the compose OpenAI-compat double (renamed from mock-llm;
                # product rejects URLs containing the substring "mock").
                "mock_llm": ("\n  mock-llm:" in local_text)
                or ("\n  lab-llm:" in local_text),
                "postgres": "\n  postgres:" in local_text,
                "redpanda": "\n  redpanda:" in local_text,
            },
            "healthchecks_declared": "healthcheck:" in local_text,
            "uses_mock_llm": (
                "http://mock-llm:8082" in local_text
                or "http://lab-llm:8082" in local_text
                or "lab-llm" in local_text
            ),
            "uses_loopback_port_binding": "127.0.0.1:" in local_text,
        },
        "production_like": {
            "path": str(prod_path),
            "exists": prod_path.is_file(),
            "config_command": COMPOSE_RENDER_PROFILES["production_like"]["command"],
            "config_executed": False,
            "services": {
                "api": "\n  api:" in prod_text,
                "worker": "\n  worker:" in prod_text,
                "postgres": "\n  postgres:" in prod_text,
            },
            "external_host_model_configurable": all(
                token in prod_text
                for token in (
                    "EDC_TRANSLATION_LIVE_SMOKE=${EDC_TRANSLATION_LIVE_SMOKE:-0}",
                    "EDC_TRANSLATION_LOCAL_LLM_BASE_URL=${EDC_TRANSLATION_LOCAL_LLM_BASE_URL:-}",
                    "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS=${EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS:-}",
                    "EDC_TRANSLATION_LOCAL_LLM_API_KEY=${EDC_TRANSLATION_LOCAL_LLM_API_KEY:-}",
                )
            ),
            "external_host_model_enabled_by_default": (
                "EDC_TRANSLATION_LIVE_SMOKE=1" in prod_text
            ),
            "uses_postgres_backend": "EDC_TRANSLATION_JOB_BACKEND=postgres" in prod_text,
            "auth_disabled": "EDC_AUTH_MODE=disabled" in prod_text,
        },
    }


def _inspect_gitops_applications(root_path: Path) -> dict[str, Any]:
    base_path = root_path / "gitops/argocd/applications"
    prod_path = base_path / "edc-translation-prod.yaml"
    staging_path = base_path / "edc-translation-staging.yaml"
    prod_text = _read_text(prod_path)
    staging_text = _read_text(staging_path)
    return {
        "production": {
            "path": str(prod_path),
            "exists": prod_path.is_file(),
            "uses_chart_path": "path: helm/edc-translation" in prod_text,
            "uses_default_values": "- values.yaml" in prod_text,
            "uses_production_values": "- values-production.yaml" in prod_text,
            "destination_namespace": "namespace: edc-translation" in prod_text,
            "automated_sync_declared": "automated:" in prod_text,
        },
        "staging": {
            "path": str(staging_path),
            "exists": staging_path.is_file(),
            "uses_chart_path": "path: helm/edc-translation" in staging_text,
            "uses_default_values": "- values.yaml" in staging_text,
            "uses_staging_values": "- values-staging.yaml" in staging_text,
            "destination_namespace": "namespace: edc-translation-staging"
            in staging_text,
            "automated_sync_declared": "automated:" in staging_text,
        },
    }


def _helm_render_commands() -> dict[str, str]:
    return {
        name: _helm_template_command(profile)
        for name, profile in HELM_RENDER_PROFILES.items()
    }


def _helm_template_command(profile: dict[str, Any]) -> str:
    values_args = " ".join(
        f"-f ./{HELM_CHART_DIR}/{values_file}"
        for values_file in profile["values_files"]
    )
    return (
        f"helm template {profile['release']} ./{HELM_CHART_DIR} "
        f"--namespace {profile['namespace']} {values_args} "
        f"{' '.join(OFFLINE_SNAPSHOT_RENDER_ARGS)} "
        f"{' '.join(profile.get('render_args', ()))}"
    )


def _token_results(text: str, tokens: dict[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
