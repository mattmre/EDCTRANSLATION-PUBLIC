"""Apply CPython's CVE-2026-15308 fix to a copied stdlib html package."""

from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

UPSTREAM_COMMIT = "07efb08123ba9367a7107325adb9d5626dca1ca9"
EXPECTED_SHA256 = "5c5ed245889135564e75dfed9a47aeb6b4d3e5a2e9614d918a986767e3747539"

REPLACEMENTS = (
    (
        """        self._escapable = True
        super().reset()
""",
        """        self._escapable = True
        self._pending = []
        self._pending_len = 0
        self._parse_threshold = 1
        super().reset()
""",
    ),
    (
        """        self.rawdata = self.rawdata + data
        self.goahead(0)

    def close(self):
        \"\"\"Handle any buffered data.\"\"\"
        self.goahead(1)
""",
        """        # Accumulate new data in a list and only join and parse it once
        # enough has piled up.  Rescanning an unparsed buffer (e.g. an
        # unterminated tag) and concatenating onto it on every call would
        # both be quadratic in the input size.
        self._pending_len += len(data)
        if self._pending_len < self._parse_threshold:
            self._pending.append(data)
        else:
            if not self._pending:
                self.rawdata += data
            else:
                self._pending.append(data)
                self.rawdata += ''.join(self._pending)
                self._pending.clear()
            self._pending_len = 0
            n = len(self.rawdata)
            self.goahead(0)
            if len(self.rawdata) < n:
                # Some data was parsed; resume on the next call.
                self._parse_threshold = 1
            else:
                # Nothing was parsed; wait until the buffer doubles.
                self._parse_threshold = len(self.rawdata)

    def close(self):
        \"\"\"Handle any buffered data.\"\"\"
        if self._pending:
            self.rawdata += ''.join(self._pending)
            self._pending.clear()
            self._pending_len = 0
        self.goahead(1)
""",
    ),
    (
        """        match = commentclose.search(rawdata, i+4)
        if not match:
            match = commentabruptclose.match(rawdata, i+4)
            if not match:
                return -1
""",
        """        # An empty comment is abruptly closed by the first \">\" or \"->\",
        # taking priority over a later \"-->\" or \"--!>\" close.
        match = commentabruptclose.match(rawdata, i+4)
        if not match:
            match = commentclose.search(rawdata, i+4)
            if not match:
                return -1
""",
    ),
)


def apply(
    source_package: Path,
    output_package: Path,
    expected_sha256: str = EXPECTED_SHA256,
) -> Path:
    if output_package.exists():
        raise RuntimeError(f"output already exists: {output_package}")
    shutil.copytree(source_package, output_package)
    parser = output_package / "parser.py"
    text = parser.read_text(encoding="utf-8")
    for old, new in REPLACEMENTS:
        if text.count(old) != 1:
            raise RuntimeError("pinned CPython source no longer matches backport input")
        text = text.replace(old, new)
    parser.write_text(text, encoding="utf-8")
    for bytecode_dir in output_package.rglob("__pycache__"):
        shutil.rmtree(bytecode_dir)
    digest = hashlib.sha256(parser.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise RuntimeError(
            f"backport output {digest} does not match upstream {UPSTREAM_COMMIT}"
        )
    return parser


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} SOURCE_HTML_PACKAGE OUTPUT_HTML_PACKAGE")
    print(apply(Path(sys.argv[1]), Path(sys.argv[2])))
