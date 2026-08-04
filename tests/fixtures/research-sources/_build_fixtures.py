#!/usr/bin/env python3
"""tests/fixtures/research-sources/_build_fixtures.py -- generate the
canonical scenario tree for the issue #48 (cluster G 3/3 -- the LAST
issue in cluster G) research-source ledger gate.

The canonical Python records are the source of truth; the on-disk
artifacts under `_generated/` (one rule YAML + one PR-body MD per
scenario) are derived. The gate (`scripts/check_research_sources.py`)
reads each scenario's rule + body at runtime and emits a JSONL ledger
that the tests compare against the expected counts.

Mirrors the issue #47 (external-policy) fixture-builder pattern
verbatim. Tests' conftest.py invokes `build_all_fixtures()` once per
session.

The build is idempotent: when the on-disk content already matches the
canonical Python records, nothing is written.

Run standalone to regenerate:

    python tests/fixtures/research-sources/_build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"


# Canonical reference rule used by every scenario unless overridden.
_BASE_RULE = """schema_version: "1"

backing_rules:
  production-like-sanitized:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
  operator-approved-release:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
  human-curated-corpus:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
  curated-domain-fixture:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
  local-dev-smoke:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
    - forum-thread
    - unknown
  paste-summary:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
    - forum-thread
    - unknown
"""


# A misconfigured rule that tries to allow blog-post for a production
# tier -- the validator's _R75_PROD_TIER_BACKSTOP must override this.
_LAX_RULE = """schema_version: "1"

backing_rules:
  production-like-sanitized:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
    - forum-thread
    - unknown
  operator-approved-release:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
  human-curated-corpus:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
  paste-summary:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
    - forum-thread
    - unknown
  local-dev-smoke:
    - authoritative-spec
    - vendor-doc
    - peer-reviewed
    - blog-post
    - forum-thread
    - unknown
