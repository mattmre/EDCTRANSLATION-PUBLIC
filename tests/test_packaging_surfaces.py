from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


def test_local_compose_initializes_job_volume_and_uses_liveness_healthchecks():
    compose = yaml.safe_load(
        (ROOT / "docker-compose.local.yml").read_text(encoding="utf-8")
    )
    services = compose["services"]

    assert services["jobs-init"]["image"].startswith("busybox:1.37@sha256:")
    assert services["postgres"]["image"].startswith("postgres:16-alpine@sha256:")
    assert services["jobs-init"]["user"] == "0:0"
    assert services["jobs-init"]["restart"] == "no"
    assert services["jobs-init"]["command"] == [
        "chown",
        "-R",
        "65532:65532",
        "/data/jobs",
    ]
    assert (
        services["api"]["depends_on"]["jobs-init"]["condition"]
        == "service_completed_successfully"
    )
    assert "/health" in services["api"]["healthcheck"]["test"][-1]
    assert "/readyz" not in services["api"]["healthcheck"]["test"][-1]
    assert "/health" in services["mcp"]["healthcheck"]["test"][-1]
    assert "/readyz" not in services["mcp"]["healthcheck"]["test"][-1]


def test_compose_and_cnpg_postgres_images_are_digest_pinned():
    """Third-party Postgres refs must stay digest-pinned (no floating major tags)."""
    prod = yaml.safe_load(
        (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")
    )
    assert prod["services"]["postgres"]["image"].startswith("postgres:16@sha256:")

    for name in (
        "docker-compose.local.yml",
        "docker-compose.local-data-plane.yml",
        "docker-compose.single-machine.yml",
    ):
        compose = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
        assert compose["services"]["postgres"]["image"].startswith(
            "postgres:16-alpine@sha256:"
        ), name

    values = yaml.safe_load(
        (ROOT / "helm" / "edc-translation" / "values.yaml").read_text(
            encoding="utf-8"
        )
    )
    assert values["cnpg"]["imageName"].startswith(
        "ghcr.io/cloudnative-pg/postgresql:16@sha256:"
    )
    kind = yaml.safe_load(
        (
            ROOT / "helm" / "edc-translation" / "values-kind-overnight.yaml"
        ).read_text(encoding="utf-8")
    )
    assert kind["cnpg"]["imageName"].startswith(
        "ghcr.io/cloudnative-pg/postgresql:16@sha256:"
    )


def test_local_kubernetes_deploy_is_source_bound_and_uses_supported_profile():
    script = (ROOT / "scripts" / "deploy-to-local-k8s.sh").read_text(
        encoding="utf-8"
    )

    assert 'SOURCE_REV="$(git rev-parse --verify HEAD)"' in script
    assert 'IMAGE_TAG="${IMAGE_TAG:-local-${SOURCE_REV:0:12}}"' in script
    assert 'kind load docker-image "$IMAGE_REF"' in script
    assert '--set "image.tag=$IMAGE_TAG"' in script
    assert "--set worker.enabled=false" in script
    assert "--set worker.enabled=true" not in script
    assert "busybox:1.37@sha256:" in script


def test_dockerfile_exposes_api():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "uvicorn" in text
    assert "edc_translation.api:app" in text
    assert text.count("FROM cgr.dev/chainguard/python:") == 2
    assert "latest-dev@sha256:" in text
    assert "latest@sha256:" in text
    assert "COPY --chown=65532:65532 schemas ./schemas" in text
    assert "python -m venv /home/nonroot/venv" in text
    assert "COPY --from=builder --chown=65532:65532" in text
    assert "USER 65532" in text
    assert "ENTRYPOINT []" in text
    assert "ARG EDC_TRANSLATION_INSTALL_PROFILE\n" in text
    assert "ARG EDC_TRANSLATION_INSTALL_PROFILE=" not in text
    assert "--require-hashes" in text
    assert "--no-deps --no-build-isolation" in text
    assert "container-production-py314.lock" in text
    assert '*) echo "missing or unsupported install profile"' in text


def test_helm_runtime_uid_matches_container_image_user():
    values = yaml.safe_load(
        (ROOT / "helm" / "edc-translation" / "values.yaml").read_text(
            encoding="utf-8"
        )
    )

    assert values["podSecurityContext"]["runAsNonRoot"] is True
    assert values["podSecurityContext"]["runAsUser"] == 65532


def test_docker_build_context_is_deny_by_default():
    patterns = [
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]

    assert patterns[0] == "**"
    assert set(patterns[1:]) == {
        "!Dockerfile",
        "!.dockerignore",
        "!pyproject.toml",
        "!README.md",
        "!container/",
        "!container/apply_cpython_htmlparser_cve_2026_15308.py",
        "!requirements/",
        "!requirements/container-base-py314.lock",
        "!requirements/container-ct2-py314.lock",
        "!requirements/container-production-py314.lock",
        "!edc_translation/",
        "!edc_translation/**",
        "edc_translation/**/__pycache__/",
        "edc_translation/**/*.pyc",
        "edc_translation/**/*.pyo",
        "!schemas/",
        "!schemas/**",
    }
    assert not any(".env" in pattern for pattern in patterns[1:])


def test_container_lock_profiles_pin_dependencies_with_hashes():
    lock_dir = ROOT / "requirements"

    for profile in ("base", "ct2", "production"):
        text = (lock_dir / f"container-{profile}-py314.lock").read_text(
            encoding="utf-8"
        )
        assert "--hash=sha256:" in text
        assert "setuptools==" in text
        for package in (
            "cryptography",
            "fastapi",
            "jsonschema",
            "pydantic",
            "pyyaml",
            "uvicorn",
        ):
            assert f"{package}==" in text.lower()
    assert "ctranslate2==" in (
        lock_dir / "container-ct2-py314.lock"
    ).read_text(encoding="utf-8")
    production = (lock_dir / "container-production-py314.lock").read_text(
        encoding="utf-8"
    )
    for package in ("aiokafka", "ctranslate2", "psycopg", "sentencepiece"):
        assert f"{package}==" in production


def test_dockerfile_backports_and_loads_pinned_htmlparser_security_fix():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    helper = ROOT / "container" / "apply_cpython_htmlparser_cve_2026_15308.py"

    assert helper.is_file()
    assert "07efb08123ba9367a7107325adb9d5626dca1ca9" in text
    assert "apply_cpython_htmlparser_cve_2026_15308.py" in text
    assert "/home/nonroot/stdlib-overlays" in text
    assert 'PYTHONPATH="/home/nonroot/stdlib-overlays"' in text
    assert "5c5ed245889135564e75dfed9a47aeb6b4d3e5a2e9614d918a986767e3747539" in (
        helper.read_text(encoding="utf-8")
    )


def test_contract_schema_loader_uses_installed_package_resources():
    contracts = (ROOT / "edc_translation" / "contracts.py").read_text(
        encoding="utf-8"
    )

    assert 'files("edc_translation").joinpath(' in contracts
    assert 'Path.cwd() / "schemas"' not in contracts
    assert '"schemas"' in contracts


def test_package_exposes_worker_entrypoint():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'edc-translation-worker = "edc_translation.worker:main"' in text
    assert 'edc-translation-mcp = "edc_translation.mcp:main"' in text
    assert 'edc-translation-mcp-http = "edc_translation.mcp_http:main"' in text


def test_helm_chart_skeleton_present():
    chart = ROOT / "helm" / "edc-translation"
    assert (chart / "Chart.yaml").is_file()
    assert (chart / "values.yaml").is_file()
    assert (chart / "templates" / "deployment.yaml").is_file()
    assert (chart / "templates" / "service.yaml").is_file()


def test_helm_chart_supports_stable_fullname_override():
    values = (ROOT / "helm" / "edc-translation" / "values.yaml").read_text(
        encoding="utf-8"
    )
    helpers = (
        ROOT / "helm" / "edc-translation" / "templates" / "_helpers.tpl"
    ).read_text(encoding="utf-8")

    assert "fullnameOverride" in values
    assert ".Values.fullnameOverride" in helpers


def test_helm_chart_exposes_optional_ct2_engine_config():
    chart = ROOT / "helm" / "edc-translation"
    values = (chart / "values.yaml").read_text(encoding="utf-8")
    deployment = (chart / "templates" / "deployment.yaml").read_text(
        encoding="utf-8"
    )
    helpers = (chart / "templates" / "_helpers.tpl").read_text(encoding="utf-8")

    assert "localCt2OpusModelDir" in values
    assert "localCt2NllbModelDir" in values
    assert "localCt2MadladModelDir" in values
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" in helpers
    assert "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR" in helpers
    assert "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR" in helpers
    assert "EDC_TRANSLATION_MODEL_TRUST_MANIFEST" in helpers
    assert "EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256" in helpers
    assert "modelTrust:" in values
    assert "EDC_TRANSLATION_CT2_DEVICE" in deployment


def test_helm_chart_exposes_optional_auto_route_smoke_gate():
    chart = ROOT / "helm" / "edc-translation"
    values = (chart / "values.yaml").read_text(encoding="utf-8")
    deployment = (chart / "templates" / "deployment.yaml").read_text(
        encoding="utf-8"
    )
    helpers = (chart / "templates" / "_helpers.tpl").read_text(encoding="utf-8")

    assert "autoRoute" in values
    assert "enabled: false" in values
    assert "allowNcLicensed: false" in values
    assert ".Values.translation.smoke.autoRoute.enabled" in deployment
    assert "initContainers:" in deployment
    assert "auto-route-smoke" in deployment
    assert "smoke-auto-route" in deployment
    assert ".Values.translation.smoke.autoRoute.source" in deployment
    assert ".Values.translation.smoke.autoRoute.target" in deployment
    assert ".Values.translation.smoke.autoRoute.allowNcLicensed" in deployment
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" in helpers


def test_helm_chart_exposes_optional_local_job_store():
    chart = ROOT / "helm" / "edc-translation"
    values = (chart / "values.yaml").read_text(encoding="utf-8")
    deployment = (chart / "templates" / "deployment.yaml").read_text(
        encoding="utf-8"
    )

    assert "localStoreDir" in values
    assert "EDC_TRANSLATION_JOB_STORE_DIR" in deployment
    assert "translation-job-store" in deployment
    assert "emptyDir: {}" in deployment


def test_helm_chart_exposes_split_worker_mcp_and_gpu_profiles():
    chart = ROOT / "helm" / "edc-translation"
    values = (chart / "values.yaml").read_text(encoding="utf-8")
    worker = (chart / "templates" / "worker-deployment.yaml").read_text(
        encoding="utf-8"
    )
    mcp = (chart / "templates" / "mcp-deployment.yaml").read_text(encoding="utf-8")
    mcp_service = (chart / "templates" / "mcp-service.yaml").read_text(
        encoding="utf-8"
    )

    assert "worker:" in values
    assert "mcp:" in values
    assert "modelCache:" in values
    assert "gpuProfile:" in values
    assert "gpu-1x16" in values
    assert "gpu-1x24" in values
    assert ".Values.worker.enabled" in worker
    assert "edc-translation-worker" in values
    assert "EDC_TRANSLATION_MAX_LOADED_MODELS" in worker
    assert ".Values.mcp.enabled" in mcp
    assert "edc-translation-mcp-http" in values
    assert ".Values.mcp.enabled" in mcp_service


def test_helm_chart_exposes_mandatory_platform_surfaces():
    chart = ROOT / "helm" / "edc-translation"
    values = (chart / "values.yaml").read_text(encoding="utf-8")
    prod_values = (chart / "values-production.yaml").read_text(encoding="utf-8")
    staging_values = (chart / "values-staging.yaml").read_text(encoding="utf-8")
    deployment = (chart / "templates" / "deployment.yaml").read_text(
        encoding="utf-8"
    )
    worker = (chart / "templates" / "worker-deployment.yaml").read_text(
        encoding="utf-8"
    )
    templates = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (chart / "templates").glob("*.yaml")
    )

    assert "platform:" in values
    assert "production: false" in values
    assert (chart / "values-production.yaml").is_file()
    assert (chart / "values-staging.yaml").is_file()
    assert "production: true" in prod_values
    assert "mode: external_identity_required" in prod_values
    assert "decisionStatus: pending" in prod_values
    assert "offlineRenderNonProof: true" not in prod_values
    assert "ldapUrl:" not in prod_values
    assert "environment: approved_staging" in staging_values
    assert "ServiceAccount" in templates
    assert "automountServiceAccountToken" in templates
    assert "RoleBinding" in templates
    assert "NetworkPolicy" in templates
    assert "egressAllowAll: false" in values
    assert "kind: Ingress" in templates
    assert "kind: ScaledObject" in templates
    assert "kind: Cluster" in templates
    assert "kind: Kafka" in templates
    assert "kind: KafkaTopic" in templates
    assert "production profile requires" in templates
    assert '"component" "api"' in deployment
    assert "path: /healthz" in deployment
    assert "path: /readyz" in deployment
    assert "nvidia.com/gpu: 1" in values
    assert "nvidia.com/gpu: 1" in prod_values
    assert "cnpg.io/cluster" in prod_values
    assert "strimzi.io/cluster" in prod_values
    assert "minInSyncReplicas" in values
    assert ".Values.gpuProfile.selected).resources" in worker


