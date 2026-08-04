#!/usr/bin/env python3
"""ET-C3 SIDECAR smoke: health → submit → status on shipped API.

Usage:
  python scripts/sidecar_edcommander_smoke.py
  EDC_TRANSLATION_BASE_URL=http://127.0.0.1:18080 python scripts/sidecar_edcommander_smoke.py
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from edc_translation.sidecar_smoke import (  # noqa: E402
    run_document_bundle_sidecar_smoke,
    run_sidecar_smoke,
)


def main() -> int:
    import subprocess
    from datetime import datetime, timezone

    base = (os.environ.get("EDC_TRANSLATION_BASE_URL") or "").strip() or None
    text_result = run_sidecar_smoke(base_url=base)
    bundle_result = run_document_bundle_sidecar_smoke(base_url=base)
    try:
        git_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        git_sha = "unknown"
    ok = bool(text_result.ok and bundle_result.ok)
    payload = {
        "artifact_type": "edc_translation_sidecar_edcommander_smoke",
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_sha": git_sha,
        "text_job": text_result.to_dict(),
        "document_bundle": bundle_result.to_dict(),
        "ok": ok,
        "pass": ok,
        "label": "sidecar_edcommander_api_path",
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    out = (
        ROOT
        / "docs/certification/etm-evidence-20260728"
        / "sidecar-edcommander-smoke.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
