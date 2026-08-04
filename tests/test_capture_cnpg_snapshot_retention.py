from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "capture_cnpg_postgres",
    ROOT / "scripts/evidence-capture/capture_cnpg_postgres.py",
)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_snapshot_retention_reads_external_required_scheduled_backup(monkeypatch) -> None:
    backup = {
        "metadata": {
            "ownerReferences": [{"kind": "ScheduledBackup", "name": "daily"}]
        },
        "spec": {"method": "volumeSnapshot"},
    }
    monkeypatch.setattr(
        MODULE,
        "kubectl_json",
        lambda *_args, **_kwargs: {
            "metadata": {
                "annotations": {
                    "edc-translation.io/snapshot-retention-management": "external-required"
                }
            }
        },
    )

    assert MODULE._backup_retention_policy("production", backup) == "external-required"


def test_snapshot_method_does_not_invent_numeric_retention(monkeypatch) -> None:
    monkeypatch.setattr(MODULE, "kubectl_json", lambda *_args, **_kwargs: {})
    backup = {"metadata": {}, "spec": {"method": "volumeSnapshot"}}

    assert MODULE._backup_retention_policy("production", backup) == ""


def test_external_required_marker_cannot_become_passed_proof() -> None:
    retention = {"retention_policy": "external-required"}

    with pytest.raises(SystemExit) as exc:
        MODULE._require_external_retention_proof(
            retention,
            external_retention_policy_ref="",
            review_ref="review://approved/42",
        )

    assert exc.value.code == 2
    assert "external_policy_ref" not in retention


def test_external_required_needs_policy_ref_and_review() -> None:
    retention = {"retention_policy": "external-required"}

    with pytest.raises(SystemExit):
        MODULE._require_external_retention_proof(
            retention,
            external_retention_policy_ref="policy://retention/2026-07",
            review_ref="",
        )

    MODULE._require_external_retention_proof(
        retention,
        external_retention_policy_ref="policy://retention/2026-07",
        review_ref="review://approved/42",
    )
    assert retention["external_policy_ref"] == "policy://retention/2026-07"