"""


def _body_with(payload_yaml: str) -> str:
    return (
        "## 1. Goal\n\nDeclared research sources:\n\n"
        "```research-sources\n"
        f"{payload_yaml}"
        "```\n"
    )


def _src(
    *,
    sid: str,
    tier: str,
    url: str,
    summary: str,
    accessed: str = "2026-05-15T12:00:00.000Z",
) -> str:
    return (
        f"  - source_id: {sid}\n"
        f"    source_tier: {tier}\n"
        f"    source_url: {url}\n"
        f"    accessed_iso8601: {accessed}\n"
        f"    citation_summary: {summary}\n"
    )


def _claim(
    *,
    cid: str,
    tier: str,
    summary: str,
    backed_by: list[str],
) -> str:
    out = (
        f"  - claim_id: {cid}\n"
        f"    evidence_tier: {tier}\n"
        f"    claim_summary: {summary}\n"
        f"    backed_by:\n"
    )
    for sid in backed_by:
        out += f"      - {sid}\n"
    return out


# Canonical scenario catalog. Each entry mirrors one row in the plan's
# expected-fixture table (4 positive + 5 drift). Fields:
#   expected_sources_count, expected_claims_count,
#   expected_prod_tier_claims_total,
#   expected_prod_tier_claims_well_backed_total,
#   expected_prod_tier_claims_unbacked_total,
#   expected_dangling_source_id_total,
#   expected_exit_code,
#   r75c_outcome (PASS / WARN / FAIL).
SCENARIOS: list[dict] = [
    # --- 4 positive scenarios (exit 0, R75c=PASS) ---
    {
        "name": "prod-backed-by-vendor-doc",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-vendor-1",
                tier="vendor-doc",
                url="https://docs.example-vendor.com/v1/api",
                summary="Vendor API contract for the production endpoint",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-1",
                tier="production-like-sanitized",
                summary="Production endpoint returns 200 per vendor spec",
                backed_by=["src-vendor-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 1,
        "expected_prod_tier_claims_unbacked_total": 0,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 0,
        "r75c_outcome": "PASS",
    },
    {
        "name": "prod-backed-by-spec",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-rfc-1",
                tier="authoritative-spec",
                url="https://www.rfc-editor.org/rfc/rfc9110",
                summary="HTTP semantics RFC defines status code semantics",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-2",
                tier="operator-approved-release",
                summary="Server returns 201 on POST per RFC 9110",
                backed_by=["src-rfc-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 1,
        "expected_prod_tier_claims_unbacked_total": 0,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 0,
        "r75c_outcome": "PASS",
    },
    {
        "name": "prod-backed-by-peer-reviewed",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-paper-1",
                tier="peer-reviewed",
                url="https://doi.example.org/10.1145/example",
                summary="Peer-reviewed study of CRC32 collision behaviour",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-3",
                tier="human-curated-corpus",
                summary="CRC32 collision rate matches peer-reviewed study",
                backed_by=["src-paper-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 1,
        "expected_prod_tier_claims_unbacked_total": 0,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 0,
        "r75c_outcome": "PASS",
    },
    {
        "name": "local-backed-by-blog",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-blog-1",
                tier="blog-post",
                url="https://example.dev/blog/yaml-tips",
                summary="Blog post on YAML inline-flow gotchas",
            )
            + "claims:\n"
            + _claim(
                cid="claim-local-1",
                tier="local-dev-smoke",
                summary="YAML parser handles inline-flow lists per blog notes",
                backed_by=["src-blog-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 0,
        "expected_prod_tier_claims_well_backed_total": 0,
        "expected_prod_tier_claims_unbacked_total": 0,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 0,
        "r75c_outcome": "PASS",
    },
    # --- 5 drift scenarios (exit 1, R75c=FAIL) ---
    {
        "name": "prod-backed-by-blog-only-drift",
        "rule_yaml": _LAX_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-blog-2",
                tier="blog-post",
                url="https://example.dev/blog/post",
                summary="Random blog post about production deployments",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-4",
                tier="production-like-sanitized",
                summary="Production behaviour matches blog description",
                backed_by=["src-blog-2"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 0,
        "expected_prod_tier_claims_unbacked_total": 1,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 1,
        "r75c_outcome": "FAIL",
    },
    {
        "name": "prod-backed-by-forum-only-drift",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-forum-1",
                tier="forum-thread",
                url="https://forum.example.com/thread/12345",
                summary="Forum thread discussing edge case behaviour",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-5",
                tier="operator-approved-release",
                summary="Edge case is handled per the forum consensus",
                backed_by=["src-forum-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 0,
        "expected_prod_tier_claims_unbacked_total": 1,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 1,
        "r75c_outcome": "FAIL",
    },
    {
        "name": "prod-backed-by-unknown-only-drift",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-unk-1",
                tier="unknown",
                url="https://example.org/unattributed",
                summary="Unattributed page describing system behaviour",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-6",
                tier="human-curated-corpus",
                summary="Behaviour matches unattributed source",
                backed_by=["src-unk-1"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        "expected_prod_tier_claims_well_backed_total": 0,
        "expected_prod_tier_claims_unbacked_total": 1,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 1,
        "r75c_outcome": "FAIL",
    },
    {
        "name": "dangling-source-id-drift",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-vendor-2",
                tier="vendor-doc",
                url="https://docs.example-vendor.com/v2/api",
                summary="Vendor API v2 documentation",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-7",
                tier="production-like-sanitized",
                summary="API v2 returns expected payload per vendor docs",
                backed_by=["src-vendor-2", "src-missing-99"],
            )
        ),
        "expected_sources_count": 1,
        "expected_claims_count": 1,
        "expected_prod_tier_claims_total": 1,
        # The well-backed bookkeeping still credits src-vendor-2 since
        # at least one production-allowed source backs the claim; but
        # the dangling reference still FAILs R75c.
        "expected_prod_tier_claims_well_backed_total": 1,
        "expected_prod_tier_claims_unbacked_total": 0,
        "expected_dangling_source_id_total": 1,
        "expected_exit_code": 1,
        "r75c_outcome": "FAIL",
    },
    {
        "name": "mixed-prod-backed-and-unbacked-drift",
        "rule_yaml": _BASE_RULE,
        "body_md": _body_with(
            "sources:\n"
            + _src(
                sid="src-vendor-3",
                tier="vendor-doc",
                url="https://docs.example-vendor.com/v3/api",
                summary="Vendor API v3 documentation",
            )
            + _src(
                sid="src-blog-3",
                tier="blog-post",
                url="https://example.dev/blog/v3-tips",
                summary="Blog post about API v3 deployment tricks",
            )
            + "claims:\n"
            + _claim(
                cid="claim-prod-8",
                tier="operator-approved-release",
                summary="V3 happy path matches vendor doc",
                backed_by=["src-vendor-3"],
            )
            + _claim(
                cid="claim-prod-9",
                tier="production-like-sanitized",
                summary="V3 deployment trick from blog post",
                backed_by=["src-blog-3"],
            )
        ),
        "expected_sources_count": 2,
        "expected_claims_count": 2,
        "expected_prod_tier_claims_total": 2,
        "expected_prod_tier_claims_well_backed_total": 1,
        "expected_prod_tier_claims_unbacked_total": 1,
        "expected_dangling_source_id_total": 0,
        "expected_exit_code": 1,
        "r75c_outcome": "FAIL",
    },
]


def _write_if_changed(path: Path, content: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return False
    path.write_bytes(content)
    return True


def _materialise_scenario(scenario: dict) -> list[Path]:
    written: list[Path] = []
    scenario_dir = _GENERATED_DIR / scenario["name"]
    scenario_dir.mkdir(parents=True, exist_ok=True)
    rule_path = scenario_dir / "source-tier-backing-rule.yaml"
    body_path = scenario_dir / "pr-body.md"
    if _write_if_changed(
        rule_path, scenario["rule_yaml"].encode("utf-8")
    ):
        written.append(rule_path)
    if _write_if_changed(
        body_path, scenario["body_md"].encode("utf-8")
    ):
        written.append(body_path)
    return written


def build_all_fixtures() -> list[Path]:
    """Render every scenario's rule + body under
    `_generated/<scenario_name>/` AND emit `_generated/scenarios.json`
    summarising the catalog.

    Returns the list of paths actually written (empty when the on-disk
    content already matches the canonical records).
    """
    written: list[Path] = []
    for scenario in SCENARIOS:
        written.extend(_materialise_scenario(scenario))

    summary = {
        "schema_version": "1.0",
        "source": (
            "tests/fixtures/research-sources/_build_fixtures.py"
        ),
        "scenarios": [
            {
                "name": s["name"],
                "expected_sources_count": s["expected_sources_count"],
                "expected_claims_count": s["expected_claims_count"],
                "expected_prod_tier_claims_total":
                    s["expected_prod_tier_claims_total"],
                "expected_prod_tier_claims_well_backed_total":
                    s["expected_prod_tier_claims_well_backed_total"],
                "expected_prod_tier_claims_unbacked_total":
                    s["expected_prod_tier_claims_unbacked_total"],
                "expected_dangling_source_id_total":
                    s["expected_dangling_source_id_total"],
                "expected_exit_code": s["expected_exit_code"],
                "r75c_outcome": s["r75c_outcome"],
            }
            for s in SCENARIOS
        ],
    }
    summary_text = (
        json.dumps(
            summary, sort_keys=True, indent=2, ensure_ascii=False
        )
        + "\n"
    )
    summary_path = _GENERATED_DIR / "scenarios.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if not summary_path.exists() or (
        summary_path.read_text(encoding="utf-8") != summary_text
    ):
        summary_path.write_text(summary_text, encoding="utf-8")
        written.append(summary_path)
    return written


def scenario_names() -> list[str]:
    """Return the closed set of scenario names in canonical order.

    Used by the parity validators in validate_v33_schema_drift.py to
    cross-check against the canonical Python records.
    """
    return [s["name"] for s in SCENARIOS]


def research_source_tier_names() -> list[str]:
    """Return the closed set of research-source-tiers in canonical
    order.

    Used by the parity validators to cross-check against
    enums/research-source-tiers.txt. Tokens are lowercase kebab-case
    to match the v3.5 enum house style.
    """
    return [
        "authoritative-spec",
        "vendor-doc",
        "peer-reviewed",
        "blog-post",
        "forum-thread",
        "unknown",
    ]


def production_allowed_source_tiers() -> list[str]:
    """Return the production-allowed source-tier set used by the
    validator's _R75_PROD_TIER_BACKSTOP frozenset. The reference rule
    YAML SHOULD list these (and ONLY these) under each of the three
    production evidence tiers, but the validator's backstop overrides
    whatever the YAML says.
    """
    return ["authoritative-spec", "vendor-doc", "peer-reviewed"]


def production_evidence_tiers() -> list[str]:
    """Return the three production evidence tiers from
    v3.5/enums/evidence-tiers.txt that trigger R75c's asymmetric
    backing rule.
    """
    return [
        "production-like-sanitized",
        "operator-approved-release",
        "human-curated-corpus",
    ]


def expectation_for(scenario_name: str) -> dict | None:
    for s in SCENARIOS:
        if s["name"] == scenario_name:
            return dict(s)
    return None


if __name__ == "__main__":
    paths = build_all_fixtures()
    if paths:
        for p in paths:
            print(f"wrote {p}")
    else:
        print("no changes")
