from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from edc_translation.bhs_evidence import (
    BRUTAL_HONESTY_KIT_IMPLEMENTATION_PATH,
    BRUTAL_HONESTY_KIT_VERSION,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
    bhs_evidence_manifest,
    bhs_rubric_status,
    local_evidence_artifact_status,
    live_smoke_artifact_status,
    production_evidence_status,
)
from edc_translation.cli import main as cli_main


def test_brutal_honesty_kit_version_is_371():
    status = bhs_rubric_status(env={})
    manifest = bhs_evidence_manifest(env={})

    assert BRUTAL_HONESTY_KIT_VERSION == "3.7.1"
    assert BRUTAL_HONESTY_KIT_IMPLEMENTATION_PATH == "v3.5"
    assert status["kit"]["name"] == "Brutal Honesty Kit"
    assert status["kit"]["version"] == "3.7.1"
    assert status["kit"]["implementation_path"] == "v3.5"
    assert status["rubric_version"] == "3.7.1"
    assert manifest["kit"]["version"] == "3.7.1"
    assert manifest["manifest_version"] == "3.7.1"


def _write_production_artifact(
    path: Path,
    *,
    requirement: str,
    controls: list[str],
    auth_mode: str = "oidc",
) -> Path:
    payload = {
        "artifact_type": "edc_translation_production_evidence",
        "requirement": requirement,
        "status": "passed",
        "environment": "approved_staging",
        "reviewed_by": "security-reviewer",
        "timestamp": "2026-05-16T12:00:00Z",
        "controls": controls,
    }
    if requirement == "auth-provider":
        payload["auth_mode"] = auth_mode
        payload.update(
            {
                "mock": False,
                "provider_detail": {"family": "oidc"},
                "identity_decision": {
                    "status": "accepted",
                    "option": "A_oidc",
                    "record_ref": "evidence://identity/decision",
                    "record_sha256": "1" * 64,
                },
                "implementation": {
                    "runtime_path_exercised": True,
                    "source_revision": "2" * 40,
                    "dependency_license_approval_ref": (
                        "evidence://identity/dependency-license"
                    ),
                    "dependency_license_approval_sha256": "3" * 64,
                    "dependency_license_approval_status": "approved",
                    "dependency_license_approved_by": "security-reviewer",
                    "dependency_license_approval_authority": "security-governance",
                },
                "jwt_validation": {
                    "issuer": "https://issuer.example.test",
                    "audience": "edc-translation-api",
                    "token_use": "access",
                    "algorithm": "RS256",
                    "configured_algorithm_allowlist": ["RS256"],
                    "nbf": 1_900_000_000,
                    "observed_at": 1_950_000_000,
                    "exp": 2_000_000_000,
                    "signature_verified": True,
                    "issuer_verified": True,
                    "audience_verified": True,
                    "expiration_verified": True,
                    "not_before_verified": True,
                    "token_use_verified": True,
                    "algorithm_allowlist_verified": True,
                },
                "mapping": {
                    "mapping_ref": "secret-config://identity/mapping",
                    "mapping_sha256": "4" * 64,
                    "allowlist_enforced": True,
                    "positive_mapping_verified": True,
                    "unknown_tenant_rejected": True,
                    "unknown_role_granted_no_scopes": True,
                    "unknown_tenant_policy": "reject",
                    "unknown_role_policy": "no_scopes",
                },
            }
        )
    payload["controls"] = [
        {
            "id": control,
            "passed": True,
            "evidence_ref": f"evidence://{requirement}/{control}",
            "command": f"validate-{control}",
        }
        for control in controls
    ]
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _write_local_artifact(path: Path) -> Path:
    path.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_local_evidence",
                "status": "passed",
                "reviewed_by": "local-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "commands": [
                    "pytest",
                    "ruff",
                    "helm_template_default",
                    "helm_template_production",
                    "bhs_run_nonclaimable",
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


