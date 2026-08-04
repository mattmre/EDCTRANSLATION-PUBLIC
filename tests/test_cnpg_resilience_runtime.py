"""Executable Helm checks for CNPG backup and restore resilience."""

from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CHART = ROOT / "helm" / "edc-translation"


def _helm(
    *args: str,
    offline_validation: bool = True,
) -> subprocess.CompletedProcess[str]:
    command = ["helm", "template", "resilience", str(CHART), *args]
    if offline_validation:
        command.extend(
            [
                "--set",
                "cnpg.backups.volumeSnapshot.offlineRenderValidation=true",
            ]
        )
    return subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
    )


def test_backup_method_is_explicit_in_scheduled_and_manual_backups() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.immediate=true",
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.count('method: "volumeSnapshot"') == 2
    assert "backup:\n    volumeSnapshot:" in result.stdout
    assert 'className: "edc-translation-postgres-snapshots"' in result.stdout
    assert "edc-translation.io/retention-policy" not in result.stdout
    assert 'edc-translation.io/snapshot-retention-management: "external-required"' in result.stdout
    assert 'edc-translation.io/snapshot-validation: "offline-render-only-not-runtime-proof"' in result.stdout


def test_live_install_fails_without_volume_snapshot_crds() -> None:
    result = _helm("--set", "cnpg.enabled=true", offline_validation=False)

    assert result.returncode != 0
    assert "require snapshot.storage.k8s.io/v1/VolumeSnapshot" in result.stderr


def test_live_install_fails_when_named_snapshot_class_lookup_is_missing() -> None:
    result = _helm(
        "--set",
        "cnpg.enabled=true",
        "--api-versions",
        "snapshot.storage.k8s.io/v1/VolumeSnapshot",
        "--api-versions",
        "snapshot.storage.k8s.io/v1/VolumeSnapshotClass",
        offline_validation=False,
    )

    assert result.returncode != 0
    assert "require existing VolumeSnapshotClass" in result.stderr


def test_production_values_do_not_bypass_live_snapshot_preflight() -> None:
    production = (CHART / "values-production.yaml").read_text(encoding="utf-8")
    assert "offlineRenderValidation: true" not in production


def test_volume_snapshot_backup_fails_closed_without_snapshot_class() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.volumeSnapshot.className=",
    )

    assert result.returncode != 0
    assert "cnpg.backups.volumeSnapshot.className is required" in result.stderr


def test_backup_method_rejects_unknown_or_unconfigured_backends() -> None:
    unknown = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.method=filesystem",
    )
    assert unknown.returncode != 0
    assert "cnpg.backups.method must be one of" in unknown.stderr

    object_store = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.method=barmanObjectStore",
    )
    assert object_store.returncode != 0
    assert "currently supports only volumeSnapshot" in object_store.stderr


def test_volume_snapshot_renders_optional_wal_snapshot_class() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.volumeSnapshot.walClassName=postgres-wal-snapshots",
    )
    assert result.returncode == 0, result.stderr
    assert 'walClassName: "postgres-wal-snapshots"' in result.stdout


def test_immediate_backup_requires_enabled_backup_configuration() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.backups.enabled=false",
        "--set", "cnpg.backups.immediate=true",
    )
    assert result.returncode != 0
    assert "immediate requires cnpg.backups.enabled=true" in result.stderr


def test_schedule_requires_nonempty_six_field_cnpg_cron() -> None:
    for schedule in ("", "0 3 * * *", "not a valid schedule"):
        result = _helm(
            "--set",
            "cnpg.enabled=true",
            "--set-string",
            f"cnpg.backups.schedule={schedule}",
        )
        assert result.returncode != 0
        assert "must be a non-empty six-field CNPG cron expression" in result.stderr


def test_immediate_backup_name_is_required_and_dns_safe() -> None:
    for name in ("", "INVALID_NAME"):
        result = _helm(
            "--set",
            "cnpg.enabled=true",
            "--set",
            "cnpg.backups.immediate=true",
            "--set-string",
            f"cnpg.backups.immediateName={name}",
        )
        assert result.returncode != 0
        expected = "is required" if not name else "valid DNS-1123 subdomain"
        assert expected in result.stderr


def test_restore_drill_bootstraps_isolated_cluster_from_named_backup() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.restoreDrill.enabled=true",
        "--set", "cnpg.restoreDrill.backupName=verified-backup-20260710",
    )

    assert result.returncode == 0, result.stderr
    assert "name: edc-translation-postgres-restore" in result.stdout
    assert "app.kubernetes.io/component: postgres-restore-drill" in result.stdout
    assert "name: verified-backup-20260710" in result.stdout


def test_restore_drill_fails_closed_without_backup_identity() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.restoreDrill.enabled=true",
    )

    assert result.returncode != 0
    assert "cnpg.restoreDrill.backupName is required" in result.stderr


def test_restore_drill_cannot_overwrite_primary_cluster() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.restoreDrill.enabled=true",
        "--set", "cnpg.restoreDrill.backupName=verified-backup",
        "--set", "cnpg.restoreDrill.clusterName=edc-translation-postgres",
    )

    assert result.returncode != 0
    assert "cnpg.restoreDrill.clusterName must differ" in result.stderr


def test_restore_drill_rejects_invalid_kubernetes_names() -> None:
    result = _helm(
        "--set", "cnpg.enabled=true",
        "--set", "cnpg.restoreDrill.enabled=true",
        "--set", "cnpg.restoreDrill.clusterName=INVALID_NAME",
        "--set", "cnpg.restoreDrill.backupName=INVALID_NAME",
    )
    assert result.returncode != 0
    assert "clusterName must be a valid DNS-1123 label" in result.stderr
