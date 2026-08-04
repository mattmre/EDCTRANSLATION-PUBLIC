from __future__ import annotations

import pytest

from edc_translation.quality import (
    DOCUMENT_CLASS_THRESHOLDS,
    QUALITY_REPORT_SCHEMA_FIELDS,
    phase27_quality_evidence_requirements,
    score_translation_pair,
)


def test_current_quality_heuristic_behavior_is_preserved_for_empty_inputs():
    score = score_translation_pair("", "Bonjour")

    assert score == {
        "source_language": "und",
        "target_language": "und",
        "score": 0.0,
        "quality_class": "low",
        "provider_id": "deterministic_local_qe",
        "signals": {
            "character_jaccard": 0.0,
            "length_ratio": 0.0,
        },
    }


@pytest.mark.parametrize(
    ("source_text", "translated_text", "expected_score", "expected_class"),
    [
        ("Hello world", "hello world", 1.0, "high"),
        ("abcd", "wxy", 0.4875, "low"),
        ("abcd", "abxy", 0.7667, "review"),
    ],
)
def test_current_quality_heuristic_scores_known_pairs(
    source_text,
    translated_text,
    expected_score,
    expected_class,
):
    score = score_translation_pair(
        source_text,
        translated_text,
        source_language="en",
        target_language="fr",
    )

    assert score["source_language"] == "en"
    assert score["target_language"] == "fr"
    assert score["provider_id"] == "deterministic_local_qe"
    assert score["score"] == expected_score
    assert score["quality_class"] == expected_class
    assert set(score["signals"]) == {"character_jaccard", "length_ratio"}


def test_phase27_quality_evidence_is_local_only_and_structured():
    evidence = phase27_quality_evidence_requirements()

    assert evidence["schema_version"] == "phase27-quality-evidence-v1"
    assert evidence["scope"] == "local_offline_evidence_contract"
    assert evidence["production_or_live_evidence_claimed"] is False
    assert evidence["current_heuristic"]["provider_id"] == "deterministic_local_qe"
    assert evidence["current_heuristic"]["signals"]["character_jaccard"][
        "weight"
    ] == 0.35
    assert evidence["current_heuristic"]["signals"]["length_ratio"]["weight"] == 0.65
    assert "does not evaluate semantic adequacy" in evidence["current_heuristic"][
        "known_limitations"
    ]


def test_phase27_quality_evidence_lists_required_external_artifacts():
    evidence = phase27_quality_evidence_requirements()

    provider = evidence["approved_qe_provider_model_required"]
    benchmark = evidence["benchmark_artifact_required"]

    assert provider["required"] is True
    assert "provider_id" in provider["expected_fields"]
    assert "model_id" in provider["expected_fields"]
    assert "calibration_summary_ref" in provider["expected_fields"]
    assert provider["approved_status_values"] == ["approved"]

    assert benchmark["required"] is True
    assert "artifact_ref" in benchmark["expected_fields"]
    assert "corpus_id" in benchmark["expected_fields"]
    assert "document_class_breakdown" in benchmark["minimum_metric_set"]


def test_phase27_quality_evidence_documents_thresholds_report_schema_and_blockers():
    evidence = phase27_quality_evidence_requirements()

    assert evidence["document_class_thresholds"] == DOCUMENT_CLASS_THRESHOLDS
    assert set(DOCUMENT_CLASS_THRESHOLDS) == {
        "general",
        "clinical",
        "regulatory",
        "legal",
    }
    assert DOCUMENT_CLASS_THRESHOLDS["legal"]["minimum_score"] > (
        DOCUMENT_CLASS_THRESHOLDS["general"]["minimum_score"]
    )
    assert evidence["quality_report_schema"]["required_fields"] == list(
        QUALITY_REPORT_SCHEMA_FIELDS
    )
    assert evidence["quality_report_schema"]["score_range"] == {
        "minimum": 0.0,
        "maximum": 1.0,
    }

    blockers = evidence["remaining_blockers_for_bhs_100"]
    assert len(blockers) >= 5
    assert any("approved QE provider/model evidence" in item for item in blockers)
    assert any("benchmark artifact" in item for item in blockers)
    assert any("quality report artifact" in item for item in blockers)
    assert any("production/live evidence" in item for item in blockers)
