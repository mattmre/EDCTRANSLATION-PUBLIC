"""Process-owned loaded-model runtime manager.

Consumes only active, approved, tenant-bound registry state. Performs a real
load during prewarm via an injectable loader (fake loaders for tests; optional
CT2/native loaders when paths are operator-approved). Does not download models
or approve licenses.

Lease/refcount prevents unload of in-use instances. Lifecycle states reflect
actual load outcomes (loading/ready/failed/unloaded), not optimistic flags.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any, Protocol

from edc_translation.model_registry import ModelBundleStatus
from edc_translation.stores import ModelRegistryStore


class ModelInstanceState(str, Enum):
    LOADING = "loading"
    READY = "ready"
    FAILED = "failed"
    UNLOADED = "unloaded"


class ModelRuntimeError(RuntimeError):
    """Base error for process-owned model runtime operations."""

    code = "model_runtime_error"


class ModelNotReadyError(ModelRuntimeError):
    code = "model_not_ready"


class ModelRuntimeCapacityError(ModelRuntimeError):
    code = "model_runtime_capacity"


class ModelInUseError(ModelRuntimeError):
    code = "model_in_use"


class StaleModelStateError(ModelRuntimeError):
    code = "stale_model_state"


@dataclass(frozen=True, slots=True)
class ModelInstanceKey:
    """Identity of one process-owned model instance."""

    tenant_id: str
    model_id: str
    lifecycle_version: int
    device: str
    profile: str

    def as_tuple(self) -> tuple[str, str, int, str, str]:
        return (
            self.tenant_id,
            self.model_id,
            int(self.lifecycle_version),
            self.device,
            self.profile,
        )


@dataclass(frozen=True, slots=True)
class LoadedModelHandle:
    """Opaque handle returned by a model loader after a successful load."""

    resource_id: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def close(self) -> None:
        """Release native/GPU resources. Loaders may override via metadata hook."""

        closer = self.metadata.get("_close")
        if callable(closer):
            closer()


class ModelLoader(Protocol):
    """Loads and releases a model from approved registry status."""

    def load(self, status: ModelBundleStatus, *, device: str, profile: str) -> LoadedModelHandle:
        """Perform a real load (or deterministic fake load in tests)."""

    def unload(self, handle: LoadedModelHandle) -> None:
        """Release resources for a previously loaded handle."""


@dataclass
class FakeModelLoader:
    """Deterministic loader for concurrency/failure tests. Never downloads."""

    fail_models: set[str] = field(default_factory=set)
    load_delay_seconds: float = 0.0
    loads: list[str] = field(default_factory=list)
    unloads: list[str] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def load(
        self, status: ModelBundleStatus, *, device: str, profile: str
    ) -> LoadedModelHandle:
        if self.load_delay_seconds > 0:
            time.sleep(self.load_delay_seconds)
        if status.model_id in self.fail_models:
            raise ModelRuntimeError(f"fake loader failed for {status.model_id}")
        resource_id = f"fake:{status.tenant_id}:{status.model_id}:{uuid.uuid4().hex[:8]}"
        with self._lock:
            self.loads.append(resource_id)
        return LoadedModelHandle(
            resource_id=resource_id,
            metadata={
                "loader": "fake",
                "device": device,
                "profile": profile,
                "path": status.path,
                "lifecycle_version": status.lifecycle_version,
            },
        )

    def unload(self, handle: LoadedModelHandle) -> None:
        with self._lock:
            self.unloads.append(handle.resource_id)
        handle.close()


@dataclass
class _Instance:
    key: ModelInstanceKey
    status_snapshot: ModelBundleStatus
    state: ModelInstanceState
    handle: LoadedModelHandle | None = None
    refcount: int = 0
    last_error: str | None = None
    loaded_at: datetime | None = None
    generation: int = 0


@dataclass(frozen=True)
class ModelRuntimeSettings:
    max_loaded_instances: int = 4
    max_concurrent_loads: int = 2
    max_inference_leases: int = 32
    load_retry_attempts: int = 1
    load_retry_backoff_seconds: float = 0.05
    default_device: str = "cpu"
    default_profile: str = "local-cpu"

    def validate(self) -> None:
        if self.max_loaded_instances < 1:
            raise ValueError("max_loaded_instances must be at least 1")
        if self.max_concurrent_loads < 1:
            raise ValueError("max_concurrent_loads must be at least 1")
        if self.max_inference_leases < 1:
            raise ValueError("max_inference_leases must be at least 1")
        if self.load_retry_attempts < 1:
            raise ValueError("load_retry_attempts must be at least 1")
        if self.load_retry_backoff_seconds < 0:
            raise ValueError("load_retry_backoff_seconds must be non-negative")


class ModelRuntimeManager:
    """Process-owned manager for approved model instances."""

    def __init__(
        self,
        registry: ModelRegistryStore,
        *,
        loader: ModelLoader | None = None,
        settings: ModelRuntimeSettings | None = None,
        worker_id: str | None = None,
    ) -> None:
        self.registry = registry
        self.loader: ModelLoader = loader or FakeModelLoader()
        self.settings = settings or ModelRuntimeSettings()
        self.settings.validate()
        self.worker_id = worker_id or "model-runtime"
        self._lock = threading.RLock()
        self._instances: dict[tuple[str, str, int, str, str], _Instance] = {}
        self._load_semaphore = threading.BoundedSemaphore(
            self.settings.max_concurrent_loads
        )
        self._inference_semaphore = threading.BoundedSemaphore(
            self.settings.max_inference_leases
        )
        self._closed = False

    def _require_open(self) -> None:
        if self._closed:
            raise ModelRuntimeError("model runtime manager is shut down")

    def _approved_status(
        self, *, tenant_id: str, model_id: str
    ) -> ModelBundleStatus:
        status = self.registry.get(model_id, tenant_id=tenant_id)
        if not status.is_active_and_approved:
            raise ModelNotReadyError(
                f"model {model_id!r} for tenant {tenant_id!r} is not active and approved"
            )
        return status

    def _key_for(
        self,
        status: ModelBundleStatus,
        *,
        device: str,
        profile: str,
    ) -> ModelInstanceKey:
        return ModelInstanceKey(
            tenant_id=status.tenant_id,
            model_id=status.model_id,
            lifecycle_version=int(status.lifecycle_version),
            device=device,
            profile=profile,
        )

    def _record_state(
        self,
        instance: _Instance,
        state: str,
        *,
        loaded_at: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        metadata = {
            "source": "model_runtime_manager",
            "lifecycle_version": instance.key.lifecycle_version,
            "device": instance.key.device,
            "profile": instance.key.profile,
            "generation": instance.generation,
            "refcount": instance.refcount,
        }
        if instance.last_error:
            metadata["last_error"] = instance.last_error
        if extra:
            metadata.update(extra)
        self.registry.upsert_current_state(
            tenant_id=instance.key.tenant_id,
            model_id=instance.key.model_id,
            state=state,
            worker_id=self.worker_id,
            model_profile=instance.key.profile,
            loaded_at=loaded_at,
            metadata=metadata,
        )

    def _evict_if_needed(
        self,
    ) -> list[tuple[_Instance, LoadedModelHandle | None]]:
        """Detach idle victims under lock; caller unloads handles outside lock."""

        pending: list[tuple[_Instance, LoadedModelHandle | None]] = []
        ready_idle = [
            inst
            for inst in self._instances.values()
            if inst.state == ModelInstanceState.READY and inst.refcount == 0
        ]
        while (
            len(
                [
                    i
                    for i in self._instances.values()
                    if i.state in {ModelInstanceState.READY, ModelInstanceState.LOADING}
                ]
            )
            >= self.settings.max_loaded_instances
            and ready_idle
        ):
            victim = ready_idle.pop(0)
            pending.append((victim, self._detach_instance_locked(victim)))
        return pending

    def _detach_instance_locked(self, instance: _Instance) -> LoadedModelHandle | None:
        """Detach instance state under lock. Caller unloads the handle outside the lock."""

        if instance.refcount > 0:
            raise ModelInUseError(
                f"cannot unload in-use model {instance.key.model_id} "
                f"(refcount={instance.refcount})"
            )
        handle = instance.handle
        instance.handle = None
        instance.state = ModelInstanceState.UNLOADED
        instance.generation += 1
        self._instances.pop(instance.key.as_tuple(), None)
        return handle

    def _finish_unload(
        self, instance: _Instance, handle: LoadedModelHandle | None
    ) -> None:
        """Release loader resources and record unloaded state outside the instance lock."""

        if handle is not None:
            try:
                self.loader.unload(handle)
            except Exception as exc:  # pragma: no cover - loader defensive
                instance.last_error = str(exc)
        self._record_state(instance, "unloaded")

    def _finish_unloads(
        self, pending: list[tuple[_Instance, LoadedModelHandle | None]]
    ) -> None:
        for instance, handle in pending:
            self._finish_unload(instance, handle)

    def load(
        self,
        *,
        tenant_id: str,
        model_id: str,
        device: str | None = None,
        profile: str | None = None,
        force_reload: bool = False,
    ) -> ModelInstanceKey:
        """Load (or reuse) an approved model; returns the instance key."""

        self._require_open()
        device = device or self.settings.default_device
        profile = profile or self.settings.default_profile
        status = self._approved_status(tenant_id=tenant_id, model_id=model_id)
        key = self._key_for(status, device=device, profile=profile)

        owner = False
        instance: _Instance | None = None
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            pending_unloads: list[tuple[_Instance, LoadedModelHandle | None]] = []
            capacity_exhausted = False
            with self._lock:
                existing = self._instances.get(key.as_tuple())
                if (
                    existing is not None
                    and existing.state == ModelInstanceState.READY
                    and not force_reload
                ):
                    return key
                if (
                    existing is not None
                    and existing.state == ModelInstanceState.LOADING
                    and not force_reload
                ):
                    # Another thread owns the load; wait outside the lock.
                    pass
                else:
                    if force_reload and existing is not None:
                        pending_unloads.append(
                            (existing, self._detach_instance_locked(existing))
                        )
                    elif existing is not None and existing.state in {
                        ModelInstanceState.FAILED,
                        ModelInstanceState.UNLOADED,
                    }:
                        self._instances.pop(key.as_tuple(), None)
                    pending_unloads.extend(self._evict_if_needed())
                    loaded_count = sum(
                        1
                        for inst in self._instances.values()
                        if inst.state
                        in {ModelInstanceState.READY, ModelInstanceState.LOADING}
                    )
                    if loaded_count >= self.settings.max_loaded_instances:
                        capacity_exhausted = True
                    else:
                        instance = _Instance(
                            key=key,
                            status_snapshot=status,
                            state=ModelInstanceState.LOADING,
                        )
                        self._instances[key.as_tuple()] = instance
                        self._record_state(instance, "loading")
                        owner = True
            # Unload detached handles outside the instance lock (M5).
            self._finish_unloads(pending_unloads)
            if capacity_exhausted:
                raise ModelRuntimeCapacityError(
                    "max_loaded_instances capacity exhausted"
                )
            if owner:
                break
            time.sleep(0.01)
        else:
            # Final check for ready after wait loop.
            with self._lock:
                existing = self._instances.get(key.as_tuple())
                if (
                    existing is not None
                    and existing.state == ModelInstanceState.READY
                    and not force_reload
                ):
                    return key
            raise ModelRuntimeCapacityError("timed out waiting for concurrent model load")

        # Owner path only: while-else always returns/raises; break only when owner.
        # M6: removed unreachable "failed to become load owner" dead code.
        assert owner and instance is not None

        acquired = self._load_semaphore.acquire(timeout=30.0)
        if not acquired:
            with self._lock:
                # M2: only pop our LOADING placeholder, never a replacement instance.
                if self._instances.get(key.as_tuple()) is instance:
                    self._instances.pop(key.as_tuple(), None)
            raise ModelRuntimeCapacityError("max_concurrent_loads capacity exhausted")

        last_error: Exception | None = None
        try:
            for attempt in range(self.settings.load_retry_attempts):
                try:
                    handle = self.loader.load(status, device=device, profile=profile)
                    stale_handle: LoadedModelHandle | None = None
                    with self._lock:
                        current = self._instances.get(key.as_tuple())
                        if current is None or current is not instance:
                            # Shutdown or replacement raced; release handle outside lock.
                            stale_handle = handle
                        else:
                            current.handle = handle
                            current.state = ModelInstanceState.READY
                            current.loaded_at = datetime.now(UTC)
                            current.last_error = None
                            current.generation += 1
                            self._record_state(
                                current,
                                "ready",
                                loaded_at=int(current.loaded_at.timestamp()),
                            )
                            return key
                    if stale_handle is not None:
                        self.loader.unload(stale_handle)
                        raise StaleModelStateError(
                            "model instance was replaced during load"
                        )
                except StaleModelStateError:
                    # M4: do not retry when instance was replaced/shutdown.
                    raise
                except Exception as exc:
                    last_error = exc
                    if attempt + 1 < self.settings.load_retry_attempts:
                        time.sleep(self.settings.load_retry_backoff_seconds)
            with self._lock:
                current = self._instances.get(key.as_tuple())
                # M3: only mark FAILED if we still own this map entry.
                if current is instance:
                    current.state = ModelInstanceState.FAILED
                    current.last_error = str(last_error)
                    current.handle = None
                    self._record_state(
                        current,
                        "failed",
                        extra={"error": str(last_error)},
                    )
            raise ModelRuntimeError(
                f"failed to load model {model_id!r}: {last_error}"
            ) from last_error
        finally:
            self._load_semaphore.release()

    def acquire(
        self,
        *,
        tenant_id: str,
        model_id: str,
        device: str | None = None,
        profile: str | None = None,
        expected_lifecycle_version: int | None = None,
    ) -> tuple[ModelInstanceKey, LoadedModelHandle]:
        """Lease a ready instance for inference (refcount +1)."""

        self._require_open()
        key = self.load(
            tenant_id=tenant_id,
            model_id=model_id,
            device=device,
            profile=profile,
        )
        if not self._inference_semaphore.acquire(timeout=30.0):
            raise ModelRuntimeCapacityError("max_inference_leases capacity exhausted")
        try:
            with self._lock:
                instance = self._instances.get(key.as_tuple())
                if (
                    instance is None
                    or instance.state != ModelInstanceState.READY
                    or instance.handle is None
                ):
                    raise ModelNotReadyError(f"model {model_id!r} is not ready")
                if (
                    expected_lifecycle_version is not None
                    and instance.key.lifecycle_version != expected_lifecycle_version
                ):
                    raise StaleModelStateError(
                        "lifecycle_version mismatch for leased model"
                    )
                # Reject registry activation drift.
                live = self._approved_status(tenant_id=tenant_id, model_id=model_id)
                if int(live.lifecycle_version) != instance.key.lifecycle_version:
                    raise StaleModelStateError(
                        "registry lifecycle advanced; instance is stale"
                    )
                instance.refcount += 1
                return key, instance.handle
        except Exception:
            self._inference_semaphore.release()
            raise

    def release(self, key: ModelInstanceKey) -> None:
        """Release an inference lease (refcount -1)."""

        with self._lock:
            instance = self._instances.get(key.as_tuple())
            if instance is None:
                self._inference_semaphore.release()
                return
            if instance.refcount <= 0:
                self._inference_semaphore.release()
                raise ModelRuntimeError("release called with zero refcount")
            instance.refcount -= 1
        self._inference_semaphore.release()

    def unload(
        self,
        *,
        tenant_id: str,
        model_id: str,
        device: str | None = None,
        profile: str | None = None,
        lifecycle_version: int | None = None,
    ) -> None:
        device = device or self.settings.default_device
        profile = profile or self.settings.default_profile
        pending: list[tuple[_Instance, LoadedModelHandle | None]] = []
        with self._lock:
            matches = [
                inst
                for inst in self._instances.values()
                if inst.key.tenant_id == tenant_id
                and inst.key.model_id == model_id
                and inst.key.device == device
                and inst.key.profile == profile
                and (
                    lifecycle_version is None
                    or inst.key.lifecycle_version == lifecycle_version
                )
            ]
            for inst in matches:
                pending.append((inst, self._detach_instance_locked(inst)))
        self._finish_unloads(pending)

    def reload(
        self,
        *,
        tenant_id: str,
        model_id: str,
        device: str | None = None,
        profile: str | None = None,
    ) -> ModelInstanceKey:
        return self.load(
            tenant_id=tenant_id,
            model_id=model_id,
            device=device,
            profile=profile,
            force_reload=True,
        )

    def readiness(
        self,
        *,
        tenant_id: str | None = None,
        model_id: str | None = None,
    ) -> dict[str, Any]:
        """Report readiness from actual loaded state."""

        with self._lock:
            instances = list(self._instances.values())
        if tenant_id is not None:
            instances = [i for i in instances if i.key.tenant_id == tenant_id]
        if model_id is not None:
            instances = [i for i in instances if i.key.model_id == model_id]
        ready = [
            i
            for i in instances
            if i.state == ModelInstanceState.READY and i.handle is not None
        ]
        return {
            "ready": bool(ready),
            "closed": self._closed,
            "instance_count": len(instances),
            "ready_count": len(ready),
            "instances": [
                {
                    "tenant_id": i.key.tenant_id,
                    "model_id": i.key.model_id,
                    "lifecycle_version": i.key.lifecycle_version,
                    "device": i.key.device,
                    "profile": i.key.profile,
                    "state": i.state.value,
                    "refcount": i.refcount,
                    "last_error": i.last_error,
                    "loaded_at": (
                        i.loaded_at.isoformat() if i.loaded_at is not None else None
                    ),
                }
                for i in instances
            ],
        }

    def prewarm_approved(
        self,
        *,
        profile: str | None = None,
        device: str | None = None,
        tenant_id: str | None = None,
    ) -> dict[str, Any]:
        """Load all active approved models matching the profile affinity."""

        self._require_open()
        profile = profile or self.settings.default_profile
        device = device or self.settings.default_device
        loaded = 0
        failed = 0
        skipped = 0
        errors: list[dict[str, str]] = []
        for status in self.registry.list(tenant_id=tenant_id):
            if not status.is_active_and_approved:
                skipped += 1
                continue
            vram = (status.vram_profile or "").lower()
            prof = profile.lower()
            if not (
                prof in vram
                or not vram
                or "default" in prof
                or "gpu" in prof
                or "local" in prof
            ):
                skipped += 1
                continue
            try:
                self.load(
                    tenant_id=status.tenant_id,
                    model_id=status.model_id,
                    device=device,
                    profile=profile,
                )
                loaded += 1
            except Exception as exc:
                failed += 1
                errors.append(
                    {
                        "tenant_id": status.tenant_id,
                        "model_id": status.model_id,
                        "error": str(exc),
                    }
                )
        return {
            "loaded": loaded,
            "failed": failed,
            "skipped": skipped,
            "errors": errors,
            "readiness": self.readiness(tenant_id=tenant_id),
        }

    def shutdown(self) -> None:
        """Deterministically unload all instances and reject new work."""

        pending: list[tuple[_Instance, LoadedModelHandle | None]] = []
        with self._lock:
            self._closed = True
            keys = list(self._instances.keys())
            for key in keys:
                instance = self._instances.get(key)
                if instance is None:
                    continue
                # Force drop refcounts for crash recovery path at process exit.
                instance.refcount = 0
                try:
                    pending.append((instance, self._detach_instance_locked(instance)))
                except Exception:
                    instance.handle = None
                    instance.state = ModelInstanceState.UNLOADED
                    self._instances.pop(key, None)
        self._finish_unloads(pending)
        # Drop process retention if this manager was the process-owned instance.
        global _process_runtime
        with _process_runtime_lock:
            if _process_runtime is self:
                _process_runtime = None


# Process-owned runtime retention (M1): prewarm must not discard the manager.
_process_runtime_lock = threading.Lock()
_process_runtime: ModelRuntimeManager | None = None


def get_process_model_runtime() -> ModelRuntimeManager | None:
    """Return the process-retained model runtime manager, if any."""

    with _process_runtime_lock:
        return _process_runtime


def retain_process_model_runtime(manager: ModelRuntimeManager) -> ModelRuntimeManager:
    """Retain a manager for the process lifetime (worker/prewarm ownership)."""

    global _process_runtime
    with _process_runtime_lock:
        _process_runtime = manager
        return manager


def shutdown_process_model_runtime() -> None:
    """Shutdown and clear the process-retained model runtime, if present."""

    global _process_runtime
    with _process_runtime_lock:
        manager = _process_runtime
        _process_runtime = None
    if manager is not None:
        manager.shutdown()


def prewarm_with_runtime(
    registry: ModelRegistryStore,
    *,
    profile: str = "local-cpu",
    worker_id: str | None = None,
    loader: ModelLoader | None = None,
    settings: ModelRuntimeSettings | None = None,
    runtime: ModelRuntimeManager | None = None,
    retain: bool = True,
) -> tuple[int, ModelRuntimeManager]:
    """Prewarm approved models via a real load path; returns loaded count + manager.

    When ``retain`` is true (default), the manager is stored as the process-owned
    runtime so loaded instances remain reachable after prewarm returns.
    """

    manager = runtime or ModelRuntimeManager(
        registry,
        loader=loader,
        settings=settings,
        worker_id=worker_id,
    )
    result = manager.prewarm_approved(profile=profile)
    if retain:
        retain_process_model_runtime(manager)
    return int(result["loaded"]), manager
