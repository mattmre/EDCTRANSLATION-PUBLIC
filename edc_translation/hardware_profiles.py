"""Hardware inventory probes and modular profile recommendations (ET-C1/C2/C4).

Pure recommendation logic accepts injected inventories so unit tests never
require a real GPU. Live probes use stdlib + optional nvidia-smi and fail closed
when facts are unknown.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping


PROFILE_IDS = (
    "solo-cpu",
    "solo-gpu",
    "sidecar",
    "dense-spark-share",
    "dense-spark-dedicated",
    "farm-small",
    "farm-large",
)


@dataclass(frozen=True)
class HostInventory:
    """Facts about the host used for profile recommendation."""

    cpu_count: int
    memory_mb: int
    gpu_count: int = 0
    gpu_vram_mb: int = 0
    gpu_names: tuple[str, ...] = ()
    probe_errors: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProfileKnobs:
    """Modular knobs applied to workers / footprint / lease budget."""

    profile_id: str
    worker_replicas: int
    max_loaded_models: int
    worker_concurrency: int
    lease_ttl_seconds: int
    lease_heartbeat_seconds: int
    batch_spans: int
    queue_backend: str
    keda_enabled: bool
    keda_max_replicas: int
    footprint_mode: str
    footprint_gpu_limit: str
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Static modular profiles (ET-C4). Caps are conservative defaults.
MODULAR_PROFILES: dict[str, ProfileKnobs] = {
    "solo-cpu": ProfileKnobs(
        profile_id="solo-cpu",
        worker_replicas=1,
        max_loaded_models=1,
        worker_concurrency=2,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=8,
        queue_backend="postgres",
        keda_enabled=False,
        keda_max_replicas=1,
        footprint_mode="share",
        footprint_gpu_limit="0",
        notes=("Single-machine CPU translation; no GPU assumed.",),
    ),
    "solo-gpu": ProfileKnobs(
        profile_id="solo-gpu",
        worker_replicas=1,
        max_loaded_models=1,
        worker_concurrency=4,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=16,
        queue_backend="postgres",
        keda_enabled=False,
        keda_max_replicas=1,
        footprint_mode="dedicated",
        footprint_gpu_limit="1",
        notes=("Single-machine GPU; one loaded model cap by default.",),
    ),
    "sidecar": ProfileKnobs(
        profile_id="sidecar",
        worker_replicas=1,
        max_loaded_models=1,
        worker_concurrency=2,
        lease_ttl_seconds=600,
        lease_heartbeat_seconds=200,
        batch_spans=8,
        queue_backend="postgres",
        keda_enabled=False,
        keda_max_replicas=1,
        footprint_mode="share",
        footprint_gpu_limit="0",
        notes=("Peer-app attach (EDCOMMANDER-class); minimal knobs.",),
    ),
    "dense-spark-share": ProfileKnobs(
        profile_id="dense-spark-share",
        worker_replicas=1,
        max_loaded_models=1,
        worker_concurrency=2,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=8,
        queue_backend="postgres",
        keda_enabled=False,
        keda_max_replicas=1,
        footprint_mode="share",
        footprint_gpu_limit="1",
        notes=("Coexist on DGX Spark-class multi-tenant GPU; KEDA off.",),
    ),
    "dense-spark-dedicated": ProfileKnobs(
        profile_id="dense-spark-dedicated",
        worker_replicas=2,
        max_loaded_models=1,
        worker_concurrency=4,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=16,
        queue_backend="postgres",
        keda_enabled=False,
        keda_max_replicas=2,
        footprint_mode="dedicated",
        footprint_gpu_limit="1",
        notes=("Own Spark partition/node for throughput; still one model cap.",),
    ),
    "farm-small": ProfileKnobs(
        profile_id="farm-small",
        worker_replicas=2,
        max_loaded_models=1,
        worker_concurrency=4,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=16,
        queue_backend="kafka",
        keda_enabled=True,
        keda_max_replicas=4,
        footprint_mode="share",
        footprint_gpu_limit="0",
        notes=("Multi-worker farm starter; lag scale capped at 4.",),
    ),
    "farm-large": ProfileKnobs(
        profile_id="farm-large",
        worker_replicas=4,
        max_loaded_models=1,
        worker_concurrency=8,
        lease_ttl_seconds=900,
        lease_heartbeat_seconds=300,
        batch_spans=32,
        queue_backend="kafka",
        keda_enabled=True,
        keda_max_replicas=16,
        footprint_mode="share",
        footprint_gpu_limit="0",
        notes=("Larger farm; operator must still prove multi-host (Wave E).",),
    ),
}


def get_modular_profile(profile_id: str) -> ProfileKnobs:
    key = (profile_id or "").strip().lower()
    if key not in MODULAR_PROFILES:
        known = ", ".join(PROFILE_IDS)
        raise ValueError(f"unknown profile_id {profile_id!r}; known: {known}")
    return MODULAR_PROFILES[key]


def list_modular_profiles() -> list[dict[str, Any]]:
    return [MODULAR_PROFILES[pid].to_dict() for pid in PROFILE_IDS]


def probe_host_inventory(
    *,
    cpu_count: int | None = None,
    memory_mb: int | None = None,
    gpu_count: int | None = None,
    gpu_vram_mb: int | None = None,
    gpu_names: tuple[str, ...] | None = None,
    run_nvidia_smi: bool = True,
) -> HostInventory:
    """Build a host inventory. Injected fields skip live probes (for tests)."""

    errors: list[str] = []

    if cpu_count is None:
        detected = os.cpu_count()
        if detected is None or detected < 1:
            errors.append("cpu_count_unknown")
            cpu_count = 1
        else:
            cpu_count = int(detected)

    if memory_mb is None:
        memory_mb, mem_err = _probe_memory_mb()
        if mem_err:
            errors.append(mem_err)

    names: tuple[str, ...] = gpu_names if gpu_names is not None else ()
    if gpu_count is None or gpu_vram_mb is None or gpu_names is None:
        if run_nvidia_smi:
            g_count, g_vram, g_names, g_err = _probe_nvidia_smi()
            if g_err:
                errors.append(g_err)
            if gpu_count is None:
                gpu_count = g_count
            if gpu_vram_mb is None:
                gpu_vram_mb = g_vram
            if gpu_names is None:
                names = g_names
        else:
            if gpu_count is None:
                gpu_count = 0
            if gpu_vram_mb is None:
                gpu_vram_mb = 0
            if gpu_names is None:
                names = ()

    return HostInventory(
        cpu_count=max(1, int(cpu_count)),
        memory_mb=max(256, int(memory_mb or 1024)),
        gpu_count=max(0, int(gpu_count or 0)),
        gpu_vram_mb=max(0, int(gpu_vram_mb or 0)),
        gpu_names=tuple(names),
        probe_errors=tuple(errors),
    )


def recommend_profile(
    inventory: HostInventory,
    *,
    intent: str = "solo",
    override_profile_id: str | None = None,
) -> dict[str, Any]:
    """Recommend a modular profile from inventory.

    Manual override always wins when the id is known. Unknown inventory that
    would force a GPU profile without GPU fails closed to solo-cpu.
    """

    intent_norm = (intent or "solo").strip().lower()
    notes: list[str] = []

    if override_profile_id:
        base = get_modular_profile(override_profile_id)
        knobs = _scale_knobs_to_inventory(base, inventory)
        notes.append(f"manual_override={override_profile_id}")
        # Honesty: override still wins on profile_id, but surface GPU clamp.
        gpu_profiles = {
            "solo-gpu",
            "dense-spark-share",
            "dense-spark-dedicated",
        }
        if base.profile_id in gpu_profiles and inventory.gpu_count < 1:
            notes.append(
                "override_gpu_profile_without_gpu: footprint_gpu_limit clamped to 0"
            )
            # Keep override id (manual wins) but mark fail_closed for honesty.
            return _recommendation_payload(
                knobs=knobs,
                inventory=inventory,
                intent=intent_norm,
                selected_reason="manual_override_gpu_without_gpu_clamped",
                extra_notes=tuple(notes),
                fail_closed=True,
            )
        return _recommendation_payload(
            knobs=knobs,
            inventory=inventory,
            intent=intent_norm,
            selected_reason="manual_override",
            extra_notes=tuple(notes),
            fail_closed=False,
        )

    if intent_norm in {"farm", "farm-small"}:
        knobs = get_modular_profile("farm-small")
        reason = "intent_farm_small"
    elif intent_norm in {"farm-large", "large-farm"}:
        knobs = get_modular_profile("farm-large")
        reason = "intent_farm_large"
    elif intent_norm in {"sidecar", "peer"}:
        knobs = get_modular_profile("sidecar")
        reason = "intent_sidecar"
    elif intent_norm in {"spark-share", "dense-spark-share", "share"}:
        if inventory.gpu_count < 1:
            knobs = get_modular_profile("solo-cpu")
            reason = "fail_closed_no_gpu_for_spark_share"
            notes.append("requested dense-spark-share without GPU; selected solo-cpu")
        else:
            knobs = get_modular_profile("dense-spark-share")
            reason = "intent_spark_share"
    elif intent_norm in {"spark-dedicated", "dense-spark-dedicated", "dedicated"}:
        if inventory.gpu_count < 1:
            knobs = get_modular_profile("solo-cpu")
            reason = "fail_closed_no_gpu_for_spark_dedicated"
            notes.append("requested dense-spark-dedicated without GPU; selected solo-cpu")
        else:
            knobs = get_modular_profile("dense-spark-dedicated")
            reason = "intent_spark_dedicated"
    else:
        # SOLO auto-tune
        knobs, reason, auto_notes = _solo_autotune(inventory)
        notes.extend(auto_notes)

    knobs = _scale_knobs_to_inventory(knobs, inventory)
    return _recommendation_payload(
        knobs=knobs,
        inventory=inventory,
        intent=intent_norm,
        selected_reason=reason,
        extra_notes=tuple(notes),
        fail_closed="fail_closed" in reason,
    )


def apply_profile_env(knobs: ProfileKnobs) -> dict[str, str]:
    """Map knobs to environment variables used by worker/runtime (documentation + export)."""

    return {
        "EDC_TRANSLATION_PROFILE_ID": knobs.profile_id,
        "EDC_TRANSLATION_WORKER_REPLICAS": str(knobs.worker_replicas),
        "EDC_TRANSLATION_MAX_LOADED_MODELS": str(knobs.max_loaded_models),
        "EDC_TRANSLATION_WORKER_CONCURRENCY": str(knobs.worker_concurrency),
        "EDC_TRANSLATION_LEASE_TTL_SECONDS": str(knobs.lease_ttl_seconds),
        "EDC_TRANSLATION_LEASE_HEARTBEAT_SECONDS": str(knobs.lease_heartbeat_seconds),
        "EDC_TRANSLATION_BATCH_SPANS": str(knobs.batch_spans),
        "EDC_TRANSLATION_QUEUE_BACKEND": knobs.queue_backend,
        "EDC_TRANSLATION_KEDA_ENABLED": "true" if knobs.keda_enabled else "false",
        "EDC_TRANSLATION_KEDA_MAX_REPLICAS": str(knobs.keda_max_replicas),
        "EDC_TRANSLATION_FOOTPRINT_MODE": knobs.footprint_mode,
        "EDC_TRANSLATION_FOOTPRINT_GPU_LIMIT": knobs.footprint_gpu_limit,
    }


def write_profile_env_file(knobs: ProfileKnobs, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{k}={v}" for k, v in apply_profile_env(knobs).items()]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def recommendation_to_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _solo_autotune(inventory: HostInventory) -> tuple[ProfileKnobs, str, list[str]]:
    notes: list[str] = []
    if inventory.gpu_count >= 1 and inventory.gpu_vram_mb >= 4096:
        base = get_modular_profile("solo-gpu")
        reason = "solo_autotune_gpu"
        notes.append(
            f"gpu_count={inventory.gpu_count} vram_mb={inventory.gpu_vram_mb}"
        )
    else:
        base = get_modular_profile("solo-cpu")
        reason = "solo_autotune_cpu"
        if inventory.gpu_count >= 1 and inventory.gpu_vram_mb < 4096:
            notes.append("gpu present but vram_mb < 4096; fail closed to solo-cpu caps")
            reason = "solo_autotune_cpu_low_vram"
        if "cpu_count_unknown" in inventory.probe_errors:
            notes.append("cpu probe incomplete; conservative solo-cpu")
    return base, reason, notes


def _scale_knobs_to_inventory(knobs: ProfileKnobs, inventory: HostInventory) -> ProfileKnobs:
    """Tighten concurrency/replicas to host capacity without exceeding profile caps."""

    cpu = max(1, inventory.cpu_count)
    # concurrency never exceeds cpu*2 and never exceeds profile default
    concurrency = min(knobs.worker_concurrency, max(1, cpu))
    if knobs.profile_id.startswith("farm"):
        # farm replicas: at most cpu//2, at least 1, at most profile default
        replicas = min(knobs.worker_replicas, max(1, cpu // 2))
    else:
        replicas = min(knobs.worker_replicas, 1 if knobs.profile_id.startswith("solo") or knobs.profile_id == "sidecar" else knobs.worker_replicas)
        if knobs.profile_id in {"dense-spark-dedicated"}:
            replicas = min(knobs.worker_replicas, max(1, min(2, cpu // 2 or 1)))

    # Memory floor: if < 4GiB, force concurrency 1 and batch 4
    batch = knobs.batch_spans
    if inventory.memory_mb < 4096:
        concurrency = 1
        batch = min(batch, 4)

    # GPU footprint: never claim GPU if inventory has none
    gpu_limit = knobs.footprint_gpu_limit
    max_models = knobs.max_loaded_models
    if inventory.gpu_count < 1:
        gpu_limit = "0"
        if knobs.profile_id in {"solo-gpu", "dense-spark-share", "dense-spark-dedicated"}:
            # already fail-closed in recommend for spark; still clamp
            max_models = 1

    return ProfileKnobs(
        profile_id=knobs.profile_id,
        worker_replicas=replicas,
        max_loaded_models=max_models,
        worker_concurrency=concurrency,
        lease_ttl_seconds=knobs.lease_ttl_seconds,
        lease_heartbeat_seconds=knobs.lease_heartbeat_seconds,
        batch_spans=batch,
        queue_backend=knobs.queue_backend,
        keda_enabled=knobs.keda_enabled,
        keda_max_replicas=knobs.keda_max_replicas,
        footprint_mode=knobs.footprint_mode,
        footprint_gpu_limit=gpu_limit,
        notes=knobs.notes,
    )


def _recommendation_payload(
    *,
    knobs: ProfileKnobs,
    inventory: HostInventory,
    intent: str,
    selected_reason: str,
    extra_notes: tuple[str, ...] = (),
    fail_closed: bool,
) -> dict[str, Any]:
    all_notes = list(knobs.notes) + list(extra_notes)
    return {
        "artifact_type": "edc_translation_hardware_profile_recommendation",
        "intent": intent,
        "selected_reason": selected_reason,
        "fail_closed": fail_closed,
        "inventory": inventory.to_dict(),
        "profile": knobs.to_dict(),
        "env": apply_profile_env(knobs),
        "notes": all_notes,
        "known_profiles": list(PROFILE_IDS),
    }


def _probe_memory_mb() -> tuple[int, str | None]:
    try:
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            text = meminfo.read_text(encoding="utf-8", errors="replace")
            match = re.search(r"^MemTotal:\s+(\d+)\s+kB", text, re.MULTILINE)
            if match:
                return max(256, int(match.group(1)) // 1024), None
    except OSError as exc:
        return 1024, f"memory_probe_failed:{exc}"
    return 1024, "memory_probe_unavailable"


def _probe_nvidia_smi() -> tuple[int, int, tuple[str, ...], str | None]:
    smi = shutil.which("nvidia-smi")
    if not smi:
        return 0, 0, (), None
    try:
        proc = subprocess.run(
            [
                smi,
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 0, 0, (), f"nvidia_smi_failed:{exc}"
    if proc.returncode != 0:
        return 0, 0, (), f"nvidia_smi_exit_{proc.returncode}"
    names: list[str] = []
    vrams: list[int] = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            names.append(parts[0])
            try:
                vrams.append(int(float(parts[1])))
            except ValueError:
                vrams.append(0)
    if not names:
        return 0, 0, (), "nvidia_smi_empty"
    return len(names), max(vrams) if vrams else 0, tuple(names), None
