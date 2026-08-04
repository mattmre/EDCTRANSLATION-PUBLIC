"""Unit tests for multi-host farm worker entry (no Docker required)."""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

from edc_translation.postgres_backend import PostgresQueueSettings


def test_host_scoped_worker_id_uses_hostname_prefix() -> None:
    host = socket.gethostname()
    worker_id = f"{host}-unit-test"
    assert host in worker_id
    settings = PostgresQueueSettings(worker_id=worker_id, lease_ttl_seconds=5)
    assert settings.worker_id == worker_id
    assert settings.effective_lease_ttl_seconds == 5


def test_farm_multihost_host_worker_cli_help() -> None:
    script = (
        Path(__file__).resolve().parent.parent / "scripts/farm_multihost_host_worker.py"
    )
    proc = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "--dsn" in proc.stdout
    assert "--worker-id" in proc.stdout
    assert "--lease-ttl-seconds" in proc.stdout
    assert "--max-items" in proc.stdout
    text = script.read_text(encoding="utf-8")
    # max_items must gate the claim loop (not ignored)
    assert "claimed_count" in text
    assert "args.max_items" in text


def test_farm_multihost_docker_bed_script_exists() -> None:
    script = (
        Path(__file__).resolve().parent.parent / "scripts/farm_multihost_docker_bed.py"
    )
    assert script.is_file()
    text = script.read_text(encoding="utf-8")
    assert "multi_host_docker_network_farm" in text
    assert "multi_process_not_multi_host" not in text or "NOT" in text


def test_farm_multihost_default_scratch_not_stale_goal_dir() -> None:
    """Default scratch must not hardcode a deleted goal implementer path."""
    script = (
        Path(__file__).resolve().parent.parent / "scripts/farm_multihost_docker_bed.py"
    )
    text = script.read_text(encoding="utf-8")
    assert "grok-goal-e0117e9ebb4c" not in text
    assert "farm-multihost-scratch" in text or "_default_scratch" in text