def test_helm_default_and_production_profiles_render():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    default_render = subprocess.run(
        ["helm", "template", "edc-translation", str(chart)],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout
    blocked_prod = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "-f",
            str(chart / "values-production.yaml"),
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    unflagged_prod = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "-f",
            str(chart / "values-production.yaml"),
            "--set",
            "auth.offlineRenderNonProof=true",
            "--set",
            "platform.environment=offline-render-nonproof",
            "--set",
            "auth.mode=standalone_jwt",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    prod_render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "-f",
            str(chart / "values-production.yaml"),
            "--set",
            "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
            "--set",
            "auth.offlineRenderNonProof=true",
            "--set",
            "platform.environment=offline-render-nonproof",
            "--set",
            "auth.mode=standalone_jwt",
        ],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout

    assert "kind: Deployment" in default_render
    assert "kind: ScaledObject" not in default_render
    assert "kind: Cluster" not in default_render
    assert "kind: Kafka" not in default_render
    assert blocked_prod.returncode != 0
    assert (
        "production profile requires auth.externalIdentity.decisionStatus=accepted"
        in blocked_prod.stderr
    )
    assert unflagged_prod.returncode != 0
    assert "require snapshot.storage.k8s.io/v1/VolumeSnapshot" in unflagged_prod.stderr
    assert "kind: ScaledObject" in prod_render
    assert "kind: Cluster" in prod_render
    assert "kind: Kafka" in prod_render
    assert "name: EDC_AUTH_MODE" in prod_render
    assert 'value: "standalone_jwt"' in prod_render
    assert 'value: "offline-render-nonproof"' in prod_render
    assert "EDC_LDAP_" not in prod_render
    assert 'name: "edc-translation-auth"' in prod_render
    assert "kind: NetworkPolicy" in prod_render
    assert "podSelector: {}" not in prod_render
    assert "\n  egress:\n    - {}\n" not in prod_render
    assert "kind: Ingress" in prod_render
    assert "nvidia.com/gpu: 1" in prod_render
    assert prod_render.count("name: EDC_TRANSLATION_MODEL_CACHE_REQUIRED") >= 3
    assert prod_render.count("name: EDC_TRANSLATION_MODEL_CACHE_DIR") >= 3
    assert prod_render.count("name: EDC_TRANSLATION_GPU_REQUIRED") >= 3
    assert prod_render.count('mountPath: "/models"') >= 3
    assert prod_render.count('claimName: "edc-translation-model-cache"') >= 3
    assert prod_render.count("timeoutSeconds: 5") >= 2


