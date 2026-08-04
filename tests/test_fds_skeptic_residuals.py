"""FDS skeptic residual gates: L4 secured sidecar, L5 DSN, S3 walk, P7 FE guards."""

from __future__ import annotations

import re

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edc_translation.auth import Principal, create_session_jwt, scopes_for_roles
from edc_translation.bhs_packet_common import as_mapping, walk_json_tree
from edc_translation.sidecar_smoke import run_sidecar_smoke


ROOT = Path(__file__).resolve().parent.parent


def test_l5_farm_multihost_requires_dsn_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_FARM_DSN", raising=False)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "farm_multihost_docker_bed.py"), "2"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "EDC_TRANSLATION_POSTGRES_FARM_DSN"},
        check=False,
    )
    assert proc.returncode != 0
    combined = (proc.stdout or "") + (proc.stderr or "")
    assert "EDC_TRANSLATION_POSTGRES_FARM_DSN is required" in combined
    assert "edc_translation_local_only" not in Path(
        ROOT / "scripts" / "farm_multihost_docker_bed.py"
    ).read_text(encoding="utf-8")
    assert "edc_translation_local_only" not in Path(
        ROOT / "scripts" / "farm_postgres_multiprocess_bed.py"
    ).read_text(encoding="utf-8")


def test_l5_farm_postgres_multiprocess_requires_dsn_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("EDC_TRANSLATION_POSTGRES_FARM_DSN", raising=False)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "farm_postgres_multiprocess_bed.py"), "2"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={k: v for k, v in os.environ.items() if k != "EDC_TRANSLATION_POSTGRES_FARM_DSN"},
        check=False,
    )
    assert proc.returncode != 0
    assert "EDC_TRANSLATION_POSTGRES_FARM_DSN is required" in (
        (proc.stdout or "") + (proc.stderr or "")
    )


def _jwt_token(*, roles: set[str] | None = None) -> str:
    roles = roles or {"tenant_admin", "translator"}
    return create_session_jwt(
        Principal(
            subject="sidecar-operator",
            tenant_id="standalone",
            roles=frozenset(roles),
            scopes=scopes_for_roles(roles),
            auth_type="standalone_jwt",
        ),
        secret="fds-sidecar-secret",
        now=int(time.time()),
        ttl_seconds=3600,
    )


def test_l4_sidecar_secured_mode_rejects_without_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "fds-sidecar-secret")
    from edc_translation.api import app

    client = TestClient(app)
    result = run_sidecar_smoke(client=client)
    assert result.ok is False
    # ready may still 200; submit must not succeed unauthenticated
    submit_steps = [s for s in result.steps if s.get("step") == "submit_text_job"]
    if submit_steps:
        assert submit_steps[0]["status_code"] in {401, 403}
    else:
        assert result.error


def test_l4_sidecar_secured_mode_accepts_bearer_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_JWT_SECRET", "fds-sidecar-secret")
    from edc_translation.api import app

    client = TestClient(app)
    token = _jwt_token()
    result = run_sidecar_smoke(
        client=client,
        authorization=f"Bearer {token}",
    )
    assert result.ok is True, result.to_dict()
    assert result.job_id
    assert any(s.get("step") == "submit_text_job" for s in result.steps)


def test_s3_shared_mapping_and_overclaim_helpers_exist() -> None:
    """dup-01/03: shared helpers exist; packets use shared as_mapping.

    Specialized acceptance packets retain local overclaim walkers when call
    signatures differ (template_only/real_packet_mode/etc.). Shared
    reject_recursive_overclaims + walk_json_tree remain available for new code.
    """
    common = (ROOT / "edc_translation" / "bhs_packet_common.py").read_text(
        encoding="utf-8"
    )
    assert "def as_mapping" in common
    assert "def reject_recursive_overclaims" in common
    assert "def walk_json_tree" in common

    import_count = 0
    local_def_mapping = 0
    for path in (ROOT / "edc_translation").rglob("*.py"):
        if path.name == "bhs_packet_common.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "bhs_packet_common import" in text and "as_mapping" in text:
            import_count += 1
        if re.search(r"^def _mapping\(", text, re.M):
            local_def_mapping += 1
    assert import_count >= 80, f"expected widespread as_mapping imports, got {import_count}"
    assert local_def_mapping == 0, f"local def _mapping remain: {local_def_mapping}"


