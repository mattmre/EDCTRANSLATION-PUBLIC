"""Tests for operator evidence intake harness (shipped validators only)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_operator_evidence_intake_reports_nonclaimable_without_production_env(
    tmp_path: Path,
) -> None:
    out = tmp_path / "report.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith("TRANSLATION_")}
    env.pop("KUBECONFIG", None)
    env.pop("PLUGIN_SANDBOX_RUNTIME_PROOF", None)
    env["PATH"] = os.environ.get("PATH", "")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/operator_evidence_intake.py"),
            "--local-evidence",
            str(ROOT / "docs/evidence/v1-local-evidence-tip-20260728.json"),
            "--product-e2e",
            str(ROOT / "docs/evidence/v1-product-e2e-tip-20260728.json"),
            "--live-smoke",
            str(ROOT / "docs/evidence/v1-live-smoke-ollama-llama32-20260728.json"),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["claimable_100"] is False
    assert report["lanes"]["local"]["score"] == 100
    assert report["lanes"]["product_e2e"]["score"] == 100
    assert report["lanes"]["production_live"]["score"] == 0
    assert report["production_evidence"]["valid_count"] == 0
    assert report["production_evidence"]["required_count"] >= 15
    assert any("TRANSLATION_" in b or "manual" in b.lower() for b in report["blockers"])


def test_kind_operational_snapshot_is_explicitly_non_production() -> None:
    path = ROOT / "docs/evidence/v1-kind-operational-snapshot-20260728.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["environment"] == "local-kind"
    assert payload["artifact_type"] == "edc_translation_kind_operational_snapshot"
    assert "not production" in payload["claim_boundary"].lower()


def test_operator_slot_checklist_matches_shipped_requirements_and_is_nonclaimable() -> None:
    """Checklist is readiness only — must track shipped requirements and never claim 100."""
    from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS

    path = ROOT / "docs/evidence/v1-release-operator-slots/operator-slot-checklist.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["artifact_type"] == "edc_translation_operator_slot_checklist"
    assert payload["not_production_evidence"] is True
    assert payload["claimable_100"] is False
    slot_envs = {slot["env"] for slot in payload["slots"]}
    required_envs = {spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()}
    assert slot_envs == required_envs
    assert len(payload["slots"]) == len(PRODUCTION_EVIDENCE_REQUIREMENTS)
    env_example = (
        ROOT / "docs/evidence/v1-release-operator-slots/operator-evidence-env.example"
    )
    assert env_example.is_file()
    text = env_example.read_text(encoding="utf-8")
    for env_name in required_envs:
        assert env_name in text


def test_claimability_status_snapshot_is_explicitly_nonclaimable() -> None:
    path = ROOT / "docs/evidence/v1-claimability-status-20260728.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["artifact_type"] == "edc_translation_claimability_status"
    assert payload["claimable_100"] is False
    assert payload["official_bhs_score"] == 0
    assert payload["lanes"]["local"] == 100
    assert payload["lanes"]["product_e2e"] == 100
    assert payload["lanes"]["production_live"] == 0
    assert payload["production_evidence"]["valid_count"] == 0
    assert payload["production_evidence"]["required_count"] >= 15
    assert "not" in payload["claim_boundary"].lower()
    assert "OPERATOR-UNLOCK-ONE-PAGER" in payload["operator_unlock"]["one_pager"]


def test_claimability_recheck_script_writes_nonclaimable_status(tmp_path: Path) -> None:
    """Recheck drives shipped intake; empty production still exits 2 and is honest."""
    status_out = tmp_path / "status.json"
    intake_out = tmp_path / "intake.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith("TRANSLATION_")}
    env.pop("KUBECONFIG", None)
    env.pop("PLUGIN_SANDBOX_RUNTIME_PROOF", None)
    env["PATH"] = os.environ.get("PATH", "")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/claimability_recheck.py"),
            "--local-evidence",
            str(ROOT / "docs/evidence/v1-local-evidence-tip-20260728.json"),
            "--product-e2e",
            str(ROOT / "docs/evidence/v1-product-e2e-tip-20260728.json"),
            "--live-smoke",
            str(ROOT / "docs/evidence/v1-live-smoke-ollama-llama32-20260728.json"),
            "--status-out",
            str(status_out),
            "--intake-out",
            str(intake_out),
        ],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    status = json.loads(status_out.read_text(encoding="utf-8"))
    intake = json.loads(intake_out.read_text(encoding="utf-8"))
    assert status["claimable_100"] is False
    assert status["official_bhs_score"] == 0
    assert status["lanes"]["local"] == 100
    assert status["lanes"]["product_e2e"] == 100
    assert status["lanes"]["production_live"] == 0
    assert status["production_evidence"]["valid_count"] == 0
    assert intake["claimable_100"] is False
    assert "claimability_recheck" in status["claim_boundary"] or "Honest" in status[
        "claim_boundary"
    ]


def test_repo_drop_dir_contains_no_production_claim_packages() -> None:
    """Shipped drop-dir is a naming scaffold only — never pretends to be filled."""
    drop = ROOT / "docs/evidence/v1-release-operator-slots/drop-dir"
    assert drop.is_dir()
    assert (drop / "README.md").is_file()
    json_files = sorted(drop.glob("*.json"))
    assert json_files == [], f"drop-dir must not ship claim packages: {json_files}"
    readme = (drop / "README.md").read_text(encoding="utf-8")
    assert "auth-provider.json" in readme
    assert "edc_translation_production_evidence" in readme
    assert "Forbidden" in readme


def test_production_dir_empty_still_nonclaimable(tmp_path: Path) -> None:
    empty = tmp_path / "packages"
    empty.mkdir()
    out = tmp_path / "report.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith("TRANSLATION_")}
    env.pop("KUBECONFIG", None)
    env.pop("PLUGIN_SANDBOX_RUNTIME_PROOF", None)
    env["PATH"] = os.environ.get("PATH", "")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/operator_evidence_intake.py"),
            "--production-dir",
            str(empty),
            "--local-evidence",
            str(ROOT / "docs/evidence/v1-local-evidence-tip-20260728.json"),
            "--product-e2e",
            str(ROOT / "docs/evidence/v1-product-e2e-tip-20260728.json"),
            "--live-smoke",
            str(ROOT / "docs/evidence/v1-live-smoke-ollama-llama32-20260728.json"),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["claimable_100"] is False
    assert report["production_evidence"]["valid_count"] == 0
    assert report["production_dir"]["path"] == str(empty)


def test_production_dir_wires_real_package_without_forcing_claimable(
    tmp_path: Path,
) -> None:
    """One valid production package improves valid_count but not claimable_100."""
    from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS

    packages = tmp_path / "packages"
    packages.mkdir()
    name = "backup-restore"
    spec = PRODUCTION_EVIDENCE_REQUIREMENTS[name]
    artifact = {
        "artifact_type": "edc_translation_production_evidence",
        "requirement": name,
        "status": "passed",
        "environment": "approved_staging",
        "reviewed_by": "operator-test-fixture",
        "timestamp": "2026-07-28T00:00:00Z",
        "controls": [
            {
                "id": control_id,
                "passed": True,
                "evidence_ref": f"evidence://test/{control_id}",
                "command": f"test-command-{control_id}",
            }
            for control_id in spec["controls"]
        ],
    }
    (packages / f"{name}.json").write_text(
        json.dumps(artifact, indent=2) + "\n", encoding="utf-8"
    )
    out = tmp_path / "report.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith("TRANSLATION_")}
    env.pop("KUBECONFIG", None)
    env.pop("PLUGIN_SANDBOX_RUNTIME_PROOF", None)
    env["PATH"] = os.environ.get("PATH", "")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/operator_evidence_intake.py"),
            "--production-dir",
            str(packages),
            "--local-evidence",
            str(ROOT / "docs/evidence/v1-local-evidence-tip-20260728.json"),
            "--product-e2e",
            str(ROOT / "docs/evidence/v1-product-e2e-tip-20260728.json"),
            "--live-smoke",
            str(ROOT / "docs/evidence/v1-live-smoke-ollama-llama32-20260728.json"),
            "--out",
            str(out),
        ],
        cwd=ROOT,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["claimable_100"] is False
    assert report["production_evidence"]["valid_count"] == 1
    assert any(
        "backup-restore" in note or "BACKUP_RESTORE" in note
        for note in report["production_dir"]["wired"]
    )
    invalid_reqs = {
        item["requirement"] for item in report["production_evidence"]["invalid"]
    }
    assert name not in invalid_reqs
