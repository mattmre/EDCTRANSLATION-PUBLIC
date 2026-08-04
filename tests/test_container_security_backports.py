from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "container" / "apply_cpython_htmlparser_cve_2026_15308.py"


def _load_helper():
    spec = importlib.util.spec_from_file_location("htmlparser_backport", HELPER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_htmlparser_backport_matches_pinned_upstream_bytes(tmp_path: Path):
    helper = _load_helper()
    source = tmp_path / "source" / "html"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text("", encoding="utf-8")
    bytecode_dir = source / "__pycache__"
    bytecode_dir.mkdir()
    (bytecode_dir / "parser.cpython-314.pyc").write_bytes(b"stale bytecode")
    vulnerable = "\n# boundary\n".join(old for old, _new in helper.REPLACEMENTS)
    expected = "\n# boundary\n".join(new for _old, new in helper.REPLACEMENTS)
    (source / "parser.py").write_text(vulnerable, encoding="utf-8")

    import hashlib

    expected_digest = hashlib.sha256(expected.encode()).hexdigest()
    patched = helper.apply(
        source,
        tmp_path / "output" / "html",
        expected_sha256=expected_digest,
    )

    assert hashlib.sha256(patched.read_bytes()).hexdigest() == expected_digest
    text = patched.read_text(encoding="utf-8")
    assert "self._pending_len += len(data)" in text
    assert "self.rawdata = self.rawdata + data" not in text
    assert not (patched.parent / "__pycache__").exists()
