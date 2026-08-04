"""Deterministic local quality-estimation helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass

QUALITY_REPORT_SCHEMA_FIELDS = (
    "schema_version",
    "provider_id",
    "model_id",
    "approved_provider_evidence_ref",
    "benchmark_artifact_ref",
    "document_class",
    "source_language",
    "target_language",
    "score",
    "quality_class",
    "thresholds",
    "signals",
    "segment_count",
    "below_threshold_count",
    "generated_at",
)

DOCUMENT_CLASS_THRESHOLDS = {
    "general": {
        "minimum_score": 0.80,
        "review_below": 0.88,
        "block_below": 0.65,
    },
    "clinical": {
        "minimum_score": 0.90,
        "review_below": 0.95,
        "block_below": 0.82,
    },
    "regulatory": {
        "minimum_score": 0.92,
        "review_below": 0.96,
        "block_below": 0.85,
    },
    "legal": {
        "minimum_score": 0.93,
        "review_below": 0.97,
        "block_below": 0.86,
    },
}


@dataclass(frozen=True)
class PairQualityScore:
    source_language: str
    target_language: str
    score: float
    quality_class: str
    provider_id: str
    signals: dict[str, float]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def phase27_quality_evidence_requirements() -> dict[str, object]:
    """Describe local QE evidence and the missing gates for BHS 100.

    This is intentionally an evidence contract, not a production claim. The
    current scorer is a deterministic local heuristic for skeleton workflows.
    """

    return {
        "schema_version": "phase27-quality-evidence-v1",
        "scope": "local_offline_evidence_contract",
        "production_or_live_evidence_claimed": False,
        "current_heuristic": {
            "provider_id": "deterministic_local_qe",
            "description": (
                "Scores character-set Jaccard overlap and normalized length "
                "ratio; it is deterministic and bounded, but it is not a "
                "semantic QE model."
            ),
            "signals": {
                "character_jaccard": {
                    "weight": 0.35,
                    "meaning": "case-folded non-whitespace character set overlap",
                },
                "length_ratio": {
                    "weight": 0.65,
                    "meaning": "shorter normalized character length divided by longer",
                },
            },
            "quality_class_bands": {
                "high": {"minimum_score": 0.85},
                "review": {"minimum_score": 0.65, "maximum_score_exclusive": 0.85},
                "low": {"maximum_score_exclusive": 0.65},
            },
            "known_limitations": [
                "does not evaluate semantic adequacy",
                "does not evaluate terminology correctness",
                "does not evaluate document-class risk",
                "can reward same-length mistranslations",
            ],
        },
        "approved_qe_provider_model_required": {
            "required": True,
            "expected_fields": [
                "provider_id",
                "model_id",
                "model_version",
                "approval_status",
                "approval_authority",
                "license",
                "intended_language_pairs",
                "supported_document_classes",
                "calibration_summary_ref",
                "quality_evidence_ref",
            ],
            "approved_status_values": ["approved"],
        },
        "benchmark_artifact_required": {
            "required": True,
            "expected_fields": [
                "artifact_ref",
                "corpus_id",
                "corpus_version",
                "language_pairs",
                "document_classes",
                "reference_translation_policy",
                "metric_set",
                "sample_count",
                "acceptance_thresholds_ref",
                "run_id",
                "created_at",
            ],
            "minimum_metric_set": [
                "segment_score_distribution",
                "below_threshold_count",
                "document_class_breakdown",
                "human_review_disagreement_rate",
            ],
        },
        "document_class_thresholds": DOCUMENT_CLASS_THRESHOLDS,
        "quality_report_schema": {
            "required_fields": list(QUALITY_REPORT_SCHEMA_FIELDS),
            "score_range": {"minimum": 0.0, "maximum": 1.0},
            "quality_class_values": ["high", "review", "low", "blocked"],
            "threshold_expectation": (
                "Each report must bind score decisions to the configured "
                "document-class thresholds."
            ),
        },
        "remaining_blockers_for_bhs_100": [
            "approved QE provider/model evidence is not attached",
            "benchmark artifact with representative corpus results is not attached",
            "document-class thresholds are requirements only, not validated policy",
            "quality report artifact conforming to this schema is not attached",
            "BHS 100 requires production/live evidence; this helper claims local evidence only",
        ],
    }


def score_translation_pair(
    source_text: str,
    translated_text: str,
    *,
    source_language: str = "und",
    target_language: str = "und",
    provider_id: str = "deterministic_local_qe",
) -> dict[str, object]:
    """Return a bounded deterministic score for local skeleton workflows."""

    source_chars = _normalized_chars(source_text)
    target_chars = _normalized_chars(translated_text)
    if not source_chars or not target_chars:
        score = 0.0
        overlap = 0.0
        length_ratio = 0.0
    else:
        overlap = _jaccard(source_chars, target_chars)
        length_ratio = min(len(source_chars), len(target_chars)) / max(
            len(source_chars),
            len(target_chars),
        )
        score = round((0.35 * overlap) + (0.65 * length_ratio), 4)

    if score >= 0.85:
        quality_class = "high"
    elif score >= 0.65:
        quality_class = "review"
    else:
        quality_class = "low"

    return PairQualityScore(
        source_language=source_language,
        target_language=target_language,
        score=score,
        quality_class=quality_class,
        provider_id=provider_id,
        signals={
            "character_jaccard": round(overlap, 4),
            "length_ratio": round(length_ratio, 4),
        },
    ).to_dict()


def _normalized_chars(text: str) -> list[str]:
    return [char.casefold() for char in text if not char.isspace()]


def _jaccard(left: list[str], right: list[str]) -> float:
    left_set = set(left)
    right_set = set(right)
    if not left_set and not right_set:
        return 1.0
    if not left_set or not right_set:
        return 0.0
    return len(left_set & right_set) / len(left_set | right_set)
