"""Model validation path jail: model_dir must stay inside allowlist.

Covers ARCH-AEP c04-a09-model-path (path traversal outside MODEL_CACHE /
MODEL_VALIDATION_ROOTS).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.auth import hash_api_token
from edc_translation.mcp import call_tool
from edc_translation.service import (
    ModelPathError,
    confine_model_validation_dir,
    validate_model_bundle,
)


def test_confine_rejects_outside_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")

    with pytest.raises(ModelPathError, match="within"):
        confine_model_validation_dir(outside)


def test_confine_accepts_inside_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = tmp_path / "cache"
    model = cache / "opus"
    model.mkdir(parents=True)
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")

    resolved = confine_model_validation_dir(model)
    assert resolved == model.resolve()


def test_confine_rejects_dotdot_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "secret"
    outside.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")

    with pytest.raises(ModelPathError, match="within"):
        confine_model_validation_dir(cache / ".." / "secret")


def test_confine_rejects_symlink_model_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = cache / "evil"
    link.symlink_to(outside)
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")

    with pytest.raises(ModelPathError, match="symlink"):
        confine_model_validation_dir(link)


def test_confine_fail_closed_when_protected_auth_without_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_CACHE_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_VALIDATION_ROOTS", raising=False)
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")

    with pytest.raises(ModelPathError, match="must be configured"):
        confine_model_validation_dir(tmp_path)


def test_confine_unrestricted_when_auth_disabled_and_no_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_CACHE_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_MODEL_VALIDATION_ROOTS", raising=False)
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")

    assert confine_model_validation_dir(tmp_path) == tmp_path.resolve()


def test_validate_bundle_rejects_nested_provenance_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    model = cache / "model"
    model.mkdir(parents=True)
    (model / "source.spm").write_text("s", encoding="utf-8")
    (model / "target.spm").write_text("t", encoding="utf-8")
    secret = tmp_path / "secret.json"
    secret.write_text('{"leak": true}', encoding="utf-8")
    (model / "provenance.json").symlink_to(secret)
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")

    result = validate_model_bundle(model, enforce_supply_chain=False)
    assert result["valid"] is False
    assert any("symlink" in err for err in result["errors"])


def test_api_validate_model_rejects_path_outside_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    token = "edc_model_write"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:write")
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/models/validate",
        headers={"Authorization": f"Bearer {token}"},
        json={"model_dir": str(outside)},
    )

    assert response.status_code == 400
    assert "within" in response.json()["detail"]


def test_api_validate_model_accepts_path_inside_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    model = cache / "m"
    model.mkdir(parents=True)
    token = "edc_model_write"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:write")
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    client = TestClient(app)

    response = client.post(
        "/api/v1/translation/models/validate",
        headers={"Authorization": f"Bearer {token}"},
        json={"model_dir": str(model), "enforce_supply_chain": False},
    )

    assert response.status_code == 200
    assert response.json()["model_status"]["valid"] is False


def test_mcp_validate_model_rejects_path_outside_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_MODEL_CACHE_DIR", str(cache))
    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")

    result = call_tool(
        "translation_validate_model_bundle",
        {"model_dir": str(outside)},
    )
    assert result["is_error"] is True
    assert "within" in result["error"]["message"]