def _valid_production_env(tmp_path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for requirement, spec in PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        env_name = spec["env"]
        artifact = _write_production_artifact(
            tmp_path / f"{requirement}.json",
            requirement=requirement,
            controls=list(spec["controls"]),
        )
        env[env_name] = str(artifact)
    return env


def test_bhs_rubric_blocks_100_without_live_and_production_evidence():
    status = bhs_rubric_status(env={})

    assert status["lanes"]["local"]["score"] == 0
    assert status["lanes"]["product_e2e"]["score"] == 0
    assert status["lanes"]["production_live"]["score"] == 0
    assert status["claimable_100"] is False
    assert status["total_score"] < 100
    assert "manual reviewed score artifact" in " ".join(status["blockers"])


def test_bhs_rubric_live_smoke_does_not_unblock_production():
    status = bhs_rubric_status(
        env={},
        live_smoke_results=[{"provider_id": "local_openai_compat", "success": True}],
    )

    assert status["lanes"]["product_e2e"]["score"] == 50
    assert status["lanes"]["production_live"]["score"] == 0
    assert status["claimable_100"] is False


def test_bhs_rubric_accepts_recorded_live_smoke_artifact(tmp_path: Path):
    artifact = tmp_path / "live-smoke.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_live_smoke",
                "status": "passed",
                "reviewed_by": "runtime-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "smoke": {
                    "provider_id": "local_openai_compat",
                    "success": True,
                    "model_id": "approved-local-runtime",
                    "latency_ms": 12,
                },
                "runtime": {
                    "runtime_kind": "local_openai_compatible_gpu",
                    "approved_runtime": True,
                    "mock_runtime": False,
                    "model_provenance_ref": "evidence://model/approved-local-runtime",
                    "gpu_readiness": {
                        "available": True,
                        "gpu_count": 1,
                        "gpus": [{"name": "NVIDIA GeForce RTX 3090"}],
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    status = bhs_rubric_status(env={}, live_smoke_artifact=str(artifact))

    assert status["lanes"]["product_e2e"]["score"] == 50
    assert status["lanes"]["product_e2e"]["live_smoke_passed"] is True
    assert status["lanes"]["product_e2e"]["live_smoke_artifact"]["valid"] is True
    assert status["claimable_100"] is False


def test_bhs_rubric_rejects_mock_local_live_smoke_artifact(tmp_path: Path):
    artifact = tmp_path / "mock-live-smoke.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_live_smoke",
                "status": "passed",
                "reviewed_by": "runtime-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "smoke": {
                    "provider_id": "local_openai_compat",
                    "success": True,
                    "model_id": "edc-local-smoke",
                    "latency_ms": 12,
                },
            }
        ),
        encoding="utf-8",
    )

    artifact_status = live_smoke_artifact_status(str(artifact))
    status = bhs_rubric_status(env={}, live_smoke_artifact=str(artifact))

    assert artifact_status["valid"] is False
    assert "mock local smoke model" in artifact_status["reason"]
    assert status["lanes"]["product_e2e"]["score"] == 0
    assert status["claimable_100"] is False


