"""PHASE-49 final BHS validation-command evidence helpers.

These helpers define and validate command-evidence shape for final Brutal
Honesty governance. They inspect checked-in sources and validate captured
command evidence as data; they do not execute commands, authenticate a PR, or
claim official/product/production BHS 100.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping


PHASE_ID = "PHASE-49"
ARTIFACT_TYPE = "phase49_final_validation_command_evidence"
SCHEMA_VERSION = "phase49.final_validation_command_evidence.v1"
REQUIRED_BHK_VERSION = "3.7.1"


@dataclass(frozen=True)
class CommandEvidenceRequirement:
    name: str
    command: str
    expected_exit_code: int
    purpose: str
    strict_expected_failure: bool = False


REQUIRED_COMMANDS: tuple[CommandEvidenceRequirement, ...] = (
    CommandEvidenceRequirement(
        name="full_pytest",
        command="python -m pytest tests/",
        expected_exit_code=0,
        purpose="full local test suite",
    ),
    CommandEvidenceRequirement(
        name="ruff",
        command="python -m ruff check .",
        expected_exit_code=0,
        purpose="repo-wide lint gate",
    ),
    CommandEvidenceRequirement(
        name="bhk_installation_validator",
        command="python scripts/validate_bhk_installation.py",
        expected_exit_code=0,
        purpose="BHK 3.7.1 local installation and strict local-staging rejection",
    ),
    CommandEvidenceRequirement(
        name="phase_foundation_validator",
        command="python scripts/validate_phase_foundation.py",
        expected_exit_code=0,
        purpose="PHASE-01 through PHASE-49 foundation artifacts",
    ),
    CommandEvidenceRequirement(
        name="schema_drift_validator",
        command="python scripts/validate_v33_schema_drift.py --json-report tmp/v33-report.json",
        expected_exit_code=0,
        purpose="BHK schema/prose/artifact drift check",
    ),
    CommandEvidenceRequirement(
        name="aggregate_breakdown_validator",
        command="python scripts/validate_aggregate_breakdown.py --file out/bhs-aggregate-breakdown.json",
        expected_exit_code=0,
        purpose="aggregate score, weakest phase, and category integrity",
    ),
    CommandEvidenceRequirement(
        name="bhs_ledger_validator",
        command="python scripts/validate_bhs_ledger.py --file out/bhs-ledger.jsonl",
        expected_exit_code=0,
        purpose="BHS ledger schema, enum, CRC, chain, and delta integrity",
    ),
    CommandEvidenceRequirement(
        name="research_sources_check",
        command="python scripts/check_research_sources.py --rule source-tier-backing-rule.yaml --body <current-pr-body.md> --report-out out/research-source-ledger.jsonl --quiet",
        expected_exit_code=0,
        purpose="source-tier backing and production-tier source checks",
    ),
    CommandEvidenceRequirement(
        name="pr_body_validator",
        command="python scripts/validate_pr_brutal_honesty.py --body <current-pr-body.md> --phase-criteria phase-criteria.yaml --phase-corpus phase-corpus.yaml",
        expected_exit_code=0,
        purpose="strict PR body governance validator",
    ),
    CommandEvidenceRequirement(
        name="strict_bhs_run_expected_fail",
        command="python -m edc_translation.cli bhs-run --out out/bhs-manifest.final.json",
        expected_exit_code=1,
        purpose="strict BHS rubric manifest while claimability remains false",
        strict_expected_failure=True,
    ),
)

REQUIRED_COMMAND_NAMES = frozenset(command.name for command in REQUIRED_COMMANDS)
COMMANDS_BY_NAME = {command.name: command for command in REQUIRED_COMMANDS}

REQUIRED_COMMAND_FIELDS = (
    "name",
    "command",
    "expected_exit_code",
    "actual_exit_code",
    "output_ref",
)

REQUIRED_SOURCE_FILES = {
    "cli": "edc_translation/cli.py",
    "bhs_evidence": "edc_translation/bhs_evidence.py",
    "bhk_installation_validator": "scripts/validate_bhk_installation.py",
    "phase_foundation_validator": "scripts/validate_phase_foundation.py",
    "schema_drift_validator": "scripts/validate_v33_schema_drift.py",
    "aggregate_breakdown_validator": "scripts/validate_aggregate_breakdown.py",
    "bhs_ledger_validator": "scripts/validate_bhs_ledger.py",
    "research_sources_check": "scripts/check_research_sources.py",
    "pr_body_validator": "scripts/validate_pr_brutal_honesty.py",
    "pr_body_validator_package": "scripts/validate_pr_brutal_honesty/_shared.py",
    "phase_criteria": "phase-criteria.yaml",
    "phase_corpus": "phase-corpus.yaml",
    "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
    "bhs_ledger": "out/bhs-ledger.jsonl",
    "source_tier_rule": "source-tier-backing-rule.yaml",
}

SOURCE_TOKENS = {
    "cli_bhs_run_returns_nonclaimable_exit_1": 'return 0 if result["claimable_100"] else 1',
    "cli_bhs_run_writes_manifest": "bhs_evidence_manifest(",
    "bhs_evidence_declares_371": f'BRUTAL_HONESTY_KIT_VERSION = "{REQUIRED_BHK_VERSION}"',
    "bhk_validator_declares_371": f'EXPECTED_VERSION = "{REQUIRED_BHK_VERSION}"',
    "phase_foundation_covers_49": 'range(1, 50)',
    "schema_drift_has_json_report": "write_json_report",
    "aggregate_validator_recomputes_weakest": "_recompute_weakest_local",
    "ledger_validator_checks_crc": "compute_crc32",
    "research_sources_checks_backing": "prod_tier_claims_unbacked_total",
    "pr_validator_supports_phase_criteria": "--phase-criteria",
    "pr_validator_supports_phase_corpus": "--phase-corpus",
}

BHS_100_BLOCKERS = (
    "Strict bhs-run is expected to remain non-claimable until product E2E, production/live, and manual review blockers are cleared.",
    "A local command-evidence artifact can record command exits, but cannot authenticate hosted CI, production/live evidence, or independent review.",
    "PHASE-49 must not claim official BHS 100 unless strict bhs-run returns claimable_100 true with no blockers and a valid manual review artifact.",
)


def final_validation_command_requirements() -> list[dict[str, Any]]:
    """Return the canonical PHASE-49 final validation command set."""

    return [asdict(command) for command in REQUIRED_COMMANDS]


def phase49_final_validation_contract() -> dict[str, Any]:
    """Return the local PHASE-49 command-evidence contract."""

    return {
        "phase": PHASE_ID,
        "scope": "local_final_validation_command_evidence_contract",
        "artifact_type": ARTIFACT_TYPE,
        "schema_version": SCHEMA_VERSION,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "production_or_live_evidence_claimed": False,
        "official_bhs_100_claimed": False,
        "shells_out": False,
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "required_command_fields": list(REQUIRED_COMMAND_FIELDS),
        "required_commands": final_validation_command_requirements(),
        "strict_bhs_run_semantics": {
            "while_claimable_100_false": "expected_exit_code=1 and actual_exit_code=1",
            "passing_exit_0_allowed_only_when": "claimable_100 true and blockers empty",
        },
        "remaining_blockers_for_bhs_100": phase49_bhs_100_blockers(),
    }


def inspect_final_validation_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in PHASE-49 validation sources without running them."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}
    source_checks = {
        "cli_bhs_run_returns_nonclaimable_exit_1": SOURCE_TOKENS[
            "cli_bhs_run_returns_nonclaimable_exit_1"
        ]
        in texts["cli"],
        "cli_bhs_run_writes_manifest": SOURCE_TOKENS["cli_bhs_run_writes_manifest"]
        in texts["cli"],
        "bhs_evidence_declares_371": SOURCE_TOKENS["bhs_evidence_declares_371"]
        in texts["bhs_evidence"],
        "bhk_validator_declares_371": SOURCE_TOKENS["bhk_validator_declares_371"]
        in texts["bhk_installation_validator"],
        "phase_foundation_covers_49": SOURCE_TOKENS["phase_foundation_covers_49"]
        in texts["phase_foundation_validator"],
        "schema_drift_has_json_report": SOURCE_TOKENS["schema_drift_has_json_report"]
        in texts["schema_drift_validator"],
        "aggregate_validator_recomputes_weakest": SOURCE_TOKENS[
            "aggregate_validator_recomputes_weakest"
        ]
        in texts["aggregate_breakdown_validator"],
        "ledger_validator_checks_crc": SOURCE_TOKENS["ledger_validator_checks_crc"]
        in texts["bhs_ledger_validator"],
        "research_sources_checks_backing": SOURCE_TOKENS[
            "research_sources_checks_backing"
        ]
        in texts["research_sources_check"],
        "pr_validator_supports_phase_criteria": SOURCE_TOKENS[
            "pr_validator_supports_phase_criteria"
        ]
        in texts["pr_body_validator_package"],
        "pr_validator_supports_phase_corpus": SOURCE_TOKENS[
            "pr_validator_supports_phase_corpus"
        ]
        in texts["pr_body_validator_package"],
    }
    command_source_refs = {
        command.name: _command_sources_exist(command.name, file_existence)
        for command in REQUIRED_COMMANDS
    }
    source_blockers = _source_blockers(
        file_existence=file_existence,
        source_checks=source_checks,
        command_source_refs=command_source_refs,
    )

    return {
        "phase": PHASE_ID,
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "official_bhs_100_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        "source_checks": source_checks,
        "command_source_refs": command_source_refs,
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": phase49_bhs_100_blockers(),
        "claimable_bhs_100": False,
    }


def validate_final_validation_command_artifact(
    artifact: Any,
) -> dict[str, Any]:
    """Validate PHASE-49 command-evidence artifact shape.

    The validator fails closed on missing commands, unexpected exit codes,
    missing output references, and any attempt to record strict bhs-run as a
    passing command while claimability remains false or blockers remain.
    """

    if not isinstance(artifact, Mapping):
        return _artifact_result(
            shape_valid=False,
            missing=[],
            rejected=["final validation artifact must be a JSON object"],
        )

    missing: list[str] = []
    rejected: list[str] = []
    for field in (
        "artifact_type",
        "schema_version",
        "phase_id",
        "brutal_honesty_kit",
        "repository_revision",
        "captured_at",
        "claimability",
        "commands",
    ):
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != ARTIFACT_TYPE:
        rejected.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if artifact.get("phase_id") != PHASE_ID:
        rejected.append(f"phase_id must be {PHASE_ID}")

    kit = _mapping(artifact.get("brutal_honesty_kit"))
    if _is_blank(kit.get("version")):
        missing.append("brutal_honesty_kit.version")
    elif kit.get("version") != REQUIRED_BHK_VERSION:
        rejected.append(f"brutal_honesty_kit.version must be {REQUIRED_BHK_VERSION}")

    claimability = _mapping(artifact.get("claimability"))
    claimable_100 = claimability.get("claimable_100")
    if claimable_100 is not False:
        rejected.append(
            "claimability.claimable_100 must be false for this non-claiming PHASE-49 helper"
        )
    blockers = claimability.get("blockers")
    if not isinstance(blockers, list):
        missing.append("claimability.blockers")
        blockers = []
    if _truthy(artifact.get("official_bhs_100_claimed")):
        rejected.append("official BHS 100 cannot be claimed by this helper")
    if _truthy(artifact.get("production_or_live_evidence_claimed")):
        rejected.append("production/live evidence cannot be claimed by this helper")

    _validate_commands(
        artifact.get("commands"),
        claimable_100=claimable_100 is True,
        blockers=_string_list(blockers),
        missing=missing,
        rejected=rejected,
    )
    _validate_bhs_run_result(
        _mapping(artifact.get("bhs_run_result")),
        claimable_100=claimable_100 is True,
        blockers=_string_list(blockers),
        rejected=rejected,
    )

    shape_valid = not missing and not rejected
    return _artifact_result(
        shape_valid=shape_valid,
        missing=missing,
        rejected=rejected,
    )


def phase49_final_validation_summary(
    *,
    root: str | Path = ".",
    artifact: Any = None,
) -> dict[str, Any]:
    """Return a local PHASE-49 summary that remains nonclaimable."""

    source_inspection = inspect_final_validation_sources(root=root)
    artifact_validation = validate_final_validation_command_artifact(artifact)
    status = "partial" if not source_inspection["source_blockers"] else "blocked"
    return {
        "phase": PHASE_ID,
        "status": status,
        "production_or_live_evidence_claimed": False,
        "official_bhs_100_claimed": False,
        "contract": phase49_final_validation_contract(),
        "source_inspection": source_inspection,
        "artifact_validation": artifact_validation,
        "strict_blockers": phase49_bhs_100_blockers(),
        "claimable_bhs_100": False,
    }


def phase49_bhs_100_blockers() -> list[str]:
    """Return blockers that keep this local helper from claiming BHS 100."""

    return list(BHS_100_BLOCKERS)


def _validate_commands(
    commands: Any,
    *,
    claimable_100: bool,
    blockers: list[str],
    missing: list[str],
    rejected: list[str],
) -> None:
    if not isinstance(commands, list) or not commands:
        rejected.append("commands must be a non-empty list")
        return

    seen: set[str] = set()
    for index, command_result in enumerate(commands):
        if not isinstance(command_result, Mapping):
            rejected.append(f"commands[{index}] must be a JSON object")
            continue
        for field in REQUIRED_COMMAND_FIELDS:
            if _is_blank(command_result.get(field)):
                missing.append(f"commands[{index}].{field}")

        name = str(command_result.get("name", "")).strip()
        if name:
            seen.add(name)
        requirement = COMMANDS_BY_NAME.get(name)
        if requirement is None:
            if name:
                rejected.append(f"commands[{index}].name is not a required command")
            continue

        command_text = str(command_result.get("command", "")).strip()
        if command_text != requirement.command:
            rejected.append(
                f"commands.{name}.command must be exactly {requirement.command}"
            )

        expected = _int_value(command_result.get("expected_exit_code"))
        actual = _int_value(command_result.get("actual_exit_code"))
        if expected is None:
            rejected.append(f"commands.{name}.expected_exit_code must be an integer")
        elif expected != requirement.expected_exit_code:
            rejected.append(
                f"commands.{name}.expected_exit_code must be {requirement.expected_exit_code}"
            )
        if actual is None:
            rejected.append(f"commands.{name}.actual_exit_code must be an integer")
        elif expected is not None and actual != expected:
            rejected.append(
                f"commands.{name}.actual_exit_code must equal expected_exit_code"
            )

        if requirement.strict_expected_failure and (
            not claimable_100 or blockers
        ):
            if expected != 1 or actual != 1:
                rejected.append(
                    "commands.strict_bhs_run_expected_fail must record exit 1 while claimable_100 is false or blockers remain"
                )

    for required_name in sorted(REQUIRED_COMMAND_NAMES - seen):
        missing.append(f"commands.{required_name}")


def _validate_bhs_run_result(
    bhs_run_result: Mapping[str, Any],
    *,
    claimable_100: bool,
    blockers: list[str],
    rejected: list[str],
) -> None:
    if not bhs_run_result:
        return
    result_claimable = bhs_run_result.get("claimable_100")
    if (not claimable_100 or blockers) and result_claimable is True:
        rejected.append(
            "bhs_run_result.claimable_100 cannot be true while PHASE-49 claimability is false or blockers remain"
        )


def _artifact_result(
    *,
    shape_valid: bool,
    missing: list[str],
    rejected: list[str],
) -> dict[str, Any]:
    return {
        "phase": PHASE_ID,
        "scope": "typed_final_validation_command_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_official_bhs_100": False,
        "shape_valid": shape_valid,
        "missing": missing,
        "rejected": rejected,
        "required_commands": final_validation_command_requirements(),
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": phase49_bhs_100_blockers(),
    }


def _command_sources_exist(
    command_name: str,
    file_existence: Mapping[str, bool],
) -> bool:
    command_to_sources = {
        "full_pytest": ("phase_criteria",),
        "ruff": ("cli",),
        "bhk_installation_validator": ("bhk_installation_validator",),
        "phase_foundation_validator": ("phase_foundation_validator",),
        "schema_drift_validator": ("schema_drift_validator",),
        "aggregate_breakdown_validator": ("aggregate_breakdown_validator",),
        "bhs_ledger_validator": ("bhs_ledger_validator",),
        "research_sources_check": ("research_sources_check", "source_tier_rule"),
        "pr_body_validator": (
            "pr_body_validator",
            "pr_body_validator_package",
            "phase_criteria",
            "phase_corpus",
        ),
        "strict_bhs_run_expected_fail": ("cli", "bhs_evidence"),
    }
    return all(
        file_existence.get(source) is True
        for source in command_to_sources.get(command_name, ())
    )


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    source_checks: Mapping[str, bool],
    command_source_refs: Mapping[str, bool],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if exists is not True
    ]
    blockers.extend(
        f"source_checks.{name} did not pass source inspection"
        for name, passed in source_checks.items()
        if passed is not True
    )
    blockers.extend(
        f"command_source_refs.{name} did not pass source inspection"
        for name, passed in command_source_refs.items()
        if passed is not True
    )
    return blockers




def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return []
    if isinstance(value, list | tuple | set):
        return [item for item in value if isinstance(item, str)]
    return []


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        return len(value) == 0
    if isinstance(value, list | tuple | set):
        return len(value) == 0
    return False


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().casefold() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
