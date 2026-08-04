from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from scripts.runtime_remediation_vex import (
    CVE_ID,
    PARSER_PATH,
    PARSER_SHA256,
    PYTHON_PACKAGE_PURL,
    UPSTREAM_COMMIT,
    build_openvex,
)


PRODUCT = "ghcr.io/example/edc-translation@sha256:" + "a" * 64


def _probe(path: Path, **changes) -> Path:
    payload = {
        "parser_path": PARSER_PATH,
        "parser_sha256": PARSER_SHA256,
        "parser_backport_active": True,
    }
    payload.update(changes)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_openvex_is_exact_product_package_and_remediation_bound(tmp_path: Path) -> None:
    timestamp = datetime(2026, 7, 19, 4, 30, tzinfo=UTC)
    payload = build_openvex(
        product=PRODUCT,
        runtime_inspection=_probe(tmp_path / "runtime.json"),
        timestamp=timestamp,
    )

    assert payload["@context"] == "https://openvex.dev/ns/v0.2.0"
    assert payload["timestamp"] == "2026-07-19T04:30:00Z"
    statement = payload["statements"]
    assert statement == [
        {
            "vulnerability": {"name": CVE_ID},
            "products": [
                {
                    "@id": PRODUCT,
                    "subcomponents": [{"@id": PYTHON_PACKAGE_PURL}],
                }
            ],
            "status": "fixed",
            "status_notes": statement[0]["status_notes"],
            "timestamp": "2026-07-19T04:30:00Z",
        }
    ]
    assert UPSTREAM_COMMIT in statement[0]["status_notes"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"parser_path": "/usr/lib/python3.14/html/parser.py"}, "overlay"),
        ({"parser_sha256": "0" * 64}, "pinned upstream backport"),
        ({"parser_backport_active": False}, "not active"),
    ],
)
def test_openvex_fails_closed_when_runtime_remediation_is_unproven(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_openvex(
            product=PRODUCT,
            runtime_inspection=_probe(tmp_path / "runtime.json", **changes),
        )


@pytest.mark.parametrize("product", ("", "moving tag", "@bad"))
def test_openvex_rejects_invalid_product_identity(tmp_path: Path, product: str) -> None:
    with pytest.raises(ValueError, match="product"):
        build_openvex(
            product=product,
            runtime_inspection=_probe(tmp_path / "runtime.json"),
        )


def test_openvex_rejects_non_regular_runtime_probe(tmp_path: Path) -> None:
    target = _probe(tmp_path / "runtime.json")
    link = tmp_path / "runtime-link.json"
    link.symlink_to(target)
    with pytest.raises(ValueError, match="regular local JSON"):
        build_openvex(product=PRODUCT, runtime_inspection=link)


def test_local_image_inspection_uses_vex_without_cve_id_bypass() -> None:
    script = Path("scripts/local_release_image_inspection.sh").read_text(
        encoding="utf-8"
    )

    assert "scripts/runtime_remediation_vex.py" in script
    assert '--vex "$OUT_DIR/runtime-remediation.openvex.json"' in script
    assert 'GRYPE_HIGH="$(jq' in script
    assert 'GRYPE_VEX_FIXED_HIGH="$(jq' in script
    assert '.vulnerability.id != "CVE-2026-15308"' not in script
    assert '"$GRYPE_HIGH" == "0"' in script
    assert '"$GRYPE_VEX_FIXED_HIGH" == "1"' in script
    assert "runtime-remediation.openvex.json sbom.spdx.json" in script