def test_bhs_rubric_rejects_unapproved_local_runtime_smoke(tmp_path: Path):
    artifact = tmp_path / "unapproved-runtime-live-smoke.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_live_smoke",
                "status": "passed",
                "reviewed_by": "runtime-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "smoke": {
                    "provider_id": "local_openai_compat",
                    "success": True,
                    "model_id": "approved-local-runtime",
                    "latency_ms": 12,
                },
                "runtime": {
                    "runtime_kind": "local_openai_compatible_gpu",
                    "approved_runtime": False,
                    "mock_runtime": False,
                    "model_provenance_ref": "evidence://model/approved-local-runtime",
                    "gpu_readiness": {
                        "available": True,
                        "gpu_count": 1,
                        "gpus": [{"name": "NVIDIA GeForce RTX 3090"}],
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    artifact_status = live_smoke_artifact_status(str(artifact))

    assert artifact_status["valid"] is False
    assert "approved_runtime must be true" in artifact_status["reason"]


def test_bhs_rubric_rejects_local_runtime_smoke_without_model_provenance(
    tmp_path: Path,
):
    artifact = tmp_path / "missing-provenance-live-smoke.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_live_smoke",
                "status": "passed",
                "reviewed_by": "runtime-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "smoke": {
                    "provider_id": "local_openai_compat",
                    "success": True,
                    "model_id": "approved-local-runtime",
                    "latency_ms": 12,
                },
                "runtime": {
                    "runtime_kind": "local_openai_compatible_gpu",
                    "approved_runtime": True,
                    "mock_runtime": False,
                    "model_provenance_ref": "",
                    "gpu_readiness": {
                        "available": True,
                        "gpu_count": 1,
                        "gpus": [{"name": "NVIDIA GeForce RTX 3090"}],
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    artifact_status = live_smoke_artifact_status(str(artifact))

    assert artifact_status["valid"] is False
    assert "model_provenance_ref is required" in artifact_status["reason"]


def test_bhs_rubric_rejects_local_runtime_smoke_without_gpu_readiness(
    tmp_path: Path,
):
    artifact = tmp_path / "missing-gpu-live-smoke.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_live_smoke",
                "status": "passed",
                "reviewed_by": "runtime-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "smoke": {
                    "provider_id": "local_openai_compat",
                    "success": True,
                    "model_id": "approved-local-runtime",
                    "latency_ms": 12,
                },
                "runtime": {
                    "runtime_kind": "local_openai_compatible_gpu",
                    "approved_runtime": True,
                    "mock_runtime": False,
                    "model_provenance_ref": "evidence://model/approved-local-runtime",
                    "gpu_readiness": {
                        "available": False,
                        "gpu_count": 0,
                        "gpus": [],
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    artifact_status = live_smoke_artifact_status(str(artifact))

    assert artifact_status["valid"] is False
    assert "at least one available GPU" in artifact_status["reason"]


def test_bhs_rubric_product_e2e_artifact_scores_product_lane(tmp_path: Path):
    artifact = tmp_path / "product-e2e.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_product_e2e",
                "status": "passed",
                "reviewed_by": "qa-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "dataset": {
                    "name": "EDC demo parallel phrases",
                    "license": "CC0-1.0",
                },
                "surfaces": [
                    "api",
                    "cli",
                    "mcp",
                    "python_client",
                    "custody_evidence",
                    "bhs_product_e2e",
                ],
                "commands": ["python -m pytest tests/test_e2e_demo.py"],
            }
        ),
        encoding="utf-8",
    )

    status = bhs_rubric_status(env={}, product_e2e_artifact=str(artifact))

    assert status["lanes"]["product_e2e"]["score"] == 50
    assert status["lanes"]["product_e2e"]["status"] == "demo_e2e_artifact_passed"
    assert status["lanes"]["production_live"]["score"] == 0
    assert status["claimable_100"] is False


def test_bhs_rubric_ready_production_still_requires_manual_review(tmp_path: Path):
    evidence = tmp_path / "evidence.txt"
    evidence.write_text("reviewed", encoding="utf-8")
    env = _valid_production_env(tmp_path)
    local = _write_local_artifact(tmp_path / "local-evidence.json")
    product = tmp_path / "product-e2e.json"
    product.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_product_e2e",
                "status": "passed",
                "reviewed_by": "qa-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "dataset": {"name": "demo", "license": "CC0-1.0"},
                "surfaces": [
                    "api",
                    "cli",
                    "mcp",
                    "python_client",
                    "custody_evidence",
                    "bhs_product_e2e",
                ],
                "commands": ["python -m pytest tests/test_e2e_demo.py"],
            }
        ),
        encoding="utf-8",
    )

    without_review = bhs_rubric_status(
        env=env,
        live_smoke_results=[{"success": True}],
        local_evidence_artifact=str(local),
        product_e2e_artifact=str(product),
    )
    with_review = bhs_rubric_status(
        env=env,
        live_smoke_results=[{"success": True}],
        local_evidence_artifact=str(local),
        product_e2e_artifact=str(product),
        manual_review_artifact=str(evidence),
    )

    assert without_review["lanes"]["production_live"]["score"] == 100
    assert without_review["claimable_100"] is False
    assert with_review["claimable_100"] is True
    assert with_review["total_score"] == 100


