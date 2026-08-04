from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

import pytest

from edc_translation.deployment_render_evidence import (
    BHS_100_BLOCKERS,
    COMPOSE_RENDER_PROFILES,
    HELM_RENDER_PROFILES,
    deployment_render_evidence_contract,
    describe_phase31_bhs_100_blockers,
    execute_local_render_validations,
    inspect_deployment_render_sources,
    phase31_deployment_render_evidence_summary,
    render_commands,
)


ROOT = Path(__file__).resolve().parents[1]


def _fake_runner(
    *,
    stdout: str = "rendered-output\n",
    returncode: int = 0,
    stderr: str = "",
):
    calls: list[list[str]] = []

    def runner(command: Sequence[str], timeout_seconds: int):
        calls.append(list(command))
        return subprocess.CompletedProcess(
            args=list(command),
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
        )

    runner.calls = calls  # type: ignore[attr-defined]
    return runner


def _force_tools_available(monkeypatch, *, available: bool = True) -> None:
    monkeypatch.setattr(
        "edc_translation.deployment_render_evidence.shutil.which",
        lambda name: f"/usr/bin/{name}" if available else None,
    )


def test_phase31_contract_is_local_only_and_does_not_claim_execution():
    contract = deployment_render_evidence_contract()

    assert contract["phase"] == "PHASE-31"
    assert contract["scope"] == "local_deployment_source_renderability_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["commands_are_described_not_executed"] is True
    assert contract["compose_profiles"]["local"]["executed"] is False
    assert contract["compose_profiles"]["production_like"]["executed"] is False
    assert "helm template" in contract["helm_profiles"]["production"]
    assert "docker compose" in contract["compose_profiles"]["local"]["command"]


def test_phase31_render_commands_describe_all_expected_profiles():
    commands = render_commands()

    assert commands["executed"] is False
    assert set(commands["helm"]) == {
        "default",
        "staging",
        "production",
        "kind-local",
        "kind-overnight",
    }
    assert "values-production.yaml" in commands["helm"]["production"]
    assert "values-staging.yaml" in commands["helm"]["staging"]
    assert "values-kind-local.yaml" in commands["helm"]["kind-local"]
    assert "values-kind-overnight.yaml" in commands["helm"]["kind-overnight"]
    assert commands["docker_compose"]["local"] == (
        "docker compose -f docker-compose.local.yml config"
    )
    assert commands["docker_compose"]["production_like"] == (
        "docker compose -f docker-compose.prod.yml config"
    )
    assert any("dry-run=server" in item for item in commands["recommended_follow_up"])


def test_phase31_source_inspection_finds_helm_chart_and_profiles():
    inspection = inspect_deployment_render_sources(root=ROOT)
    chart = inspection["helm_chart"]
    profiles = inspection["helm_profiles"]

    assert inspection["production_or_live_evidence_claimed"] is False
    assert chart["chart_exists"] is True
    assert chart["chart_api_v2"] is True
    assert chart["chart_name"] is True
    assert chart["has_api_deployment"] is True
    assert chart["has_worker_deployment"] is True
    assert chart["has_prod_required_template"] is True
    assert chart["has_external_secret_template"] is True
    assert chart["has_network_policy_template"] is True
    assert chart["template_count"] >= 10
    assert all(profile["values_files_exist"] for profile in profiles.values())
    assert profiles["production"]["environment_declared"] is True
    assert profiles["production"]["production_flag_declared"] is True
    assert profiles["staging"]["environment_declared"] is True
    assert profiles["kind-local"]["environment_declared"] is True
    assert profiles["kind-overnight"]["environment_declared"] is True
    assert all(profile["render_executed"] is False for profile in profiles.values())


def test_phase31_source_inspection_records_bootstrap_values_and_prod_guards():
    inspection = inspect_deployment_render_sources(root=ROOT)
    bootstrap = inspection["bootstrap_values"]
    guard_messages = inspection["production_guards"]["guard_messages"]

    assert all(bootstrap["production"].values())
    assert all(bootstrap["staging"].values())
    assert all(bootstrap["kind"]["kind_local"].values())
    assert all(bootstrap["kind"]["kind_overnight"].values())
    assert inspection["production_guards"]["exists"] is True
    assert all(guard_messages.values())
    assert guard_messages["identity_decision"] is True
    assert guard_messages["implemented_identity_mode"] is True
    assert guard_messages["gpu_profile"] is True


