"""Store boundaries for local and durable EDC_TRANSLATION backends."""

from __future__ import annotations

import builtins
from dataclasses import asdict, dataclass, field
from threading import Lock
from typing import Any, Protocol

from edc_translation.auth import ApiTokenRecord, AuditEvent
from edc_translation.jobs import utc_now_iso
from edc_translation.governance import _coerce_strict_bool
from edc_translation.model_registry import (
    ModelBundleStatus,
    ModelLifecycleAction,
    ModelLifecycleConflict,
    ModelLifecycleError,
    ModelLifecycleState,
    ModelLifecycleTransition,
    coerce_strict_lifecycle_version,
    model_lifecycle_target,
)


@dataclass(frozen=True)
class ResultRecord:
    job_id: str
    document_id: str
    status: str
    result_ref: str | None = None
    translation_bundle: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    created_at: str = field(default_factory=utc_now_iso)
    updated_at: str = field(default_factory=utc_now_iso)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ResultStore(Protocol):
    def save(self, record: ResultRecord) -> ResultRecord: ...

    def get(self, job_id: str) -> ResultRecord: ...

    def list(self) -> list[ResultRecord]: ...


class AuditStore(Protocol):
    def record(self, event: AuditEvent) -> AuditEvent: ...

    def list_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> list[AuditEvent]: ...


class TokenStore(Protocol):
    def save(self, record: ApiTokenRecord) -> ApiTokenRecord: ...

    def list(self, *, tenant_id: str | None = None) -> list[ApiTokenRecord]: ...

    def get(self, token_id: str) -> ApiTokenRecord: ...