def test_local_evidence_requires_recorded_validation_artifact(tmp_path: Path):
    missing = local_evidence_artifact_status(None)
    valid = local_evidence_artifact_status(str(_write_local_artifact(tmp_path / "local.json")))
    incomplete = tmp_path / "incomplete-local.json"
    incomplete.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_local_evidence",
                "status": "passed",
                "reviewed_by": "local-reviewer",
                "timestamp": "2026-05-16T12:00:00Z",
                "commands": ["pytest"],
            }
        ),
        encoding="utf-8",
    )

    assert missing["valid"] is False
    assert valid["valid"] is True
    assert local_evidence_artifact_status(str(incomplete))["valid"] is False


def test_production_evidence_rejects_malformed_typed_artifact(tmp_path: Path):
    env = _valid_production_env(tmp_path)
    bad = tmp_path / "bad-cloud.json"
    bad.write_text("{}", encoding="utf-8")
    env["TRANSLATION_CLOUD_RESIDENCY_EVIDENCE"] = str(bad)

    status = bhs_rubric_status(
        env=env,
        live_smoke_results=[{"success": True}],
        manual_review_artifact=env["KUBECONFIG"],
    )
    cloud = next(
        item
        for item in production_evidence_status(env)
        if item["requirement"] == "cloud-residency"
    )

    assert cloud["valid"] is False
    assert "artifact_type" in cloud["reason"]
    assert status["lanes"]["production_live"]["score"] == 0
    assert status["claimable_100"] is False


def test_production_evidence_rejects_missing_required_controls(tmp_path: Path):
    env = _valid_production_env(tmp_path)
    artifact = _write_production_artifact(
        tmp_path / "network-rbac-incomplete.json",
        requirement="network-rbac",
        controls=["default_deny_network_policy"],
    )
    env["TRANSLATION_NETWORK_RBAC_EVIDENCE"] = str(artifact)

    evidence = production_evidence_status(env)
    network = next(item for item in evidence if item["requirement"] == "network-rbac")

    assert network["valid"] is False
    assert "least_privilege_service_account" in network["reason"]


def test_production_evidence_rejects_local_staging_candidate_artifact(tmp_path: Path):
    env = _valid_production_env(tmp_path)
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS["kubeconfig"]
    artifact = _write_production_artifact(
        tmp_path / "local-staging-candidate.json",
        requirement="kubeconfig",
        controls=list(spec["controls"]),
    )
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    payload["environment"] = "local-staging-candidate"
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    env["KUBECONFIG"] = str(artifact)

    kubeconfig = next(
        item
        for item in production_evidence_status(env)
        if item["requirement"] == "kubeconfig"
    )

    assert kubeconfig["valid"] is False
    assert "production or approved_staging" in kubeconfig["reason"]


def test_product_e2e_artifact_requires_review_metadata_and_command(tmp_path: Path):
    artifact = tmp_path / "unreviewed-product-e2e.json"
    artifact.write_text(
        json.dumps(
            {
                "artifact_type": "edc_translation_product_e2e",
                "status": "passed",
                "dataset": {"name": "demo", "license": "CC0-1.0"},
                "surfaces": [
                    "api",
                    "cli",
                    "mcp",
                    "python_client",
                    "custody_evidence",
                    "bhs_product_e2e",
                ],
            }
        ),
        encoding="utf-8",
    )

    status = bhs_rubric_status(env={}, product_e2e_artifact=str(artifact))

    assert status["lanes"]["product_e2e"]["artifact"]["valid"] is False
    assert status["lanes"]["product_e2e"]["score"] == 0
    assert status["claimable_100"] is False


def test_auth_provider_evidence_rejects_disabled_auth(tmp_path: Path):
    env = _valid_production_env(tmp_path)
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS["auth-provider"]
    artifact = _write_production_artifact(
        tmp_path / "auth-disabled.json",
        requirement="auth-provider",
        controls=list(spec["controls"]),
        auth_mode="disabled",
    )
    env["TRANSLATION_AUTH_PROVIDER_EVIDENCE"] = str(artifact)

    auth_provider = next(
        item
        for item in production_evidence_status(env)
        if item["requirement"] == "auth-provider"
    )

    assert auth_provider["valid"] is False
    assert "disabled auth" in auth_provider["reason"]


