from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from edc_translation.final_bhs_validation_evidence import (
    ARTIFACT_TYPE,
    PHASE_ID,
    REQUIRED_BHK_VERSION,
    REQUIRED_COMMANDS,
    SCHEMA_VERSION,
    final_validation_command_requirements,
    inspect_final_validation_sources,
    phase49_bhs_100_blockers,
    phase49_final_validation_contract,
    phase49_final_validation_summary,
    validate_final_validation_command_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase49_contract_defines_nonclaiming_final_command_set() -> None:
    contract = phase49_final_validation_contract()
    command_names = [command["name"] for command in contract["required_commands"]]
    commands = {
        command["name"]: command["command"]
        for command in contract["required_commands"]
    }

    assert contract["phase"] == PHASE_ID
    assert contract["artifact_type"] == ARTIFACT_TYPE
    assert contract["schema_version"] == SCHEMA_VERSION
    assert contract["required_bhk_version"] == REQUIRED_BHK_VERSION
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["official_bhs_100_claimed"] is False
    assert contract["shells_out"] is False
    assert "full_pytest" in command_names
    assert "ruff" in command_names
    assert "bhk_installation_validator" in command_names
    assert "phase_foundation_validator" in command_names
    assert "schema_drift_validator" in command_names
    assert "aggregate_breakdown_validator" in command_names
    assert "bhs_ledger_validator" in command_names
    assert "research_sources_check" in command_names
    assert "pr_body_validator" in command_names
    assert "strict_bhs_run_expected_fail" in command_names
    assert "--body <current-pr-body.md>" in commands["research_sources_check"]
    assert "--body <current-pr-body.md>" in commands["pr_body_validator"]
    assert contract["remaining_blockers_for_bhs_100"] == phase49_bhs_100_blockers()


def test_phase49_source_inspection_finds_required_local_surfaces() -> None:
    inspection = inspect_final_validation_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["official_bhs_100_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["source_checks"].values())
    assert all(inspection["command_source_refs"].values())
    assert inspection["source_blockers"] == []
    assert inspection["claimable_bhs_100"] is False


def test_phase49_source_inspection_fail_closes_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_final_validation_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["source_checks"].values())
    assert not any(inspection["command_source_refs"].values())
    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )
    assert any(
        "source_checks.cli_bhs_run_returns_nonclaimable_exit_1" in blocker
        for blocker in inspection["source_blockers"]
    )


def test_accepts_complete_nonclaimable_command_artifact_shape() -> None:
    result = validate_final_validation_command_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_official_bhs_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert len(result["required_commands"]) == len(REQUIRED_COMMANDS)


def test_rejects_missing_required_command() -> None:
    artifact = _complete_artifact()
    artifact["commands"] = [
        command
        for command in artifact["commands"]
        if command["name"] != "bhs_ledger_validator"
    ]

    result = validate_final_validation_command_artifact(artifact)

    assert result["shape_valid"] is False
    assert "commands.bhs_ledger_validator" in result["missing"]


def test_rejects_unexpected_exit_code_and_missing_output_ref() -> None:
    artifact = _complete_artifact()
    artifact["commands"][0]["actual_exit_code"] = 1
    artifact["commands"][1]["output_ref"] = ""

    result = validate_final_validation_command_artifact(artifact)

    assert result["shape_valid"] is False
    assert "commands[1].output_ref" in result["missing"]
    assert (
        "commands.full_pytest.actual_exit_code must equal expected_exit_code"
        in result["rejected"]
    )


def test_rejects_strict_bhs_run_claimability_mismatch() -> None:
    artifact = _complete_artifact()
    strict = _command_by_name(artifact, "strict_bhs_run_expected_fail")
    strict["expected_exit_code"] = 0
    strict["actual_exit_code"] = 0
    artifact["bhs_run_result"]["claimable_100"] = True

    result = validate_final_validation_command_artifact(artifact)

    assert result["shape_valid"] is False
    assert (
        "commands.strict_bhs_run_expected_fail.expected_exit_code must be 1"
        in result["rejected"]
    )
    assert (
        "commands.strict_bhs_run_expected_fail must record exit 1 while claimable_100 is false or blockers remain"
        in result["rejected"]
    )
    assert any("bhs_run_result.claimable_100 cannot be true" in item for item in result["rejected"])


def test_phase49_summary_remains_partial_and_nonclaimable() -> None:
    summary = phase49_final_validation_summary(root=ROOT, artifact=_complete_artifact())

    assert summary["phase"] == PHASE_ID
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["official_bhs_100_claimed"] is False
    assert summary["source_inspection"]["source_blockers"] == []
    assert summary["artifact_validation"]["shape_valid"] is True
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == phase49_bhs_100_blockers()


def _complete_artifact() -> dict:
    return {
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "repository_revision": "f" * 40,
        "captured_at": "2026-05-24T12:00:00Z",
        "brutal_honesty_kit": {"version": REQUIRED_BHK_VERSION},
        "claimability": {
            "claimable_100": False,
            "blockers": [
                "product E2E, production/live, and manual review evidence remain incomplete"
            ],
        },
        "commands": [
            _command_result(command["name"], command["command"], command["expected_exit_code"])
            for command in final_validation_command_requirements()
        ],
        "bhs_run_result": {
            "claimable_100": False,
            "local_score": 100,
            "product_e2e_score": 50,
            "production_live_score": 0,
        },
    }


def _command_result(name: str, command: str, expected_exit_code: int) -> dict:
    return {
        "name": name,
        "command": command,
        "expected_exit_code": expected_exit_code,
        "actual_exit_code": expected_exit_code,
        "output_ref": f"out/phase49/{name}.txt",
    }


def _command_by_name(artifact: dict, name: str) -> dict:
    commands = deepcopy(artifact["commands"])
    artifact["commands"] = commands
    for command in commands:
        if command["name"] == name:
            return command
    raise AssertionError(f"missing command {name}")