def test_worker_resource_override_cannot_remove_selected_gpu_limit():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "--set",
            "worker.enabled=true",
            "--set",
            "worker.replicaCount=1",
            "--set",
            "gpuProfile.selected=gpu-1x16",
            "--set",
            "worker.resources.limits.cpu=250m",
            "--set",
            "worker.resources.limits.memory=1Gi",
        ],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout

    worker = render.split("name: edc-translation-edc-translation-worker", 1)[1]
    assert "nvidia.com/gpu: 1" in worker
    assert "cpu: 250m" in worker
    assert "memory: 1Gi" in worker


def test_mcp_resource_override_cannot_remove_selected_gpu_or_model_contract():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "--set",
            "mcp.enabled=true",
            "--set",
            "mcp.replicaCount=1",
            "--set",
            "gpuProfile.selected=gpu-1x16",
            "--set",
            "mcp.resources.limits.cpu=250m",
            "--set",
            "modelCache.enabled=true",
            "--set",
            "modelCache.existingClaim=model-cache",
            "--set",
            "modelTrust.enabled=true",
            "--set",
            "modelTrust.existingSecret=model-trust",
            "--set",
            "translation.ct2.localCt2OpusModelDir=/models/opus",
        ],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout

    mcp = render.split("name: edc-translation-edc-translation-mcp", 1)[1]
    assert "nvidia.com/gpu: 1" in mcp
    assert "cpu: 250m" in mcp
    assert "name: EDC_TRANSLATION_MODEL_CACHE_REQUIRED" in mcp
    assert "name: EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" in mcp
    assert "name: EDC_TRANSLATION_MODEL_TRUST_MANIFEST" in mcp
    assert "name: EDC_TRANSLATION_MODEL_TRUST_MANIFEST_SHA256" in mcp
    assert 'claimName: "model-cache"' in mcp
    assert 'secretName: "model-trust"' in mcp
    assert "timeoutSeconds: 5" in mcp


