"""PHASE-39 image supply chain and model/GPU provenance evidence helpers.

These helpers inspect checked-in source files only. They do not run Docker,
Helm, cosign, vulnerability scanners, kubectl, nvidia-smi, or model runtimes,
and they do not claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


HELM_CHART_DIR = "helm/edc-translation"

REQUIRED_SOURCE_FILES = {
    "dockerfile": "Dockerfile",
    "pyproject": "pyproject.toml",
    "container_base_lock": "requirements/container-base-py314.lock",
    "container_ct2_lock": "requirements/container-ct2-py314.lock",
    "container_production_lock": "requirements/container-production-py314.lock",
    "helm_values": "helm/edc-translation/values.yaml",
    "helm_production_values": "helm/edc-translation/values-production.yaml",
    "helm_staging_values": "helm/edc-translation/values-staging.yaml",
    "helm_helpers": "helm/edc-translation/templates/_helpers.tpl",
    "helm_worker_deployment": "helm/edc-translation/templates/worker-deployment.yaml",
    "helm_mcp_deployment": "helm/edc-translation/templates/mcp-deployment.yaml",
    "helm_api_deployment": "helm/edc-translation/templates/deployment.yaml",
    "helm_prod_required": "helm/edc-translation/templates/prod-required.yaml",
    "model_registry": "edc_translation/model_registry.py",
    "ct2_evidence": "edc_translation/ct2_evidence.py",
    "gpu_runtime_evidence": "edc_translation/gpu_runtime_evidence.py",
    "provenance": "edc_translation/provenance.py",
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "verify_model_cache_recipe": "scripts/verify_model_cache_recipe.py",
    "verify_model_license_chain": "scripts/verify_model_license_chain.py",
}

OPTIONAL_SOURCE_FILES = {
    "model_cache_evidence": "edc_translation/model_cache_evidence.py",
}

DOCKERFILE_EXPECTATIONS = {
    "uses_digest_pinned_minimal_python_builder": (
        "FROM cgr.dev/chainguard/python:latest-dev@sha256:"
    ),
    "uses_digest_pinned_minimal_python_runtime": (
        "FROM cgr.dev/chainguard/python:latest@sha256:"
    ),
    "copies_package_metadata": "pyproject.toml README.md ./",
    "copies_package_sources": "edc_translation ./edc_translation",
    "copies_schemas": "schemas ./schemas",
    "creates_isolated_virtualenv": "python -m venv /home/nonroot/venv",
    "installs_hash_locked_dependencies": "pip install --no-cache-dir --require-hashes",
    "installs_local_package": (
        "pip install --no-cache-dir --no-deps --no-build-isolation ."
    ),
    "copies_only_virtualenv_to_runtime": "COPY --from=builder",
    "declares_numeric_non_root_user": "USER 65532",
    "clears_upstream_entrypoint": "ENTRYPOINT []",
    "exposes_api_port": "EXPOSE 8080",
    "runs_uvicorn_api": '"edc_translation.api:app"',
}

PYPROJECT_EXPECTATIONS = {
    "requires_supported_python_range": 'requires-python = ">=3.11,<3.15"',
    "declares_fastapi_dependency": '"fastapi>=0.100"',
    "declares_jsonschema_dependency": '"jsonschema>=4.0"',
    "declares_pydantic_dependency": '"pydantic>=2.0"',
    "declares_uvicorn_dependency": '"uvicorn>=0.30"',
    "declares_ct2_extra": "ctranslate2>=4.0",
    "declares_sentencepiece_extra": "sentencepiece>=0.2",
}

MODEL_PROVENANCE_EXPECTATIONS = {
    "provenance_requires_weights_sha256": "weights_sha256",
    "provenance_requires_runtime_version": "runtime_version",
    "provenance_requires_slsa_uri": "slsa_provenance_uri",
    "provenance_requires_intoto_attestation": "intoto_attestation_sha256",
    "provenance_requires_sbom_sha256": "sbom_sha256",
    "provenance_rejects_missing_supply_chain_by_default": (
        "missing and enforce_supply_chain"
    ),
    "model_registry_loads_provenance": "load_model_provenance_from_dir",
    "model_registry_records_quality_ref": "quality_evidence_ref",
    "ct2_evidence_requires_provenance_json": "provenance.json",
    "ct2_evidence_requires_registry_binding": "CT2_REQUIRED_REGISTRY_BINDING_FIELDS",
    "cache_recipe_validator_present": "verify_model_cache_recipe.py",
    "license_chain_validator_present": "verify_model_license_chain.py",
}

GPU_RUNTIME_EXPECTATIONS = {
    "worker_uses_gpu_profile_resources": "gpuProfile.profiles",
    "worker_uses_profile_node_selector": ".nodeSelector",
    "worker_uses_profile_tolerations": ".tolerations",
    "worker_passes_model_profile_arg": "--model-profile",
    "worker_sets_ct2_device_env": "EDC_TRANSLATION_CT2_DEVICE",
    "worker_sets_max_loaded_models_env": "EDC_TRANSLATION_MAX_LOADED_MODELS",
    "values_declares_gpu_1x16": "gpu-1x16:",
    "values_declares_gpu_1x24": "gpu-1x24:",
    "values_declares_nvidia_gpu_limit": "nvidia.com/gpu: 1",
    "production_selects_gpu_profile": "gpuProfile:\n  selected: gpu-1x24",
    "production_declares_gpu_node_selector": 'nvidia.com/gpu.present: "true"',
    "production_declares_gpu_toleration": "key: nvidia.com/gpu",
    "prod_guard_rejects_local_cpu_gpu_profile": (
        'fail "production profile requires a GPU profile"'
    ),
    "gpu_helper_declares_operator_evidence": "GPU_OPERATOR_EVIDENCE_EXPECTATIONS",
}

BHS_REQUIREMENT_EXPECTATIONS = {
    "image_supply_chain_requirement": '"image-supply-chain"',
    "image_sbom_control": '"sbom_generated"',
    "image_signature_control": '"image_signature_verified"',
    "image_vulnerability_control": '"critical_vulnerabilities_resolved"',
    "gpu_model_requirement": '"gpu-model-provenance"',
    "gpu_scheduling_control": '"gpu_scheduling_verified"',
    "model_provenance_control": '"model_provenance_verified"',
    "model_quality_control": '"model_quality_report_approved"',
}

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "image_sbom": {
        "required_fields": (
            "format",
            "artifact_ref",
            "artifact_sha256",
            "generated_by",
            "package_count",
            "image_digest",
        ),
        "minimum_expectations": (
            "SBOM is generated for the exact image digest deployed.",
            "SBOM artifact is retained by immutable reference and digest.",
            "Package inventory count is recorded for reviewer sanity checks.",
        ),
    },
    "image_signature": {
        "required_fields": (
            "tool",
            "certificate_or_key_ref",
            "signature_ref",
            "signature_sha256",
            "verified_digest",
            "verification_command",
        ),
        "minimum_expectations": (
            "Image signature verifies against the exact deployed image digest.",
            "Certificate, key, or identity reference is retained for review.",
            "Verification command output is retained by digest or artifact ref.",
        ),
    },
    "vulnerability_scan": {
        "required_fields": (
            "scanner",
            "scanner_version",
            "artifact_ref",
            "artifact_sha256",
            "critical_count",
            "high_count",
            "scan_command",
            "policy_result",
        ),
        "minimum_expectations": (
            "Scan targets the exact deployed image digest.",
            "Critical vulnerability count is zero or explicitly remediated.",
            "Scanner version and output artifact are retained.",
        ),
    },
    "model_provenance": {
        "required_fields": (
            "model_id",
            "provenance_ref",
            "weights_sha256",
            "license",
            "runtime_version",
            "slsa_provenance_uri",
            "intoto_attestation_sha256",
            "sbom_sha256",
            "license_review_ref",
            "quality_evidence_ref",
        ),
        "minimum_expectations": (
            "Model provenance is approved for the exact model id in use.",
            "Weights, SLSA, in-toto, and model SBOM digests are recorded.",
            "License and quality review refs are attached.",
        ),
    },
    "gpu_runtime_provenance": {
        "required_fields": (
            "cluster_context",
            "namespace",
            "worker_pod",
            "gpu_operator_version",
            "device_plugin_version",
            "node_name",
            "gpu_model",
            "gpu_count",
            "driver_version",
            "nvidia_smi_ref",
            "pod_spec_ref",
            "runtime_smoke_ref",
            "scheduled_with_gpu_limit",
        ),
        "minimum_expectations": (
            "Worker pod is scheduled on an approved GPU node.",
            "GPU operator or device plugin version and driver are recorded.",
            "Runtime smoke artifact is tied to the scheduled non-mock worker.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "No reviewed image SBOM artifact for the deployed image digest is captured here.",
    "No verified image signature artifact for the deployed image digest is captured here.",
    "No reviewed vulnerability scan artifact with critical findings resolved is captured here.",
    "No approved model provenance artifact tied to the deployed model id is captured here.",
    "No reviewed GPU runtime provenance from an approved cluster worker pod is captured here.",
    "Local source inspection cannot raise production/live BHS to 100.",
)

_SHA256_HEX_LENGTH = 64


def image_model_gpu_supply_chain_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-39 local source-inspection evidence contract."""

    return {
        "phase": "PHASE-39",
        "scope": "local_image_model_gpu_supply_chain_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": [
            "docker",
            "cosign",
            "syft",
            "trivy",
            "grype",
            "helm",
            "kubectl",
            "nvidia-smi",
        ],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "optional_source_files": dict(OPTIONAL_SOURCE_FILES),
        "source_surfaces": {
            "dockerfile": list(DOCKERFILE_EXPECTATIONS),
            "pyproject": list(PYPROJECT_EXPECTATIONS),
            "model_provenance": list(MODEL_PROVENANCE_EXPECTATIONS),
            "gpu_runtime": list(GPU_RUNTIME_EXPECTATIONS),
            "bhs_requirements": list(BHS_REQUIREMENT_EXPECTATIONS),
        },
        "typed_production_evidence_requirements": (
            phase39_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase39_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed external evidence requirements for PHASE-39 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_image_model_gpu_supply_chain_sources(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Inspect checked-in sources without invoking build, scan, or runtime tools."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    optional_paths = {
        key: root_path / relative_path
        for key, relative_path in OPTIONAL_SOURCE_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}
    optional_texts = {
        key: _read_text(path) for key, path in optional_paths.items()
    }
    file_existence = {key: path.is_file() for key, path in paths.items()}
    optional_file_existence = {
        key: path.is_file() for key, path in optional_paths.items()
    }

    inspections = {
        "dockerfile": _inspect_dockerfile(texts["dockerfile"]),
        "pyproject": _token_results(texts["pyproject"], PYPROJECT_EXPECTATIONS),
        "helm_image_values": _inspect_helm_image_values(texts),
        "model_provenance_sources": _inspect_model_provenance_sources(
            texts,
            optional_texts,
            optional_file_existence,
        ),
        "gpu_runtime_sources": _inspect_gpu_runtime_sources(texts),
        "bhs_production_requirements": _token_results(
            texts["bhs_evidence"],
            BHS_REQUIREMENT_EXPECTATIONS,
        ),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": "PHASE-39",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "optional_paths": {
            key: str(path) for key, path in optional_paths.items()
        },
        "file_existence": file_existence,
        "optional_file_existence": optional_file_existence,
        **inspections,
        "source_blockers": source_blockers,
        "typed_production_evidence_requirements": (
            phase39_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_phase39_supply_chain_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the local shape of an external PHASE-39 evidence artifact.

    This checks field presence and basic consistency only. It does not verify
    signatures, scanner results, cluster authenticity, model bytes, or artifact
    immutability, and it never turns a shaped artifact into a BHS 100 claim.
    """

    missing: list[str] = []
    rejected: list[str] = []

    required_top_level = (
        "artifact_type",
        "schema_version",
        "environment",
        "repository_revision",
        "captured_at",
        "reviewed_by",
        "review_ref",
        "manual_reviewed",
        "image",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase39_image_model_gpu_supply_chain_evidence":
        rejected.append(
            "artifact_type must be phase39_image_model_gpu_supply_chain_evidence"
        )
    if artifact.get("environment") not in {"production", "approved_staging"}:
        rejected.append("environment must be production or approved_staging")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")

    image = artifact.get("image")
    if not isinstance(image, Mapping):
        rejected.append("image must be an object")
        image = {}
    for field in (
        "image_ref",
        "registry",
        "digest",
        "dockerfile_sha256",
        "build_command",
        "source_revision",
    ):
        if _is_blank(image.get(field)):
            missing.append(f"image.{field}")
    image_digest = _string(image.get("digest"))
    if image_digest and not _is_sha256_reference(image_digest):
        rejected.append("image.digest must be sha256:<64 hex chars>")
    dockerfile_sha = _string(image.get("dockerfile_sha256"))
    if dockerfile_sha and not _is_sha256(dockerfile_sha):
        rejected.append("image.dockerfile_sha256 must be a SHA-256 hex digest")

    sections = artifact.get("sections")
    if not isinstance(sections, Mapping):
        rejected.append("sections must be an object keyed by evidence section")
        sections = {}

    for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        section_payload = sections.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(f"sections.{section}")
            continue
        for field in requirement["required_fields"]:
            if _is_blank(section_payload.get(field)):
                missing.append(f"sections.{section}.{field}")

    _validate_image_sections(image_digest, sections, rejected)

    return {
        "phase": "PHASE-39",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "artifact_declares_production_evidence": artifact.get("environment")
        == "production",
        "shape_valid": not missing and not rejected,
        "missing": missing,
        "rejected": rejected,
        "validated_sections": [
            section
            for section in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS
            if isinstance(sections.get(section), Mapping)
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase39_supply_chain_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-39 contract and local source inspection."""

    inspection = inspect_image_model_gpu_supply_chain_sources(root=root)
    return {
        "phase": "PHASE-39",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": image_model_gpu_supply_chain_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase39_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-39 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_dockerfile(text: str) -> dict[str, bool]:
    results = _token_results(text, DOCKERFILE_EXPECTATIONS)
    has_text = bool(text.strip())
    from_lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip().casefold().startswith("from ")
    ]
    results["base_image_digest_pinned"] = bool(from_lines) and all(
        "@sha256:" in line for line in from_lines
    )
    results["declares_non_root_user"] = any(
        line.strip().casefold().startswith("user ") for line in text.splitlines()
    )
    results["does_not_copy_unbounded_repo_root"] = has_text and "COPY . " not in text
    return results


def _inspect_helm_image_values(texts: Mapping[str, str]) -> dict[str, bool]:
    values_text = texts["helm_values"]
    production_text = texts["helm_production_values"]
    helpers_text = texts["helm_helpers"]
    worker_text = texts["helm_worker_deployment"]
    mcp_text = texts["helm_mcp_deployment"]
    api_text = texts["helm_api_deployment"]
    return {
        "declares_image_repository": "image:\n  repository:" in values_text,
        "declares_image_tag": "tag:" in values_text,
        "declares_image_digest": "digest:" in values_text,
        "declares_image_pull_policy": "pullPolicy:" in values_text,
        "declares_sbom_metadata": "sbomRef:" in values_text
        and "sbomSha256:" in values_text,
        "declares_signature_metadata": "signatureRef:" in values_text
        and "signatureSha256:" in values_text,
        "declares_vulnerability_scan_metadata": "vulnerabilityScanRef:" in values_text
        and "vulnerabilityScanSha256:" in values_text,
        "declares_build_provenance_metadata": "buildProvenanceRef:" in values_text,
        "production_profile_declared": "environment: production" in production_text,
        "production_image_is_not_local_dev_tag": (
            bool(production_text.strip()) and "tag: local" not in production_text
        ),
        "api_uses_configured_image_ref": (
            'image: {{ include "edc-translation.image" . | quote }}' in api_text
        ),
        "worker_uses_configured_image_ref": (
            'image: {{ include "edc-translation.image" . | quote }}' in worker_text
        ),
        "mcp_uses_configured_image_ref": (
            'image: {{ include "edc-translation.image" . | quote }}' in mcp_text
        ),
        "image_helper_supports_digest": (
            'define "edc-translation.image"' in helpers_text
            and ".Values.image.digest" in helpers_text
            and "%s@%s" in helpers_text
        ),
        "supply_chain_annotations_helper_declared": (
            'define "edc-translation.supplyChainAnnotations"' in helpers_text
            and "edc-translation.io/sbom-ref" in helpers_text
            and "edc-translation.io/signature-ref" in helpers_text
            and "edc-translation.io/vulnerability-scan-ref" in helpers_text
            and "edc-translation.io/build-provenance-ref" in helpers_text
        ),
    }


def _inspect_model_provenance_sources(
    texts: Mapping[str, str],
    optional_texts: Mapping[str, str],
    optional_file_existence: Mapping[str, bool],
) -> dict[str, bool]:
    combined = "\n".join(
        (
            texts["provenance"],
            texts["model_registry"],
            texts["ct2_evidence"],
            texts["verify_model_cache_recipe"],
            texts["verify_model_license_chain"],
            optional_texts["model_cache_evidence"],
        )
    )
    results = _token_results(combined, MODEL_PROVENANCE_EXPECTATIONS)
    results["model_cache_helper_present"] = bool(
        optional_file_existence.get("model_cache_evidence")
    )
    results["cache_recipe_validator_is_available"] = bool(
        texts["verify_model_cache_recipe"]
    )
    results["license_chain_validator_is_available"] = bool(
        texts["verify_model_license_chain"]
    )
    return results


def _inspect_gpu_runtime_sources(texts: Mapping[str, str]) -> dict[str, bool]:
    combined = "\n".join(
        (
            texts["helm_worker_deployment"],
            texts["helm_values"],
            texts["helm_production_values"],
            texts["helm_prod_required"],
            texts["gpu_runtime_evidence"],
        )
    )
    return _token_results(combined, GPU_RUNTIME_EXPECTATIONS)


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(
        _false_paths(
            "dockerfile",
            inspections["dockerfile"],
            required_keys=tuple(DOCKERFILE_EXPECTATIONS)
            + ("does_not_copy_unbounded_repo_root",),
        )
    )
    blockers.extend(
        _false_paths(
            "pyproject",
            inspections["pyproject"],
            required_keys=tuple(PYPROJECT_EXPECTATIONS),
        )
    )
    blockers.extend(
        _false_paths(
            "helm_image_values",
            inspections["helm_image_values"],
            required_keys=(
                "declares_image_repository",
                "declares_image_tag",
                "declares_image_digest",
                "declares_image_pull_policy",
                "declares_sbom_metadata",
                "declares_signature_metadata",
                "declares_vulnerability_scan_metadata",
                "declares_build_provenance_metadata",
                "production_profile_declared",
                "api_uses_configured_image_ref",
                "worker_uses_configured_image_ref",
                "mcp_uses_configured_image_ref",
                "image_helper_supports_digest",
                "supply_chain_annotations_helper_declared",
            ),
        )
    )
    blockers.extend(
        _false_paths(
            "model_provenance_sources",
            inspections["model_provenance_sources"],
            required_keys=tuple(MODEL_PROVENANCE_EXPECTATIONS)
            + (
                "cache_recipe_validator_is_available",
                "license_chain_validator_is_available",
            ),
        )
    )
    blockers.extend(
        _false_paths(
            "gpu_runtime_sources",
            inspections["gpu_runtime_sources"],
            required_keys=tuple(GPU_RUNTIME_EXPECTATIONS),
        )
    )
    blockers.extend(
        _false_paths(
            "bhs_production_requirements",
            inspections["bhs_production_requirements"],
            required_keys=tuple(BHS_REQUIREMENT_EXPECTATIONS),
        )
    )
    return blockers


def _validate_image_sections(
    image_digest: str,
    sections: Mapping[str, Any],
    rejected: list[str],
) -> None:
    sbom = _section(sections, "image_sbom")
    signature = _section(sections, "image_signature")
    scan = _section(sections, "vulnerability_scan")
    model = _section(sections, "model_provenance")
    gpu = _section(sections, "gpu_runtime_provenance")

    for section_name, section in (
        ("sections.image_sbom", sbom),
        ("sections.image_signature", signature),
        ("sections.vulnerability_scan", scan),
    ):
        section_digest = _string(
            section.get("image_digest")
            or section.get("verified_digest")
            or section.get("scanned_digest")
        )
        if section_digest and image_digest and section_digest != image_digest:
            rejected.append(f"{section_name} digest must match image.digest")

    _require_sha_field(sbom, "artifact_sha256", "sections.image_sbom", rejected)
    _require_sha_field(
        signature,
        "signature_sha256",
        "sections.image_signature",
        rejected,
    )
    _require_sha_field(
        scan,
        "artifact_sha256",
        "sections.vulnerability_scan",
        rejected,
    )
    for field in ("weights_sha256", "intoto_attestation_sha256", "sbom_sha256"):
        _require_sha_field(model, field, "sections.model_provenance", rejected)

    if _int_or_none(sbom.get("package_count")) is None:
        rejected.append("sections.image_sbom.package_count must be an integer")

    critical_count = _int_or_none(scan.get("critical_count"))
    high_count = _int_or_none(scan.get("high_count"))
    if critical_count is None or critical_count != 0:
        rejected.append("sections.vulnerability_scan.critical_count must be 0")
    if high_count is None or high_count < 0:
        rejected.append(
            "sections.vulnerability_scan.high_count must be a non-negative integer"
        )
    if _string(scan.get("policy_result")) not in {"passed", "approved"}:
        rejected.append(
            "sections.vulnerability_scan.policy_result must be passed or approved"
        )

    gpu_count = _int_or_none(gpu.get("gpu_count"))
    if gpu_count is None or gpu_count < 1:
        rejected.append("sections.gpu_runtime_provenance.gpu_count must be >= 1")
    if gpu.get("scheduled_with_gpu_limit") is not True:
        rejected.append(
            "sections.gpu_runtime_provenance.scheduled_with_gpu_limit must be true"
        )


def _section(sections: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = sections.get(name)
    if isinstance(value, Mapping):
        return value
    return {}


def _require_sha_field(
    section: Mapping[str, Any],
    field: str,
    prefix: str,
    rejected: list[str],
) -> None:
    value = _string(section.get(field))
    if value and not _is_sha256(value):
        rejected.append(f"{prefix}.{field} must be a SHA-256 hex digest")


def _false_paths(
    prefix: str,
    results: Mapping[str, bool],
    *,
    required_keys: tuple[str, ...],
) -> list[str]:
    return [
        f"{prefix}.{key} did not pass source inspection"
        for key in required_keys
        if results.get(key) is not True
    ]


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {key: token in text for key, token in tokens.items()}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _string(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _is_sha256_reference(value: str) -> bool:
    prefix = "sha256:"
    if not value.startswith(prefix):
        return False
    return _is_sha256(value[len(prefix) :])


def _is_sha256(value: str) -> bool:
    normalized = value.strip().lower()
    if len(normalized) != _SHA256_HEX_LENGTH:
        return False
    try:
        int(normalized, 16)
    except ValueError:
        return False
    return True
