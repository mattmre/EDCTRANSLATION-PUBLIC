"""Multi-machine scale controller (pure decision logic).

Decides how many machine slots should be active given queue depth and idle
time. Used by the multi-machine Docker/kind simulation beds and unit tests
without requiring live VMs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, ClassVar, Mapping, Sequence


@dataclass(frozen=True)
class MachineSlot:
    """One provisioned machine (VM / container host / node)."""

    machine_id: str
    hostname: str
    profile_id: str
    cpu_count: int
    memory_mb: int
    worker_concurrency: int
    state: str = "stopped"  # stopped | starting | running | draining
    queue_claimed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScalePolicy:
    """Admin/tuning knobs for multi-machine autoscale."""

    min_machines: int = 1
    max_machines: int = 3
    scale_up_queue_threshold: int = 5
    scale_up_step: int = 1
    scale_down_idle_seconds: float = 8.0
    jobs_per_machine_target: int = 20

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    # Hard ceiling for admin/env tuning so a typo cannot request absurd fleets.
    MAX_MACHINES_CEILING: ClassVar[int] = 64

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any] | None) -> ScalePolicy:
        raw = raw or {}
        min_machines = max(0, int(raw.get("min_machines", 1)))
        max_machines = max(1, int(raw.get("max_machines", 3)))
        max_machines = min(max_machines, cls.MAX_MACHINES_CEILING)
        # Keep [min, max] coherent: min must not exceed max (AEP-ZDA-R1-M001).
        if min_machines > max_machines:
            min_machines = max_machines
        return cls(
            min_machines=min_machines,
            max_machines=max_machines,
            scale_up_queue_threshold=max(1, int(raw.get("scale_up_queue_threshold", 5))),
            scale_up_step=max(1, int(raw.get("scale_up_step", 1))),
            scale_down_idle_seconds=float(raw.get("scale_down_idle_seconds", 8.0)),
            jobs_per_machine_target=max(1, int(raw.get("jobs_per_machine_target", 20))),
        )


@dataclass
class ScaleControllerState:
    """Mutable controller view for simulation."""

    machines: list[MachineSlot] = field(default_factory=list)
    policy: ScalePolicy = field(default_factory=ScalePolicy)
    queued: int = 0
    running: int = 0
    succeeded: int = 0
    seconds_idle: float = 0.0
    events: list[dict[str, Any]] = field(default_factory=list)

    def active_count(self) -> int:
        return sum(1 for m in self.machines if m.state in {"starting", "running", "draining"})

    def running_count(self) -> int:
        return sum(1 for m in self.machines if m.state == "running")

    def to_dict(self) -> dict[str, Any]:
        return {
            "machines": [m.to_dict() for m in self.machines],
            "policy": self.policy.to_dict(),
            "queued": self.queued,
            "running": self.running,
            "succeeded": self.succeeded,
            "seconds_idle": self.seconds_idle,
            "active_count": self.active_count(),
            "events": list(self.events),
        }


def desired_active_machines(
    *,
    queued: int,
    running_jobs: int,
    active_machines: int,
    seconds_idle: float,
    policy: ScalePolicy,
) -> int:
    """Return desired active machine count (min..max) for this observation."""

    backlog = max(0, int(queued) + int(running_jobs))
    active = max(0, int(active_machines))
    desired = max(policy.min_machines, active)

    # Scale up: backlog at/above threshold → add machines (at least one step).
    if backlog >= policy.scale_up_queue_threshold:
        by_target = max(
            policy.min_machines,
            (backlog + policy.jobs_per_machine_target - 1)
            // policy.jobs_per_machine_target,
        )
        # Always allow at least +step when threshold is hit, even if target math
        # still equals min (small fleets / high jobs_per_machine_target).
        by_target = max(by_target, active + policy.scale_up_step)
        by_target = min(policy.max_machines, by_target)
        if by_target > active:
            desired = min(by_target, active + policy.scale_up_step)

    # Scale down: idle long enough and no backlog.
    if backlog == 0 and seconds_idle >= policy.scale_down_idle_seconds:
        desired = policy.min_machines

    # Clamp into [lo, hi]. max_machines is the hard ceiling; if a raw ScalePolicy
    # was built with min > max (bypass of from_mapping), collapse min to max.
    hi = max(0, int(policy.max_machines))
    lo = min(max(0, int(policy.min_machines)), hi)
    return max(lo, min(hi, desired))


def plan_scale_actions(
    machines: Sequence[MachineSlot],
    *,
    desired_active: int,
) -> list[dict[str, Any]]:
    """Plan start/stop actions to reach desired_active machines."""

    ordered = list(machines)
    active = [m for m in ordered if m.state in {"starting", "running", "draining"}]
    stopped = [m for m in ordered if m.state == "stopped"]
    actions: list[dict[str, Any]] = []

    if len(active) < desired_active:
        need = desired_active - len(active)
        for machine in stopped[:need]:
            actions.append(
                {
                    "action": "start",
                    "machine_id": machine.machine_id,
                    "hostname": machine.hostname,
                    "profile_id": machine.profile_id,
                }
            )
    elif len(active) > desired_active:
        # Prefer stopping machines with zero claims first (newest last started).
        stoppable = sorted(
            active,
            key=lambda m: (m.queue_claimed, m.machine_id),
            reverse=False,
        )
        excess = len(active) - desired_active
        for machine in stoppable[:excess]:
            actions.append(
                {
                    "action": "stop",
                    "machine_id": machine.machine_id,
                    "hostname": machine.hostname,
                    "profile_id": machine.profile_id,
                }
            )
    return actions


def apply_actions(
    state: ScaleControllerState,
    actions: Sequence[Mapping[str, Any]],
    *,
    now_label: str,
) -> ScaleControllerState:
    """Return a new state with start/stop actions applied (simulation)."""

    by_id = {m.machine_id: m for m in state.machines}
    for action in actions:
        mid = str(action["machine_id"])
        machine = by_id.get(mid)
        if machine is None:
            continue
        if action["action"] == "start" and machine.state == "stopped":
            by_id[mid] = MachineSlot(
                **{**machine.to_dict(), "state": "running"}
            )
            state.events.append(
                {
                    "t": now_label,
                    "phase": "scale_up_start_machine",
                    "machine_id": mid,
                    "hostname": machine.hostname,
                    "profile_id": machine.profile_id,
                }
            )
        elif action["action"] == "stop" and machine.state in {
            "running",
            "starting",
            "draining",
        }:
            by_id[mid] = MachineSlot(
                **{**machine.to_dict(), "state": "stopped", "queue_claimed": 0}
            )
            state.events.append(
                {
                    "t": now_label,
                    "phase": "scale_down_stop_machine",
                    "machine_id": mid,
                    "hostname": machine.hostname,
                    "profile_id": machine.profile_id,
                }
            )
    state.machines = [by_id[m.machine_id] for m in state.machines]
    return state


def build_machine_fleet(
    *,
    count: int,
    inventories: Sequence[Mapping[str, Any]] | None = None,
    default_profile_id: str = "farm-small",
) -> list[MachineSlot]:
    """Create stopped machine slots with per-host profile recommendations."""

    from edc_translation.hardware_profiles import (
        HostInventory,
        recommend_profile,
    )

    slots: list[MachineSlot] = []
    for index in range(max(1, count)):
        inv_raw = {}
        if inventories and index < len(inventories):
            inv_raw = dict(inventories[index])
        inventory = HostInventory(
            cpu_count=int(inv_raw.get("cpu_count", 2 + index)),
            memory_mb=int(inv_raw.get("memory_mb", 4096 + 1024 * index)),
            gpu_count=int(inv_raw.get("gpu_count", 0)),
            gpu_vram_mb=int(inv_raw.get("gpu_vram_mb", 0)),
            gpu_names=tuple(inv_raw.get("gpu_names", ()) or ()),
        )
        rec = recommend_profile(
            inventory,
            intent="farm",
            override_profile_id=str(inv_raw.get("profile_id") or default_profile_id),
        )
        knobs = rec.get("profile") or rec.get("knobs") or {}
        slots.append(
            MachineSlot(
                machine_id=f"machine-{index}",
                hostname=f"mm-host-{index}",
                profile_id=str(knobs.get("profile_id") or default_profile_id),
                cpu_count=inventory.cpu_count,
                memory_mb=inventory.memory_mb,
                worker_concurrency=int(knobs.get("worker_concurrency") or 2),
                state="stopped",
            )
        )
    return slots
