"""ET-D1/D2/D3: corpus + soak + priority on shipped TranslationWorker path."""

from __future__ import annotations

from pathlib import Path

from edc_translation.contracts import DOCUMENT_BUNDLE_SCHEMA, validate_payload
from edc_translation.scale_bed import (
    generate_corpus,
    generate_document_bundle,
    run_priority_under_load_slice,
    run_soak,
    write_corpus,
)


def test_generated_bundle_validates_contract() -> None:
    unit = generate_document_bundle(document_id="doc-scale-ok", text="Hello scale.")
    validate_payload(unit, DOCUMENT_BUNDLE_SCHEMA)


def test_corpus_includes_controls() -> None:
    units = generate_corpus(5, include_corrupt=2, include_empty=1, prefix="t")
    assert len(units) == 8
    corrupt = [u for u in units if "source_file_sha256" not in u]
    assert len(corrupt) == 2


def test_soak_100_units_zero_double_success() -> None:
    units = generate_corpus(100, include_corrupt=3, include_empty=2)
    metrics = run_soak(units, chaos_kill_every=10)
    # corrupt controls skipped at enqueue; empty units still process
    assert metrics.unit_count == 102
    assert metrics.succeeded == metrics.unit_count
    assert metrics.failed == 0
    assert metrics.double_success_events == 0
    # Chaos mid-job kill must reclaim at least once (not vacuous theater).
    assert metrics.resume_ok > 0
    assert any("chaos_kills=" in n for n in metrics.notes)
    assert metrics.throughput_units_per_sec > 0
    assert metrics.latency_p95_ms >= metrics.latency_p50_ms


def test_chaos_reclaim_does_not_count_double_success() -> None:
    """Kill-before-ack + reclaim = resume_ok; two terminal acks would be ds."""
    units = generate_corpus(20, prefix="chaos")
    metrics = run_soak(units, chaos_kill_every=5)
    assert metrics.double_success_events == 0
    assert metrics.resume_ok >= 3  # ~20/5 kills
    assert metrics.succeeded == metrics.unit_count


def test_priority_under_load_claims_high_first() -> None:
    result = run_priority_under_load_slice(count=16)
    assert result["high_priority_first"] is True
    assert result["first_claim_priority"] == 90


def test_hang_correction_feature_load() -> None:
    from edc_translation.scale_bed import run_hang_correction_feature_load

    result = run_hang_correction_feature_load(count=24)
    assert result["pass"] is True
    assert result["hang_stale_is_hanging"] is True
    assert result["soak_under_chaos"]["resume_ok"] > 0
    assert result["soak_under_chaos"]["double_success_events"] == 0


def test_write_corpus(tmp_path: Path) -> None:
    units = generate_corpus(3, prefix="w")
    out = write_corpus(units, tmp_path / "corpus")
    assert (out / "index.json").is_file()
    assert len(list(out.glob("w-*.json"))) == 3
