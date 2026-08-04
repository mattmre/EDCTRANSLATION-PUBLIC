from __future__ import annotations

from pathlib import Path

from edc_translation.pr_phase_evidence import (
    BHS_100_BLOCKERS,
    SCHEMA_VERSION,
    describe_phase47_bhs_100_blockers,
    expected_phase_ids,
    inspect_pr_phase_evidence_sources,
    phase47_pr_phase_evidence_summary,
    pr_phase_evidence_contract,
    validate_pr_phase_evidence_artifact,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase47_contract_is_local_only_and_full_range():
    contract = pr_phase_evidence_contract()

    assert contract["phase"] == "PHASE-47"
    assert contract["scope"] == "local_pr_phase_coverage_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["independent_review_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["mutates_repo_state"] is False
    assert contract["expected_phase_ids"] == expected_phase_ids()
    assert len(contract["expected_phase_ids"]) == 49
    assert contract["expected_phase_ids"][0] == "PHASE-01"
    assert contract["expected_phase_ids"][-1] == "PHASE-49"
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase47_source_inspection_finds_criteria_corpus_and_aggregate_coverage():
    inspection = inspect_pr_phase_evidence_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["independent_review_claimed"] is False
    assert all(inspection["file_existence"].values())
    assert inspection["phase_criteria"]["coverage"]["covers_expected_range"] is True
    assert inspection["phase_corpus"]["coverage"]["covers_expected_range"] is True
    assert inspection["aggregate_breakdown"]["coverage"]["covers_expected_range"] is True
    assert inspection["aggregate_breakdown"]["weakest_local_phase_id"].startswith(
        "PHASE-"
    )
    assert inspection["phase_criteria"]["requirement_coverage"][
        "covers_expected_requirements"
    ] is True
    assert inspection["phase_corpus"]["requirement_coverage"][
        "covers_expected_requirements"
    ] is True


def test_phase47_source_inspection_links_ledger_and_sticky_caveat_report():
    inspection = inspect_pr_phase_evidence_sources(root=ROOT)
    ledger = inspection["ledger"]
    sticky = inspection["sticky_caveats"]
    expected_refs = inspection["expected_pr_body_refs"]

    assert ledger["record_count"] >= 1
    assert ledger["combined_coverage"]["covers_expected_range"] is True
    assert set(ledger["referenced_phase_ids"]) == set(expected_phase_ids())
    assert isinstance(ledger["explicit_coverage"]["missing_phase_ids"], list)
    assert sticky["report_ref"].startswith("out/sticky-caveats.jsonl:transitions=")
    assert sticky["coverage"]["covers_expected_range"] is True
    assert expected_refs["bhs_delta"] == f"bhs-ledger.jsonl:{ledger['latest_line']}"
    assert expected_refs["bhs_aggregate_breakdown"].startswith(
        "bhs-aggregate-breakdown.json:weakest="
    )
    assert expected_refs["sticky_caveat_report"] == sticky["report_ref"]
    assert expected_refs["corpus_selection_mode"] == "full-program"
    assert expected_refs["corpus_selection_phase_ids"] == expected_phase_ids()


def test_phase47_source_inspection_finds_pr_validator_expectations():
    inspection = inspect_pr_phase_evidence_sources(root=ROOT)
    validator = inspection["pr_validator_expectations"]

    assert validator["all_expected_tokens_present"] is True
    assert all(validator["shared_py"].values())
    assert validator["shared_py"]["requires_bhs_delta_field"] is True
    assert validator["shared_py"]["opens_aggregate_breakdown"] is True
    assert validator["shared_py"]["checks_sticky_report_active_count"] is True
    assert all(validator["pr_body_template"].values())
    assert all(validator["pr_body_merge_snippet"].values())


def test_phase47_source_inspection_fail_closes_for_missing_root(tmp_path: Path):
    inspection = inspect_pr_phase_evidence_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert inspection["phase_criteria"]["coverage"]["missing_phase_ids"] == (
        expected_phase_ids()
    )
    assert inspection["ledger"]["combined_coverage"]["missing_phase_ids"] == (
        expected_phase_ids()
    )
    assert any("missing required source file" in item for item in inspection["source_blockers"])
    assert any("phase_criteria missing phase coverage" in item for item in inspection["source_blockers"])


def test_phase47_typed_artifact_shape_validation_accepts_complete_shape():
    result = validate_pr_phase_evidence_artifact(_complete_artifact())

    assert result["shape_valid"] is True
    assert result["phase_aware_coverage_shape_valid"] is True
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["helper_claims_independent_review"] is False
    assert result["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert set(result["validated_sections"]) == {
        "phase_criteria",
        "phase_corpus",
        "aggregate_breakdown",
        "ledger",
        "sticky_caveats",
    }


def test_phase47_typed_artifact_shape_validation_rejects_gaps_and_overclaims():
    artifact = _complete_artifact()
    artifact["phase_ids"] = artifact["phase_ids"][:-1]
    artifact["manual_reviewed"] = False
    artifact["bhs_100_claimed"] = True
    artifact["coverage"]["ledger"]["covers_expected_range"] = False
    artifact["coverage"]["ledger"]["latest_line"] = 0
    artifact["coverage"]["sticky_caveats"]["report"] = "sticky:none"
    artifact["pr_body_expectations"]["bhs_delta"] = "ledger:latest"
    artifact["pr_body_expectations"]["corpus_selection_mode"] = "single-pr-claim"
    del artifact["pr_body_expectations"]["phase_corpus_path"]

    result = validate_pr_phase_evidence_artifact(artifact)

    assert result["shape_valid"] is False
    assert "pr_body_expectations.phase_corpus_path" in result["missing"]
    assert "phase_ids must be exactly PHASE-01 through PHASE-49" in result["rejected"]
    assert "manual_reviewed must be true" in result["rejected"]
    assert "BHS 100 cannot be claimed by this local helper" in result["rejected"]
    assert "coverage.ledger.covers_expected_range must be true" in result["rejected"]
    assert "coverage.ledger.latest_line must be a positive integer" in result["rejected"]
    assert any("sticky_caveats.report must match" in item for item in result["rejected"])
    assert any("bhs_delta must be bhs-ledger.jsonl" in item for item in result["rejected"])
    assert any("must not be single-pr-claim" in item for item in result["rejected"])


def test_phase47_summary_remains_partial_and_nonclaimable():
    summary = phase47_pr_phase_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-47"
    assert summary["status"] in {"partial", "blocked"}
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["independent_review_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert describe_phase47_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert summary["source_inspection"]["remaining_blockers_for_bhs_100"]


def _complete_artifact() -> dict:
    phases = expected_phase_ids()
    return {
        "artifact_type": "phase47_pr_phase_evidence",
        "schema_version": SCHEMA_VERSION,
        "repository_revision": "abc123",
        "captured_at": "2026-05-24T12:00:00Z",
        "phase_ids": phases,
        "manual_reviewed": True,
        "coverage": {
            "phase_criteria": {
                "phase_ids": phases,
                "covers_expected_range": True,
            },
            "phase_corpus": {
                "phase_ids": phases,
                "covers_expected_range": True,
            },
            "aggregate_breakdown": {
                "phase_ids": phases,
                "covers_expected_range": True,
                "weakest_local_phase_id": "PHASE-43",
            },
            "ledger": {
                "phase_ids": phases,
                "covers_expected_range": True,
                "latest_line": 11,
            },
            "sticky_caveats": {
                "phase_ids": phases,
                "covers_expected_range": True,
                "report": "out/sticky-caveats.jsonl:transitions=0:active=0",
            },
        },
        "pr_body_expectations": {
            "bhs_delta": "bhs-ledger.jsonl:11",
            "bhs_aggregate_breakdown": (
                "bhs-aggregate-breakdown.json:weakest=PHASE-43:cap=0"
            ),
            "weakest_phase": "weakest phase: PHASE-43",
            "sticky_caveat_report": (
                "out/sticky-caveats.jsonl:transitions=0:active=0"
            ),
            "corpus_selection_mode": "full-program",
            "phase_criteria_path": "phase-criteria.yaml",
            "phase_corpus_path": "phase-corpus.yaml",
        },
    }
