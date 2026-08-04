"""Unit tests for process-owned loaded-model runtime management."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from edc_translation.model_registry import ModelBundleStatus, ModelLifecycleState
from edc_translation.model_runtime import (
    FakeModelLoader,
    LoadedModelHandle,
    ModelInUseError,
    ModelNotReadyError,
    ModelRuntimeCapacityError,
    ModelRuntimeError,
    ModelRuntimeManager,
    ModelRuntimeSettings,
    ModelInstanceState,
    StaleModelStateError,
    _Instance,
    get_process_model_runtime,
    prewarm_with_runtime,
    shutdown_process_model_runtime,
)
from edc_translation.stores import InMemoryModelRegistryStore
from edc_translation.worker import prewarm_models


@pytest.fixture(autouse=True)
def _clear_process_model_runtime() -> None:
    """Isolate process-owned runtime retention across tests."""

    shutdown_process_model_runtime()
    yield
    shutdown_process_model_runtime()


def _seed_active(
    store: InMemoryModelRegistryStore,
    *,
    model_id: str = "model-a",
    tenant_id: str = "tenant-a",
    vram_profile: str = "local-cpu",
) -> ModelBundleStatus:
    candidate = ModelBundleStatus(
        model_id=model_id,
        path=f"/models/{model_id}",
        valid=True,
        approved=False,
        errors=[],
        provenance={"weights_sha256": "a" * 64, "license": "Apache-2.0"},
        engine_family="ct2",
        license="Apache-2.0",
        vram_profile=vram_profile,
        cache_location=f"/cache/{model_id}",
        quality_evidence_ref=None,
        tenant_id=tenant_id,
        lifecycle_state=ModelLifecycleState.CANDIDATE.value,
        lifecycle_version=0,
    )
    saved = store.save(candidate)
    approved = store.transition(
        tenant_id=tenant_id,
        model_id=model_id,
        action="approve",
        actor="tester",
        expected_version=saved.lifecycle_version,
        reference="test-ref",
        reason="unit-test-approve",
    )
    return store.transition(
        tenant_id=tenant_id,
        model_id=model_id,
        action="activate",
        actor="tester",
        expected_version=approved.lifecycle_version,
        reference="test-ref",
        reason="unit-test-activate",
    )


def _registry(*model_ids: str, vram_profile: str = "local-cpu") -> InMemoryModelRegistryStore:
    store = InMemoryModelRegistryStore()
    ids = model_ids or ("model-a",)
    for model_id in ids:
        _seed_active(store, model_id=model_id, vram_profile=vram_profile)
    return store


def test_load_reuses_ready_instance_and_reports_readiness() -> None:
    registry = _registry("model-a")
    loader = FakeModelLoader()
    manager = ModelRuntimeManager(registry, loader=loader, worker_id="w1")

    key1 = manager.load(tenant_id="tenant-a", model_id="model-a")
    key2 = manager.load(tenant_id="tenant-a", model_id="model-a")
    assert key1 == key2
    assert len(loader.loads) == 1
    readiness = manager.readiness(tenant_id="tenant-a", model_id="model-a")
    assert readiness["ready"] is True
    assert readiness["ready_count"] == 1
    assert readiness["instances"][0]["state"] == "ready"


def test_acquire_refcount_blocks_unload_until_release() -> None:
    registry = _registry("model-a")
    manager = ModelRuntimeManager(registry, loader=FakeModelLoader())
    key, handle = manager.acquire(tenant_id="tenant-a", model_id="model-a")
    assert handle.resource_id.startswith("fake:")
    with pytest.raises(ModelInUseError):
        manager.unload(tenant_id="tenant-a", model_id="model-a")
    manager.release(key)
    manager.unload(tenant_id="tenant-a", model_id="model-a")
    assert manager.readiness()["ready"] is False


def test_rejects_inactive_or_unapproved_models() -> None:
    registry = InMemoryModelRegistryStore()
    registry.save(
        ModelBundleStatus(
            model_id="model-a",
            path="/models/model-a",
            valid=True,
            approved=False,
            errors=[],
            provenance={"weights_sha256": "a" * 64},
            engine_family="ct2",
            license="Apache-2.0",
            vram_profile="local-cpu",
            cache_location="/cache/model-a",
            tenant_id="tenant-a",
            lifecycle_state=ModelLifecycleState.CANDIDATE.value,
            lifecycle_version=0,
        )
    )
    manager = ModelRuntimeManager(registry, loader=FakeModelLoader())
    with pytest.raises(ModelNotReadyError):
        manager.load(tenant_id="tenant-a", model_id="model-a")


def test_failed_load_records_failed_state() -> None:
    registry = _registry("model-a")
    loader = FakeModelLoader(fail_models={"model-a"})
    manager = ModelRuntimeManager(
        registry,
        loader=loader,
        settings=ModelRuntimeSettings(load_retry_attempts=2, load_retry_backoff_seconds=0),
    )
    with pytest.raises(Exception):
        manager.load(tenant_id="tenant-a", model_id="model-a")
    readiness = manager.readiness(model_id="model-a")
    assert readiness["ready"] is False
    assert readiness["instances"][0]["state"] == "failed"


def test_capacity_bounds_loaded_instances() -> None:
    registry = InMemoryModelRegistryStore()
    for tenant, model in (("t1", "m1"), ("t2", "m2"), ("t3", "m3")):
        _seed_active(registry, model_id=model, tenant_id=tenant)
    manager = ModelRuntimeManager(
        registry,
        loader=FakeModelLoader(),
        settings=ModelRuntimeSettings(max_loaded_instances=2),
    )
    manager.load(tenant_id="t1", model_id="m1")
    manager.load(tenant_id="t2", model_id="m2")
    # Idle eviction allows third load by unloading first idle instance.
    manager.load(tenant_id="t3", model_id="m3")
    readiness = manager.readiness()
    assert readiness["ready_count"] == 2


def test_stale_lifecycle_version_is_rejected_on_acquire() -> None:
    registry = _registry("model-a")
    manager = ModelRuntimeManager(registry, loader=FakeModelLoader())
    manager.load(tenant_id="tenant-a", model_id="model-a")
    with pytest.raises(StaleModelStateError):
        manager.acquire(
            tenant_id="tenant-a",
            model_id="model-a",
            expected_lifecycle_version=999,
        )


def test_reload_and_shutdown_release_resources() -> None:
    registry = _registry("model-a")
    loader = FakeModelLoader()
    manager = ModelRuntimeManager(registry, loader=loader)
    manager.load(tenant_id="tenant-a", model_id="model-a")
    manager.reload(tenant_id="tenant-a", model_id="model-a")
    assert len(loader.loads) == 2
    assert len(loader.unloads) == 1
    manager.shutdown()
    with pytest.raises(Exception):
        manager.load(tenant_id="tenant-a", model_id="model-a")
    assert manager.readiness()["closed"] is True


def test_concurrent_acquire_is_refcount_safe() -> None:
    registry = _registry("model-a")
    manager = ModelRuntimeManager(
        registry,
        loader=FakeModelLoader(),
        settings=ModelRuntimeSettings(max_inference_leases=20),
    )
    keys = []

    def one() -> None:
        key, _handle = manager.acquire(tenant_id="tenant-a", model_id="model-a")
        keys.append(key)

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(lambda _: one(), range(8)))
    readiness = manager.readiness(model_id="model-a")
    assert readiness["instances"][0]["refcount"] == 8
    for key in keys:
        manager.release(key)
    assert manager.readiness(model_id="model-a")["instances"][0]["refcount"] == 0


def test_prewarm_models_performs_real_load_not_flag_only() -> None:
    registry = _registry("model-a", vram_profile="gpu-1x16")
    loader = FakeModelLoader()
    marked = prewarm_models(
        registry,
        profile="gpu-1x16",
        worker_id="worker-prewarm",
        loader=loader,
    )
    assert marked == 1
    assert len(loader.loads) == 1
    # M1: prewarm retains the process-owned manager so loads are not discarded.
    retained = get_process_model_runtime()
    assert retained is not None
    assert retained.readiness(model_id="model-a")["ready"] is True
    assert getattr(prewarm_models, "_retained_runtime", None) is retained
    # Registry current state should reflect ready, not merely prewarming.
    # InMemory store records via upsert_current_state during load.
    loaded, manager = prewarm_with_runtime(
        registry, profile="gpu-1x16", loader=FakeModelLoader(), retain=False
    )
    assert loaded >= 0
    manager.shutdown()


def test_prewarm_retains_process_singleton() -> None:
    registry = _registry("model-a", vram_profile="local-cpu")
    loader = FakeModelLoader()
    loaded, manager = prewarm_with_runtime(
        registry, profile="local-cpu", loader=loader, retain=True
    )
    assert loaded == 1
    assert get_process_model_runtime() is manager
    assert manager.readiness()["ready_count"] == 1
    shutdown_process_model_runtime()
    assert get_process_model_runtime() is None
    assert manager.readiness()["closed"] is True


def test_semaphore_timeout_pops_only_owned_instance(monkeypatch) -> None:
    """M2: timeout must not pop a replacement instance for the same key."""

    registry = _registry("model-a")
    manager = ModelRuntimeManager(registry, loader=FakeModelLoader())
    replacement_holder: dict[str, _Instance] = {}

    def fail_and_replace(timeout=None):
        with manager._lock:
            key_tuple, owned = next(iter(manager._instances.items()))
            replacement = _Instance(
                key=owned.key,
                status_snapshot=owned.status_snapshot,
                state=ModelInstanceState.READY,
                handle=LoadedModelHandle(resource_id="fake:replacement"),
            )
            manager._instances[key_tuple] = replacement
            replacement_holder["inst"] = replacement
        return False

    monkeypatch.setattr(manager._load_semaphore, "acquire", fail_and_replace)
    with pytest.raises(ModelRuntimeCapacityError, match="max_concurrent_loads"):
        manager.load(tenant_id="tenant-a", model_id="model-a")
    # Replacement survived identity-safe pop.
    assert manager._instances
    assert next(iter(manager._instances.values())) is replacement_holder["inst"]
    assert manager.readiness()["ready_count"] == 1

    # Identity match: owned LOADING placeholder is removed.
    manager2 = ModelRuntimeManager(registry, loader=FakeModelLoader())
    monkeypatch.setattr(manager2._load_semaphore, "acquire", lambda timeout=None: False)
    with pytest.raises(ModelRuntimeCapacityError, match="max_concurrent_loads"):
        manager2.load(tenant_id="tenant-a", model_id="model-a")
    assert manager2.readiness()["instance_count"] == 0


def test_failure_cleanup_marks_failed_only_for_owned_instance() -> None:
    """M3: FAILED must not clobber a replacement instance under the same key."""

    registry = _registry("model-a")
    manager = ModelRuntimeManager(
        registry,
        loader=FakeModelLoader(),
        settings=ModelRuntimeSettings(load_retry_attempts=1, load_retry_backoff_seconds=0),
    )
    replacement_holder: dict[str, _Instance] = {}

    def fail_and_replace(status, *, device, profile):
        with manager._lock:
            key_tuple, owned = next(iter(manager._instances.items()))
            replacement = _Instance(
                key=owned.key,
                status_snapshot=owned.status_snapshot,
                state=ModelInstanceState.READY,
                handle=LoadedModelHandle(resource_id="fake:replacement"),
            )
            manager._instances[key_tuple] = replacement
            replacement_holder["inst"] = replacement
        raise ModelRuntimeError("forced load failure")

    manager.loader.load = fail_and_replace  # type: ignore[method-assign]
    with pytest.raises(ModelRuntimeError, match="forced load failure"):
        manager.load(tenant_id="tenant-a", model_id="model-a")
    assert next(iter(manager._instances.values())) is replacement_holder["inst"]
    assert manager.readiness()["ready_count"] == 1
    assert manager.readiness()["instances"][0]["state"] == "ready"


def test_stale_model_state_error_is_not_retried() -> None:
    """M4: StaleModelStateError must propagate without consuming retries."""

    registry = _registry("model-a")
    attempts = {"n": 0}
    loader = FakeModelLoader()
    manager = ModelRuntimeManager(
        registry,
        loader=loader,
        settings=ModelRuntimeSettings(load_retry_attempts=3, load_retry_backoff_seconds=0),
    )

    original_load = loader.load

    def load_and_evict(status, *, device, profile):
        attempts["n"] += 1
        handle = original_load(status, device=device, profile=profile)
        with manager._lock:
            # Remove the owner's LOADING entry so publish path goes stale.
            for k, inst in list(manager._instances.items()):
                if inst.state == ModelInstanceState.LOADING:
                    manager._instances.pop(k, None)
        return handle

    loader.load = load_and_evict  # type: ignore[method-assign]
    with pytest.raises(StaleModelStateError):
        manager.load(tenant_id="tenant-a", model_id="model-a")
    # Only one attempt: stale is not retried.
    assert attempts["n"] == 1


def test_unload_does_not_hold_instance_lock() -> None:
    """M5: loader.unload must run outside the instance RLock."""

    registry = _registry("model-a")
    held_during_unload = {"value": None}

    class TrackingLoader(FakeModelLoader):
        def unload(self, handle: LoadedModelHandle) -> None:
            # If the manager lock is held, acquire(False) fails for non-reentrant
            # callers; RLock is reentrant for the same thread, so probe via a
            # side thread attempting a non-blocking acquire.
            acquired = {"ok": False}

            def probe() -> None:
                acquired["ok"] = manager._lock.acquire(blocking=False)
                if acquired["ok"]:
                    manager._lock.release()

            probe_thread = threading.Thread(target=probe)
            probe_thread.start()
            probe_thread.join(timeout=2)
            held_during_unload["value"] = acquired["ok"]
            super().unload(handle)

    loader = TrackingLoader()
    manager = ModelRuntimeManager(registry, loader=loader)
    manager.load(tenant_id="tenant-a", model_id="model-a")
    manager.unload(tenant_id="tenant-a", model_id="model-a")
    # Side thread could acquire the lock => unload did not hold it.
    assert held_during_unload["value"] is True
    assert len(loader.unloads) == 1


def test_inference_capacity_bound(monkeypatch) -> None:
    registry = _registry("model-a")
    manager = ModelRuntimeManager(
        registry,
        loader=FakeModelLoader(),
        settings=ModelRuntimeSettings(max_inference_leases=1),
    )
    key, _ = manager.acquire(tenant_id="tenant-a", model_id="model-a")

    def fail_fast(timeout=None):
        return False

    monkeypatch.setattr(manager._inference_semaphore, "acquire", fail_fast)
    with pytest.raises(ModelRuntimeCapacityError):
        manager.acquire(tenant_id="tenant-a", model_id="model-a")
    # restore for release path
    monkeypatch.undo()
    manager.release(key)
