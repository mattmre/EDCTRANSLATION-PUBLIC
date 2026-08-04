from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def test_bhs_status_blocks_independent_100_claim():
    text = (ROOT / "BHS_STATUS.md").read_text(encoding="utf-8")

    assert "does not yet have an independent" in text
    assert "100/100 BHS score" in text
    # Tip state must stay non-claimable; historical foundation snapshot retained.
    assert "## Current authoritative tip state —" in text
    assert "**claimable_100:** `false`" in text or "`claimable_100` is false" in text
    assert "PR #115" in text or "ZRC" in text
    assert "Historical note — 2026-07-10" in text or "2026-07-10" in text
    assert "`aggregate_local` is 0" in text
    assert "historical external OCR-remediation planning" in text
    assert "| Local BHS | 99/100 | Local remediation evidence only. |" in text
    assert "| Product E2E | 96/100 | Deployed local stack evidence only. |" in text
    assert (
        "| Production/live BHS | 78/100 | Blocked on operator/legal/production evidence. |"
        in text
    )
    assert "Do not claim `EDC_TRANSLATION` is BHS 100/100" in text


def test_bhs_status_records_process_guardrails():
    text = (ROOT / "BHS_STATUS.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert "## Current Evidence Pass" in text
    assert "## Process Guardrails" in text
    assert "Define the `EDC_TRANSLATION`-specific scoring rubric." in text
    assert "Require a separate review artifact for any score increase." in text
    assert "BHS status is tracked in [BHS_STATUS.md](BHS_STATUS.md)." in readme
