"""Offline PHASE-47 PR/aggregate/sticky-caveat evidence helpers.

These helpers inspect checked-in files only. They do not call GitHub, mutate
the BHS ledger, rewrite the aggregate, open a PR, or claim independent review.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import yaml


SCHEMA_VERSION = "phase47.pr_phase_evidence.v1"
EXPECTED_PHASE_IDS = tuple(f"PHASE-{number:02d}" for number in range(1, 50))

REQUIRED_SOURCE_FILES = {
    "phase_criteria": "phase-criteria.yaml",
    "phase_corpus": "phase-corpus.yaml",
    "aggregate_breakdown": "out/bhs-aggregate-breakdown.json",
    "bhs_ledger": "out/bhs-ledger.jsonl",
    "sticky_caveats": "out/sticky-caveats.jsonl",
    "pr_validator": "scripts/validate_pr_brutal_honesty/_shared.py",
    "pr_body_template": (
        "docs/conventions/brutal-honesty-kit/templates/pr-body.md.template"
    ),
    "pr_body_merge_snippet": (
        "docs/conventions/brutal-honesty-kit/templates/pr-body-merge-snippet.md"
    ),
}

PR_VALIDATOR_EXPECTATION_TOKENS = {
    "requires_bhs_delta_field": '"BHS_DELTA"',
    "requires_aggregate_field": '"BHS_AGGREGATE_BREAKDOWN"',
    "requires_weakest_phase_field": '"WEAKEST_PHASE"',
    "requires_sticky_caveat_report_field": '"STICKY_CAVEAT_REPORT"',
    "opens_aggregate_breakdown": 'Path("out/bhs-aggregate-breakdown.json")',
    "checks_weakest_local_phase_id": "weakest_local_phase_id",
    "checks_bhs_delta_ledger_line": "BHS_DELTA: ledger line",
    "checks_sticky_report_active_count": "STICKY_CAVEAT_REPORT claims active=",
    "supports_phase_criteria_cli": "--phase-criteria",
    "supports_phase_corpus_cli": "--phase-corpus",
    "supports_corpus_selection": "CORPUS_SELECTION",
    "rejects_single_pr_multi_phase_claim": "more than one phase_id",
}

PR_TEMPLATE_TOKENS = {
    "template_has_bhs_delta": "BHS_DELTA:",
    "template_has_aggregate_breakdown": "BHS_AGGREGATE_BREAKDOWN:",
    "template_has_sticky_caveat_report": "STICKY_CAVEAT_REPORT:",
    "template_has_corpus_selection_block": "CORPUS_SELECTION:",
    "template_has_corpus_selection_end": "CORPUS_SELECTION_END",
    "template_has_requirement_refs_block": "REQUIREMENT_REFS:",
    "template_has_requirement_refs_end": "REQUIREMENT_REFS_END",
}

REQUIRED_ARTIFACT_COVERAGE_SECTIONS = (
    "phase_criteria",
    "phase_corpus",
    "aggregate_breakdown",
    "ledger",
    "sticky_caveats",
)

REQUIRED_PR_BODY_EXPECTATIONS = (
    "bhs_delta",
    "bhs_aggregate_breakdown",
    "weakest_phase",
    "sticky_caveat_report",
    "corpus_selection_mode",
    "phase_criteria_path",
    "phase_corpus_path",
)

BHS_100_BLOCKERS = (
    "No current PR body artifact is validated against the generated PHASE-01 through PHASE-49 references.",
    "Ledger phase coverage can still be indirect through evidence_ref documents instead of one explicit current-row phase map.",
    "Sticky caveat coverage is a global report, not a per-phase caveat lifecycle ledger.",
    "No independent Tier-B/manual review artifact ties PHASE-47 evidence to the current HEAD.",
    "Local source inspection cannot raise official or production/live BHS to 100.",
)


def expected_phase_ids() -> list[str]:
    """Return the canonical EDC PHASE-01 through PHASE-49 identifiers."""

    return list(EXPECTED_PHASE_IDS)


def pr_phase_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-47 local evidence contract."""

    return {
        "phase": "PHASE-47",
        "scope": "local_pr_phase_coverage_contract",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "independent_review_claimed": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "expected_phase_ids": expected_phase_ids(),
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "validator_expectation_tokens": list(PR_VALIDATOR_EXPECTATION_TOKENS),
        "template_tokens": list(PR_TEMPLATE_TOKENS),
        "typed_artifact_sections": list(REQUIRED_ARTIFACT_COVERAGE_SECTIONS),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def inspect_pr_phase_evidence_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect local PHASE-47 phase-aware PR evidence surfaces."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    criteria = _inspect_phase_criteria(paths["phase_criteria"])
    corpus = _inspect_phase_corpus(paths["phase_corpus"])
    aggregate = _inspect_aggregate(paths["aggregate_breakdown"])
    ledger = _inspect_ledger(paths["bhs_ledger"], root_path=root_path)
    sticky = _inspect_sticky_caveats(paths["sticky_caveats"])
    validator = _inspect_pr_validator(texts)

    expected_refs = _expected_pr_body_refs(
        aggregate=aggregate,
        ledger=ledger,
        sticky=sticky,
    )
    source_blockers = _source_blockers(
        file_existence=file_existence,
        criteria=criteria,
        corpus=corpus,
        aggregate=aggregate,
        ledger=ledger,
        sticky=sticky,
        validator=validator,
    )

    return {
        "phase": "PHASE-47",
        "scope": "local_source_inspection",
        "schema_version": SCHEMA_VERSION,
        "production_or_live_evidence_claimed": False,
        "independent_review_claimed": False,
        "shells_out": False,
        "mutates_repo_state": False,
        "expected_phase_ids": expected_phase_ids(),
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        "phase_criteria": criteria,
        "phase_corpus": corpus,
        "aggregate_breakdown": aggregate,
        "ledger": ledger,
        "sticky_caveats": sticky,
        "pr_validator_expectations": validator,
        "expected_pr_body_refs": expected_refs,
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": _remaining_blockers(
            ledger=ledger,
            sticky=sticky,
            source_blockers=source_blockers,
        ),
        "claimable_bhs_100": False,
    }


