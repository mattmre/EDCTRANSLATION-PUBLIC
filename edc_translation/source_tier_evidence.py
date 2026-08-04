"""PHASE-48 source-tier backing evidence helpers.

These helpers inspect checked-in source-tier policy and checker contracts only.
They do not fetch research, validate URLs, approve sources, mutate ledgers, or
claim BHS 100.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import yaml

from scripts.check_research_sources import (
    production_allowed_source_tiers,
    production_evidence_tiers,
    research_source_tier_names,
)


SCHEMA_VERSION = "phase48.source_tier_evidence.v1"

REQUIRED_SOURCE_FILES = {
    "root_rule": "source-tier-backing-rule.yaml",
    "research_checker": "scripts/check_research_sources.py",
    "r75_constants": "scripts/_r75_constants.py",
    "source_tier_enum": (
        "docs/conventions/brutal-honesty-kit/v3.5/enums/"
        "research-source-tiers.txt"
    ),
    "evidence_tier_enum": (
        "docs/conventions/brutal-honesty-kit/v3.5/enums/evidence-tiers.txt"
    ),
}

CHECKER_CONTRACT_TOKENS = {
    "imports_shared_backstop": (
        "from scripts._r75_constants import _R75_PROD_TIER_BACKSTOP"
    ),
    "declares_production_evidence_tiers": "PRODUCTION_EVIDENCE_TIERS",
    "checks_backing_tiers_against_backstop": (
        "backing_tiers & _R75_PROD_TIER_BACKSTOP"
    ),
    "counts_unbacked_production_claims": "prod_tier_claims_unbacked_total",
    "counts_dangling_source_ids": "dangling_source_id_total",
    "drifts_on_unbacked_or_dangling": "return EXIT_DRIFT, summary",
    "exposes_source_tier_names": "def research_source_tier_names()",
    "exposes_production_evidence_tiers": "def production_evidence_tiers()",
    "exposes_allowed_source_tiers": "def production_allowed_source_tiers()",
}

R75_CONSTANT_TOKENS = {
    "canonical_backstop_name": "R75_PROD_TIER_BACKSTOP",
    "compat_backstop_alias": "_R75_PROD_TIER_BACKSTOP",
    "authoritative_spec_allowed": "authoritative-spec",
    "vendor_doc_allowed": "vendor-doc",
    "peer_reviewed_allowed": "peer-reviewed",
}

BHS_100_BLOCKERS = (
    "PHASE-48 local inspection cannot prove that every roadmap claim has a "
    "complete current research-sources block.",
    "The helper does not fetch or validate external URLs, publication status, "
    "or source authenticity.",
    "The helper does not provide operator approval, independent review, or "
    "manual acceptance tied to the current HEAD.",
    "Local source-tier policy closure cannot raise official or production/live "
    "BHS to 100.",
)


def source_tier_evidence_contract() -> dict[str, Any]:
    """Return the local PHASE-48 source-tier evidence contract."""

    return {
        "phase": "PHASE-48",
        "scope": "local_source_tier_policy_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "external_research_approval_claimed": False,
        "independent_review_claimed": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "production_evidence_tiers": production_evidence_tiers(),
        "production_allowed_source_tiers": production_allowed_source_tiers(),
        "checker_contract_tokens": list(CHECKER_CONTRACT_TOKENS),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_source_tier_evidence_sources(
    *, root: str | Path = "."
) -> dict[str, Any]:
    """Inspect PHASE-48 source-tier policy and checker surfaces.

    The result is fail-closed: missing files, unknown tiers, a permissive
    production rule, or checker contract drift all produce source blockers.
    """

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    rule = _inspect_root_rule(paths["root_rule"])
    checker = _inspect_checker_contract(texts)
    constants = _inspect_r75_constants(texts["r75_constants"])
    enum_parity = _inspect_enum_parity(texts)
    source_blockers = _source_blockers(
        file_existence=file_existence,
        rule=rule,
        checker=checker,
        constants=constants,
        enum_parity=enum_parity,
    )

    return {
        "phase": "PHASE-48",
        "scope": "local_source_inspection",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "external_research_approval_claimed": False,
        "independent_review_claimed": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        "root_rule": rule,
        "checker_contract": checker,
        "r75_constants": constants,
        "enum_parity": enum_parity,
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def phase48_source_tier_evidence_summary(
    *, root: str | Path = "."
) -> dict[str, Any]:
    """Combine the PHASE-48 contract and local source inspection."""

    inspection = inspect_source_tier_evidence_sources(root=root)
    return {
        "phase": "PHASE-48",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "external_research_approval_claimed": False,
        "independent_review_claimed": False,
        "contract": source_tier_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase48_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-48 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_root_rule(path: Path) -> dict[str, Any]:
    data = _load_yaml(path)
    rules = data.get("backing_rules", {}) if isinstance(data, Mapping) else {}
    if not isinstance(rules, Mapping):
        rules = {}

    known_source_tiers = set(research_source_tier_names())
    production_tiers = set(production_evidence_tiers())
    backstop = set(production_allowed_source_tiers())

    rule_entries: dict[str, list[str]] = {}
    unknown_source_tiers: dict[str, list[str]] = {}
    missing_production_tiers: list[str] = []
    permissive_production_tiers: dict[str, list[str]] = {}

    for evidence_tier, source_tiers in rules.items():
        if not isinstance(evidence_tier, str):
            continue
        tiers = _string_list(source_tiers)
        rule_entries[evidence_tier] = tiers
        unknown = sorted(set(tiers) - known_source_tiers)
        if unknown:
            unknown_source_tiers[evidence_tier] = unknown

    for tier in sorted(production_tiers):
        allowed = set(rule_entries.get(tier, []))
        if not allowed:
            missing_production_tiers.append(tier)
            continue
        extra = sorted(allowed - backstop)
        if extra:
            permissive_production_tiers[tier] = extra

    return {
        "present": path.is_file(),
        "schema_version": data.get("schema_version") if isinstance(data, Mapping) else None,
        "schema_version_is_1": (
            isinstance(data, Mapping) and str(data.get("schema_version")) == "1"
        ),
        "backing_rule_count": len(rule_entries),
        "production_evidence_tiers": sorted(production_tiers),
        "production_allowed_source_tiers": sorted(backstop),
        "production_tiers_declared": {
            tier: tier in rule_entries for tier in sorted(production_tiers)
        },
        "production_tiers_match_backstop": (
            not missing_production_tiers and not permissive_production_tiers
        ),
        "missing_production_tiers": missing_production_tiers,
        "permissive_production_tiers": permissive_production_tiers,
        "unknown_source_tiers": unknown_source_tiers,
        "local_tiers_declared": {
            tier: tier in rule_entries for tier in ("local-dev-smoke", "paste-summary")
        },
    }


def _inspect_checker_contract(texts: Mapping[str, str]) -> dict[str, Any]:
    checks = _token_results(texts["research_checker"], CHECKER_CONTRACT_TOKENS)
    return {
        "token_checks": checks,
        "all_expected_tokens_present": all(checks.values()),
        "runtime_production_evidence_tiers": sorted(production_evidence_tiers()),
        "runtime_production_allowed_source_tiers": production_allowed_source_tiers(),
        "runtime_research_source_tiers": research_source_tier_names(),
    }


def _inspect_r75_constants(text: str) -> dict[str, Any]:
    checks = _token_results(text, R75_CONSTANT_TOKENS)
    return {
        "token_checks": checks,
        "all_expected_tokens_present": all(checks.values()),
        "runtime_production_allowed_source_tiers": production_allowed_source_tiers(),
    }


def _inspect_enum_parity(texts: Mapping[str, str]) -> dict[str, Any]:
    source_tiers_from_file = _enum_tokens(texts["source_tier_enum"])
    evidence_tiers_from_file = _enum_tokens(texts["evidence_tier_enum"])
    return {
        "source_tiers_from_enum": source_tiers_from_file,
        "source_tiers_from_checker": research_source_tier_names(),
        "source_tiers_match_checker": (
            source_tiers_from_file == research_source_tier_names()
        ),
        "production_evidence_tiers_from_checker": sorted(production_evidence_tiers()),
        "production_evidence_tiers_in_enum": all(
            tier in evidence_tiers_from_file for tier in production_evidence_tiers()
        ),
    }


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    rule: Mapping[str, Any],
    checker: Mapping[str, Any],
    constants: Mapping[str, Any],
    enum_parity: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    if rule.get("schema_version_is_1") is not True:
        blockers.append("root_rule.schema_version must be '1'")
    if rule.get("production_tiers_match_backstop") is not True:
        blockers.append(
            "root_rule production tiers must exist and must not allow tiers outside the R75 backstop"
        )
    if rule.get("unknown_source_tiers"):
        blockers.append("root_rule references unknown source tiers")
    if checker.get("all_expected_tokens_present") is not True:
        blockers.extend(_false_checks("checker_contract", checker["token_checks"]))
    if constants.get("all_expected_tokens_present") is not True:
        blockers.extend(_false_checks("r75_constants", constants["token_checks"]))
    if enum_parity.get("source_tiers_match_checker") is not True:
        blockers.append("source-tier enum does not match check_research_sources.py")
    if enum_parity.get("production_evidence_tiers_in_enum") is not True:
        blockers.append("production evidence tiers are not all present in evidence-tiers enum")
    return blockers


def _false_checks(prefix: str, checks: Mapping[str, bool]) -> list[str]:
    return [
        f"{prefix}.{name} did not pass source inspection"
        for name, passed in checks.items()
        if passed is not True
    ]


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _enum_tokens(text: str) -> list[str]:
    tokens: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        tokens.append(line)
    return tokens


def _load_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _string_list(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, Mapping):
        return []
    if isinstance(value, list | tuple | set):
        return [item for item in value if isinstance(item, str)]
    return []
