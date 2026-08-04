"""Admin hardware profile + scale policy API (tuning surface)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from edc_translation.api import app


def test_list_hardware_profiles() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/translation/hardware-profiles")
    assert response.status_code == 200
    profiles = response.json()["profiles"]
    assert any(p["profile_id"] == "farm-small" for p in profiles)
    farm = next(p for p in profiles if p["profile_id"] == "farm-small")
    assert farm["keda_enabled"] is True
    assert farm["keda_max_replicas"] >= 2


def test_recommend_profile_for_farm_intent() -> None:
    client = TestClient(app)
    response = client.get(
        "/api/v1/translation/hardware-profiles/recommend",
        params={"intent": "farm", "cpu_count": 4, "memory_mb": 8192, "gpu_count": 0},
    )
    assert response.status_code == 200
    rec = response.json()["recommendation"]
    assert rec["profile"]["profile_id"] in {"farm-small", "solo-cpu", "farm-large"}
    assert "scale_policy_defaults" in rec
    assert "env" in rec


def test_scale_policy_endpoint() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/translation/scale-policy")
    assert response.status_code == 200
    policy = response.json()["scale_policy"]
    assert policy["min_machines"] >= 0
    assert policy["max_machines"] >= policy["min_machines"]
    assert "scale_up_queue_threshold" in policy


def test_admin_html_has_hardware_tuning_panel() -> None:
    from pathlib import Path

    admin = Path("edc_translation/static/admin.html").read_text(encoding="utf-8")
    assert 'id="hardwareProfiles"' in admin
    assert "/api/v1/translation/hardware-profiles" in admin
    assert "/api/v1/translation/scale-policy" in admin