def validate_pr_phase_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the local shape of an external PHASE-47 coverage artifact.

    This checks phase-aware coverage declarations and PR-body reference shape
    only. It does not verify GitHub PR state, reviewer independence, or any
    production/live evidence.
    """

    missing: list[str] = []
    rejected: list[str] = []

    for field in (
        "artifact_type",
        "schema_version",
        "repository_revision",
        "captured_at",
        "phase_ids",
        "coverage",
        "pr_body_expectations",
        "manual_reviewed",
    ):
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "phase47_pr_phase_evidence":
        rejected.append("artifact_type must be phase47_pr_phase_evidence")
    if artifact.get("schema_version") != SCHEMA_VERSION:
        rejected.append(f"schema_version must be {SCHEMA_VERSION}")
    if not _parse_timestamp(str(artifact.get("captured_at", ""))):
        rejected.append("captured_at must be an ISO-8601 timestamp")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")
    if _truthy(artifact.get("bhs_100_claimed")) or _truthy(
        artifact.get("claimable_bhs_100")
    ):
        rejected.append("BHS 100 cannot be claimed by this local helper")

    phase_ids = _string_list(artifact.get("phase_ids"))
    if phase_ids != expected_phase_ids():
        rejected.append("phase_ids must be exactly PHASE-01 through PHASE-49")

    coverage = artifact.get("coverage")
    if not isinstance(coverage, Mapping):
        rejected.append("coverage must be an object")
        coverage = {}
    for section in REQUIRED_ARTIFACT_COVERAGE_SECTIONS:
        section_payload = coverage.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(f"coverage.{section}")
            continue
        _validate_coverage_section(section, section_payload, missing, rejected)

    pr_body = artifact.get("pr_body_expectations")
    if not isinstance(pr_body, Mapping):
        rejected.append("pr_body_expectations must be an object")
        pr_body = {}
    for field in REQUIRED_PR_BODY_EXPECTATIONS:
        if _is_blank(pr_body.get(field)):
            missing.append(f"pr_body_expectations.{field}")
    _validate_pr_body_expectations(pr_body, rejected)

    shape_valid = not missing and not rejected
    return {
        "phase": "PHASE-47",
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "helper_claims_independent_review": False,
        "shape_valid": shape_valid,
        "phase_aware_coverage_shape_valid": shape_valid,
        "missing": missing,
        "rejected": rejected,
        "validated_sections": [
            section
            for section in REQUIRED_ARTIFACT_COVERAGE_SECTIONS
            if isinstance(coverage.get(section), Mapping)
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase47_pr_phase_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-47 contract and local source inspection."""

    contract = pr_phase_evidence_contract()
    inspection = inspect_pr_phase_evidence_sources(root=root)
    return {
        "phase": "PHASE-47",
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "independent_review_claimed": False,
        "contract": contract,
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase47_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local PHASE-47 source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_phase_criteria(path: Path) -> dict[str, Any]:
    data = _load_yaml(path)
    rows = data.get("rows", []) if isinstance(data, Mapping) else []
    phase_ids: list[str] = []
    requirement_ids: list[str] = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        phase_id = row.get("phase_id")
        requirement_id = row.get("requirement_id")
        if isinstance(phase_id, str):
            phase_ids.append(phase_id)
        if isinstance(requirement_id, str):
            requirement_ids.append(requirement_id)
    return {
        "phase_ids": _sorted_phase_ids(phase_ids),
        "requirement_ids": sorted(set(requirement_ids)),
        "coverage": _coverage_result(phase_ids),
        "requirement_coverage": _requirement_coverage(requirement_ids),
    }


def _inspect_phase_corpus(path: Path) -> dict[str, Any]:
    data = _load_yaml(path)
    phases = data.get("phases", []) if isinstance(data, Mapping) else []
    phase_ids: list[str] = []
    requirement_ids: list[str] = []
    for row in phases:
        if not isinstance(row, Mapping):
            continue
        phase_id = row.get("phase_id")
        if isinstance(phase_id, str):
            phase_ids.append(phase_id)
        for requirement_id in row.get("requirement_ids", []) or []:
            if isinstance(requirement_id, str):
                requirement_ids.append(requirement_id)
    return {
        "phase_ids": _sorted_phase_ids(phase_ids),
        "requirement_ids": sorted(set(requirement_ids)),
        "coverage": _coverage_result(phase_ids),
        "requirement_coverage": _requirement_coverage(requirement_ids),
    }


def _inspect_aggregate(path: Path) -> dict[str, Any]:
    data = _load_json(path)
    phases = data.get("phases", []) if isinstance(data, Mapping) else []
    rows = [row for row in phases if isinstance(row, Mapping)]
    phase_ids = [
        row["phase_id"]
        for row in rows
        if isinstance(row.get("phase_id"), str)
    ]
    in_scope_rows = [row for row in rows if row.get("in_scope") is True]
    local_scores = [
        score
        for row in in_scope_rows
        if isinstance(score := row.get("local_score"), int)
    ]
    weakest_score = min(local_scores) if local_scores else None
    return {
        "phase_ids": _sorted_phase_ids(phase_ids),
        "coverage": _coverage_result(phase_ids),
        "weakest_local_phase_id": data.get("weakest_local_phase_id"),
        "weakest_production_phase_id": data.get("weakest_production_phase_id"),
        "aggregate_local": data.get("aggregate_local"),
        "aggregate_production": data.get("aggregate_production"),
        "cap_reason": data.get("cap_reason"),
        "weakest_in_scope_local_score": weakest_score,
        "all_in_scope": len(in_scope_rows) == len(EXPECTED_PHASE_IDS),
        "categories": data.get("categories", []),
    }


def _inspect_ledger(path: Path, *, root_path: Path) -> dict[str, Any]:
    records = _load_jsonl(path)
    explicit_phase_ids: set[str] = set()
    referenced_phase_ids: set[str] = set()
    pr_refs: set[str] = set()
    evidence_refs: list[str] = []

    for record in records:
        explicit_phase_ids.update(_phase_ids_from_value(record))
        pr_ref = record.get("pr_ref")
        if isinstance(pr_ref, str) and pr_ref:
            pr_refs.add(pr_ref)
        evidence_ref = record.get("evidence_ref")
        if isinstance(evidence_ref, str) and evidence_ref:
            evidence_refs.append(evidence_ref)
            ref_path = root_path / evidence_ref
            if ref_path.is_file():
                referenced_phase_ids.update(_phase_ids_from_text(_read_text(ref_path)))

    combined_phase_ids = explicit_phase_ids | referenced_phase_ids
    return {
        "record_count": len(records),
        "latest_line": len(records) if records else None,
        "pr_refs": sorted(pr_refs),
        "evidence_refs": sorted(set(evidence_refs)),
        "explicit_phase_ids": _sorted_phase_ids(explicit_phase_ids),
        "referenced_phase_ids": _sorted_phase_ids(referenced_phase_ids),
        "combined_phase_ids": _sorted_phase_ids(combined_phase_ids),
        "explicit_coverage": _coverage_result(explicit_phase_ids),
        "referenced_coverage": _coverage_result(referenced_phase_ids),
        "combined_coverage": _coverage_result(combined_phase_ids),
    }


def _inspect_sticky_caveats(path: Path) -> dict[str, Any]:
    records = _load_jsonl(path)
    states: dict[str, dict[str, Any]] = {}
    explicit_phase_ids: set[str] = set()

    for record in records:
        explicit_phase_ids.update(_phase_ids_from_value(record))
        fingerprint = str(record.get("fingerprint", ""))
        state = states.setdefault(
            fingerprint,
            {
                "state": None,
                "owner": None,
                "attempt_ref": None,
                "review_ref": None,
                "impossibility_ref": None,
            },
        )
        state["state"] = record.get("state_after")
        for field in ("owner", "attempt_ref", "review_ref", "impossibility_ref"):
            if record.get(field):
                state[field] = record[field]

    active = {
        fingerprint: state
        for fingerprint, state in states.items()
        if state["state"]
        not in (None, "closed_evidence", "closed_impossibility", "closed_scope_waiver")
    }
    global_empty_report = not records
    covered_phase_ids = (
        set(EXPECTED_PHASE_IDS) if global_empty_report else explicit_phase_ids
    )
    return {
        "transition_count": len(records),
        "active_count": len(active),
        "report_ref": (
            f"out/sticky-caveats.jsonl:transitions={len(records)}:"
            f"active={len(active)}"
        ),
        "global_empty_report": global_empty_report,
        "phase_scope": (
            "global_empty_report" if global_empty_report else "phase_tagged_records"
        ),
        "explicit_phase_ids": _sorted_phase_ids(explicit_phase_ids),
        "covered_phase_ids": _sorted_phase_ids(covered_phase_ids),
        "coverage": _coverage_result(covered_phase_ids),
        "active_states": active,
    }


def _inspect_pr_validator(texts: Mapping[str, str]) -> dict[str, Any]:
    shared_text = texts["pr_validator"]
    template_text = texts["pr_body_template"]
    snippet_text = texts["pr_body_merge_snippet"]
    shared_checks = _token_results(shared_text, PR_VALIDATOR_EXPECTATION_TOKENS)
    template_checks = _token_results(template_text, PR_TEMPLATE_TOKENS)
    snippet_checks = _token_results(snippet_text, PR_TEMPLATE_TOKENS)
    return {
        "shared_py": shared_checks,
        "pr_body_template": template_checks,
        "pr_body_merge_snippet": snippet_checks,
        "all_expected_tokens_present": (
            all(shared_checks.values())
            and all(template_checks.values())
            and all(snippet_checks.values())
        ),
    }


def _expected_pr_body_refs(
    *,
    aggregate: Mapping[str, Any],
    ledger: Mapping[str, Any],
    sticky: Mapping[str, Any],
) -> dict[str, Any]:
    weakest_phase = str(aggregate.get("weakest_local_phase_id") or "")
    cap = _int_or_default(aggregate.get("aggregate_local"), 0)
    latest_line = ledger.get("latest_line")
    phase_range = f"{EXPECTED_PHASE_IDS[0]} through {EXPECTED_PHASE_IDS[-1]}"
    return {
        "bhs_delta": (
            f"bhs-ledger.jsonl:{latest_line}" if isinstance(latest_line, int) else ""
        ),
        "bhs_aggregate_breakdown": (
            f"bhs-aggregate-breakdown.json:weakest={weakest_phase}:cap={cap}"
            if weakest_phase
            else ""
        ),
        "weakest_phase": f"weakest phase: {weakest_phase}" if weakest_phase else "",
        "sticky_caveat_report": sticky.get("report_ref", ""),
        "corpus_selection_mode": "full-program",
        "corpus_selection_phase_ids": expected_phase_ids(),
        "corpus_selection_pr_window": "all",
        "corpus_selection_rationale": (
            f"PHASE-47 evidence checks the full remediation roadmap from "
            f"{phase_range} across criteria, corpus, aggregate, ledger, "
            f"sticky caveats, and PR validator inputs."
        ),
        "phase_criteria_path": "phase-criteria.yaml",
        "phase_corpus_path": "phase-corpus.yaml",
    }


def _validate_coverage_section(
    section_name: str,
    section: Mapping[str, Any],
    missing: list[str],
    rejected: list[str],
) -> None:
    phase_ids = _string_list(section.get("phase_ids"))
    if phase_ids != expected_phase_ids():
        rejected.append(
            f"coverage.{section_name}.phase_ids must be exactly PHASE-01 through PHASE-49"
        )
    if section.get("covers_expected_range") is not True:
        rejected.append(f"coverage.{section_name}.covers_expected_range must be true")
    if section_name == "aggregate_breakdown":
        weakest = section.get("weakest_local_phase_id")
        if not isinstance(weakest, str) or weakest not in EXPECTED_PHASE_IDS:
            rejected.append(
                "coverage.aggregate_breakdown.weakest_local_phase_id must be a known phase"
            )
    if section_name == "ledger":
        latest_line = _int_or_none(section.get("latest_line"))
        if latest_line is None or latest_line < 1:
            rejected.append("coverage.ledger.latest_line must be a positive integer")
    if section_name == "sticky_caveats":
        if _is_blank(section.get("report")):
            missing.append("coverage.sticky_caveats.report")
        report = str(section.get("report", "")).strip()
        if not _valid_sticky_report(report):
            rejected.append(
                "coverage.sticky_caveats.report must match out/sticky-caveats.jsonl:transitions=<N>:active=<N>"
            )


def _validate_pr_body_expectations(
    pr_body: Mapping[str, Any],
    rejected: list[str],
) -> None:
    bhs_delta = str(pr_body.get("bhs_delta", "")).strip()
    if not re.match(r"^bhs-ledger\.jsonl:\d+$", bhs_delta):
        rejected.append("pr_body_expectations.bhs_delta must be bhs-ledger.jsonl:<N>")
    aggregate = str(pr_body.get("bhs_aggregate_breakdown", "")).strip()
    if not re.match(
        r"^bhs-aggregate-breakdown\.json:weakest=PHASE-\d{2}:cap=\d+$",
        aggregate,
    ):
        rejected.append(
            "pr_body_expectations.bhs_aggregate_breakdown must use weakest=<phase>:cap=<N>"
        )
    weakest = str(pr_body.get("weakest_phase", "")).casefold()
    if "weakest phase: phase-" not in weakest:
        rejected.append("pr_body_expectations.weakest_phase must name weakest phase")
    sticky = str(pr_body.get("sticky_caveat_report", "")).strip()
    if not _valid_sticky_report(sticky):
        rejected.append(
            "pr_body_expectations.sticky_caveat_report must match validator format"
        )
    mode = str(pr_body.get("corpus_selection_mode", "")).strip()
    if mode not in {"full-program", "phase-range"}:
        rejected.append(
            "pr_body_expectations.corpus_selection_mode must not be single-pr-claim for full roadmap coverage"
        )
    if pr_body.get("phase_criteria_path") != "phase-criteria.yaml":
        rejected.append("pr_body_expectations.phase_criteria_path must be phase-criteria.yaml")
    if pr_body.get("phase_corpus_path") != "phase-corpus.yaml":
        rejected.append("pr_body_expectations.phase_corpus_path must be phase-corpus.yaml")


def _source_blockers(
    *,
    file_existence: Mapping[str, bool],
    criteria: Mapping[str, Any],
    corpus: Mapping[str, Any],
    aggregate: Mapping[str, Any],
    ledger: Mapping[str, Any],
    sticky: Mapping[str, Any],
    validator: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    for name, payload in (
        ("phase_criteria", criteria),
        ("phase_corpus", corpus),
        ("aggregate_breakdown", aggregate),
    ):
        blockers.extend(_coverage_blockers(name, payload["coverage"]))
    blockers.extend(_coverage_blockers("ledger.combined", ledger["combined_coverage"]))
    blockers.extend(_coverage_blockers("sticky_caveats", sticky["coverage"]))
    if not validator["all_expected_tokens_present"]:
        for section_name, section in validator.items():
            if isinstance(section, Mapping):
                blockers.extend(
                    f"pr_validator_expectations.{section_name}.{name} missing"
                    for name, present in section.items()
                    if present is not True
                )
    return blockers


def _remaining_blockers(
    *,
    ledger: Mapping[str, Any],
    sticky: Mapping[str, Any],
    source_blockers: list[str],
) -> list[str]:
    blockers = list(BHS_100_BLOCKERS)
    if source_blockers:
        blockers.append(
            "One or more local PHASE-47 source coverage checks still fail."
        )
    if not ledger["explicit_coverage"]["covers_expected_range"]:
        blockers.append(
            "Ledger rows do not explicitly spell out every phase without following evidence_ref documents."
        )
    if sticky.get("global_empty_report") is True:
        blockers.append(
            "Sticky caveat file is empty, so phase coverage is global-zero rather than phase-tagged."
        )
    return blockers


def _coverage_blockers(prefix: str, coverage: Mapping[str, Any]) -> list[str]:
    return [
        f"{prefix} missing phase coverage: {', '.join(coverage['missing_phase_ids'])}"
    ] if coverage.get("missing_phase_ids") else []


def _coverage_result(phase_ids: Any) -> dict[str, Any]:
    present = set(_string_list(phase_ids))
    expected = set(EXPECTED_PHASE_IDS)
    missing = sorted(expected - present)
    extras = sorted(present - expected)
    return {
        "covers_expected_range": not missing and not extras,
        "phase_count": len(present & expected),
        "missing_phase_ids": missing,
        "unexpected_phase_ids": extras,
    }


def _requirement_coverage(requirement_ids: list[str]) -> dict[str, Any]:
    expected = {f"R-PHASE-{number:02d}-1" for number in range(1, 50)}
    present = set(requirement_ids)
    return {
        "covers_expected_requirements": expected.issubset(present),
        "requirement_count": len(present & expected),
        "missing_requirement_ids": sorted(expected - present),
    }


def _phase_ids_from_value(value: Any) -> set[str]:
    if isinstance(value, str):
        return _phase_ids_from_text(value)
    if isinstance(value, Mapping):
        ids: set[str] = set()
        for key, nested_value in value.items():
            ids.update(_phase_ids_from_value(key))
            ids.update(_phase_ids_from_value(nested_value))
        return ids
    if isinstance(value, list | tuple | set):
        ids = set()
        for item in value:
            ids.update(_phase_ids_from_value(item))
        return ids
    return set()


def _phase_ids_from_text(text: str) -> set[str]:
    ids = set(re.findall(r"\bPHASE-\d{2}\b", text))
    for start, end in re.findall(
        r"\bPHASE-(\d{2})\s+(?:through|to)\s+PHASE-(\d{2})\b",
        text,
        flags=re.IGNORECASE,
    ):
        low = int(start)
        high = int(end)
        if low <= high:
            ids.update(f"PHASE-{number:02d}" for number in range(low, high + 1))
    return ids


def _sorted_phase_ids(values: Any) -> list[str]:
    def sort_key(value: str) -> tuple[int, str]:
        match = re.match(r"^PHASE-(\d{2})$", value)
        return (int(match.group(1)), value) if match else (999, value)

    return sorted(set(_string_list(values)), key=sort_key)


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _load_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    records: list[dict[str, Any]] = []
    for line in lines:
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(record, dict):
            records.append(record)
    return records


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


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _int_or_default(value: Any, default: int) -> int:
    parsed = _int_or_none(value)
    return default if parsed is None else parsed


def _valid_sticky_report(value: str) -> bool:
    return bool(
        re.match(
            r"^out/sticky-caveats\.jsonl:transitions=\d+:active=\d+$",
            value,
        )
    )


def _parse_timestamp(value: str) -> datetime | None:
    if not value.strip():
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None