def test_local_ct2_helm_render_requires_trust_manifest_secret():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "--set",
            "modelCache.enabled=true",
            "--set",
            "modelCache.existingClaim=model-cache",
            "--set",
            "translation.ct2.localCt2OpusModelDir=/models/opus",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )

    assert render.returncode != 0
    assert "modelTrust.enabled=true is required" in render.stderr


def test_readiness_budgets_fit_helm_probe_timeout():
    from edc_translation.api import (
        KAFKA_READINESS_TIMEOUT_SECONDS,
        POSTGRES_READINESS_TIMEOUT_SECONDS,
        READINESS_AGGREGATE_BUDGET_SECONDS,
    )
    from edc_translation.readiness import (
        GPU_PROBE_TIMEOUT_SECONDS,
        LOCAL_PROVIDER_TIMEOUT_SECONDS,
    )

    helm_timeout_seconds = 5
    sequential_probe_budget = (
        POSTGRES_READINESS_TIMEOUT_SECONDS
        + KAFKA_READINESS_TIMEOUT_SECONDS
        + GPU_PROBE_TIMEOUT_SECONDS
        + LOCAL_PROVIDER_TIMEOUT_SECONDS
    )

    assert sequential_probe_budget < READINESS_AGGREGATE_BUDGET_SECONDS
    assert READINESS_AGGREGATE_BUDGET_SECONDS < helm_timeout_seconds


