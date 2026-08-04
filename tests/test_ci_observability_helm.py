from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "helm" / "edc-translation"
LOCAL_MATRIX = ROOT / "scripts" / "local_ci_parity_matrix.sh"
OFFLINE_MARKER = (
    'edc-translation.io/snapshot-validation: "offline-render-only-not-runtime-proof"'
)
PRODUCTION_ARGS = (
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


def _helm(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")
    return subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(CHART),
            "--set",
            "fullnameOverride=edc-translation",
            *args,
        ],
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def _documents(*args: str) -> list[dict]:
    return [item for item in yaml.safe_load_all(_helm(*args).stdout) if item]


def test_local_matrix_production_render_is_explicitly_offline_and_nonclaiming() -> None:
    command = LOCAL_MATRIX.read_text(encoding="utf-8")

    assert "cnpg.backups.volumeSnapshot.offlineRenderValidation=true" in command
    assert "auth.offlineRenderNonProof=true" in command
    assert "platform.environment=offline-render-nonproof" in command
    assert "auth.mode=standalone_jwt" in command
    assert OFFLINE_MARKER in command
    assert "offlineRenderValidation: true" not in (
        CHART / "values-production.yaml"
    ).read_text(encoding="utf-8")
    assert OFFLINE_MARKER in _helm(*PRODUCTION_ARGS).stdout


def test_local_matrix_is_the_authoritative_release_gate() -> None:
    matrix = LOCAL_MATRIX.read_text(encoding="utf-8")

    assert "GitHub Actions are intentionally not used" in matrix
    assert "run_step pytest_full pytest -q" in matrix
    assert "run_step helm_lint helm lint" in matrix


def test_production_metrics_are_scrapeable_but_not_publicly_routable() -> None:
    manifests = _documents(*PRODUCTION_ARGS)
    services = {
        item["metadata"]["name"]: item
        for item in manifests
        if item.get("kind") == "Service"
    }
    deployments = {
        item["metadata"]["labels"].get("app.kubernetes.io/component"): item
        for item in manifests
        if item.get("kind") == "Deployment"
    }

    metrics = services["edc-translation-metrics"]
    assert metrics["spec"] == {
        "type": "ClusterIP",
        "selector": {
            "app.kubernetes.io/name": "edc-translation",
            "app.kubernetes.io/instance": "edc-translation",
            "app.kubernetes.io/component": "api",
        },
        "ports": [{"name": "metrics", "port": 9090, "targetPort": "metrics"}],
    }
    assert services["edc-translation"]["spec"]["ports"] == [
        {"name": "http", "port": 8080, "protocol": "TCP", "targetPort": "http"}
    ]

    for component, port in {"api": "9090", "mcp": "9090", "worker": "8082"}.items():
        annotations = deployments[component]["spec"]["template"]["metadata"]["annotations"]
        assert annotations == {
            **{key: value for key, value in annotations.items() if not key.startswith("prometheus.io/")},
            "prometheus.io/scrape": "true",
            "prometheus.io/path": "/metrics",
            "prometheus.io/port": port,
        }

    ingress = next(item for item in manifests if item.get("kind") == "Ingress")
    backend_names = {
        path["backend"]["service"]["name"]
        for rule in ingress["spec"]["rules"]
        for path in rule["http"]["paths"]
    }
    assert backend_names == {"edc-translation"}

    policy = next(item for item in manifests if item.get("kind") == "NetworkPolicy")
    monitoring_rule = next(
        rule
        for rule in policy["spec"]["ingress"]
        if rule.get("from", [{}])[0]
        .get("namespaceSelector", {})
        .get("matchLabels", {})
        .get("kubernetes.io/metadata.name")
        == "monitoring"
    )
    assert {port["port"] for port in monitoring_rule["ports"]} == {8082, 9090}


@pytest.mark.parametrize(
    ("set_flag", "override", "expected"),
    [
        ("--set", "observability.metricsEnabled=false", "metricsEnabled=true"),
        ("--set-json", "networkPolicy.monitoringNamespaceSelector={}", "monitoringNamespaceSelector"),
        ("--set", "observability.metricsPort=8080", "differ from service.port"),
        ("--set", "observability.metricsPort=8081", "differ from mcp.service.port"),
    ],
)
def test_production_metrics_configuration_fails_closed(
    set_flag: str, override: str, expected: str
) -> None:
    result = _helm(*PRODUCTION_ARGS, set_flag, override, check=False)
    assert result.returncode != 0
    assert expected in result.stderr


def test_default_profile_has_no_metrics_listener_or_service() -> None:
    manifests = _documents()
    assert "edc-translation-metrics" not in {
        item["metadata"]["name"] for item in manifests if item.get("kind") == "Service"
    }
    api = next(
        item
        for item in manifests
        if item.get("kind") == "Deployment"
        and item["metadata"]["labels"].get("app.kubernetes.io/component") == "api"
    )
    assert "prometheus.io/scrape" not in api["spec"]["template"]["metadata"].get(
        "annotations", {}
    )
    assert [
        port["name"] for port in api["spec"]["template"]["spec"]["containers"][0]["ports"]
    ] == ["http"]


def test_chart_does_not_claim_unconfigured_alert_delivery() -> None:
    templates = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (CHART / "templates").glob("*.yaml")
    )
    runbook = " ".join(
        (ROOT / "docs" / "observability-runbook.md")
        .read_text(encoding="utf-8")
        .split()
    )

    assert "kind: PrometheusRule" not in templates
    assert "kind: ServiceMonitor" not in templates
    assert "no Prometheus Operator/API contract" in runbook
    assert "operator guidance, not active alerts" in runbook
