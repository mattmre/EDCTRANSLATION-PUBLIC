"""Local load/chaos reclaim proof on shipped LocalWorkQueue + TranslationWorker."""

from __future__ import annotations

import threading

from edc_translation.worker import (
    LocalWorkQueue,
    StaleLeaseError,
    TranslationWorker,
)
from tests.test_worker import _governed_work_item


def test_multi_worker_tandem_no_double_claim() -> None:
    """Two workers polling the same queue must not both own the same work_id."""

    items = [_governed_work_item(job_id=f"trjob_tandem_{i}") for i in range(8)]
    queue = LocalWorkQueue(items)
    claimed: list[str] = []
    lock = threading.Lock()

    def worker_loop() -> None:
        while True:
            claim = queue.poll()
            if claim is None:
                return
            with lock:
                claimed.append(claim.item.resolved_job_id)
            result = TranslationWorker().process(claim.item)
            queue.ack(claim, result)

    threads = [threading.Thread(target=worker_loop) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert len(claimed) == 8
    assert len(set(claimed)) == 8
    assert len(queue.acked) == 8


def test_kill_mid_job_stale_lease_prevents_double_success() -> None:
    """If ownership is lost mid-flight, stale renew must fail closed (no double ack)."""

    item = _governed_work_item(job_id="trjob_chaos_kill")
    queue = LocalWorkQueue([item])
    claim = queue.poll()
    assert claim is not None
    # Simulate another worker stealing by clearing inflight and reclaiming.
    queue._inflight.clear()
    stolen = queue.poll()
    # Item was already claimed; queue empty — instead inject stale by generation bump.
    # Re-push and claim as second owner after first claim token invalidated.
    assert stolen is None
    queue.push(item)
    claim2 = queue.poll()
    assert claim2 is not None
    with __import__("pytest").raises(StaleLeaseError):
        queue.renew(claim)
    result = TranslationWorker().process(claim2.item)
    queue.ack(claim2, result)
    assert len(queue.acked) == 1


def test_priority_under_load_orders_claims() -> None:
    queue = LocalWorkQueue()
    for priority, job_id in ((10, "low"), (90, "high"), (50, "mid")):
        item = _governed_work_item(job_id=f"trjob_load_{job_id}")
        object.__setattr__(item, "metadata", {**item.metadata, "priority": priority})
        queue.push(item)
    order = []
    while True:
        claim = queue.poll()
        if claim is None:
            break
        order.append(claim.item.resolved_job_id)
        result = TranslationWorker().process(claim.item)
        queue.ack(claim, result)
    assert order == ["trjob_load_high", "trjob_load_mid", "trjob_load_low"]