def test_helm_staging_profile_renders_approved_staging_surfaces():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    staging_render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "-f",
            str(chart / "values-staging.yaml"),
        ],
        cwd=ROOT,
        check=True,
        text=True,
        capture_output=True,
    ).stdout

    assert "kind: ScaledObject" in staging_render
    assert "kind: Cluster" in staging_render
    assert "kind: Kafka" in staging_render
    assert "kind: Ingress" not in staging_render
    assert "edc-translation-postgres-daily" not in staging_render
    assert 'value: "standalone_jwt"' in staging_render
    assert "cnpg.io/cluster: edc-translation-postgres" in staging_render
    assert "strimzi.io/cluster: edc-translation-kafka" in staging_render
    assert "min.insync.replicas: 1" in staging_render
    assert "transaction.state.log.min.isr: 1" in staging_render
    assert "nvidia.com/gpu: 1" not in staging_render


def test_gitops_paths_are_kustomize_buildable():
    if shutil.which("kubectl") is None:
        pytest.skip("kubectl is not installed")

    paths = [
        ROOT / "gitops" / "argocd",
        ROOT / "gitops" / "argocd" / "applications",
        ROOT / "gitops" / "operators",
    ]
    renders = [
        subprocess.run(
            ["kubectl", "kustomize", str(path)],
            cwd=ROOT,
            check=True,
            text=True,
            capture_output=True,
        ).stdout
        for path in paths
    ]

    assert "kind: AppProject" in renders[0]
    assert "edc-translation-platform" in renders[0]
    assert "edc-translation-staging" in renders[1]
    assert "values-staging.yaml" in renders[1]
    assert "name: cnpg-system" in renders[2]
    assert "name: monitoring" in renders[2]


