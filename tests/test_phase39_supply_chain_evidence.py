from __future__ import annotations

import shutil
from pathlib import Path

from edc_translation.supply_chain_evidence import (
    BHS_100_BLOCKERS,
    describe_phase39_bhs_100_blockers,
    image_model_gpu_supply_chain_evidence_contract,
    inspect_image_model_gpu_supply_chain_sources,
    phase39_supply_chain_evidence_summary,
    phase39_typed_production_evidence_requirements,
    validate_phase39_supply_chain_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase39_contract_is_dependency_free_and_non_claiming():
    contract = image_model_gpu_supply_chain_evidence_contract()

    assert contract["phase"] == "PHASE-39"
    assert contract["scope"] == "local_image_model_gpu_supply_chain_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert "docker" in contract["forbidden_runtime_commands"]
    assert "kubectl" in contract["forbidden_runtime_commands"]
    assert "nvidia-smi" in contract["forbidden_runtime_commands"]
    assert "Dockerfile" in contract["required_source_files"].values()
    assert "model_cache_evidence.py" in contract["optional_source_files"][
        "model_cache_evidence"
    ]


def test_phase39_typed_requirements_cover_bhs_100_evidence_categories():
    requirements = phase39_typed_production_evidence_requirements()

    assert set(requirements) == {
        "image_sbom",
        "image_signature",
        "vulnerability_scan",
        "model_provenance",
        "gpu_runtime_provenance",
    }
    assert "artifact_sha256" in requirements["image_sbom"]["required_fields"]
    assert "verified_digest" in requirements["image_signature"]["required_fields"]
    assert "critical_count" in requirements["vulnerability_scan"]["required_fields"]
    assert "slsa_provenance_uri" in requirements["model_provenance"]["required_fields"]
    assert "worker_pod" in requirements["gpu_runtime_provenance"]["required_fields"]
    assert all(
        item["provided_by_local_helper"] is False
        for item in requirements.values()
    )


def test_phase39_source_inspection_finds_current_local_sources():
    inspection = inspect_image_model_gpu_supply_chain_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert inspection["optional_file_existence"]["model_cache_evidence"] is False
    assert (
        inspection["dockerfile"]["uses_digest_pinned_minimal_python_builder"]
        is True
    )
    assert (
        inspection["dockerfile"]["uses_digest_pinned_minimal_python_runtime"]
        is True
    )
    assert inspection["dockerfile"]["base_image_digest_pinned"] is True
    assert inspection["dockerfile"]["declares_non_root_user"] is True
    assert inspection["dockerfile"]["installs_hash_locked_dependencies"] is True
    assert inspection["dockerfile"]["installs_local_package"] is True
    assert inspection["dockerfile"]["does_not_copy_unbounded_repo_root"] is True
    assert all(inspection["pyproject"].values())
    assert inspection["helm_image_values"]["api_uses_configured_image_ref"] is True
    assert inspection["helm_image_values"]["worker_uses_configured_image_ref"] is True
    assert inspection["source_blockers"] == []


def test_phase39_source_inspection_records_supply_chain_metadata_hooks():
    inspection = inspect_image_model_gpu_supply_chain_sources(root=ROOT)

    assert inspection["helm_image_values"]["declares_image_digest"] is True
    assert inspection["helm_image_values"]["declares_sbom_metadata"] is True
    assert inspection["helm_image_values"]["declares_signature_metadata"] is True
    assert inspection["helm_image_values"]["declares_vulnerability_scan_metadata"] is True
    assert inspection["helm_image_values"]["declares_build_provenance_metadata"] is True
    assert inspection["helm_image_values"]["image_helper_supports_digest"] is True
    assert inspection["helm_image_values"]["supply_chain_annotations_helper_declared"] is True
    assert inspection["helm_image_values"]["mcp_uses_configured_image_ref"] is True
    bhs = inspection["bhs_production_requirements"]
    assert bhs["image_supply_chain_requirement"] is True
    assert bhs["image_sbom_control"] is True
    assert bhs["image_signature_control"] is True
    assert bhs["image_vulnerability_control"] is True
    assert bhs["gpu_model_requirement"] is True


def test_phase39_source_inspection_finds_model_and_gpu_provenance_hooks():
    inspection = inspect_image_model_gpu_supply_chain_sources(root=ROOT)
    model = inspection["model_provenance_sources"]
    gpu = inspection["gpu_runtime_sources"]

    assert model["provenance_requires_weights_sha256"] is True
    assert model["provenance_requires_slsa_uri"] is True
    assert model["provenance_requires_intoto_attestation"] is True
    assert model["model_registry_loads_provenance"] is True
    assert model["ct2_evidence_requires_registry_binding"] is True
    assert model["cache_recipe_validator_is_available"] is True
    assert model["license_chain_validator_is_available"] is True
    assert model["model_cache_helper_present"] is False
    assert gpu["worker_uses_gpu_profile_resources"] is True
    assert gpu["production_selects_gpu_profile"] is True
    assert gpu["production_declares_gpu_node_selector"] is True
    assert gpu["prod_guard_rejects_local_cpu_gpu_profile"] is True


def test_phase39_missing_sources_fail_closed(tmp_path: Path):
    inspection = inspect_image_model_gpu_supply_chain_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["dockerfile"].values())
    assert not any(inspection["pyproject"].values())
    assert any(
        "missing required source file" in item
        for item in inspection["source_blockers"]
    )
    assert any(
        "dockerfile.uses_digest_pinned_minimal_python_builder did not pass source inspection"
        in item
        for item in inspection["source_blockers"]
    )
    assert any(
        "bhs_production_requirements.image_supply_chain_requirement" in item
        for item in inspection["source_blockers"]
    )


