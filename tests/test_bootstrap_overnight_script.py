from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "bootstrap_overnight.sh"


def test_bootstrap_is_portable_non_destructive_and_bounded() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert 'ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"' in source
    assert "/mnt/c/" not in source
    assert "docker compose" in source
    assert "down -v" not in source
    assert "sudo " not in source
    assert "STARTUP_TIMEOUT_SECONDS" in source
    assert "did not become healthy within" in source


def test_bootstrap_installs_validation_profiles_and_checks_prerequisites() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert "dev,postgres,kafka,ct2" in source
    assert 'python -m pip install -e ".[${INSTALL_PROFILE}]"' in source
    assert "python -m playwright install chromium" in source
    for command in ("git", "docker", "curl", "helm", "kind"):
        assert command in source
    assert "python -m ruff check ." in source
    assert "python -m pytest -q" in source


def test_bootstrap_separates_test_health_from_mock_provider_readiness() -> None:
    source = SCRIPT.read_text(encoding="utf-8")

    assert "18080/health" in source
    assert "18081/health" in source
    assert "18082/healthz" in source
    assert "18082/v1/models" in source
    assert "exc.code != 503" in source
    assert 'get("local_provider") != "unavailable"' in source
    assert "incorrectly reported production-style readiness" in source