def test_s3_walk_json_tree_visits_nested_keys() -> None:
    seen: list[str] = []

    def on_entry(key: str, _nested: object, path: str) -> None:
        seen.append(path)

    walk_json_tree(
        {"a": {"claimable_100": True}, "b": [1, {"official_bhs_score": 100}]},
        on_mapping_entry=on_entry,
    )
    assert "a" in seen
    assert "a.claimable_100" in seen
    assert as_mapping(None) == {}


def test_p7_fe005_env_discovery_api_shapes(tmp_path: Path, monkeypatch) -> None:
    """AEP-20260709-FE005-001 on the shipped env-discovery API path."""
    from fastapi.testclient import TestClient

    from edc_translation.api import app

    monkeypatch.delenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", raising=False)
    client = TestClient(app)
    unconfigured = client.get(
        "/api/v1/translation/env-discovery", params={"root": str(tmp_path)}
    )
    assert unconfigured.status_code == 200
    body = unconfigured.json()
    assert body["configured"] is False
    assert body["env_files"] == []
    assert "EDC_TRANSLATION_ENV_DISCOVERY_ROOTS" in body.get("reason", "")

    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(tmp_path))
    empty_ok = client.get(
        "/api/v1/translation/env-discovery", params={"root": str(tmp_path)}
    )
    assert empty_ok.status_code == 200
    empty_body = empty_ok.json()
    assert empty_body["configured"] is True
    assert empty_body["allowed"] is True
    assert empty_body["env_files"] == []

    outside = tmp_path / "outside"
    outside.mkdir()
    inside = tmp_path / "inside"
    inside.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(inside))
    denied = client.get(
        "/api/v1/translation/env-discovery", params={"root": str(outside)}
    )
    assert denied.status_code == 403


def test_p7_fe010_rank_uses_live_smoke_language_query_params() -> None:
    """AEP-20260709-FE010-001: Rank URL must pass source/target from Live Smoke."""
    admin = (ROOT / "edc_translation" / "static" / "admin.html").read_text(
        encoding="utf-8"
    )
    assert 'dataset.action === "rank"' in admin
    assert "local-model-ranking?" in admin
    assert "source_language" in admin
    assert "target_language" in admin
    assert "#liveSmoke" in admin
    # bare path without query construction must not remain the rank assignment
    assert 'url = "/api/v1/translation/local-model-ranking";' not in admin


def test_p7_aep_fe_residual_cluster_mapping() -> None:
    """Honest checks keyed to real AEP FE IDs (not remapped aliases)."""
    admin = (ROOT / "edc_translation" / "static" / "admin.html").read_text(
        encoding="utf-8"
    )
    # FE002 response.ok
    assert "const apiFetch" in admin and "if (!response.ok)" in admin
    # FE003 language catalog / models:read gating
    assert "models:read" in admin
    assert "setLanguageCatalogState" in admin
    assert "data-requires-language-catalog" in admin
    # FE004 JSON.parse try/catch via parseOperatorJson
    assert "parseOperatorJson" in admin
    assert "invalid_json" in admin
    # FE005 env unconfigured guidance in admin
    assert "payload.configured === false" in admin
    assert "EDC_TRANSLATION_ENV_DISCOVERY_ROOTS" in admin
    # FE006 batch poll generation / AbortController
    assert "batchPollGeneration" in admin and "AbortController" in admin
    # FE007 RBAC scopes
    assert "data-requires-scopes" in admin and "principalScopes" in admin
    # FE010 rank languages
    assert "local-model-ranking?" in admin