def test_phase31_source_inspection_finds_compose_and_gitops_sources():
    inspection = inspect_deployment_render_sources(root=ROOT)
    compose = inspection["docker_compose_profiles"]
    gitops = inspection["gitops_applications"]

    assert compose["local"]["exists"] is True
    assert all(compose["local"]["services"].values())
    assert compose["local"]["healthchecks_declared"] is True
    assert compose["local"]["uses_mock_llm"] is True
    assert compose["local"]["uses_loopback_port_binding"] is True
    assert compose["production_like"]["exists"] is True
    assert all(compose["production_like"]["services"].values())
    assert compose["production_like"]["external_host_model_configurable"] is True
    assert compose["production_like"]["external_host_model_enabled_by_default"] is False
    assert compose["production_like"]["uses_postgres_backend"] is True
    assert compose["production_like"]["auth_disabled"] is True
    assert gitops["production"]["uses_production_values"] is True
    assert gitops["production"]["destination_namespace"] is True
    assert gitops["staging"]["uses_staging_values"] is True
    assert gitops["staging"]["destination_namespace"] is True


def test_phase31_source_inspection_is_fail_closed_for_missing_root(tmp_path: Path):
    inspection = inspect_deployment_render_sources(root=tmp_path)

    assert inspection["helm_chart"]["chart_exists"] is False
    assert inspection["helm_chart"]["template_count"] == 0
    assert not any(
        profile["values_files_exist"]
        for profile in inspection["helm_profiles"].values()
    )
    assert not any(inspection["bootstrap_values"]["production"].values())
    assert not any(inspection["production_guards"]["guard_messages"].values())
    assert inspection["docker_compose_profiles"]["local"]["exists"] is False
    assert inspection["gitops_applications"]["production"]["exists"] is False


def test_phase31_summary_remains_partial_and_nonclaimable():
    summary = phase31_deployment_render_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-31"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert any("helm template" in blocker for blocker in summary["strict_blockers"])
    assert any("manual reviewed score artifact" in blocker for blocker in summary["strict_blockers"])
    assert describe_phase31_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def test_phase31_local_render_execution_captures_reviewed_hashes(monkeypatch):
    _force_tools_available(monkeypatch, available=True)
    runner = _fake_runner(stdout="rendered\n", returncode=0)

    result = execute_local_render_validations(root=ROOT, runner=runner)

    expected_hash = hashlib.sha256(b"rendered\n").hexdigest()
    assert result["production_or_live_evidence_claimed"] is False
    assert result["tools_available"]["helm"] is True
    assert result["tools_available"]["docker_compose"] is True
    assert result["helm_lint"]["executed"] is True
    assert result["helm_lint"]["succeeded"] is True
    assert result["helm_lint"]["output_sha256"] == expected_hash
    assert set(result["helm_templates"]) == set(HELM_RENDER_PROFILES)
    assert set(result["compose_configs"]) == set(COMPOSE_RENDER_PROFILES)
    for profile_result in result["helm_templates"].values():
        assert profile_result["succeeded"] is True
        assert profile_result["output_sha256"] == expected_hash
    for compose_result in result["compose_configs"].values():
        assert compose_result["succeeded"] is True
        assert compose_result["output_sha256"] == expected_hash
    lane = result["local_render_lane"]
    assert lane["helm_lint_succeeded"] is True
    assert lane["helm_template_all_profiles_succeeded"] is True
    assert lane["compose_config_all_files_succeeded"] is True
    assert lane["closes_local_render_artifact_blocker"] is True
    assert lane["closes_local_helm_lint_blocker"] is True
    # One helm lint + one helm template per profile + one compose config per file.
    assert len(runner.calls) == 1 + len(HELM_RENDER_PROFILES) + len(
        COMPOSE_RENDER_PROFILES
    )


def test_phase31_local_render_execution_invokes_real_render_commands(monkeypatch):
    _force_tools_available(monkeypatch, available=True)
    runner = _fake_runner()

    execute_local_render_validations(root=ROOT, runner=runner)

    commands = [" ".join(call) for call in runner.calls]
    chart_dir = str(ROOT / "helm" / "edc-translation")
    assert any(
        cmd.startswith("helm lint") and chart_dir in cmd
        for cmd in commands
    )
    assert any(
        cmd.startswith("helm template edc-translation-prod")
        and "values-production.yaml" in cmd
        and "offlineRenderValidation=true" in cmd
        and "auth.offlineRenderNonProof=true" in cmd
        and "platform.environment=offline-render-nonproof" in cmd
        and "auth.mode=standalone_jwt" in cmd
        for cmd in commands
    )
    assert all(
        "offlineRenderValidation=true" in cmd
        for cmd in commands
        if cmd.startswith("helm lint") or cmd.startswith("helm template")
    )
    assert any(
        cmd.startswith("docker compose")
        and "docker-compose.local.yml" in cmd
        and cmd.endswith("config")
        for cmd in commands
    )