def test_auth_provider_evidence_rejects_standalone_jwt(tmp_path: Path):
    env = _valid_production_env(tmp_path)
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS["auth-provider"]
    artifact = _write_production_artifact(
        tmp_path / "auth-standalone.json",
        requirement="auth-provider",
        controls=list(spec["controls"]),
        auth_mode="standalone_jwt",
    )
    env["TRANSLATION_AUTH_PROVIDER_EVIDENCE"] = str(artifact)

    status = next(
        item
        for item in production_evidence_status(env)
        if item["requirement"] == "auth-provider"
    )

    assert status["valid"] is False
    assert "non-external auth_mode standalone_jwt" in status["reason"]


def _auth_provider_status(env: dict[str, str]) -> dict[str, Any]:
    return next(
        item
        for item in production_evidence_status(env)
        if item["requirement"] == "auth-provider"
    )


def _mutated_auth_provider_status(
    tmp_path: Path,
    mutate: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    env = _valid_production_env(tmp_path)
    artifact = Path(env["TRANSLATION_AUTH_PROVIDER_EVIDENCE"])
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    mutate(payload)
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    return _auth_provider_status(env)


def test_auth_provider_strict_contract_accepts_complete_synthetic_fixture(
    tmp_path: Path,
):
    env = _valid_production_env(tmp_path)
    status = _auth_provider_status(env)

    assert status["valid"] is True
    assert status["reason"] == "typed production evidence artifact validated"


@pytest.mark.parametrize(
    ("section", "field", "value", "reason"),
    [
        ("identity_decision", "record_ref", "<decision-ref>", "record_ref is required"),
        ("mapping", "mapping_ref", "<mapping-ref>", "mapping_ref is required"),
        (
            "implementation",
            "dependency_license_approval_ref",
            "<approval-ref>",
            "dependency_license_approval_ref is required",
        ),
        (
            "implementation",
            "dependency_license_approved_by",
            "<approver>",
            "dependency_license_approved_by is required",
        ),
        (
            "implementation",
            "dependency_license_approval_authority",
            "pending",
            "dependency_license_approval_authority is required",
        ),
    ],
)
def test_auth_provider_rejects_placeholder_shaped_references(
    tmp_path: Path,
    section: str,
    field: str,
    value: str,
    reason: str,
):
    status = _mutated_auth_provider_status(
        tmp_path,
        lambda payload: payload[section].__setitem__(field, value),
    )

    assert status["valid"] is False
    assert reason in status["reason"]


def test_auth_provider_requires_explicit_dependency_license_approval(tmp_path: Path):
    status = _mutated_auth_provider_status(
        tmp_path,
        lambda payload: payload["implementation"].__setitem__(
            "dependency_license_approval_status", "pending"
        ),
    )

    assert status["valid"] is False
    assert "dependency_license_approval_status must be approved" in status["reason"]


@pytest.mark.parametrize("target", ["reviewed_by", "control_evidence_ref"])
def test_auth_provider_rejects_placeholder_reviewer_and_control_refs(
    tmp_path: Path,
    target: str,
):
    def mutate(payload: dict[str, Any]) -> None:
        if target == "reviewed_by":
            payload["reviewed_by"] = "<reviewer>"
        else:
            payload["controls"][0]["evidence_ref"] = "<control-evidence-ref>"

    status = _mutated_auth_provider_status(tmp_path, mutate)

    assert status["valid"] is False
    assert "concrete" in status["reason"]


def test_auth_provider_group_presence_cannot_replace_allowlisted_mapping(tmp_path: Path):
    def mutate(payload: dict[str, Any]) -> None:
        payload["provider_detail"]["groups_claim_present"] = True
        payload["mapping"]["allowlist_enforced"] = False

    status = _mutated_auth_provider_status(tmp_path, mutate)

    assert status["valid"] is False
    assert "mapping.allowlist_enforced must be true" in status["reason"]


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("issuer", "", "jwt_validation.issuer is required"),
        ("audience", "", "jwt_validation.audience is required"),
        ("not_before_verified", False, "jwt_validation.not_before_verified must be true"),
        ("token_use_verified", False, "jwt_validation.token_use_verified must be true"),
        ("algorithm", "<algorithm>", "jwt_validation.algorithm is required"),
        ("exp", "2000000000", "jwt_validation.exp must be a finite numeric timestamp"),
        ("nbf", None, "jwt_validation.nbf must be a finite numeric timestamp"),
        (
            "observed_at",
            True,
            "jwt_validation.observed_at must be a finite numeric timestamp",
        ),
    ],
)
def test_auth_provider_requires_strict_jwt_claim_binding(
    tmp_path: Path,
    field: str,
    value: object,
    reason: str,
):
    status = _mutated_auth_provider_status(
        tmp_path,
        lambda payload: payload["jwt_validation"].__setitem__(field, value),
    )

    assert status["valid"] is False
    assert reason in status["reason"]


