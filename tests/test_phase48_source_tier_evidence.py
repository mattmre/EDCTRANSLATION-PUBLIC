from __future__ import annotations

from pathlib import Path

from edc_translation.source_tier_evidence import (
    BHS_100_BLOCKERS,
    describe_phase48_bhs_100_blockers,
    inspect_source_tier_evidence_sources,
    phase48_source_tier_evidence_summary,
    source_tier_evidence_contract,
)


ROOT = Path(__file__).resolve().parents[1]


def test_phase48_contract_is_local_only_and_nonclaiming() -> None:
    contract = source_tier_evidence_contract()

    assert contract["phase"] == "PHASE-48"
    assert contract["scope"] == "local_source_tier_policy_contract"
    assert contract["production_or_live_evidence_claimed"] is False
    assert contract["external_research_approval_claimed"] is False
    assert contract["independent_review_claimed"] is False
    assert contract["shells_out"] is False
    assert contract["mutates_repo_state"] is False
    assert contract["production_allowed_source_tiers"] == [
        "authoritative-spec",
        "peer-reviewed",
        "vendor-doc",
    ]
    assert contract["remaining_blockers_for_bhs_100"] == list(BHS_100_BLOCKERS)


def test_phase48_source_inspection_passes_current_local_policy() -> None:
    inspection = inspect_source_tier_evidence_sources(root=ROOT)

    assert inspection["production_or_live_evidence_claimed"] is False
    assert inspection["external_research_approval_claimed"] is False
    assert inspection["independent_review_claimed"] is False
    assert all(inspection["file_existence"].values())
    assert inspection["root_rule"]["schema_version_is_1"] is True
    assert inspection["root_rule"]["production_tiers_match_backstop"] is True
    assert inspection["root_rule"]["unknown_source_tiers"] == {}
    assert all(inspection["root_rule"]["production_tiers_declared"].values())
    assert all(inspection["root_rule"]["local_tiers_declared"].values())
    assert inspection["checker_contract"]["all_expected_tokens_present"] is True
    assert inspection["r75_constants"]["all_expected_tokens_present"] is True
    assert inspection["enum_parity"]["source_tiers_match_checker"] is True
    assert inspection["enum_parity"]["production_evidence_tiers_in_enum"] is True
    assert inspection["source_blockers"] == []
    assert inspection["claimable_bhs_100"] is False


def test_phase48_source_inspection_fail_closes_for_missing_root(
    tmp_path: Path,
) -> None:
    inspection = inspect_source_tier_evidence_sources(root=tmp_path)

    assert inspection["claimable_bhs_100"] is False
    assert not any(inspection["file_existence"].values())
    assert inspection["root_rule"]["schema_version_is_1"] is False
    assert inspection["root_rule"]["production_tiers_match_backstop"] is False
    assert inspection["checker_contract"]["all_expected_tokens_present"] is False
    assert inspection["r75_constants"]["all_expected_tokens_present"] is False
    assert inspection["source_blockers"]
    assert any(
        blocker.startswith("missing required source file:")
        for blocker in inspection["source_blockers"]
    )
    assert "root_rule.schema_version must be '1'" in inspection["source_blockers"]


def test_phase48_source_inspection_rejects_permissive_production_rule(
    tmp_path: Path,
) -> None:
    _copy_required_sources(tmp_path)
    (tmp_path / "source-tier-backing-rule.yaml").write_text(
        """schema_version: "1"
backing_rules:
  production-like-sanitized:
    - authoritative-spec
    - blog-post
  operator-approved-release:
    - vendor-doc
  human-curated-corpus:
    - peer-reviewed
  local-dev-smoke:
    - unknown
  paste-summary:
    - unknown
""",
        encoding="utf-8",
    )

    inspection = inspect_source_tier_evidence_sources(root=tmp_path)

    assert inspection["root_rule"]["production_tiers_match_backstop"] is False
    assert inspection["root_rule"]["permissive_production_tiers"] == {
        "production-like-sanitized": ["blog-post"]
    }
    assert any("production tiers must exist" in item for item in inspection["source_blockers"])


def test_phase48_source_inspection_rejects_unknown_source_tier(
    tmp_path: Path,
) -> None:
    _copy_required_sources(tmp_path)
    (tmp_path / "source-tier-backing-rule.yaml").write_text(
        """schema_version: "1"
backing_rules:
  production-like-sanitized:
    - authoritative-spec
  operator-approved-release:
    - vendor-doc
  human-curated-corpus:
    - peer-reviewed
  local-dev-smoke:
    - made-up-source
  paste-summary:
    - unknown
""",
        encoding="utf-8",
    )

    inspection = inspect_source_tier_evidence_sources(root=tmp_path)

    assert inspection["root_rule"]["unknown_source_tiers"] == {
        "local-dev-smoke": ["made-up-source"]
    }
    assert "root_rule references unknown source tiers" in inspection["source_blockers"]


def test_phase48_summary_remains_partial_and_nonclaimable() -> None:
    summary = phase48_source_tier_evidence_summary(root=ROOT)

    assert summary["phase"] == "PHASE-48"
    assert summary["status"] == "partial"
    assert summary["production_or_live_evidence_claimed"] is False
    assert summary["external_research_approval_claimed"] is False
    assert summary["independent_review_claimed"] is False
    assert summary["claimable_bhs_100"] is False
    assert summary["source_inspection"]["source_blockers"] == []
    assert summary["strict_blockers"] == list(BHS_100_BLOCKERS)
    assert describe_phase48_bhs_100_blockers() == list(BHS_100_BLOCKERS)
    assert any("complete current research-sources block" in item for item in BHS_100_BLOCKERS)


def _copy_required_sources(tmp_path: Path) -> None:
    for relative_path in (
        "scripts/check_research_sources.py",
        "scripts/_r75_constants.py",
        "docs/conventions/brutal-honesty-kit/v3.5/enums/research-source-tiers.txt",
        "docs/conventions/brutal-honesty-kit/v3.5/enums/evidence-tiers.txt",
    ):
        source = ROOT / relative_path
        target = tmp_path / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
