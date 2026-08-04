#!/usr/bin/env python3
"""Mirror product surfaces into the public release repository.

Copies only allowlisted product/operator paths from the private EDC_TRANSLATION
tree into EDCTRANSLATION-PUBLIC (or another destination). Explicitly denies
internal remediation campaigns, agent notes, local evidence packages, ledgers,
and secret-bearing paths.

Usage (from private repo root):

  python scripts/sync_public_release.py --dest ../EDCTRANSLATION-PUBLIC --dry-run
  python scripts/sync_public_release.py --dest ../EDCTRANSLATION-PUBLIC

Does not push remotes, invent claim packages, or set claimable_100.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import stat
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Top-level / recursive allowlist (relative posix paths). Directories copy tree.
ALLOW_PATHS: tuple[str, ...] = (
    "edc_translation",
    "schemas",
    "helm",
    "ansible",
    "gitops",
    "examples",
    "container",
    "Dockerfile",
    "docker-compose.local.yml",
    "docker-compose.prod.yml",
    "docker-compose.single-machine.yml",
    "LICENSE",
    "NOTICE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "pyproject.toml",
    "smoke.config.json",
    "docs/api",
    "docs/live-provider-setup.md",
    "docs/help",
    "docs/runbooks",
    "docs/adr",
    "docs/setup",
    "docs/user",
    "docs/releases/v1.2.0.md",
    "docs/README.md",
    # Product tests (no secrets in fixtures by design); still scanned.
    "tests",
    "scripts/smoke_pipeline.py",
    "scripts/smoke.sh",
    "scripts/smoke.ps1",
    "scripts/production_test_readiness.py",
    "scripts/sidecar_edcommander_smoke.py",
    "scripts/generate_openapi.py",
    "scripts/release_artifacts.py",
    "scripts/sync_public_release.py",
    "scripts/build_docs_site.py",
    "scripts/smoke.config.json.example",
    "scripts/smoke.config.json.README.md",
)

# Never copy these path prefixes or names (anywhere under an allowlisted tree).
DENY_GLOBS: tuple[str, ...] = (
    "**/__pycache__/**",
    "**/*.pyc",
    "**/.pytest_cache/**",
    "**/.mypy_cache/**",
    "**/.ruff_cache/**",
    "**/.venv/**",
    "**/node_modules/**",
    "**/.env",
    "**/.env.*",
    "**/*.pem",
    "**/*.key",
    "**/id_rsa*",
    "**/credentials*",
    "**/secrets*",
    # Internal campaign / honesty / agent surfaces
    "**/docs/aep-remediation/**",
    "**/docs/certification/**",
    "**/docs/planning/**",
    "**/docs/reviews/**",
    "**/docs/evidence/**",
    "**/docs/agents/**",
    "**/docs/conventions/**",
    "**/docs/site/**",
    "**/AGENTS.md",
    "**/CLAUDE.md",
    "**/BHS_STATUS.md",
    "**/v3.5/**",
    "**/phase-corpus.yaml",
    "**/phase-criteria.yaml",
    "**/source-tier-backing-rule.yaml",
    "**/out/**",
    "**/tmp/**",
    "**/build/**",
    "**/hooks/**",
    "**/commands/**",
    "**/reports/**",
)

# Filename deny (basename match)
DENY_BASENAMES: frozenset[str] = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
        "desktop.ini",
        "bhs-manifest.json",
        "intake-report.json",
    }
)

# High-confidence live secrets. Test fixtures that plant fake tokens for
# scanners are excluded via path rules in _scan_secrets.
SECRET_PATTERNS_HARD: tuple[re.Pattern[str], ...] = (
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{36,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    re.compile(r"\bsk-live-[A-Za-z0-9]{20,}\b"),
)

# Soft patterns outside tests/examples/docs/compose lab samples.
SECRET_PATTERNS_SOFT: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-]{24,}['\"]"),
)

TEXT_SUFFIXES = frozenset(
    {
        ".py",
        ".md",
        ".toml",
        ".yml",
        ".yaml",
        ".json",
        ".txt",
        ".sh",
        ".ps1",
        ".example",
        ".cfg",
        ".ini",
        ".sql",
        ".html",
        ".css",
        ".js",
        ".ts",
        ".tsx",
        ".svg",
        ".Dockerfile",
        "",
    }
)


@dataclass
class SyncReport:
    source: str
    dest: str
    dry_run: bool
    copied: list[str]
    skipped_denied: list[str]
    skipped_unchanged: list[str]
    secret_hits: list[str]
    rewritten: list[str]
    generated_at: str


def _posix(path: Path) -> str:
    return path.as_posix()


def _is_denied(rel: Path) -> bool:
    rel_s = _posix(rel)
    if rel.name in DENY_BASENAMES:
        return True
    for pattern in DENY_GLOBS:
        if fnmatch.fnmatch(rel_s, pattern) or fnmatch.fnmatch("/" + rel_s, pattern):
            return True
        # also match directory prefixes
        if pattern.endswith("/**"):
            prefix = pattern[:-3].lstrip("*/")
            if prefix and (rel_s == prefix or rel_s.startswith(prefix + "/")):
                return True
    return False


def _iter_allowed_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for item in ALLOW_PATHS:
        src = root / item
        if not src.exists():
            continue
        if src.is_file():
            rel = Path(item)
            if not _is_denied(rel):
                files.append(rel)
            continue
        for path in src.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if _is_denied(rel):
                continue
            files.append(rel)
    # stable unique
    seen: set[str] = set()
    ordered: list[Path] = []
    for rel in sorted(files, key=lambda p: _posix(p)):
        key = _posix(rel)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(rel)
    return ordered


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _scan_secrets(path: Path, rel: Path) -> list[str]:
    hits: list[str] = []
    if path.stat().st_size > 2_000_000:
        return hits
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return hits
    rel_s = _posix(rel)
    # Planted scanner fixtures / lab compose credentials are not live secrets.
    if rel_s.startswith("tests/") or rel_s.startswith("examples/"):
        for pattern in SECRET_PATTERNS_HARD[:1]:  # private keys only
            if pattern.search(text):
                hits.append(f"{_posix(rel)}: HARD matched private key block")
        return hits
    for pattern in SECRET_PATTERNS_HARD:
        if pattern.search(text):
            hits.append(f"{_posix(rel)}: HARD matched {pattern.pattern[:48]}")
    if rel_s.startswith("docs/") or rel_s.startswith("docker-compose"):
        return hits
    for pattern in SECRET_PATTERNS_SOFT:
        if pattern.search(text):
            hits.append(f"{_posix(rel)}: SOFT matched {pattern.pattern[:48]}")
    return hits


def _rewrite_public_pyproject(text: str) -> str:
    """Point package URLs at the public repository."""
    text = text.replace(
        "https://github.com/mattmre/EDC_TRANSLATION",
        "https://github.com/mattmre/EDCTRANSLATION-PUBLIC",
    )
    # Private agent/docs paths must not be required for public install.
    return text


def _should_rewrite(rel: Path) -> bool:
    return _posix(rel) in {"pyproject.toml", "CHANGELOG.md", "docs/releases/v1.2.0.md"}


def sync(
    *,
    source: Path,
    dest: Path,
    dry_run: bool,
    fail_on_secrets: bool,
) -> SyncReport:
    source = source.resolve()
    dest = dest.resolve()
    if not dest.exists() or not (dest / ".git").exists():
        raise SystemExit(
            f"destination must be an existing git checkout: {dest}\n"
            "Expected EDCTRANSLATION-PUBLIC (or similar) with its own history."
        )

    copied: list[str] = []
    skipped_denied: list[str] = []
    skipped_unchanged: list[str] = []
    secret_hits: list[str] = []
    rewritten: list[str] = []

    # Record denied allowlist roots that exist but entire tree denied — N/A
    files = _iter_allowed_files(source)
    for rel in files:
        src_path = source / rel
        secret_hits.extend(_scan_secrets(src_path, rel))

    if secret_hits and fail_on_secrets:
        report = SyncReport(
            source=str(source),
            dest=str(dest),
            dry_run=dry_run,
            copied=[],
            skipped_denied=skipped_denied,
            skipped_unchanged=[],
            secret_hits=secret_hits,
            rewritten=[],
            generated_at=datetime.now(timezone.utc).isoformat(),
        )
        print(json.dumps(asdict(report), indent=2), file=sys.stderr)
        raise SystemExit(f"refusing sync: {len(secret_hits)} secret-pattern hit(s)")

    for rel in files:
        src_path = source / rel
        dst_path = dest / rel
        payload = src_path.read_bytes()
        if _should_rewrite(rel):
            try:
                text = payload.decode("utf-8")
            except UnicodeDecodeError:
                text = None
            if text is not None:
                new_text = text
                if rel.name == "pyproject.toml":
                    new_text = _rewrite_public_pyproject(text)
                if new_text != text:
                    payload = new_text.encode("utf-8")
                    rewritten.append(_posix(rel))

        if dst_path.exists() and dst_path.is_file():
            if _file_sha256(dst_path) == hashlib.sha256(payload).hexdigest():
                skipped_unchanged.append(_posix(rel))
                continue

        copied.append(_posix(rel))
        if dry_run:
            continue
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        dst_path.write_bytes(payload)
        # preserve executable bit for scripts
        mode = src_path.stat().st_mode
        if mode & stat.S_IXUSR:
            dst_path.chmod(mode & 0o777)

    # Public-facing release note fragment for operators of the public tree
    public_note = dest / "docs" / "releases" / "PUBLIC_MIRROR.md"
    note_body = (
        "# Public mirror of EDC Translation\n\n"
        f"- Product version: **1.2.0**\n"
        f"- Mirrored from private product tree: `{source.name}`\n"
        f"- Generated (UTC): {datetime.now(timezone.utc).isoformat()}\n"
        "- This tree excludes internal remediation campaigns, agent notes,\n"
        "  local evidence packages, and secret-bearing paths.\n"
        "- `claimable_100` remains false until operator production packages\n"
        "  and an independent manual score exist.\n"
    )
    if not dry_run:
        public_note.parent.mkdir(parents=True, exist_ok=True)
        if not public_note.exists() or public_note.read_text(encoding="utf-8") != note_body:
            public_note.write_text(note_body, encoding="utf-8")
            if _posix(public_note.relative_to(dest)) not in copied:
                copied.append(_posix(public_note.relative_to(dest)))
    else:
        copied.append("docs/releases/PUBLIC_MIRROR.md")

    return SyncReport(
        source=str(source),
        dest=str(dest),
        dry_run=dry_run,
        copied=copied,
        skipped_denied=skipped_denied,
        skipped_unchanged=skipped_unchanged,
        secret_hits=secret_hits,
        rewritten=rewritten,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT,
        help="Private product repo root (default: this checkout)",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        required=True,
        help="Public release repo checkout (e.g. ../EDCTRANSLATION-PUBLIC)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report planned copies without writing",
    )
    parser.add_argument(
        "--allow-secret-hits",
        action="store_true",
        help="Do not fail when secret patterns match (still report)",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Optional JSON report path",
    )
    args = parser.parse_args(argv)

    report = sync(
        source=args.source,
        dest=args.dest,
        dry_run=args.dry_run,
        fail_on_secrets=not args.allow_secret_hits,
    )
    print(
        json.dumps(
            {
                "dry_run": report.dry_run,
                "copied_count": len(report.copied),
                "unchanged_count": len(report.skipped_unchanged),
                "secret_hits": len(report.secret_hits),
                "rewritten": report.rewritten,
                "sample_copied": report.copied[:40],
            },
            indent=2,
        )
    )
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
