from __future__ import annotations

import re
from pathlib import Path

from edc_translation.platform_evidence import phase18_strimzi_keda_chart_evidence


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "helm" / "edc-translation"


def _topic_names_from_values(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"(?ms)^strimzi:\n.*?^  topics:\n(?P<body>.*?)(?:^\S|\Z)", text)
    assert match, f"missing strimzi.topics in {path}"
    return re.findall(r"^    ([a-z0-9-]+):\s*$", match.group("body"), re.MULTILINE)


def _scalar_from_values(path: Path, dotted_path: str) -> str:
    text = path.read_text(encoding="utf-8")
    section, child, key = dotted_path.split(".")
    match = re.search(
        rf"(?ms)^{section}:\n.*?^  {child}:\n(?P<body>.*?)(?:^  \S|^\S|\Z)",
        text,
    )
    assert match, f"missing {section}.{child} in {path}"
    scalar = re.search(rf"^    {key}:\s*\"?([^\"\n]+)\"?\s*$", match.group("body"), re.MULTILINE)
    assert scalar, f"missing {dotted_path} in {path}"
    return scalar.group(1)


def test_phase18_helper_matches_default_strimzi_topics_and_template_kinds() -> None:
    evidence = phase18_strimzi_keda_chart_evidence()
    strimzi_template = (CHART / "templates" / "strimzi.yaml").read_text(
        encoding="utf-8"
    )
    template_kinds = re.findall(r"^kind:\s+([A-Za-z]+)\s*$", strimzi_template, re.MULTILINE)

    assert evidence["evidence_scope"] == "local-static-chart-contract"
    assert evidence["production_claim"] is False
    assert evidence["bhs_100_ready"] is False
    assert evidence["strimzi"]["required_topics"] == _topic_names_from_values(
        CHART / "values.yaml"
    )
    assert evidence["strimzi"]["resource_kinds"] == template_kinds
    assert evidence["strimzi"]["topic_cr_kind"] == "KafkaTopic"


def test_phase18_helper_matches_keda_template_trigger_contract() -> None:
    evidence = phase18_strimzi_keda_chart_evidence()
    keda_template = (CHART / "templates" / "keda-scaledobject.yaml").read_text(
        encoding="utf-8"
    )
    trigger_types = re.findall(r"^\s+- type:\s+([a-z]+)\s*$", keda_template, re.MULTILINE)

    assert evidence["keda"]["scaled_object_kind"] == "ScaledObject"
    assert evidence["keda"]["trigger_types"] == trigger_types
    assert ".Values.dataPlane.segmentWorker.consumerGroup" in keda_template
    assert ".Values.worker.kafka.consumerGroup" in keda_template
    assert "lagThreshold: {{ .Values.keda.kafka.lagThreshold | quote }}" in keda_template
    assert evidence["keda"]["consumer_group"] == _scalar_from_values(
        CHART / "values.yaml", "keda.kafka.consumerGroup"
    )
    assert evidence["keda"]["lag_threshold_contract"]["default"] == _scalar_from_values(
        CHART / "values.yaml", "keda.kafka.lagThreshold"
    )


def test_phase18_helper_tracks_values_overlays_where_practical() -> None:
    evidence = phase18_strimzi_keda_chart_evidence()
    lag_contract = evidence["keda"]["lag_threshold_contract"]

    for overlay, expected_topic in (
        ("staging", "translation-jobs"),
        ("production", "translation-segments"),
    ):
        values = CHART / f"values-{overlay}.yaml"
        assert evidence["strimzi"]["required_topics"] == _topic_names_from_values(values)
        assert evidence["keda"]["consumer_group"] == _scalar_from_values(
            values, "keda.kafka.consumerGroup"
        )
        assert lag_contract[overlay] == _scalar_from_values(
            values, "keda.kafka.lagThreshold"
        )
        assert lag_contract["scale_topic"][overlay] == _scalar_from_values(
            values, "keda.kafka.topic"
        )
        assert lag_contract["scale_topic"][overlay] == expected_topic


def test_phase18_helper_is_brutally_honest_about_missing_live_evidence() -> None:
    evidence = phase18_strimzi_keda_chart_evidence()

    blockers = " ".join(evidence["remaining_blockers"])
    required = " ".join(evidence["required_for_bhs_100"])

    assert "No live topic creation output" in blockers
    assert "No live consumer-group lag" in blockers
    assert "No KEDA ScaledObject status" in blockers
    assert "translation-dlq" in blockers
    assert "translation-dead-letter" not in blockers
    assert "kubectl or operator status evidence" in required
    assert "Consumer-group lag evidence" in required
    assert "KEDA ScaledObject status" in required
