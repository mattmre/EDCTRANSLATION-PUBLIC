"""Unit tests for multi-machine scale controller (pure logic)."""

from __future__ import annotations

from edc_translation.multi_machine_scale_controller import (
    MachineSlot,
    ScalePolicy,
    apply_actions,
    build_machine_fleet,
    desired_active_machines,
    plan_scale_actions,
    ScaleControllerState,
)


def test_scale_up_when_queue_exceeds_threshold() -> None:
    policy = ScalePolicy(min_machines=1, max_machines=3, scale_up_queue_threshold=5)
    assert desired_active_machines(
        queued=12, running_jobs=0, active_machines=1, seconds_idle=0, policy=policy
    ) >= 2


def test_scale_down_when_idle_and_empty() -> None:
    policy = ScalePolicy(min_machines=1, max_machines=3, scale_down_idle_seconds=5)
    assert (
        desired_active_machines(
            queued=0,
            running_jobs=0,
            active_machines=3,
            seconds_idle=10,
            policy=policy,
        )
        == 1
    )


def test_plan_starts_stopped_and_stops_excess() -> None:
    machines = [
        MachineSlot("m0", "h0", "farm-small", 2, 4096, 2, state="running"),
        MachineSlot("m1", "h1", "farm-small", 2, 4096, 2, state="stopped"),
        MachineSlot("m2", "h2", "farm-small", 2, 4096, 2, state="stopped"),
    ]
    ups = plan_scale_actions(machines, desired_active=3)
    assert [a["action"] for a in ups] == ["start", "start"]
    machines2 = [
        MachineSlot("m0", "h0", "farm-small", 2, 4096, 2, state="running"),
        MachineSlot("m1", "h1", "farm-small", 2, 4096, 2, state="running"),
        MachineSlot("m2", "h2", "farm-small", 2, 4096, 2, state="running", queue_claimed=0),
    ]
    downs = plan_scale_actions(machines2, desired_active=1)
    assert len(downs) == 2
    assert all(a["action"] == "stop" for a in downs)


def test_apply_actions_records_events() -> None:
    fleet = build_machine_fleet(count=3)
    state = ScaleControllerState(machines=fleet, policy=ScalePolicy())
    actions = plan_scale_actions(state.machines, desired_active=2)
    apply_actions(state, actions, now_label="t1")
    assert state.active_count() == 2
    assert any(e["phase"] == "scale_up_start_machine" for e in state.events)


def test_fleet_profiles_tuned_per_inventory() -> None:
    fleet = build_machine_fleet(
        count=2,
        inventories=[
            {"cpu_count": 2, "memory_mb": 2048, "profile_id": "solo-cpu"},
            {"cpu_count": 8, "memory_mb": 16384, "profile_id": "farm-small"},
        ],
    )
    assert fleet[0].profile_id == "solo-cpu"
    assert fleet[1].profile_id == "farm-small"
    assert fleet[1].worker_concurrency >= fleet[0].worker_concurrency


def test_from_mapping_coerces_min_not_above_max() -> None:
    """AEP-ZDA-R1-M001: env typos must not produce min > max fleets."""
    policy = ScalePolicy.from_mapping({"min_machines": 5, "max_machines": 2})
    assert policy.min_machines == 2
    assert policy.max_machines == 2
    desired = desired_active_machines(
        queued=0,
        running_jobs=0,
        active_machines=2,
        seconds_idle=100,
        policy=policy,
    )
    assert desired == 2


def test_from_mapping_caps_absurd_max_machines() -> None:
    """AEP-ZDA-R1-L001: unbounded max from env is capped."""
    policy = ScalePolicy.from_mapping({"max_machines": 10**9})
    assert policy.max_machines == ScalePolicy.MAX_MACHINES_CEILING


def test_desired_clamps_when_raw_policy_min_exceeds_max() -> None:
    """Defense in depth if ScalePolicy is constructed without from_mapping."""
    policy = ScalePolicy(min_machines=5, max_machines=2)
    desired = desired_active_machines(
        queued=0,
        running_jobs=0,
        active_machines=2,
        seconds_idle=100,
        policy=policy,
    )
    assert desired == 2
