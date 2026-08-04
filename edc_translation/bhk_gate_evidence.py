"""PHASE-46 BHK 3.7.1 strict-gate evidence helpers.

These helpers inspect checked-in source and local validation gate files only.
They do not call GitHub, execute validators, or claim hosted CI success.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping


EXPECTED_BHK_VERSION = "3.7.1"
LOCAL_VALIDATION_GATE_PATH = "scripts/local_validation_gate.py"

REQUIRED_SOURCE_FILES = {
    "version_file": "docs/conventions/brutal-honesty-kit/VERSION",
    "version_markdown": "docs/conventions/brutal-honesty-kit/VERSION.md",
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "bhk_install_validator": "scripts/validate_bhk_installation.py",
    "schema_drift_validator": "scripts/validate_v33_schema_drift.py",
    "phase_foundation_validator": "scripts/validate_phase_foundation.py",
    "pr_body_validator": "scripts/validate_pr_brutal_honesty.py",
    "phase_criteria": "phase-criteria.yaml",
    "phase_corpus": "phase-corpus.yaml",
    "local_staging_test": "tests/test_bhs_rubric.py",
    "phase10_harness": "scripts/validate_phase10_harness.py",
    "local_validation_gate": LOCAL_VALIDATION_GATE_PATH,
}

VERSION_TOKENS = {
    "version_file_is_371": EXPECTED_BHK_VERSION,
    "version_markdown_is_371": EXPECTED_BHK_VERSION,
    "bhs_constant_is_371": f'BRUTAL_HONESTY_KIT_VERSION = "{EXPECTED_BHK_VERSION}"',
    "rubric_version_is_371": "BHS_RUBRIC_VERSION = BRUTAL_HONESTY_KIT_VERSION",
    "manifest_version_is_371": "BHS_MANIFEST_VERSION = BRUTAL_HONESTY_KIT_VERSION",
}

LOCAL_GATE_TOKENS = {
    "bhk_install_validator_declares_371": f'EXPECTED_VERSION = "{EXPECTED_BHK_VERSION}"',
    "bhk_install_validator_checks_local_staging": "validate_strict_local_staging_rejection",
    "schema_drift_validator_has_cli": "validate_v33_schema_drift",
    "schema_drift_validator_checks_phase_schema": "phase-criteria.schema.json",
    "phase_foundation_validator_checks_phase_criteria": '"phase-criteria.yaml"',
    "phase_foundation_validator_checks_phase_corpus": '"phase-corpus.yaml"',
    "phase_foundation_validator_checks_aggregate": '"out/bhs-aggregate-breakdown.json"',
    "phase10_harness_requires_bhk_install": '"scripts/validate_bhk_installation.py"',
    "phase10_harness_requires_phase_foundation": '"scripts/validate_phase_foundation.py"',
    "phase10_harness_requires_schema_drift": '"scripts/validate_v33_schema_drift.py"',
    "local_staging_rejection_test_present": (
        "test_production_evidence_rejects_local_staging_candidate_artifact"
    ),
    "local_staging_rejection_test_uses_forbidden_env": "local-staging-candidate",
    "local_staging_rejection_test_requires_strict_envs": "production or approved_staging",
}

LOCAL_RUNNER_TOKENS = {
    "pytest_full_suite_runs": '"pytest", [sys.executable, "-m", "pytest", "-q"]',
    "ruff_runs": '"ruff", [sys.executable, "-m", "ruff", "check", "."]',
    "compileall_runs": '"compileall"',
    "bhk_install_validator_runs": "scripts/validate_bhk_installation.py",
    "schema_drift_validator_runs": "scripts/validate_v33_schema_drift.py",
    "schema_drift_writes_json_report": "tmp/v33-report-local-gate.json",
    "phase_foundation_validator_runs": "scripts/validate_phase_foundation.py",
    "local_staging_rejection_test_runs": (
        "tests/test_bhs_rubric.py::"
        "test_production_evidence_rejects_local_staging_candidate_artifact"
    ),
    "helm_lint_runs": (
        '["helm", "lint", "helm/edc-translation", '
        "*offline_snapshot_validation]"
    ),
    "helm_offline_snapshot_validation_is_explicit": (
        '"cnpg.backups.volumeSnapshot.offlineRenderValidation=true"'
    ),
    "full_smoke_runs": '["bash", "scripts/smoke.sh"]',
    "bhs_ledger_validator_runs": "scripts/validate_bhs_ledger.py",
    "bhs_aggregate_validator_runs": "scripts/validate_aggregate_breakdown.py",
    "evidence_secret_scan_runs": "scripts/scan_evidence_secrets.py",
    "strict_bhs_run_allows_nonclaimable_exit": "allowed_returncodes={0, 1}",
    "strict_bhs_run_checks_371": 'kit.get("version") != "3.7.1"',
}

FORBIDDEN_LOCAL_GATE_TOKENS = {
    "continue_on_error_true": "continue-on-error: true",
    "always_condition": "if: always()",
    "shell_warning_shim": "|| true",
}

BHS_100_BLOCKERS = (
    "PHASE-46 local gate wiring does not itself provide production/live "
    "runtime evidence.",
    "PHASE-46 local gate wiring does not itself provide independent manual "
    "review or a final reviewed score artifact.",
)


def bhk_gate_evidence_contract() -> dict[str, Any]:
    """Return the local PHASE-46 source-inspection evidence contract."""

    return {
        "phase": "PHASE-46",
        "scope": "local_bhk_371_strict_gate_source_contract",
        "production_or_live_evidence_claimed": False,
        "hosted_ci_success_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["gh", "git", "python", "pytest"],
        "expected_bhk_version": EXPECTED_BHK_VERSION,
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "local_gate_surfaces": list(LOCAL_GATE_TOKENS),
        "local_runner_surfaces": list(LOCAL_RUNNER_TOKENS),
        "hosted_ci_required": False,
        "offline_helm_render_is_runtime_proof": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_bhk_gate_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect PHASE-46 BHK strict-gate sources without executing them."""

    root_path = Path(root)
    paths = {
        key: root_path / relative_path
        for key, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {key: _read_text(path) for key, path in paths.items()}
    file_existence = {key: path.is_file() for key, path in paths.items()}

    version_declarations = _inspect_version_declarations(texts)
    local_gates = _inspect_local_gates(texts)
    local_runner_gates = _inspect_local_runner_gates(texts["local_validation_gate"])
    local_gate_guardrails = _inspect_local_gate_guardrails(
        texts["local_validation_gate"]
    )
    source_blockers = _source_blockers(
        file_existence=file_existence,
        version_declarations=version_declarations,
        local_gates=local_gates,
        local_runner_gates=local_runner_gates,
        local_gate_guardrails=local_gate_guardrails,
    )

    return {
        "phase": "PHASE-46",
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "hosted_ci_success_claimed": False,
        "offline_helm_render_is_runtime_proof": False,
        "shells_out": False,
        "paths": {key: str(path) for key, path in paths.items()},
        "file_existence": file_existence,
        "version_declarations": version_declarations,
        "local_gates": local_gates,
        "local_runner_gates": local_runner_gates,
        "local_gate_guardrails": local_gate_guardrails,
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase46_bhk_gate_evidence_summary(*, root: str | Path = ".") -> dict[str, Any]:
    """Combine the PHASE-46 contract and source inspection."""

    inspection = inspect_bhk_gate_sources(root=root)
    return {
        "phase": "PHASE-46",
        "status": (
            "local_gate_source_ready"
            if not inspection["source_blockers"]
            else "blocked"
        ),
        "production_or_live_evidence_claimed": False,
        "hosted_ci_success_claimed": False,
        "contract": bhk_gate_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase46_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-46 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_version_declarations(texts: Mapping[str, str]) -> dict[str, bool]:
    version_file = texts["version_file"].strip()
    version_markdown = texts["version_markdown"]
    bhs_evidence = texts["bhs_evidence"]
    return {
        "version_file_is_371": version_file == EXPECTED_BHK_VERSION,
        "version_markdown_is_371": EXPECTED_BHK_VERSION in version_markdown,
        "bhs_constant_is_371": VERSION_TOKENS["bhs_constant_is_371"] in bhs_evidence,
        "rubric_version_is_371": VERSION_TOKENS["rubric_version_is_371"]
        in bhs_evidence,
        "manifest_version_is_371": VERSION_TOKENS["manifest_version_is_371"]
        in bhs_evidence,
    }


def _inspect_local_gates(texts: Mapping[str, str]) -> dict[str, bool]:
    combined_sources = {
        "bhk_install_validator_declares_371": texts["bhk_install_validator"],
        "bhk_install_validator_checks_local_staging": texts["bhk_install_validator"],
        "schema_drift_validator_has_cli": texts["schema_drift_validator"],
        "schema_drift_validator_checks_phase_schema": texts["schema_drift_validator"],
        "phase_foundation_validator_checks_phase_criteria": texts[
            "phase_foundation_validator"
        ],
        "phase_foundation_validator_checks_phase_corpus": texts[
            "phase_foundation_validator"
        ],
        "phase_foundation_validator_checks_aggregate": texts[
            "phase_foundation_validator"
        ],
        "phase10_harness_requires_bhk_install": texts["phase10_harness"],
        "phase10_harness_requires_phase_foundation": texts["phase10_harness"],
        "phase10_harness_requires_schema_drift": texts["phase10_harness"],
        "local_staging_rejection_test_present": texts["local_staging_test"],
        "local_staging_rejection_test_uses_forbidden_env": texts[
            "local_staging_test"
        ],
        "local_staging_rejection_test_requires_strict_envs": texts[
            "local_staging_test"
        ],
    }
    return {
        key: token in combined_sources[key]
        for key, token in LOCAL_GATE_TOKENS.items()
    }


def _inspect_local_runner_gates(local_gate_text: str) -> dict[str, bool]:
    return {
        key: token in local_gate_text
        for key, token in LOCAL_RUNNER_TOKENS.items()
    }


def _inspect_local_gate_guardrails(local_gate_text: str) -> dict[str, bool]:
    return {
        "forbidden_continue_on_error_absent": (
            FORBIDDEN_LOCAL_GATE_TOKENS["continue_on_error_true"]
            not in local_gate_text
        ),
        "forbidden_always_condition_absent": (
            FORBIDDEN_LOCAL_GATE_TOKENS["always_condition"] not in local_gate_text
        ),
        "shell_warning_shim_absent": (
            FORBIDDEN_LOCAL_GATE_TOKENS["shell_warning_shim"]
            not in local_gate_text
        ),
        "strict_bhs_nonclaimable_exit_is_explicit": (
            "allowed_returncodes={0, 1}" in local_gate_text
            and "claimable_100" in local_gate_text
        ),
    }


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    version_declarations: Mapping[str, bool],
    local_gates: Mapping[str, bool],
    local_runner_gates: Mapping[str, bool],
    local_gate_guardrails: Mapping[str, bool],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(_false_checks("version_declarations", version_declarations))
    blockers.extend(_false_checks("local_gates", local_gates))
    blockers.extend(_false_checks("local_runner_gates", local_runner_gates))
    blockers.extend(_false_checks("local_gate_guardrails", local_gate_guardrails))
    return blockers


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, passed in checks.items()
        if passed is not True
    ]


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