def test_phase31_local_render_execution_is_fail_closed_when_tools_missing(monkeypatch):
    _force_tools_available(monkeypatch, available=False)

    def explode(command, timeout_seconds):  # pragma: no cover - must not run
        raise AssertionError("runner must not be called when tools are missing")

    result = execute_local_render_validations(root=ROOT, runner=explode)

    assert result["tools_available"]["helm"] is False
    assert result["tools_available"]["docker_compose"] is False
    assert result["helm_lint"]["executed"] is False
    assert result["helm_lint"]["succeeded"] is False
    assert result["helm_lint"]["output_sha256"] is None
    assert all(
        r["executed"] is False and r["succeeded"] is False
        for r in result["helm_templates"].values()
    )
    lane = result["local_render_lane"]
    assert lane["closes_local_render_artifact_blocker"] is False
    assert lane["closes_local_helm_lint_blocker"] is False


def test_phase31_local_render_execution_reports_nonzero_returncode_failure(monkeypatch):
    _force_tools_available(monkeypatch, available=True)
    runner = _fake_runner(stdout="", returncode=1, stderr="render boom")

    result = execute_local_render_validations(root=ROOT, runner=runner)

    assert result["helm_lint"]["executed"] is True
    assert result["helm_lint"]["succeeded"] is False
    assert result["helm_lint"]["returncode"] == 1
    assert result["helm_lint"]["output_sha256"] is None
    assert "render boom" in result["helm_lint"]["error"]
    assert result["local_render_lane"]["closes_local_render_artifact_blocker"] is False


def test_phase31_local_render_execution_handles_missing_executable(monkeypatch):
    _force_tools_available(monkeypatch, available=True)

    def runner(command, timeout_seconds):
        raise FileNotFoundError(command[0])

    result = execute_local_render_validations(root=ROOT, runner=runner)

    assert result["helm_lint"]["executed"] is False
    assert result["helm_lint"]["succeeded"] is False
    assert "not found" in result["helm_lint"]["error"]


def test_phase31_local_render_execution_handles_timeout(monkeypatch):
    _force_tools_available(monkeypatch, available=True)

    def runner(command, timeout_seconds):
        raise subprocess.TimeoutExpired(cmd=list(command), timeout=timeout_seconds)

    result = execute_local_render_validations(root=ROOT, runner=runner)

    assert result["helm_lint"]["executed"] is False
    assert result["helm_lint"]["succeeded"] is False
    assert "timed out" in result["helm_lint"]["error"]


def test_phase31_summary_local_render_is_opt_in_and_does_not_change_claimability(
    monkeypatch,
):
    _force_tools_available(monkeypatch, available=True)
    runner = _fake_runner()

    default_summary = phase31_deployment_render_evidence_summary(root=ROOT)
    assert "local_render_execution" not in default_summary

    opt_in_summary = phase31_deployment_render_evidence_summary(
        root=ROOT,
        include_local_render_execution=True,
        runner=runner,
    )
    assert "local_render_execution" in opt_in_summary
    # Honesty gates are unchanged: local render proof does not make BHS 100
    # claimable and does not weaken the strict production-lane blockers.
    assert opt_in_summary["claimable_bhs_100"] is False
    assert opt_in_summary["status"] == "partial"
    assert opt_in_summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert (
        opt_in_summary["local_render_execution"]["production_or_live_evidence_claimed"]
        is False
    )


@pytest.mark.skipif(
    shutil.which("helm") is None or shutil.which("docker") is None,
    reason="helm and docker are required for real local render execution",
)
def test_phase31_local_render_execution_runs_real_tools_on_this_host():
    result = execute_local_render_validations(root=ROOT)

    assert result["helm_lint"]["succeeded"] is True
    assert len(result["helm_lint"]["output_sha256"]) == 64
    assert result["local_render_lane"]["helm_lint_succeeded"] is True
    assert result["local_render_lane"]["helm_template_all_profiles_succeeded"] is True
    assert result["local_render_lane"]["compose_config_all_files_succeeded"] is True
    assert result["local_render_lane"]["closes_local_render_artifact_blocker"] is True
