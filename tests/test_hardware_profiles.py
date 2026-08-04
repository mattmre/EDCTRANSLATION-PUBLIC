"""ET-C1/C2/C4: shipped hardware profile recommendation path."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from edc_translation.hardware_profiles import (
    HostInventory,
    MODULAR_PROFILES,
    PROFILE_IDS,
    apply_profile_env,
    get_modular_profile,
    list_modular_profiles,
    probe_host_inventory,
    recommend_profile,
    write_profile_env_file,
)
from edc_translation.cli import main as cli_main


def test_modular_profiles_cover_required_ids() -> None:
    for pid in (
        "solo-cpu",
        "solo-gpu",
        "sidecar",
        "dense-spark-share",
        "dense-spark-dedicated",
        "farm-small",
        "farm-large",
    ):
        assert pid in PROFILE_IDS
        knobs = get_modular_profile(pid)
        assert knobs.profile_id == pid
        assert knobs.max_loaded_models >= 1
        assert knobs.worker_replicas >= 1


def test_solo_autotune_cpu_only_inventory() -> None:
    inv = HostInventory(cpu_count=8, memory_mb=16384, gpu_count=0, gpu_vram_mb=0)
    result = recommend_profile(inv, intent="solo")
    assert result["profile"]["profile_id"] == "solo-cpu"
    assert result["profile"]["footprint_gpu_limit"] == "0"
    assert result["profile"]["worker_concurrency"] <= 8
    assert result["fail_closed"] is False
    assert "solo_autotune_cpu" in result["selected_reason"]


def test_solo_autotune_gpu_when_vram_sufficient() -> None:
    inv = HostInventory(
        cpu_count=16,
        memory_mb=65536,
        gpu_count=1,
        gpu_vram_mb=24576,
        gpu_names=("NVIDIA L4",),
    )
    result = recommend_profile(inv, intent="solo")
    assert result["profile"]["profile_id"] == "solo-gpu"
    assert result["profile"]["max_loaded_models"] == 1
    assert result["profile"]["footprint_gpu_limit"] == "1"


def test_low_vram_gpu_fail_closed_to_cpu_caps() -> None:
    inv = HostInventory(cpu_count=4, memory_mb=8192, gpu_count=1, gpu_vram_mb=2048)
    result = recommend_profile(inv, intent="solo")
    assert result["profile"]["profile_id"] == "solo-cpu"
    assert "low_vram" in result["selected_reason"] or result["profile"]["footprint_gpu_limit"] == "0"


def test_spark_share_without_gpu_fail_closed() -> None:
    inv = HostInventory(cpu_count=8, memory_mb=16384, gpu_count=0)
    result = recommend_profile(inv, intent="spark-share")
    assert result["profile"]["profile_id"] == "solo-cpu"
    assert result["fail_closed"] is True


def test_manual_override_wins() -> None:
    inv = HostInventory(cpu_count=2, memory_mb=2048, gpu_count=0)
    result = recommend_profile(inv, intent="solo", override_profile_id="farm-small")
    assert result["profile"]["profile_id"] == "farm-small"
    assert result["selected_reason"] == "manual_override"
    # still scaled down to host
    assert result["profile"]["worker_concurrency"] <= 2


def test_manual_override_gpu_profile_without_gpu_is_fail_closed_honest() -> None:
    """Override still selects solo-gpu id but honesty flags clamp + fail_closed."""
    inv = HostInventory(cpu_count=4, memory_mb=8192, gpu_count=0, gpu_vram_mb=0)
    result = recommend_profile(inv, intent="solo", override_profile_id="solo-gpu")
    assert result["profile"]["profile_id"] == "solo-gpu"
    assert result["profile"]["footprint_gpu_limit"] == "0"
    assert result["fail_closed"] is True
    assert result["selected_reason"] == "manual_override_gpu_without_gpu_clamped"
    assert any("without_gpu" in n for n in result["notes"])


def test_unknown_override_raises() -> None:
    inv = HostInventory(cpu_count=4, memory_mb=8192)
    with pytest.raises(ValueError, match="unknown profile_id"):
        recommend_profile(inv, override_profile_id="not-a-profile")


def test_low_memory_tightens_batch_and_concurrency() -> None:
    inv = HostInventory(cpu_count=8, memory_mb=2048, gpu_count=0)
    result = recommend_profile(inv, intent="solo")
    assert result["profile"]["worker_concurrency"] == 1
    assert result["profile"]["batch_spans"] <= 4


def test_apply_profile_env_and_write(tmp_path: Path) -> None:
    knobs = get_modular_profile("sidecar")
    env = apply_profile_env(knobs)
    assert env["EDC_TRANSLATION_PROFILE_ID"] == "sidecar"
    assert env["EDC_TRANSLATION_QUEUE_BACKEND"] == "postgres"
    path = write_profile_env_file(knobs, tmp_path / "profile.env")
    text = path.read_text(encoding="utf-8")
    assert "EDC_TRANSLATION_PROFILE_ID=sidecar" in text


def test_probe_host_inventory_accepts_injected_facts() -> None:
    inv = probe_host_inventory(
        cpu_count=12,
        memory_mb=32000,
        gpu_count=0,
        gpu_vram_mb=0,
        gpu_names=(),
        run_nvidia_smi=False,
    )
    assert inv.cpu_count == 12
    assert inv.memory_mb == 32000
    assert inv.gpu_count == 0


def test_list_modular_profiles_stable() -> None:
    rows = list_modular_profiles()
    assert len(rows) == len(MODULAR_PROFILES)
    assert {r["profile_id"] for r in rows} == set(PROFILE_IDS)


def test_cli_list_profiles() -> None:
    # Capture via main return; stdout is printed — exercise entry point.
    code = cli_main(["list-profiles"])
    assert code == 0


def test_cli_recommend_profile_no_nvidia(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli_main(["recommend-profile", "--intent", "solo", "--no-nvidia-smi"])
    assert code == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["artifact_type"] == "edc_translation_hardware_profile_recommendation"
    assert payload["profile"]["profile_id"] in PROFILE_IDS
    assert "env" in payload