@pytest.mark.parametrize(
    ("algorithm", "allowlist", "reason"),
    [
        ("RS256", [], "configured_algorithm_allowlist must be a non-empty list"),
        ("RS256", ["<algorithm>"], "must contain concrete algorithm names"),
        ("RS256", ["ES256"], "algorithm must be in configured_algorithm_allowlist"),
        ("NoNe", ["NoNe"], "algorithm must not be none"),
        (
            "RS256",
            ["RS256", "NONE"],
            "configured_algorithm_allowlist must not include none",
        ),
    ],
)
def test_auth_provider_binds_observed_algorithm_to_configured_allowlist(
    tmp_path: Path,
    algorithm: str,
    allowlist: list[str],
    reason: str,
):
    def mutate(payload: dict[str, Any]) -> None:
        payload["jwt_validation"]["algorithm"] = algorithm
        payload["jwt_validation"]["configured_algorithm_allowlist"] = allowlist

    status = _mutated_auth_provider_status(tmp_path, mutate)

    assert status["valid"] is False
    assert reason in status["reason"]


@pytest.mark.parametrize(
    ("nbf", "observed_at", "exp"),
    [
        (1_950_000_001, 1_950_000_000, 2_000_000_000),
        (1_900_000_000, 2_000_000_000, 2_000_000_000),
        (2_000_000_000, 1_950_000_000, 1_900_000_000),
    ],
)
def test_auth_provider_requires_coherent_observed_jwt_times(
    tmp_path: Path,
    nbf: int,
    observed_at: int,
    exp: int,
):
    status = _mutated_auth_provider_status(
        tmp_path,
        lambda payload: payload["jwt_validation"].update(
            {"nbf": nbf, "observed_at": observed_at, "exp": exp}
        ),
    )

    assert status["valid"] is False
    assert "nbf <= observed_at < exp" in status["reason"]


def test_cli_bhs_run_reports_nonclaimable_status(capsys):
    assert cli_main(["bhs-run"]) == 1

    payload = capsys.readouterr().out
    assert '"claimable_100": false' in payload


def test_cli_bhs_run_out_writes_bounded_manifest_without_env_values(
    tmp_path: Path,
    monkeypatch,
    capsys,
):
    secret_values = {
        spec["env"]: f"secret-{name}"
        for name, spec in PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }
    for env_name, value in secret_values.items():
        monkeypatch.setenv(env_name, value)

    out = tmp_path / "bhs-manifest.json"

    assert cli_main(["bhs-run", "--out", str(out)]) == 1

    capsys.readouterr()
    raw_manifest = out.read_text(encoding="utf-8")
    manifest = json.loads(raw_manifest)

    assert manifest["timestamp"]
    assert manifest["env_var_names"] == list(secret_values)
    assert len(manifest["production_requirements"]) == len(secret_values)
    assert manifest["claimable_100"] is False
    assert manifest["blockers"]
    for secret_value in secret_values.values():
        assert secret_value not in raw_manifest
