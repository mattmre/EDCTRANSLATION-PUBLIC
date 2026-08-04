from __future__ import annotations

from pathlib import Path

from edc_translation.keda_evidence import (
    BHS_100_BLOCKERS,
    describe_phase36_bhs_100_blockers,
    inspect_keda_autoscaling_sources,
    keda_autoscaling_evidence_contract,
    phase36_keda_evidence_summary,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase36_contract_is_local_only_and_dependency_free():
    contract = keda_autoscaling_evidence_contract()

    assert contract["phase"] == "PHASE-36"
    assert contract["scope"] == "local_helm_keda_source_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["template_path"].endswith("templates/keda-scaledobject.yaml")
    assert "kubectl" not in str(contract)
    assert "helm template" not in str(contract)
    assert set(contract["typed_production_evidence_requirements"]) == {
        "applied_scaledobject",
        "lag_metric",
        "scale_out_event",
        "scale_in_event",
    }
    assert all(
        requirement["provided_by_local_helper"] is False
        for requirement in contract["typed_production_evidence_requirements"].values()
    )


def test_phase36_source_inspection_finds_scaledobject_template_contract():
    inspection = inspect_keda_autoscaling_sources(root=ROOT)
    template = inspection["template"]

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["shells_out"] is False
    assert template["exists"] is True
    assert all(template["tokens"].values())
    assert template["trigger_types"] == ["kafka", "postgresql"]
    assert template["scale_target_ref"] == {
        "declared": True,
        "targets_worker": True,
    }
    assert all(template["replica_settings"].values())


def test_phase36_values_profiles_find_required_kafka_and_replica_settings():
    profiles = inspect_keda_autoscaling_sources(root=ROOT)["values_profiles"]

    assert profiles["staging"]["files_exist"] is True
    assert profiles["staging"]["autoscaling_enabled"] is True
    assert profiles["staging"]["kafka_trigger_ready"] is True
    assert profiles["staging"]["replica_bounds_valid"] is True
    assert profiles["staging"]["effective_values"]["kafka_bootstrap_servers"].endswith(
        "edc-translation-staging.svc:9092"
    )
    assert profiles["staging"]["effective_values"]["kafka_topic"] == "translation-segments"
    assert (
        profiles["staging"]["effective_values"]["kafka_consumer_group"]
        == "edc-translation-segment-workers"
    )
    assert profiles["staging"]["effective_values"]["kafka_lag_threshold"] == "5"


def test_phase36_production_profile_enables_kafka_and_postgres_triggers():
    production = inspect_keda_autoscaling_sources(root=ROOT)["values_profiles"][
        "production"
    ]

    assert production["files_exist"] is True
    assert production["autoscaling_enabled"] is True
    assert production["kafka_trigger_ready"] is True
    assert production["postgres_trigger_configured"] is True
    assert production["postgres_metadata_ready"] is True
    assert production["replica_bounds_valid"] is True
    assert production["effective_values"]["max_replica_count"] == "8"
    assert production["effective_values"]["kafka_topic"] == "translation-segments"
    assert production["effective_values"]["kafka_lag_threshold"] == "20"
    assert (
        production["effective_values"]["postgres_query"]
        == "SELECT count(*) FROM translation_work_queue WHERE status = 'queued'"
    )


def test_phase36_kind_overnight_profile_covers_local_staging_keda_shape():
    kind_overnight = inspect_keda_autoscaling_sources(root=ROOT)["values_profiles"][
        "kind_overnight"
    ]

    assert kind_overnight["files_exist"] is True
    assert kind_overnight["autoscaling_enabled"] is True
    assert kind_overnight["kafka_trigger_ready"] is True
    assert kind_overnight["postgres_trigger_configured"] is True
    assert kind_overnight["postgres_metadata_ready"] is True
    assert kind_overnight["replica_bounds_valid"] is True
    assert kind_overnight["effective_values"]["min_replica_count"] == "0"
    assert kind_overnight["effective_values"]["max_replica_count"] == "2"
    assert kind_overnight["effective_values"]["postgres_target_query_value"] == "1"


def test_phase36_source_inspection_fails_closed_for_missing_root(tmp_path: Path):
    inspection = inspect_keda_autoscaling_sources(root=tmp_path)

    assert inspection["template"]["exists"] is False
    assert not any(inspection["template"]["tokens"].values())
    assert inspection["values_profiles"]["production"]["files_exist"] is False
    assert inspection["values_profiles"]["production"]["autoscaling_enabled"] is False
    assert inspection["values_profiles"]["production"]["kafka_trigger_ready"] is False
    assert inspection["values_profiles"]["production"]["postgres_metadata_ready"] is False
    assert inspection["source_blockers"]
    assert inspection["claimable_bhs_100"] is False


def test_phase36_summary_remains_partial_and_nonclaimable():
    summary = phase36_keda_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-36"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert describe_phase36_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("ScaledObject" in blocker for blocker in summary["strict_blockers"])
    assert any("scale-out" in blocker for blocker in summary["strict_blockers"])