def test_phase39_source_inspection_flags_missing_dockerfile_token(tmp_path: Path):
    for dirname in ("helm", "edc_translation", "requirements", "scripts"):
        shutil.copytree(ROOT / dirname, tmp_path / dirname)
    shutil.copy2(ROOT / "pyproject.toml", tmp_path / "pyproject.toml")
    shutil.copy2(ROOT / "Dockerfile", tmp_path / "Dockerfile")
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        dockerfile.read_text(encoding="utf-8").replace(
            "pip install --no-cache-dir --no-deps --no-build-isolation .",
            "RUN python -m pip --version",
        ),
        encoding="utf-8",
    )

    inspection = inspect_image_model_gpu_supply_chain_sources(root=tmp_path)

    assert inspection["dockerfile"]["installs_local_package"] is False
    assert any(
        "dockerfile.installs_local_package did not pass source inspection" in item
        for item in inspection["source_blockers"]
    )


def test_phase39_typed_artifact_shape_validation_accepts_complete_shape_only():
    artifact = _complete_artifact()

    result = validate_phase39_supply_chain_artifact(artifact)

    assert result["shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "image_sbom",
        "image_signature",
        "vulnerability_scan",
        "model_provenance",
        "gpu_runtime_provenance",
    }


def test_phase39_typed_artifact_shape_validation_rejects_gaps_and_mismatches():
    artifact = _complete_artifact()
    artifact["environment"] = "local-staging-candidate"
    artifact["manual_reviewed"] = False
    del artifact["sections"]["model_provenance"]["quality_evidence_ref"]
    artifact["sections"]["image_signature"]["verified_digest"] = (
        "sha256:" + "b" * 64
    )
    artifact["sections"]["vulnerability_scan"]["critical_count"] = 1
    artifact["sections"]["vulnerability_scan"]["policy_result"] = "failed"
    artifact["sections"]["gpu_runtime_provenance"]["gpu_count"] = 0
    artifact["sections"]["gpu_runtime_provenance"][
        "scheduled_with_gpu_limit"
    ] = False

    result = validate_phase39_supply_chain_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.model_provenance.quality_evidence_ref" in result["missing"]
    assert "environment must be production or approved_staging" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert any("digest must match image.digest" in item for item in result["rejected"])
    assert (
        "sections.vulnerability_scan.critical_count must be 0"
        in result["rejected"]
    )
    assert any("gpu_count must be >= 1" in item for item in result["rejected"])
    assert any(
        "scheduled_with_gpu_limit must be true" in item
        for item in result["rejected"]
    )


def test_phase39_summary_remains_partial_and_nonclaimable():
    summary = phase39_supply_chain_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-39"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase39_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("image SBOM" in item for item in BHS_100_BLOCKERS)
    assert any("GPU runtime provenance" in item for item in BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    image_digest = "sha256:" + "a" * 64
    return {
        "artifact_type": "phase39_image_model_gpu_supply_chain_evidence",
        "schema_version": "phase39.v1",
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:00:00Z",
        "reviewed_by": "tier-b-reviewer",
        "review_ref": "REV-PHASE-39",
        "manual_reviewed": True,
        "image": {
            "image_ref": "registry.example/edc-translation@sha256:" + "a" * 64,
            "registry": "registry.example",
            "digest": image_digest,
            "dockerfile_sha256": "1" * 64,
            "build_command": "docker buildx build --provenance --sbom",
            "source_revision": "abc123",
        },
        "sections": {
            "image_sbom": {
                "format": "SPDX-2.3",
                "artifact_ref": "evidence://phase39/sbom.spdx.json",
                "artifact_sha256": "2" * 64,
                "generated_by": "syft",
                "package_count": 42,
                "image_digest": image_digest,
            },
            "image_signature": {
                "tool": "cosign",
                "certificate_or_key_ref": "evidence://phase39/cert.pem",
                "signature_ref": "evidence://phase39/signature.bundle",
                "signature_sha256": "3" * 64,
                "verified_digest": image_digest,
                "verification_command": "cosign verify registry.example/edc",
            },
            "vulnerability_scan": {
                "scanner": "trivy",
                "scanner_version": "1.0.0",
                "artifact_ref": "evidence://phase39/trivy.json",
                "artifact_sha256": "4" * 64,
                "critical_count": 0,
                "high_count": 0,
                "scan_command": "trivy image --exit-code 1",
                "policy_result": "passed",
            },
            "model_provenance": {
                "model_id": "approved-qwen-runtime",
                "provenance_ref": "evidence://phase39/model-provenance.json",
                "weights_sha256": "5" * 64,
                "license": "Apache-2.0",
                "runtime_version": "ctranslate2-4.6.1",
                "slsa_provenance_uri": "https://models.example/slsa.intoto.jsonl",
                "intoto_attestation_sha256": "6" * 64,
                "sbom_sha256": "7" * 64,
                "license_review_ref": "LEGAL-PHASE-39",
                "quality_evidence_ref": "QE-PHASE-39",
            },
            "gpu_runtime_provenance": {
                "cluster_context": "prod-redacted",
                "namespace": "edc-translation",
                "worker_pod": "edc-translation-worker-0",
                "gpu_operator_version": "24.9.0",
                "device_plugin_version": "0.16.0",
                "node_name": "gpu-node-1",
                "gpu_model": "NVIDIA L4",
                "gpu_count": 1,
                "driver_version": "555.42",
                "nvidia_smi_ref": "evidence://phase39/nvidia-smi.txt",
                "pod_spec_ref": "evidence://phase39/worker-pod.json",
                "runtime_smoke_ref": "evidence://phase39/live-smoke.json",
                "scheduled_with_gpu_limit": True,
            },
        },
    }