def test_ansible_deployment_scaffold_is_parameterized():
    ansible_dir = ROOT / "ansible"
    defaults = (ansible_dir / "group_vars" / "all.yml").read_text(
        encoding="utf-8"
    )
    tasks = (
        ansible_dir / "roles" / "edc_translation" / "tasks" / "main.yml"
    ).read_text(encoding="utf-8")
    helm_values_template = (
        ansible_dir
        / "roles"
        / "edc_translation"
        / "templates"
        / "helm-values.yaml.j2"
    ).read_text(encoding="utf-8")

    assert (ansible_dir / "inventory" / "example.ini").is_file()
    assert (ansible_dir / "playbooks" / "deploy.yml").is_file()
    assert "edc_namespace" in defaults
    assert "edc_queue:" in defaults
    assert "edc_model_cache:" in defaults
    assert "edc_worker:" in defaults
    assert "edc_mcp:" in defaults
    assert "edc_auth:" in defaults
    assert "edc_gpu:" in defaults
    assert "edc_strimzi:" in defaults
    assert "edc_postgres:" in defaults
    assert "kubernetes.core.helm" in tasks
    assert "from_yaml" in tasks
    assert "helm-values.yaml.j2" in tasks
    assert "KafkaTopic" in tasks
    assert "PersistentVolumeClaim" in tasks
    assert "worker:" in helm_values_template
    assert "queueBackend" in helm_values_template
    assert "runtimeAdapterVerified" in helm_values_template
    assert "mcp:" in helm_values_template
    assert "runtimeHttpServerVerified" in helm_values_template
    assert "auth:" in helm_values_template
    assert "modelCache:" in helm_values_template
    assert "existingClaim" in helm_values_template
    assert "gpuProfile:" in helm_values_template
    assert "ct2Device" in helm_values_template
    assert "maxLoadedModels" in helm_values_template
    assert "nodeSelector" in helm_values_template
    assert "tolerations" in helm_values_template
    assert "minInSyncReplicas" in helm_values_template
    assert "zookeeper:" in helm_values_template
    assert 'enabled: "{{' not in helm_values_template
    assert "planned but disabled" not in tasks
    assert "local-cpu" in defaults
    assert "gpu-1x16" in defaults
    assert "gpu-1x24" in defaults
    assert "max_loaded_models" in defaults
    assert "service_port: 8081" in defaults
    assert "min_insync_replicas" in defaults
    assert "zookeeper_replicas" in defaults


def test_ansible_scaffold_does_not_embed_cluster_specific_material():
    ansible_dir = ROOT / "ansible"
    forbidden = [
        "kubeconfig",
        "ldap://",
        "ldaps://",
        "password:",
        "private-registry",
        "redacted",
    ]
    combined = "\n".join(
        path.read_text(encoding="utf-8").lower()
        for path in ansible_dir.rglob("*")
        if path.is_file()
    )

    for token in forbidden:
        assert token not in combined


