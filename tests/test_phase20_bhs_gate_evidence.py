from __future__ import annotations

from edc_translation.bhs_evidence import (
    BHS_RUBRIC,
    PRODUCTION_EVIDENCE_REQUIREMENTS,
    production_bhs_gate_evidence_summary,
)


def test_phase20_summary_represents_all_production_env_requirements():
    summary = production_bhs_gate_evidence_summary(env={})

    expected_envs = {
        spec["env"]
        for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }
    summary_envs = {
        item["env"]
        for item in summary["production_requirements"]
    }
    status_envs = {
        item["env"]
        for item in summary["production_requirement_status"]
    }

    assert summary_envs == expected_envs
    assert status_envs == expected_envs
    assert len(summary["production_requirements"]) == len(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert all(item["kind"] == "typed_json" for item in summary["production_requirements"])
    assert all(item["controls"] for item in summary["production_requirements"])


def test_phase20_summary_keeps_manual_review_required_without_artifact():
    summary = production_bhs_gate_evidence_summary(env={})

    manual = summary["manual_review_requirement"]

    assert manual["id"] == "manual-reviewed-score-artifact"
    assert manual["required_for_claimable_100"] is True
    assert manual["artifact_present"] is False
    assert manual["valid"] is False
    assert "manual-reviewed-score-artifact" in summary["strict_blockers"]


def test_phase20_summary_reports_rubric_lane_scores_from_current_rubric():
    summary = production_bhs_gate_evidence_summary(env={})

    expected_scores = {
        lane: sum(section["points"] for section in sections)
        for lane, sections in BHS_RUBRIC.items()
    }
    actual_scores = {
        lane: detail["max_points"]
        for lane, detail in summary["lane_scores"].items()
    }

    assert actual_scores == expected_scores
    assert summary["lane_scores"]["production_live"]["max_points"] == 100
    assert summary["lane_scores"]["local"]["max_points"] == 100
    assert summary["lane_scores"]["product_e2e"]["max_points"] == 100


def test_phase20_summary_remains_nonclaimable_without_artifacts():
    summary = production_bhs_gate_evidence_summary(env={})

    missing_envs = {
        spec["env"]
        for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }

    assert summary["claimable_100"] is False
    assert missing_envs.issubset(set(summary["strict_blockers"]))
    assert "manual-reviewed-score-artifact" in summary["strict_blockers"]
    assert "cannot raise the official production/live BHS lane" in (
        summary["local_evidence_limitation"]
    )
