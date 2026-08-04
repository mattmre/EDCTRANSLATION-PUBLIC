"""FDS structural: shared BHS packet helpers (dup-01 / dup-03)."""

from __future__ import annotations

from edc_translation.bhs_packet_common import as_mapping, reject_recursive_overclaims


def test_as_mapping_empty_for_non_mapping() -> None:
    assert as_mapping(None) == {}
    assert as_mapping("x") == {}
    assert as_mapping(1) == {}


def test_as_mapping_passthrough() -> None:
    payload = {"a": 1}
    assert as_mapping(payload) is payload


def test_reject_recursive_overclaims_flags_boolean_and_score() -> None:
    rejected: list[str] = []
    reject_recursive_overclaims(
        {"claimable_100": True, "nested": {"official_bhs_score": 100}},
        rejected=rejected,
        message_suffix="in unit test",
        boolean_keys={"claimable_100"},
        score_keys={"official_bhs_score"},
        status_keys=set(),
        full_score=100,
    )
    assert any("claimable_100" in item for item in rejected)
    assert any("official_bhs_score" in item for item in rejected)
