from __future__ import annotations

import json
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.cli import main as cli_main
from edc_translation.client import TranslationClient

ROOT = Path(__file__).resolve().parent.parent
LOCAL_ARTIFACT = ROOT / "examples" / "e2e-demo" / "local-evidence-artifact.local.json"
PRODUCT_ARTIFACT = ROOT / "examples" / "e2e-demo" / "product-e2e-artifact.local.json"


def test_phase07_cli_and_client_expose_bounded_bhs_evidence_manifest(
    tmp_path: Path,
    capsys,
    monkeypatch,
):
    for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values():
        monkeypatch.delenv(spec["env"], raising=False)
    monkeypatch.setenv("PHASE07_SENTINEL_SECRET_VALUE", "phase07-do-not-leak")

    manifest_path = tmp_path / "phase07-bhs-manifest.json"
    args = [
        "bhs-run",
        "--local-evidence-artifact",
        str(LOCAL_ARTIFACT),
        "--product-e2e-artifact",
        str(PRODUCT_ARTIFACT),
        "--out",
        str(manifest_path),
    ]

    assert cli_main(args) == 1
    cli_payload = json.loads(capsys.readouterr().out)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    client = TranslationClient()
    client_rubric = client.bhs_rubric_status(
        local_evidence_artifact=str(LOCAL_ARTIFACT),
        product_e2e_artifact=str(PRODUCT_ARTIFACT),
    )
    client_manifest = client.bhs_evidence_manifest(
        local_evidence_artifact=str(LOCAL_ARTIFACT),
        product_e2e_artifact=str(PRODUCT_ARTIFACT),
    )

    assert cli_payload["bhs_rubric"]["lanes"]["local"]["score"] == 100
    assert cli_payload["bhs_rubric"]["lanes"]["product_e2e"]["score"] == 50
    assert cli_payload["bhs_rubric"]["lanes"]["production_live"]["score"] == 0
    assert cli_payload["bhs_rubric"]["claimable_100"] is False

    assert client_rubric["lanes"]["local"]["score"] == 100
    assert client_rubric["lanes"]["product_e2e"]["score"] == 50
    assert client_rubric["claimable_100"] is False
    assert client_manifest["claimable_100"] is False

    assert manifest["local_evidence_artifact_valid"] is True
    assert manifest["product_e2e_artifact_valid"] is True
    assert manifest["live_smoke_artifact_valid"] is False
    assert set(manifest["env_var_names"]) == {
        spec["env"] for spec in PRODUCTION_EVIDENCE_REQUIREMENTS.values()
    }
    rendered_manifest = json.dumps(manifest)
    assert str(LOCAL_ARTIFACT) not in rendered_manifest
    assert str(PRODUCT_ARTIFACT) not in rendered_manifest
    assert "phase07-do-not-leak" not in rendered_manifest
