from __future__ import annotations

from pathlib import Path
import shutil

from edc_translation.strimzi_kafka_evidence import (
    BHS_100_BLOCKERS,
    EXPECTED_CONSUMER_GROUP,
    REQUIRED_TOPICS,
    describe_phase35_bhs_100_blockers,
    inspect_strimzi_kafka_sources,
    phase35_strimzi_kafka_evidence_summary,
    strimzi_kafka_fanout_evidence_contract,
    _inspect_values_profiles,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase35_contract_is_local_only_and_lists_required_runtime_proof() -> None:
    contract = strimzi_kafka_fanout_evidence_contract()

    assert contract["phase"] == "PHASE-35"
    assert contract["scope"] == "local_strimzi_kafka_fanout_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_consumer_group"] == EXPECTED_CONSUMER_GROUP
    assert contract["expected_segment_consumer_group"] == (
        "edc-translation-segment-workers"
    )
    assert contract["runtime_expectations"]["fanout_topic"] == "translation-segments"
    assert contract["runtime_expectations"]["result_topic"] == "translation-results"
    assert contract["runtime_expectations"]["dlq_topic"] == "translation-dlq"

    required = " ".join(contract["typed_production_evidence_requirements"])
    assert "KafkaNodePool" in required
    assert "kafka-topics" in required
    assert "consumer-group" in required
    assert "lag" in required
    assert "retry" in required
    assert "translation-dlq" in required
    assert "manual review" in required


def test_phase35_source_inspection_finds_strimzi_keda_backend_contracts() -> None:
    inspection = inspect_strimzi_kafka_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert all(inspection["file_existence"].values())
    assert all(inspection["strimzi_template"].values())
    assert all(inspection["keda_template"].values())
    assert all(inspection["kafka_backend"].values())

    production = inspection["values_profiles"]["production"]
    staging = inspection["values_profiles"]["staging"]
    overnight = inspection["values_profiles"]["kind_overnight"]

    for profile in (production, staging, overnight):
        assert profile["strimzi_enabled"] is True
        assert profile["keda_enabled"] is True
        assert profile["worker_enabled"] is True
        assert profile["has_required_topics"] is True
        assert profile["topic_partitions_positive"] is True
        assert profile["topic_replicas_positive"] is True
        assert profile["keda_matches_expected_group"] is True
        assert profile["keda_lag_threshold_is_positive_integer"] is True
        assert profile["bootstrap_points_to_strimzi"] is True

    assert production["worker_queue_backend"] == "kafka"
    assert staging["worker_queue_backend"] == "kafka"
    assert production["keda"]["topic"] == "translation-segments"
    assert staging["keda"]["topic"] == "translation-segments"
    assert production["keda"]["consumerGroup"] == "edc-translation-segment-workers"
    assert staging["keda"]["consumerGroup"] == "edc-translation-segment-workers"
    assert overnight["keda"]["consumerGroup"] == EXPECTED_CONSUMER_GROUP
    assert overnight["topics"]["translation-dlq"]["partitions"] == 1


def test_phase35_source_inspection_confirms_worker_runtime_alignment_with_keda() -> None:
    inspection = inspect_strimzi_kafka_sources(root=ROOT)
    worker_template = inspection["worker_template"]
    worker_runtime = inspection["worker_runtime"]
    alignment_blockers = " ".join(inspection["runtime_alignment_blockers"])
    source_blockers = " ".join(inspection["source_blockers"])

    assert worker_template["passes_queue_backend_arg"] is True
    assert worker_template["sets_queue_backend_env"] is True
    assert worker_template["injects_kafka_bootstrap_env"] is True
    assert worker_template["injects_static_kafka_consumer_group_env"] is True
    assert worker_template["injects_kafka_consume_topics_env"] is True
    assert worker_runtime["supports_kafka_backend"] is True
    assert worker_runtime["reads_kafka_bootstrap_env"] is True
    assert worker_runtime["reads_kafka_consumer_group_env"] is True
    assert worker_runtime["reads_kafka_consume_topics_env"] is True
    assert worker_runtime["uses_static_consumer_group"] is True
    assert worker_runtime["does_not_use_worker_specific_consumer_group"] is True
    assert worker_runtime["passes_configured_consume_topics"] is True
    assert alignment_blockers == ""
    assert "worker_template.injects_kafka_bootstrap_env" not in source_blockers
    assert "worker_runtime.uses_static_consumer_group" not in source_blockers


def test_phase35_source_inspection_is_fail_closed_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_strimzi_kafka_sources(root=tmp_path)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert not any(inspection["strimzi_template"].values())
    assert not any(inspection["keda_template"].values())
    assert not any(inspection["kafka_backend"].values())
    assert inspection["values_profiles"]["production"]["topics"] == {}
    assert inspection["values_profiles"]["production"]["keda"] == {}
    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )


def test_phase35_summary_remains_nonclaimable_until_live_evidence_exists() -> None:
    summary = phase35_strimzi_kafka_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-35"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)


def test_phase35_reads_actual_segment_group_instead_of_inventing_expected(
    tmp_path: Path,
) -> None:
    shutil.copytree(ROOT / "helm", tmp_path / "helm")
    production = tmp_path / "helm/edc-translation/values-production.yaml"
    production.write_text(
        production.read_text(encoding="utf-8")
        + "\ndataPlane:\n  segmentWorker:\n    enabled: true\n    topic: wrong-topic\n    consumerGroup: wrong-group\n",
        encoding="utf-8",
    )

    profile = _inspect_values_profiles(tmp_path)["production"]

    assert profile["keda"]["topic"] == "wrong-topic"
    assert profile["keda"]["consumerGroup"] == "wrong-group"
    assert profile["keda_matches_expected_group"] is False
    assert profile["keda_topic_is_contract_topic"] is False
    assert describe_phase35_bhs_100_blockers() == list(BHS_100_BLOCKERS)


def test_phase35_rejects_job_worker_group_for_segment_worker_topology(
    tmp_path: Path,
) -> None:
    shutil.copytree(ROOT / "helm", tmp_path / "helm")
    production = tmp_path / "helm/edc-translation/values-production.yaml"
    production.write_text(
        production.read_text(encoding="utf-8")
        + "\ndataPlane:\n  segmentWorker:\n    enabled: true\n"
        + "    topic: translation-segments\n"
        + "    consumerGroup: edc-translation-workers\n",
        encoding="utf-8",
    )

    profile = _inspect_values_profiles(tmp_path)["production"]

    assert profile["topology"] == "segment-worker"
    assert profile["expected_keda_consumer_group"] == (
        "edc-translation-segment-workers"
    )
    assert profile["keda_matches_expected_group"] is False
