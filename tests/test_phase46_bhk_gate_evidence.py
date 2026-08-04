from __future__ import annotations

from pathlib import Path

from edc_translation.bhk_gate_evidence import (
    BHS_100_BLOCKERS,
    bhk_gate_evidence_contract,
    describe_phase46_bhs_100_blockers,
    inspect_bhk_gate_sources,
    phase46_bhk_gate_evidence_summary,
    _inspect_local_runner_gates,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase46_contract_is_dependency_free_and_nonclaiming() -> None:
    contract = bhk_gate_evidence_contract()

    assert contract["phase"] == "PHASE-46"
    assert contract["scope"] == "local_bhk_371_strict_gate_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["hosted_ci_success_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["expected_bhk_version"] == "3.7.1"
    assert "gh" in contract["forbidden_runtime_commands"]
    assert "scripts/local_validation_gate.py" in (
        contract["required_source_files"].values()
    )
    assert contract["hosted_ci_required"] is False
    assert contract["offline_helm_render_is_runtime_proof"] is False
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase46_source_inspection_finds_local_gate_sources() -> None:
    inspection = inspect_bhk_gate_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["hosted_ci_success_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["version_declarations"].values())
    assert all(inspection["local_gates"].values())
    assert inspection["local_gates"]["bhk_install_validator_declares_371"] is True
    assert (
        inspection["local_gates"]["bhk_install_validator_checks_local_staging"]
        is True
    )
    assert (
        inspection["local_gates"]["phase_foundation_validator_checks_phase_criteria"]
        is True
    )
    assert inspection["local_gates"]["schema_drift_validator_checks_phase_schema"]
    assert inspection["source_blockers"] == []
    assert inspection["claimable_bhs_100"] is False


def test_phase46_source_inspection_finds_local_runner_gates() -> None:
    inspection = inspect_bhk_gate_sources(root=ROOT)
    runner = inspection["local_runner_gates"]

    assert runner["pytest_full_suite_runs"] is True
    assert runner["ruff_runs"] is True
    assert runner["compileall_runs"] is True
    assert runner["bhk_install_validator_runs"] is True
    assert runner["schema_drift_validator_runs"] is True
    assert runner["schema_drift_writes_json_report"] is True
    assert runner["phase_foundation_validator_runs"] is True
    assert runner["local_staging_rejection_test_runs"] is True
    assert runner["helm_lint_runs"] is True
    assert runner["helm_offline_snapshot_validation_is_explicit"] is True
    assert runner["full_smoke_runs"] is True
    assert runner["bhs_ledger_validator_runs"] is True
    assert runner["bhs_aggregate_validator_runs"] is True
    assert runner["evidence_secret_scan_runs"] is True
    assert runner["strict_bhs_run_allows_nonclaimable_exit"] is True
    assert runner["strict_bhs_run_checks_371"] is True
    assert all(inspection["local_gate_guardrails"].values())
    assert inspection["offline_helm_render_is_runtime_proof"] is False


def test_phase46_rejects_helm_lint_without_explicit_offline_boundary() -> None:
    gate = (ROOT / "scripts/local_validation_gate.py").read_text(encoding="utf-8")
    mutated = gate.replace(
        '"cnpg.backups.volumeSnapshot.offlineRenderValidation=true"',
        '"cnpg.backups.volumeSnapshot.offlineRenderValidation=false"',
    )

    checks = _inspect_local_runner_gates(mutated)

    assert checks["helm_offline_snapshot_validation_is_explicit"] is False


def test_phase46_source_inspection_is_fail_closed_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_bhk_gate_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["version_declarations"].values())
    assert not any(inspection["local_gates"].values())
    assert not any(inspection["local_runner_gates"].values())
    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "local_runner_gates.phase_foundation_validator_runs did not pass source inspection"
        in blocker
        for blocker in inspection["source_blockers"]
    )


def test_phase46_local_gate_source_contains_no_warning_shims() -> None:
    gate = (ROOT / "scripts/local_validation_gate.py").read_text(
        encoding="utf-8"
    )

    for command in (
        "scripts/validate_bhk_installation.py",
        "scripts/validate_v33_schema_drift.py",
        "scripts/validate_phase_foundation.py",
    ):
        assert command in gate

    assert "continue-on-error: true" not in gate
    assert "if: always()" not in gate
    assert "|| true" not in gate
    assert "allowed_returncodes={0, 1}" in gate


def test_phase46_summary_reports_local_gate_source_ready() -> None:
    summary = phase46_bhk_gate_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-46"
    assert summary["status"] == "local_gate_source_ready"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["hosted_ci_success_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["source_inspection"]["source_blockers"] == []
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert describe_phase46_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("production/live" in item for item in BHS_100_BLOCKERS)
