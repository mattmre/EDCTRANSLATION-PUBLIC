from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

import edc_translation.api as api_module
from edc_translation.api import app
from edc_translation.auth import hash_api_token
from edc_translation.model_registry import (
    ModelBundleStatus,
    ModelLifecycleConflict,
    ModelLifecycleError,
)
from edc_translation.stores import InMemoryModelRegistryStore
from edc_translation.worker import prewarm_models


def _candidate(
    model_id: str,
    *,
    tenant_id: str = "tenant-a",
    valid: bool = True,
) -> ModelBundleStatus:
    return ModelBundleStatus(
        model_id=model_id,
        tenant_id=tenant_id,
        path=f"/models/{model_id}",
        valid=valid,
        approved=False,
        errors=[] if valid else ["invalid bundle"],
        provenance={"weights_sha256": "a" * 64, "license": "operator-undecided"},
    )


def _transition(
    store: InMemoryModelRegistryStore,
    model_id: str,
    action: str,
    version: int,
    *,
    tenant_id: str = "tenant-a",
) -> ModelBundleStatus:
    return store.transition(
        tenant_id=tenant_id,
        model_id=model_id,
        action=action,
        actor="principal:operator-a",
        expected_version=version,
        reference="change://models/42",
        reason=f"operator requested {action}",
    )


def test_validation_candidate_cannot_auto_approve_or_skip_approval() -> None:
    store = InMemoryModelRegistryStore()
    saved = store.save(_candidate("model-a"))

    assert saved.approved is False
    assert saved.lifecycle_state == "candidate"
    assert prewarm_models(store, profile="gpu-1x16") == 0

    with pytest.raises(ModelLifecycleConflict, match="cannot activate"):
        _transition(store, "model-a", "activate", 0)

    with pytest.raises(ModelLifecycleError, match="candidate state only"):
        store.save(
            ModelBundleStatus(
                model_id="forged-approved",
                tenant_id="tenant-a",
                path="/models/forged",
                valid=True,
                approved=True,
                lifecycle_state="approved",
                errors=[],
            )
        )

    store.save(_candidate("invalid-model", valid=False))
    with pytest.raises(ModelLifecycleConflict, match="validation is not valid"):
        _transition(store, "invalid-model", "approve", 0)


@pytest.mark.parametrize("field", ["actor", "reference", "reason"])
def test_transition_requires_complete_attribution(field: str) -> None:
    store = InMemoryModelRegistryStore()
    store.save(_candidate("model-attribution"))
    kwargs = {
        "tenant_id": "tenant-a",
        "model_id": "model-attribution",
        "action": "approve",
        "actor": "principal:operator-a",
        "expected_version": 0,
        "reference": "change://models/42",
        "reason": "reviewed approval",
    }
    kwargs[field] = "   "

    with pytest.raises(ModelLifecycleError, match=field):
        store.transition(**kwargs)


def test_explicit_lifecycle_controls_prewarm_revoke_and_reactivation() -> None:
    store = InMemoryModelRegistryStore()
    store.save(_candidate("model-a"))

    approved = _transition(store, "model-a", "approve", 0)
    assert approved.lifecycle_state == "approved"
    assert approved.approved is True
    assert prewarm_models(store, profile="gpu-1x16") == 0

    active = _transition(store, "model-a", "activate", 1)
    assert active.is_active_and_approved is True
    assert prewarm_models(store, profile="gpu-1x16", worker_id="worker-1") == 1

    revoked = _transition(store, "model-a", "revoke", 2)
    assert revoked.lifecycle_state == "revoked"
    assert revoked.approved is False
    assert prewarm_models(store, profile="gpu-1x16", worker_id="worker-2") == 0

    reactivated = _transition(store, "model-a", "reactivate", 3)
    assert reactivated.lifecycle_state == "approved"
    assert reactivated.approved is True
    assert prewarm_models(store, profile="gpu-1x16") == 0

    transitions = store.list_transitions(tenant_id="tenant-a", model_id="model-a")
    assert [transition.action for transition in transitions] == [
        "approve",
        "activate",
        "revoke",
        "reactivate",
    ]
    assert all(transition.actor == "principal:operator-a" for transition in transitions)
    assert all(
        transition.reference == "change://models/42" for transition in transitions
    )
    assert all(transition.reason for transition in transitions)
    assert all(transition.timestamp for transition in transitions)


