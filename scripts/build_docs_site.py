#!/usr/bin/env python3
"""Build polished static HTML docs site from markdown + presentation shells.

Stdlib only. Run from repo root:
  python scripts/build_docs_site.py
"""

from __future__ import annotations

import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "docs" / "site"
VERSION = "1.2.0"

NAV = [
    ("Home", "index.html"),
    ("Setup", "setup/index.html"),
    ("Help", "help/index.html"),
    ("For AI Agents", "agents/index.html"),
    ("Architecture", "architecture/index.html"),
    ("Presentations", "presentations/index.html"),
]


def md_inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", text)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        r'<a href="\2">\1</a>',
        text,
    )
    return text


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    in_code = False
    code_lang = ""
    code_buf: list[str] = []
    in_ul = False
    in_ol = False
    in_table = False
    table_rows: list[list[str]] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def flush_table() -> None:
        nonlocal in_table, table_rows
        if not table_rows:
            return
        out.append("<table>")
        for ri, row in enumerate(table_rows):
            tag = "th" if ri == 0 else "td"
            if ri == 1 and all(re.fullmatch(r":?-{3,}:?", c.strip()) for c in row):
                continue
            out.append("<tr>")
            for cell in row:
                out.append(f"<{tag}>{md_inline(cell.strip())}</{tag}>")
            out.append("</tr>")
        out.append("</table>")
        table_rows = []
        in_table = False

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            if not in_code:
                close_lists()
                flush_table()
                in_code = True
                code_lang = line[3:].strip()
                code_buf = []
            else:
                out.append(f'<pre><code class="lang-{html.escape(code_lang)}">')
                out.append(html.escape("\n".join(code_buf)))
                out.append("</code></pre>")
                in_code = False
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if "|" in line and line.strip().startswith("|"):
            close_lists()
            cells = [c for c in line.strip().strip("|").split("|")]
            table_rows.append(cells)
            in_table = True
            i += 1
            continue
        if in_table:
            flush_table()

        if not line.strip():
            close_lists()
            i += 1
            continue

        if line.startswith("#"):
            close_lists()
            m = re.match(r"^(#{1,4})\s+(.*)$", line)
            if m:
                level = len(m.group(1))
                title = m.group(2).strip()
                slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
                out.append(f'<h{level} id="{slug}">{md_inline(title)}</h{level}>')
            i += 1
            continue

        if line.startswith("> "):
            close_lists()
            out.append(f'<div class="callout"><p>{md_inline(line[2:])}</p></div>')
            i += 1
            continue

        if re.match(r"^[-*]\s+", line):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            bullet_body = re.sub(r"^[-*]\s+", "", line)
            out.append(f"<li>{md_inline(bullet_body)}</li>")
            i += 1
            continue

        if re.match(r"^\d+\.\s+", line):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            numbered_body = re.sub(r"^\d+\.\s+", "", line)
            out.append(f"<li>{md_inline(numbered_body)}</li>")
            i += 1
            continue

        close_lists()
        # Join consecutive prose lines into one paragraph (many docs soft-wrap).
        para = [line]
        while i + 1 < len(lines):
            nxt = lines[i + 1]
            if (
                not nxt.strip()
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith("> ")
                or nxt.startswith("|")
                or re.match(r"^[-*]\s+", nxt)
                or re.match(r"^\d+\.\s+", nxt)
            ):
                break
            para.append(nxt)
            i += 1
        out.append(f"<p>{md_inline(' '.join(para))}</p>")
        i += 1

    close_lists()
    flush_table()
    return "\n".join(out)


def page_shell(
    title: str,
    body: str,
    *,
    rel_prefix: str = "",
    active: str = "",
    extra_body_class: str = "",
) -> str:
    nav = []
    for label, href in NAV:
        cls = "active" if active == label else ""
        nav.append(f'<a class="{cls}" href="{rel_prefix}{href}">{label}</a>')
    nav_html = "\n".join(nav)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)} · EDC_TRANSLATION {VERSION}</title>
  <meta name="description" content="EDC_TRANSLATION {VERSION} operator and AI-agent documentation." />
  <link rel="stylesheet" href="{rel_prefix}css/site.css" />
</head>
<body class="{extra_body_class}">
  <header class="site-header">
    <div class="inner">
      <a class="brand" href="{rel_prefix}index.html">EDC_TRANSLATION <span>v{VERSION}</span></a>
      <nav class="nav">{nav_html}</nav>
    </div>
  </header>
  <main class="wrap">
{body}
    <footer class="footer">
      EDC_TRANSLATION v{VERSION} · claimable_100 remains false without operator packages ·
      OCR interaction is contract-only (DocumentBundle v1 → TranslationBundle v1)
    </footer>
  </main>
