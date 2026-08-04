from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "helm" / "edc-translation"
COMPOSE_FILE = ROOT / "docker-compose.prod.yml"
DEPLOY_SCRIPT = ROOT / "scripts" / "deploy-to-local-k8s.sh"
LOCAL_PROVIDER_ENV = (
    "EDC_TRANSLATION_LIVE_SMOKE",
    "EDC_TRANSLATION_LOCAL_LLM_BASE_URL",
    "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS",
    "EDC_TRANSLATION_LOCAL_LLM_API_KEY",
)


def _compose_config(overrides: dict[str, str] | None = None) -> dict:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker compose is not installed")
    env = os.environ.copy()
    for name in LOCAL_PROVIDER_ENV:
        env.pop(name, None)
    env.update(overrides or {})
    result = subprocess.run(
        [docker, "compose", "-f", str(COMPOSE_FILE), "config"],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return yaml.safe_load(result.stdout)


def _helm(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    helm = shutil.which("helm")
    if helm is None:
        pytest.skip("helm is not installed")
    return subprocess.run(
        [helm, "template", "model-provider", str(CHART), *args],
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def _application_env(rendered: str) -> dict[str, dict]:
    documents = [item for item in yaml.safe_load_all(rendered) if item]
    deployment = next(
        item
        for item in documents
        if item.get("kind") == "Deployment"
        and item["metadata"]["name"] == "model-provider-edc-translation"
    )
    container = next(
        item
        for item in deployment["spec"]["template"]["spec"]["containers"]
        if item["name"] == "edc-translation"
    )
    return {item["name"]: item for item in container["env"]}


def test_production_compose_defaults_external_provider_off() -> None:
    config = _compose_config()

    for service_name in ("api", "worker"):
        env = config["services"][service_name]["environment"]
        assert env["EDC_TRANSLATION_LIVE_SMOKE"] == "0"
        assert env["EDC_TRANSLATION_LOCAL_LLM_BASE_URL"] == ""
        assert env["EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS"] == ""
        assert env["EDC_TRANSLATION_LOCAL_LLM_API_KEY"] == ""
        assert not any(name.startswith("EDC_TRANSLATION_LLM_") for name in env)


def test_production_compose_publishes_database_and_api_on_loopback_only() -> None:
    config = _compose_config()

    assert config["services"]["postgres"]["ports"] == [
        {
            "mode": "ingress",
            "target": 5432,
            "published": "15432",
            "protocol": "tcp",
            "host_ip": "127.0.0.1",
        }
    ]
    assert config["services"]["api"]["ports"] == [
        {
            "mode": "ingress",
            "target": 8080,
            "published": "18080",
            "protocol": "tcp",
            "host_ip": "127.0.0.1",
        }
    ]


def test_production_compose_preserves_explicit_provider_configuration() -> None:
    config = _compose_config(
        {
            "EDC_TRANSLATION_LIVE_SMOKE": "1",
            "EDC_TRANSLATION_LOCAL_LLM_BASE_URL": (
                "http://host.docker.internal:8081/v1"
            ),
            "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS": "model-a,model-b",
            "EDC_TRANSLATION_LOCAL_LLM_API_KEY": "compose-test-token",
        }
    )

    for service_name in ("api", "worker"):
        env = config["services"][service_name]["environment"]
        assert env["EDC_TRANSLATION_LIVE_SMOKE"] == "1"
        assert env["EDC_TRANSLATION_LOCAL_LLM_BASE_URL"] == (
            "http://host.docker.internal:8081/v1"
        )
        assert env["EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS"] == "model-a,model-b"
        assert env["EDC_TRANSLATION_LOCAL_LLM_API_KEY"] == "compose-test-token"


def test_helm_default_and_production_profiles_do_not_enable_local_provider() -> None:
    default_env = _application_env(_helm().stdout)
    production = _helm(
        "-f",
        str(CHART / "values-production.yaml"),
        "--set",
        "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
        "--set",
        "auth.offlineRenderNonProof=true",
        "--set",
        "platform.environment=offline-render-nonproof",
        "--set",
        "auth.mode=standalone_jwt",
    )
    production_env = _application_env(production.stdout)
    production_values = yaml.safe_load(
        (CHART / "values-production.yaml").read_text(encoding="utf-8")
    )

    assert production_values["localLlm"]["enabled"] is False
    for name in LOCAL_PROVIDER_ENV:
        assert name not in default_env
        assert name not in production_env


def test_helm_enabled_provider_injects_gate_exact_models_and_secret(
    tmp_path: Path,
) -> None:
    override = tmp_path / "local-llm.yaml"
    override.write_text(
        yaml.safe_dump(
            {
                "localLlm": {
                    "enabled": True,
                    "baseUrl": "http://host.docker.internal:8081/v1",
                    "modelIds": "model-a,model-b",
                    "apiKey": {
                        "existingSecret": "model-provider-secret",
                        "key": "api-key",
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    env = _application_env(_helm("-f", str(override)).stdout)

    assert env["EDC_TRANSLATION_LIVE_SMOKE"]["value"] == "1"
    assert env["EDC_TRANSLATION_LOCAL_LLM_BASE_URL"]["value"] == (
        "http://host.docker.internal:8081/v1"
    )
    assert env["EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS"]["value"] == (
        "model-a,model-b"
    )
    api_key = env["EDC_TRANSLATION_LOCAL_LLM_API_KEY"]
    assert "value" not in api_key
    assert api_key["valueFrom"]["secretKeyRef"] == {
        "name": "model-provider-secret",
        "key": "api-key",
    }


def test_helm_rejects_enabled_provider_without_exact_model_ids() -> None:
    result = _helm(
        "--set",
        "localLlm.enabled=true",
        "--set",
        "localLlm.baseUrl=http://host.docker.internal:8081/v1",
        check=False,
    )

    assert result.returncode != 0
    assert "localLlm.modelIds with exact provider model IDs is required" in (
        result.stderr
    )


def test_local_k8s_deploy_requires_exact_model_id_before_mutation() -> None:
    script = DEPLOY_SCRIPT.read_text(encoding="utf-8")
    guard = script.index("ERROR: MODEL_ID must be explicitly set")

    assert 'MODEL_ID="${MODEL_ID-}"' in script
    assert "qwen36-heretic-48k" not in script
    assert 'MODEL_ID="${MODEL_ID:-' not in script
    assert '--set-string localLlm.modelIds="$MODEL_ID"' in script
    for mutation in (
        "# --- 1. Build the local image",
        "kubectl create namespace",
        'helm upgrade --install "$RELEASE"',
    ):
        assert guard < script.index(mutation)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    deploy_commands = [
        line
        for line in readme.splitlines()
        if "./scripts/deploy-to-local-k8s.sh" in line
    ]
    assert deploy_commands
    assert all("MODEL_ID=" in line for line in deploy_commands)