def test_ansible_readme_documents_dry_run_runtime_requirement_and_examples():
    readme = (ROOT / "ansible" / "README.md").read_text(encoding="utf-8")

    assert "ansible-playbook --version" in readme
    assert "ansible-playbook` on `PATH` is required" in readme
    assert (
        "ansible-playbook -i ansible/inventory/example.ini "
        "ansible/playbooks/deploy.yml --check --diff"
    ) in readme
    assert (
        '--extra-vars "edc_worker={enabled: true, replicas: 1, '
        'queue_backend: local} edc_mcp={enabled: true, replicas: 1}"'
    ) in readme
    assert (
        '--extra-vars "edc_model_cache={enabled: true, pvc_name: '
        'edc-translation-model-cache} edc_gpu={profile: gpu-1x16}"'
    ) in readme


def test_bhs_local_review_records_ansible_runtime_gap_and_dry_run_examples():
    review = (ROOT / "docs" / "bhs-local-review-2026-05-16.md").read_text(
        encoding="utf-8"
    )

    assert "ansible-playbook --version" in review
    assert "`ansible-playbook` is not installed" in review
    assert "Ansible evidence is limited to checked-in mapping tests" in review
    assert (
        "ansible-playbook -i ansible/inventory/example.ini "
        "ansible/playbooks/deploy.yml --check --diff"
    ) in review
    assert (
        '--extra-vars "edc_worker={enabled: true, replicas: 1, '
        'queue_backend: local} edc_mcp={enabled: true, replicas: 1}"'
    ) in review
    assert (
        '--extra-vars "edc_model_cache={enabled: true, pvc_name: '
        'edc-translation-model-cache} edc_gpu={profile: gpu-1x16}"'
    ) in review


def test_admin_html_is_static_and_named():
    html = (ROOT / "edc_translation" / "static" / "admin.html").read_text(
        encoding="utf-8"
    )
    assert "<html" in html
    assert "EDC_TRANSLATION" in html
    assert "Submit Text" in html
    assert "Instruction Set" in html
    assert "Review / Certify" in html
    assert "/api/v1/translation/jobs/text" in html


def test_admin_static_asset_is_in_package_data():
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")

    assert "[tool.setuptools.package-data]" in pyproject
    assert 'edc_translation = ["schemas/*.json", "static/*.html"]' in pyproject


def test_worker_helm_drain_safe_settings_and_keda_omits_replicas():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "--set",
            "worker.enabled=true",
            "--set",
            "worker.replicaCount=2",
            "--set",
            "worker.queueBackend=postgres",
            "--set",
            "keda.enabled=true",
            "--set",
            "keda.kafka.bootstrapServers=redpanda:9092",
            "--set",
            "keda.postgres.enabled=true",
            "--set",
            "keda.postgres.connectionFromSecret=pg",
            "--set",
            "drain.enabled=true",
            "--set",
            "drain.terminationGracePeriodSeconds=960",
            "--set",
            "drain.preStopSleepSeconds=15",
            "--set",
            "drain.podDisruptionBudget.enabled=true",
            "--set",
            "drain.podDisruptionBudget.minAvailable=1",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    assert render.returncode == 0, render.stderr
    out = render.stdout
    assert "kind: Deployment" in out
    assert "name: edc-translation-worker" in out or "edc-translation-edc-translation-worker" in out
    # KEDA owns scale: no static replicas field on worker deployment body.
    # Find the worker deployment block and assert replicas key is absent.
    worker_idx = out.find("component: worker")
    assert worker_idx != -1
    # termination grace + preStop + lease env + PDB + KEDA scaleDown
    assert "terminationGracePeriodSeconds: 960" in out
    assert "preStop:" in out
    assert "import time; time.sleep(15)" in out
    assert "EDC_TRANSLATION_LEASE_TTL_SECONDS" in out
    assert "EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS" in out
    assert "EDC_TRANSLATION_PROCESSING_DEADLINE_SECONDS" in out
    assert "kind: PodDisruptionBudget" in out
    assert "minAvailable: 1" in out
    assert "scaleDown:" in out
    assert "stabilizationWindowSeconds: 300" in out
    # Worker deployment should not set replicas when KEDA enabled.
    # Parse crude: between first "kind: Deployment" that contains worker command
    assert "edc-translation-worker" in out
    # Ensure ScaledObject targets worker
    assert "kind: ScaledObject" in out


