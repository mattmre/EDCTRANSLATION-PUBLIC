from __future__ import annotations

from pathlib import Path
import shutil

from edc_translation.secret_manager_evidence import (
    BHS_100_BLOCKERS,
    BHS_SECRET_MANAGER_CONTROLS,
    BHS_SECRET_MANAGER_ENV,
    describe_phase38_bhs_100_blockers,
    inspect_secret_manager_sources,
    phase38_secret_manager_evidence_summary,
    phase38_typed_production_evidence_requirements,
    secret_manager_evidence_contract,
    validate_secret_manager_evidence_artifact,
    _inspect_value_profiles,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase38_contract_is_dependency_free_and_bhs_bound() -> None:
    contract = secret_manager_evidence_contract()

    assert contract["phase"] == "PHASE-38"
    assert contract["scope"] == "local_external_secrets_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["forbidden_runtime_commands"] == ["helm", "kubectl", "esoctl"]
    assert contract["bhs_requirement_binding"] == {
        "env": BHS_SECRET_MANAGER_ENV,
        "controls": list(BHS_SECRET_MANAGER_CONTROLS),
    }
    assert set(contract["accepted_evidence_sections"]) == {
        "externalsecret",
        "secret_store",
        "rotation",
        "render_scan",
        "controller_runtime",
    }
    assert contract["runtime_acceptance_packet_lane"]["local_shape_only"] is True
    assert (
        contract["runtime_acceptance_packet_lane"][
            "production_or_live_evidence_claimed"
        ]
        is False
    )


def test_phase38_typed_requirements_cover_secret_store_rotation_and_scan() -> None:
    requirements = phase38_typed_production_evidence_requirements()

    assert set(requirements) == {
        "externalsecret",
        "secret_store",
        "rotation",
        "render_scan",
        "controller_runtime",
    }
    assert "secret_store_ref_name" in requirements["externalsecret"][
        "required_fields"
    ]
    assert "access_policy_ref" in requirements["secret_store"]["required_fields"]
    assert "rotation_policy_reviewed" in requirements["rotation"][
        "required_fields"
    ]
    assert "plaintext_secret_values_found" in requirements["render_scan"][
        "required_fields"
    ]
    assert "externalsecret_synced" in requirements["controller_runtime"][
        "required_fields"
    ]
    assert all(
        item["provided_by_local_helper"] is False for item in requirements.values()
    )


def test_phase38_source_inspection_finds_externalsecret_and_production_values() -> None:
    inspection = inspect_secret_manager_sources(root=ROOT)
    externalsecret = inspection["externalsecret_template"]
    production = inspection["values_profiles"]["production"]

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(externalsecret.values())
    assert production["files_exist"] is True
    assert production["secret_manager_enabled"] is True
    assert production["provider_external_secrets"] is True
    assert production["uses_cluster_secret_store"] is True
    assert production["target_secret_name_resolves"] is True
    assert production["target_matches_auth_existing_secret"] is True
    assert production["remote_refs_configured"] is True
    assert production["effective_values"]["secret_store_ref_name"] == (
        "edc-translation-production-secrets"
    )
    assert production["effective_values"]["target_secret_name"] == (
        "edc-translation-auth"
    )
    assert production["remote_refs"]["jwtSecret"]["remote_key"] == (
        "edc-translation/production/auth"
    )


def test_phase38_source_inspection_finds_deployment_secret_refs_and_scans() -> None:
    inspection = inspect_secret_manager_sources(root=ROOT)
    deployment_secret_refs = inspection["deployment_secret_refs"]

    assert all(deployment_secret_refs["api"].values())
    assert all(deployment_secret_refs["worker"].values())
    assert all(deployment_secret_refs["mcp"].values())
    assert deployment_secret_refs["all_workload_secret_refs_are_value_from"] is True
    assert all(inspection["no_plaintext_source_scan"].values())
    assert inspection["production_guards"]["requires_auth_existing_secret"] is True
    assert inspection["source_blockers"] == []


def test_phase38_static_mode_requires_static_remote_ref_values(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "helm", tmp_path / "helm")
    production = tmp_path / "helm/edc-translation/values-production.yaml"
    production.write_text(
        production.read_text(encoding="utf-8")
        + "\nauth:\n  mode: static\nsecretManager:\n  remoteRefs:\n    staticApiTokenHash:\n      key: ''\n      property: ''\n",
        encoding="utf-8",
    )

    profile = _inspect_value_profiles(tmp_path)["production"]

    assert profile["required_remote_refs"] == ["staticApiTokenHash"]
    assert profile["remote_refs_configured"] is False


def test_phase38_standalone_jwt_mode_requires_each_selected_remote_ref(tmp_path: Path) -> None:
    shutil.copytree(ROOT / "helm", tmp_path / "helm")
    production = tmp_path / "helm/edc-translation/values-production.yaml"
    production.write_text(
        production.read_text(encoding="utf-8")
        + "\nauth:\n  mode: standalone_jwt\nsecretManager:\n  remoteRefs:\n    jwtSecret:\n      key: ''\n      property: ''\n",
        encoding="utf-8",
    )

    profile = _inspect_value_profiles(tmp_path)["production"]

    assert profile["required_remote_refs"] == ["jwtSecret"]
    assert profile["remote_refs_configured"] is False


def test_phase38_source_inspection_fails_closed_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_secret_manager_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert inspection["externalsecret_template"]["kind"] is False
    assert inspection["externalsecret_template"]["api_version"] is False
    assert inspection["values_profiles"]["production"]["files_exist"] is False
    assert inspection["values_profiles"]["production"]["secret_manager_enabled"] is False
    assert inspection["values_profiles"]["production"]["remote_refs_configured"] is False
    assert (
        inspection["deployment_secret_refs"]["all_workload_secret_refs_are_value_from"]
        is False
    )
    assert any(
        item.startswith("missing required source file:")
        for item in inspection["source_blockers"]
    )
    assert any(
        "externalsecret_template.kind did not pass source inspection" in item
        for item in inspection["source_blockers"]
    )


def test_phase38_artifact_validation_accepts_complete_reviewed_shape() -> None:
    result = validate_secret_manager_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["artifact_declares_production_evidence"] is True
    assert result["captures_required_accepted_evidence"] is True
    assert set(result["accepted_evidence_sections"]) == {
        "externalsecret",
        "secret_store",
        "rotation",
        "render_scan",
        "controller_runtime",
    }
    assert result["controller_runtime_evidence_present"] is True
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase38_artifact_validation_rejects_gaps_and_overclaims() -> None:
    artifact = _complete_artifact()
    artifact["environment"] = "approved_staging"
    artifact["manual_reviewed"] = False
    artifact["sections"]["secret_store"]["accepted"] = False
    artifact["sections"]["rotation"]["rotation_policy_reviewed"] = False
    artifact["sections"]["render_scan"]["plaintext_secret_values_found"] = True
    artifact["sections"]["render_scan"]["findings"] = ["Secret value leaked"]
    artifact["sections"]["controller_runtime"]["externalsecret_synced"] = False
    del artifact["sections"]["externalsecret"]["secret_store_ref_name"]

    result = validate_secret_manager_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "sections.externalsecret.secret_store_ref_name" in result["missing"]
    assert "environment must be production for PHASE-38 closure" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert "sections.secret_store.accepted must be true" in result["rejected"]
    assert any("missing accepted evidence sections" in item for item in result["rejected"])
    assert "sections.rotation.rotation_policy_reviewed must be true" in result["rejected"]
    assert any("plaintext_secret_values_found must be false" in item for item in result["rejected"])
    assert "sections.render_scan.findings must be empty" in result["rejected"]
    assert (
        "sections.controller_runtime.externalsecret_synced must be true"
        in result["rejected"]
    )


def test_phase38_summary_remains_partial_and_nonclaimable() -> None:
    summary = phase38_secret_manager_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-38"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["source_blockers"] == []
    assert describe_phase38_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("controller status" in item for item in BHS_100_BLOCKERS)
    assert any("cannot raise production/live BHS to 100" in item for item in BHS_100_BLOCKERS)


def _complete_artifact() -> dict:
    return {
        "artifact_type": "secret_manager_boundary_evidence",
        "schema_version": "phase38.v1",
        "phase": "PHASE-38",
        "environment": "production",
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:00:00Z",
        "reviewer_id": "tier-b-reviewer",
        "review_ref": "REV-PHASE-38",
        "manual_reviewed": True,
        "sections": {
            "externalsecret": {
                "accepted": True,
                "evidence_ref": "out/externalsecret.json.sha256",
                "api_version": "external-secrets.io/v1",
                "kind": "ExternalSecret",
                "namespace": "edc-translation",
                "name": "edc-translation-auth",
                "target_secret_name": "edc-translation-auth",
                "secret_store_ref_kind": "ClusterSecretStore",
                "secret_store_ref_name": "edc-translation-production-secrets",
                "refresh_interval": "1h",
                "remote_refs": {
                    "jwtSecret": {"key": "redacted", "property": "jwt-secret"},
                },
                "kubectl_get_externalsecret_sha256": "sha256:externalsecret",
            },
            "secret_store": {
                "accepted": True,
                "evidence_ref": "out/clustersecretstore.json.sha256",
                "kind": "ClusterSecretStore",
                "name": "edc-translation-production-secrets",
                "provider": "aws-secrets-manager",
                "namespace_or_scope": "cluster",
                "access_policy_ref": "iam-policy-redacted",
                "status_condition": "Ready",
                "kubectl_get_store_sha256": "sha256:store",
            },
            "rotation": {
                "accepted": True,
                "evidence_ref": "out/rotation.md.sha256",
                "refresh_interval": "1h",
                "rotation_policy_ref": "sec-rotation-30d",
                "rotation_policy_reviewed": True,
                "last_refresh_time": "2026-05-24T12:10:00Z",
                "old_version_ref": "secret-version-redacted-old",
                "new_version_ref": "secret-version-redacted-new",
                "rotation_test_passed": True,
            },
            "render_scan": {
                "accepted": True,
                "evidence_ref": "out/helm-render-secret-scan.json.sha256",
                "helm_template_command": (
                    "helm template edc ./helm/edc-translation "
                    "-f values.yaml -f values-production.yaml"
                ),
                "values_files": ["values.yaml", "values-production.yaml"],
                "rendered_manifest_sha256": "sha256:rendered",
                "scanner": "scan_evidence_secrets.py",
                "scanner_status": "passed",
                "scanned_rendered_manifests": True,
                "plaintext_secret_values_found": False,
                "findings": [],
            },
            "controller_runtime": {
                "accepted": True,
                "evidence_ref": "out/external-secrets-controller.json.sha256",
                "external_secrets_operator_version": "0.10.0",
                "controller_namespace": "external-secrets",
                "external_secrets_controller_ready": True,
                "externalsecret_synced": True,
                "target_secret_created": True,
                "controller_status_sha256": "sha256:controller",
                "target_secret_metadata_sha256": "sha256:target-secret-metadata",
            },
        },
    }