def test_atomic_rollback_switches_only_between_explicitly_approved_models() -> None:
    store = InMemoryModelRegistryStore()
    store.save(_candidate("model-current"))
    store.save(_candidate("model-previous"))
    _transition(store, "model-current", "approve", 0)
    _transition(store, "model-current", "activate", 1)
    _transition(store, "model-previous", "approve", 0)

    activated = store.rollback(
        tenant_id="tenant-a",
        active_model_id="model-current",
        rollback_model_id="model-previous",
        actor="principal:operator-a",
        expected_active_version=2,
        expected_rollback_version=1,
        reference="incident://model-regression/7",
        reason="restore the last accepted model",
    )

    assert activated.model_id == "model-previous"
    assert activated.is_active_and_approved is True
    assert store.get("model-current", tenant_id="tenant-a").lifecycle_state == (
        "approved"
    )
    assert prewarm_models(store, profile="gpu-1x16") == 1
    rollback_entries = [
        item
        for item in store.list_transitions(tenant_id="tenant-a")
        if item.action == "rollback"
    ]
    assert [(item.from_state, item.to_state) for item in rollback_entries] == [
        ("active", "approved"),
        ("approved", "active"),
    ]


def test_tenant_isolation_allows_same_model_id_without_cross_tenant_state() -> None:
    store = InMemoryModelRegistryStore()
    store.save(_candidate("shared-id", tenant_id="tenant-a"))
    store.save(_candidate("shared-id", tenant_id="tenant-b"))

    _transition(store, "shared-id", "approve", 0, tenant_id="tenant-a")

    assert store.get("shared-id", tenant_id="tenant-a").approved is True
    assert store.get("shared-id", tenant_id="tenant-b").approved is False
    assert store.list(tenant_id="tenant-a")[0].tenant_id == "tenant-a"
    assert store.list(tenant_id="tenant-b")[0].tenant_id == "tenant-b"
    assert len(store.list_transitions(tenant_id="tenant-a")) == 1
    assert store.list_transitions(tenant_id="tenant-b") == []


def test_optimistic_version_allows_only_one_concurrent_transition() -> None:
    store = InMemoryModelRegistryStore()
    store.save(_candidate("model-race"))

    def approve() -> str:
        try:
            _transition(store, "model-race", "approve", 0)
        except ModelLifecycleConflict:
            return "conflict"
        return "approved"

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: approve(), range(2)))

    assert sorted(outcomes) == ["approved", "conflict"]
    assert len(store.list_transitions(tenant_id="tenant-a")) == 1


def test_transition_rejects_stringly_valid_without_mutating_store() -> None:
    """C20 residual: bool('false') must not approve; store stays candidate."""

    store = InMemoryModelRegistryStore()
    store.save(_candidate("invalid-stringly", valid=False))
    key = ("tenant-a", "invalid-stringly")
    with store._lock:
        store._statuses[key]["valid"] = "false"
        store._statuses[key]["approved"] = "false"
        before = dict(store._statuses[key])

    with pytest.raises(ModelLifecycleError, match="invalid lifecycle fields"):
        _transition(store, "invalid-stringly", "approve", 0)

    with store._lock:
        after = dict(store._statuses[key])
    assert after["lifecycle_state"] == before["lifecycle_state"] == "candidate"
    assert after["lifecycle_version"] == before["lifecycle_version"] == 0
    assert after["approved"] == "false"
    assert store.list_transitions(tenant_id="tenant-a") == []


def test_transition_rejects_bool_lifecycle_version_cas_confusion() -> None:
    """int(True)==1 must not satisfy expected_version optimistic CAS."""

    store = InMemoryModelRegistryStore()
    store.save(_candidate("bool-version"))
    with store._lock:
        store._statuses[("tenant-a", "bool-version")]["lifecycle_version"] = True

    with pytest.raises(ModelLifecycleError, match="invalid lifecycle fields"):
        _transition(store, "bool-version", "approve", 1)

    with store._lock:
        assert store._statuses[("tenant-a", "bool-version")]["lifecycle_state"] == (
            "candidate"
        )
    assert store.list_transitions(tenant_id="tenant-a") == []


def test_lifecycle_api_requires_policy_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "edc_model_lifecycle_readonly"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:write")

    response = TestClient(app).post(
        "/api/v1/translation/models/model-a/lifecycle",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "action": "approve",
            "expected_version": 0,
            "reference": "change://42",
            "reason": "reviewed",
        },
    )

    assert response.status_code == 403
    assert "tenant:policy:write" in response.json()["detail"]


def test_lifecycle_api_attributes_action_to_authenticated_principal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "edc_model_lifecycle_admin"
    captured: dict[str, object] = {}

    def fake_transition(model_id: str, **kwargs: object) -> dict[str, object]:
        captured.update({"model_id": model_id, **kwargs})
        return {"model_id": model_id, "lifecycle_state": "approved"}

    monkeypatch.setattr(api_module, "transition_model_lifecycle", fake_transition)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "tenant:policy:write")

    response = TestClient(app).post(
        "/api/v1/translation/models/model-a/lifecycle",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "action": "approve",
            "expected_version": 0,
            "reference": "change://42",
            "reason": "reviewed",
        },
    )

    assert response.status_code == 200
    assert captured["actor"] == "static-api-token"
    assert captured["tenant_id"] == "tenant-a"
    assert captured["action"] == "approve"