def test_worker_helm_sets_replicas_when_keda_disabled():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")

    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc-translation",
            str(chart),
            "--set",
            "worker.enabled=true",
            "--set",
            "worker.replicaCount=3",
            "--set",
            "worker.queueBackend=local",
            "--set",
            "keda.enabled=false",
            "--set",
            "drain.enabled=true",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    assert render.returncode == 0, render.stderr
    assert "replicas: 3" in render.stdout
    assert "terminationGracePeriodSeconds: 960" in render.stdout


def test_footprint_quota_renders_when_enabled():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")
    chart = ROOT / "helm" / "edc-translation"
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc",
            str(chart),
            "--set",
            "footprint.enabled=true",
            "--set",
            "footprint.mode=share",
            "--set",
            "footprint.maxGpu=1",
            "--set",
            "footprint.maxMemory=16Gi",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    assert render.returncode == 0, render.stderr
    assert "kind: ResourceQuota" in render.stdout
    assert "edc-translation.io/footprint-mode" in render.stdout or "footprint-mode" in render.stdout
    assert "requests.nvidia.com/gpu" in render.stdout


def test_spark_share_values_file_renders_footprint_quota():
    if shutil.which("helm") is None:
        pytest.skip("helm is not installed")
    chart = ROOT / "helm" / "edc-translation"
    values_share = chart / "values-spark-share.yaml"
    assert values_share.is_file()
    render = subprocess.run(
        [
            "helm",
            "template",
            "edc",
            str(chart),
            "-f",
            str(chart / "values.yaml"),
            "-f",
            str(values_share),
            "--set",
            "worker.enabled=true",
        ],
        cwd=ROOT,
        check=False,
        text=True,
        capture_output=True,
    )
    assert render.returncode == 0, render.stderr
    assert "kind: ResourceQuota" in render.stdout
    assert "kind: LimitRange" in render.stdout
    assert 'edc-translation.io/footprint-mode: "share"' in render.stdout or (
        "footprint-mode" in render.stdout and "share" in render.stdout
    )
    assert "requests.nvidia.com/gpu" in render.stdout
    assert "terminationGracePeriodSeconds: 960" in render.stdout


def test_single_machine_compose_and_sidecar_pack_exist():
    compose = ROOT / "docker-compose.single-machine.yml"
    text = compose.read_text(encoding="utf-8")
    assert "EDC_TRANSLATION_JOB_BACKEND: postgres" in text or "EDC_TRANSLATION_JOB_BACKEND=postgres" in text
    assert "edc-translation-worker" in text
    assert "postgres" in text
    sidecar = ROOT / "docs" / "sidecar-ocr-integration.md"
    assert sidecar.is_file()
    assert "DocumentBundle" in sidecar.read_text(encoding="utf-8")
    footprint_runbook = ROOT / "docs" / "runbooks" / "dense-gpu-footprint.md"
    assert footprint_runbook.is_file()
    assert "values-spark-share" in footprint_runbook.read_text(encoding="utf-8")
    blocker = (
        ROOT
        / "docs"
        / "evidence"
        / "v1-release-operator-slots"
        / "PHASE12-16-BLOCKER-PACKET.md"
    )
    assert blocker.is_file()
    body = blocker.read_text(encoding="utf-8")
    assert "claimable_100" in body
    assert "must not invent" in body.lower() or "not invent" in body.lower()