</body>
</html>
"""


def render_md_file(src: Path, dest: Path, *, title: str, active: str, rel_prefix: str) -> None:
    md = src.read_text(encoding="utf-8")
    # strip first H1 if present for page title already set
    body = md_to_html(md)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        page_shell(title, body, rel_prefix=rel_prefix, active=active),
        encoding="utf-8",
    )


def main() -> int:
    SITE.mkdir(parents=True, exist_ok=True)
    # Markdown sources under docs/{setup,help,agents,architecture}
    mapping = [
        # Setup
        (ROOT / "docs/setup/00-overview.md", SITE / "setup/index.html", "Team Setup", "Setup", "../"),
        (ROOT / "docs/setup/01-local-dev.md", SITE / "setup/local-dev.html", "Local Development", "Setup", "../"),
        (ROOT / "docs/setup/02-docker-compose.md", SITE / "setup/docker.html", "Docker Compose", "Setup", "../"),
        (ROOT / "docs/setup/03-farm-multihost.md", SITE / "setup/farm.html", "Multi-host Farm", "Setup", "../"),
        (ROOT / "docs/setup/04-oidc-auth.md", SITE / "setup/oidc.html", "OIDC Auth", "Setup", "../"),
        (ROOT / "docs/setup/05-helm-k8s.md", SITE / "setup/helm.html", "Helm / Kubernetes", "Setup", "../"),
        (ROOT / "docs/setup/06-validation.md", SITE / "setup/validation.html", "Validation Gates", "Setup", "../"),
        (ROOT / "docs/setup/07-cli-and-api.md", SITE / "setup/cli-api.html", "CLI and API", "Setup", "../"),
        (ROOT / "docs/setup/08-workers-and-queues.md", SITE / "setup/workers.html", "Workers and Queues", "Setup", "../"),
        (ROOT / "docs/setup/09-providers-and-engines.md", SITE / "setup/providers.html", "Providers and Engines", "Setup", "../"),
        (ROOT / "docs/setup/10-admin-and-browser.md", SITE / "setup/admin.html", "Admin and Browser", "Setup", "../"),
        (ROOT / "docs/setup/11-release-and-publish.md", SITE / "setup/release.html", "Release and Publish", "Setup", "../"),
        (ROOT / "docs/setup/12-security-hardening.md", SITE / "setup/security.html", "Security Hardening", "Setup", "../"),
        # Help
        (ROOT / "docs/help/index.md", SITE / "help/index.html", "Help Center", "Help", "../"),
        (ROOT / "docs/help/faq.md", SITE / "help/faq.html", "FAQ", "Help", "../"),
        (ROOT / "docs/help/troubleshooting.md", SITE / "help/troubleshooting.html", "Troubleshooting", "Help", "../"),
        (ROOT / "docs/help/team-roles.md", SITE / "help/team-roles.html", "Team Roles", "Help", "../"),
        (ROOT / "docs/help/glossary.md", SITE / "help/glossary.html", "Glossary", "Help", "../"),
        (ROOT / "docs/help/decision-tree.md", SITE / "help/decision-tree.html", "Decision Trees", "Help", "../"),
        (ROOT / "docs/help/quick-reference.md", SITE / "help/quick-reference.html", "Quick Reference", "Help", "../"),
        # Agents
        (ROOT / "docs/agents/README.md", SITE / "agents/index.html", "For AI Agents", "For AI Agents", "../"),
        (ROOT / "docs/agents/extension-sidecar-guide.md", SITE / "agents/extensions.html", "Extensions & Sidecars", "For AI Agents", "../"),
        (ROOT / "docs/agents/standup-checklist.md", SITE / "agents/standup.html", "Agent Stand-up", "For AI Agents", "../"),
        (ROOT / "docs/agents/tooling-map.md", SITE / "agents/tooling.html", "Tooling Map", "For AI Agents", "../"),
        (ROOT / "docs/agents/contracts.md", SITE / "agents/contracts.html", "Contracts", "For AI Agents", "../"),
        (ROOT / "docs/agents/prompts-library.md", SITE / "agents/prompts.html", "Prompts Library", "For AI Agents", "../"),
        (ROOT / "docs/agents/anti-patterns.md", SITE / "agents/anti-patterns.html", "Anti-patterns", "For AI Agents", "../"),
        (ROOT / "docs/agents/mcp-agent.md", SITE / "agents/mcp.html", "MCP for Agents", "For AI Agents", "../"),
        (ROOT / "docs/agents/evidence-emission.md", SITE / "agents/evidence.html", "Evidence Emission", "For AI Agents", "../"),
        # Architecture
        (ROOT / "docs/architecture/overview.md", SITE / "architecture/index.html", "Architecture", "Architecture", "../"),
        (ROOT / "docs/architecture/honesty-boundaries.md", SITE / "architecture/honesty.html", "Honesty Boundaries", "Architecture", "../"),
        (ROOT / "docs/architecture/data-flow.md", SITE / "architecture/data-flow.html", "Data Flow", "Architecture", "../"),
        (ROOT / "docs/architecture/deployment-topology.md", SITE / "architecture/deployment.html", "Deployment Topology", "Architecture", "../"),
        (ROOT / "docs/architecture/security-architecture.md", SITE / "architecture/security.html", "Security Architecture", "Architecture", "../"),
    ]
    built = 0
    for src, dest, title, active, rel in mapping:
        if src.is_file():
            render_md_file(src, dest, title=title, active=active, rel_prefix=rel)
            built += 1
            print("built", dest.relative_to(ROOT))
        else:
            print("skip missing", src.relative_to(ROOT))

    # Presentations already HTML — ensure index exists from template if present
    print(f"markdown pages built: {built}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