class ModelRegistryStore(Protocol):
    def save(self, status: ModelBundleStatus) -> ModelBundleStatus: ...

    def list(self, *, tenant_id: str | None = None) -> list[ModelBundleStatus]: ...

    def get(
        self,
        model_id: str,
        *,
        tenant_id: str = "standalone",
    ) -> ModelBundleStatus: ...

    def transition(
        self,
        *,
        tenant_id: str,
        model_id: str,
        action: str,
        actor: str,
        expected_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus: ...

    def rollback(
        self,
        *,
        tenant_id: str,
        active_model_id: str,
        rollback_model_id: str,
        actor: str,
        expected_active_version: int,
        expected_rollback_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus: ...

    def list_transitions(
        self,
        *,
        tenant_id: str,
        model_id: str | None = None,
    ) -> builtins.list[ModelLifecycleTransition]: ...

    def upsert_current_state(
        self,
        *,
        tenant_id: str,
        model_id: str,
        state: str,
        worker_id: str | None = None,
        model_profile: str | None = None,
        loaded_at: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool: ...


class EvidenceStore(Protocol):
    def save(self, job_id: str, evidence_bundle: dict[str, Any]) -> dict[str, Any]: ...

    def get(self, job_id: str) -> dict[str, Any]: ...


class InMemoryResultStore:
    def __init__(self) -> None:
        self._records: dict[str, ResultRecord] = {}
        self._lock = Lock()

    def save(self, record: ResultRecord) -> ResultRecord:
        with self._lock:
            self._records[record.job_id] = record
        return record

    def get(self, job_id: str) -> ResultRecord:
        with self._lock:
            return self._records[job_id]

    def list(self) -> list[ResultRecord]:
        with self._lock:
            return list(self._records.values())


class InMemoryAuditStore:
    def __init__(self) -> None:
        self._events: list[AuditEvent] = []
        self._lock = Lock()

    def record(self, event: AuditEvent) -> AuditEvent:
        with self._lock:
            self._events.append(event)
        return event

    def list_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> list[AuditEvent]:
        with self._lock:
            events = list(self._events)
        if tenant_id is not None:
            events = [event for event in events if event.tenant_id == tenant_id]
        if event_type is not None:
            events = [event for event in events if event.event_type == event_type]
        return events


class InMemoryTokenStore:
    def __init__(self) -> None:
        self._records: dict[str, ApiTokenRecord] = {}
        self._lock = Lock()

    def save(self, record: ApiTokenRecord) -> ApiTokenRecord:
        with self._lock:
            if record.token_id in self._records:
                raise ValueError(f"API token identity already exists: {record.token_id}")
            self._records[record.token_id] = record
        return record

    def list(self, *, tenant_id: str | None = None) -> list[ApiTokenRecord]:
        with self._lock:
            records = list(self._records.values())
        if tenant_id is None:
            return records
        return [record for record in records if record.tenant_id == tenant_id]

    def get(self, token_id: str) -> ApiTokenRecord:
        with self._lock:
            return self._records[token_id]


class InMemoryModelRegistryStore:
    def __init__(self) -> None:
        self._statuses: dict[tuple[str, str], dict[str, Any]] = {}
        self._transitions: list[ModelLifecycleTransition] = []
        self._current_states: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = Lock()

    def save(self, status: ModelBundleStatus) -> ModelBundleStatus:
        if (
            status.approved
            or status.lifecycle_state != ModelLifecycleState.CANDIDATE.value
        ):
            raise ModelLifecycleError(
                "technical validation may persist candidate state only"
            )
        if not status.tenant_id.strip() or not status.model_id.strip():
            raise ModelLifecycleError("tenant_id and model_id must be non-empty")
        key = (status.tenant_id, status.model_id)
        with self._lock:
            existing = self._statuses.get(key)
            if existing is not None and existing["lifecycle_state"] != (
                ModelLifecycleState.CANDIDATE.value
            ):
                raise ModelLifecycleConflict(
                    "validated metadata cannot overwrite a transitioned model"
                )
            payload = status.to_dict()
            payload["approved"] = False
            payload["lifecycle_state"] = ModelLifecycleState.CANDIDATE.value
            if existing is not None:
                prior = coerce_strict_lifecycle_version(
                    existing.get("lifecycle_version", 0)
                )
                payload["lifecycle_version"] = prior + 1
            else:
                payload["lifecycle_version"] = 0
            # Normalize via from_dict before commit (strict bool/version/errors).
            normalized = ModelBundleStatus.from_dict(payload)
            self._statuses[key] = normalized.to_dict()
            return normalized

    def list(self, *, tenant_id: str | None = None) -> list[ModelBundleStatus]:
        with self._lock:
            statuses = [
                status
                for (record_tenant, _), status in self._statuses.items()
                if tenant_id is None or record_tenant == tenant_id
            ]
        return [ModelBundleStatus.from_dict(status) for status in statuses]

    def get(
        self,
        model_id: str,
        *,
        tenant_id: str = "standalone",
    ) -> ModelBundleStatus:
        with self._lock:
            status = self._statuses[(tenant_id, model_id)]
        return ModelBundleStatus.from_dict(status)

    def transition(
        self,
        *,
        tenant_id: str,
        model_id: str,
        action: str,
        actor: str,
        expected_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus:
        _validate_transition_attribution(actor, reference, reason)
        key = (tenant_id, model_id)
        with self._lock:
            try:
                payload = dict(self._statuses[key])
            except KeyError as exc:
                raise ModelLifecycleConflict(
                    "model lifecycle transition target was not found"
                ) from exc
            # Fail closed on type confusion BEFORE mutate (C20 residual):
            # bool("false") is True and int(True)==1 would pass version CAS;
            # from_dict-after-write left approved dirty when valid was stringly.
            try:
                current_version = coerce_strict_lifecycle_version(
                    payload.get("lifecycle_version", 0)
                )
                valid = _coerce_strict_bool(payload["valid"], field="valid")
                _coerce_strict_bool(
                    payload.get("approved", False), field="approved"
                )
            except (KeyError, TypeError, ValueError) as exc:
                raise ModelLifecycleError(
                    "model registry record has invalid lifecycle fields"
                ) from exc
            if current_version != expected_version:
                raise ModelLifecycleConflict(
                    "model lifecycle version changed; refresh before retrying"
                )
            target_state = model_lifecycle_target(
                action,
                current_state=str(payload["lifecycle_state"]),
                valid=valid,
            )
            if target_state == ModelLifecycleState.ACTIVE.value:
                if any(
                    record_tenant == tenant_id
                    and record_model_id != model_id
                    and status["lifecycle_state"] == ModelLifecycleState.ACTIVE.value
                    for (
                        record_tenant,
                        record_model_id,
                    ), status in self._statuses.items()
                ):
                    raise ModelLifecycleConflict(
                        "tenant already has an active model; use atomic rollback"
                    )
            from_state = str(payload["lifecycle_state"])
            version = expected_version + 1
            next_payload = dict(payload)
            next_payload["lifecycle_state"] = target_state
            next_payload["lifecycle_version"] = version
            next_payload["approved"] = target_state in {
                ModelLifecycleState.APPROVED.value,
                ModelLifecycleState.ACTIVE.value,
            }
            next_payload["updated_at"] = utc_now_iso()
            # Validate full record before commit so store never holds partial state.
            try:
                normalized = ModelBundleStatus.from_dict(next_payload)
            except (TypeError, ValueError, KeyError) as exc:
                raise ModelLifecycleError(
                    "model registry record has invalid lifecycle fields"
                ) from exc
            self._statuses[key] = normalized.to_dict()
            transition = ModelLifecycleTransition(
                tenant_id=tenant_id,
                model_id=model_id,
                action=action,
                from_state=from_state,
                to_state=target_state,
                actor=actor,
                timestamp=str(normalized.updated_at),
                reference=reference,
                reason=reason,
                lifecycle_version=version,
            )
            self._transitions.append(transition)
            if target_state in {
                ModelLifecycleState.ACTIVE.value,
                ModelLifecycleState.REVOKED.value,
            }:
                self._current_states[key] = {
                    "state": (
                        "activation_pending"
                        if target_state == ModelLifecycleState.ACTIVE.value
                        else "revoked"
                    ),
                    "metadata": {
                        "lifecycle_version": version,
                        "lifecycle_action": action,
                    },
                }
            return normalized

    def rollback(
        self,
        *,
        tenant_id: str,
        active_model_id: str,
        rollback_model_id: str,
        actor: str,
        expected_active_version: int,
        expected_rollback_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus:
        _validate_transition_attribution(actor, reference, reason)
        if active_model_id == rollback_model_id:
            raise ModelLifecycleError("rollback models must be different")
        active_key = (tenant_id, active_model_id)
        rollback_key = (tenant_id, rollback_model_id)
        with self._lock:
            try:
                active = dict(self._statuses[active_key])
                rollback = dict(self._statuses[rollback_key])
            except KeyError as exc:
                raise ModelLifecycleConflict(
                    "rollback model lifecycle target was not found"
                ) from exc
            # Strict version/bool before any store mutation (C20 residual).
            try:
                active_version_now = coerce_strict_lifecycle_version(
                    active.get("lifecycle_version", 0)
                )
                rollback_version_now = coerce_strict_lifecycle_version(
                    rollback.get("lifecycle_version", 0)
                )
                rollback_valid = _coerce_strict_bool(
                    rollback["valid"], field="valid"
                )
                rollback_approved = _coerce_strict_bool(
                    rollback.get("approved", False), field="approved"
                )
                _coerce_strict_bool(active.get("valid", False), field="valid")
                _coerce_strict_bool(active.get("approved", False), field="approved")
            except (KeyError, TypeError, ValueError) as exc:
                raise ModelLifecycleError(
                    "model registry record has invalid lifecycle fields"
                ) from exc
            if (
                active_version_now != expected_active_version
                or rollback_version_now != expected_rollback_version
            ):
                raise ModelLifecycleConflict(
                    "model lifecycle version changed; refresh before retrying"
                )
            if active["lifecycle_state"] != ModelLifecycleState.ACTIVE.value:
                raise ModelLifecycleConflict("rollback source is not the active model")
            if (
                rollback["lifecycle_state"] != ModelLifecycleState.APPROVED.value
                or not rollback_approved
                or not rollback_valid
            ):
                raise ModelLifecycleConflict(
                    "rollback target must be valid and explicitly approved"
                )
            now = utc_now_iso()
            active_version = expected_active_version + 1
            rollback_version = expected_rollback_version + 1
            next_active = dict(active)
            next_active.update(
                lifecycle_state=ModelLifecycleState.APPROVED.value,
                lifecycle_version=active_version,
                approved=True,
                updated_at=now,
            )
            next_rollback = dict(rollback)
            next_rollback.update(
                lifecycle_state=ModelLifecycleState.ACTIVE.value,
                lifecycle_version=rollback_version,
                approved=True,
                updated_at=now,
            )
            try:
                normalized_active = ModelBundleStatus.from_dict(next_active)
                normalized_rollback = ModelBundleStatus.from_dict(next_rollback)
            except (TypeError, ValueError, KeyError) as exc:
                raise ModelLifecycleError(
                    "model registry record has invalid lifecycle fields"
                ) from exc
            self._statuses[active_key] = normalized_active.to_dict()
            self._statuses[rollback_key] = normalized_rollback.to_dict()
            self._transitions.extend(
                (
                    ModelLifecycleTransition(
                        tenant_id=tenant_id,
                        model_id=active_model_id,
                        action=ModelLifecycleAction.ROLLBACK.value,
                        from_state=ModelLifecycleState.ACTIVE.value,
                        to_state=ModelLifecycleState.APPROVED.value,
                        actor=actor,
                        timestamp=now,
                        reference=reference,
                        reason=reason,
                        lifecycle_version=active_version,
                    ),
                    ModelLifecycleTransition(
                        tenant_id=tenant_id,
                        model_id=rollback_model_id,
                        action=ModelLifecycleAction.ROLLBACK.value,
                        from_state=ModelLifecycleState.APPROVED.value,
                        to_state=ModelLifecycleState.ACTIVE.value,
                        actor=actor,
                        timestamp=now,
                        reference=reference,
                        reason=reason,
                        lifecycle_version=rollback_version,
                    ),
                )
            )
            self._current_states[active_key] = {
                "state": "rollback_deactivated",
                "metadata": {"lifecycle_version": active_version},
            }
            self._current_states[rollback_key] = {
                "state": "activation_pending",
                "metadata": {"lifecycle_version": rollback_version},
            }
            return normalized_rollback

    def list_transitions(
        self,
        *,
        tenant_id: str,
        model_id: str | None = None,
    ) -> builtins.list[ModelLifecycleTransition]:
        with self._lock:
            return [
                transition
                for transition in self._transitions
                if transition.tenant_id == tenant_id
                and (model_id is None or transition.model_id == model_id)
            ]

    def upsert_current_state(
        self,
        *,
        tenant_id: str,
        model_id: str,
        state: str,
        worker_id: str | None = None,
        model_profile: str | None = None,
        loaded_at: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        key = (tenant_id, model_id)
        with self._lock:
            status = self._statuses.get(key)
            if (
                status is None
                or not ModelBundleStatus.from_dict(status).is_active_and_approved
            ):
                return False
            self._current_states[key] = {
                "state": state,
                "worker_id": worker_id,
                "model_profile": model_profile,
                "loaded_at": loaded_at,
                "metadata": dict(metadata or {}),
            }
            return True


def _validate_transition_attribution(
    actor: str,
    reference: str,
    reason: str,
) -> None:
    for name, value in (
        ("actor", actor),
        ("reference", reference),
        ("reason", reason),
    ):
        if not value.strip():
            raise ModelLifecycleError(f"model lifecycle {name} must be non-empty")


class EvidenceConflictError(ValueError):
    """Raised when durable evidence would overwrite a conflicting payload."""

    code = "evidence_conflict"


class InMemoryEvidenceStore:
    """Append-only/idempotent evidence store: identical replay is allowed.

    Conflicting overwrite of an existing job_id is fail-closed.
    """

    def __init__(self) -> None:
        self._bundles: dict[str, dict[str, Any]] = {}
        self._digests: dict[str, str] = {}
        self._lock = Lock()

    def save(self, job_id: str, evidence_bundle: dict[str, Any]) -> dict[str, Any]:
        from edc_translation.contracts import canonical_json_sha256

        digest = canonical_json_sha256(evidence_bundle)
        with self._lock:
            existing = self._digests.get(job_id)
            if existing is not None and existing != digest:
                raise EvidenceConflictError(
                    f"evidence for job {job_id} already exists with a different digest"
                )
            self._digests[job_id] = digest
            stored = dict(evidence_bundle)
            stored.setdefault("content_sha256", digest)
            self._bundles[job_id] = stored
            return dict(stored)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._bundles[job_id])
