from __future__ import annotations

import json
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from edc_translation.bhs_evidence import PRODUCTION_EVIDENCE_REQUIREMENTS
from edc_translation.phase20_production_artifact_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase20_production_artifact_acceptance_packet_template,
    phase20_production_artifact_acceptance_packet_blockers,
    phase20_production_artifact_acceptance_packet_contract,
    validate_phase20_production_artifact_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "phase20-production-artifact-acceptance-packet.template.json"
)
NOW = datetime(2026, 5, 24, 12, 0, tzinfo=UTC)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
SHA_A = "1234567890abcdef" * 4
SHA_B = "abcdef0123456789" * 4
SHA_C = "fedcba9876543210" * 4
SHA_D = "0123456789abcdef" * 4
SHA_E = "89abcdef01234567" * 4


def test_phase20_artifact_acceptance_contract_is_fail_closed() -> None:
    contract = phase20_production_artifact_acceptance_packet_contract()

    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["required_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert contract["requires_typed_production_artifact_refs"] is True
    assert contract["requires_artifact_digests"] is True
    assert contract["requires_signatures_or_reviewer_attestations"] is True
    assert contract["requires_freshness_refs"] is True
    assert contract["requires_redaction_refs"] is True
    assert contract["requires_retention_refs"] is True
    assert contract["requires_source_tier_refs"] is True
    assert contract["requires_current_commit_range_refs"] is True
    assert contract["requires_strict_bhs_run_refs"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_manual_review_refs"] is True
    assert contract["requires_blocker_inventory_closure_refs"] is True
    assert contract["requires_command_transcript_refs"] is True
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_fake_accepted_approved_score100_claimable_language"] is True
    assert contract["rejects_local_mock_dev_localhost_refs"] is True
    assert contract["rejects_secret_like_keys"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase20_production_artifact_acceptance_packet_blockers()
    )


def test_phase20_artifact_acceptance_template_file_is_valid_non_evidence() -> None:
    result = load_phase20_production_artifact_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["supplied_acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase20_artifact_acceptance_accepts_valid_local_shape_only_packet() -> None:
    result = _validate(_valid_packet())

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["strict_bhs_run_manifest_ref"] == (
        "evidence://phase20/strict-bhs-run/manifest.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase20/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase20/ledger/bhs-ledger.jsonl"
    assert result["manual_review_score_artifact_ref"] == (
        "evidence://phase20/manual-review/score.json"
    )
    assert result["validated_production_live_classes"] == sorted(
        PRODUCTION_EVIDENCE_REQUIREMENTS
    )
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False


def test_phase20_artifact_acceptance_rejects_missing_class_signature_freshness_and_manual_review() -> None:
    payload = _valid_packet()
    payload["production_artifact_acceptance"].pop("auth-provider")
    first = payload["production_artifact_acceptance"]["argocd-gitops"]
    del first["authentication"]["artifact_signature_ref"]
    del first["authentication"]["reviewer_attestation_ref"]
    del first["freshness"]["freshness_ref"]
    del payload["manual_review_refs"]["review_ref"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "production_artifact_acceptance.auth-provider" in result["missing"]
    assert (
        "production_artifact_acceptance.argocd-gitops.authentication.artifact_signature_ref"
        in result["missing"]
    )
    assert (
        "production_artifact_acceptance.argocd-gitops.authentication.reviewer_attestation_ref"
        in result["missing"]
    )
    assert (
        "production_artifact_acceptance.argocd-gitops.freshness.freshness_ref"
        in result["missing"]
    )
    assert "manual_review_refs.review_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_template_as_evidence() -> None:
    result = _validate(_template_payload())

    assert result["packet_shape_valid"] is False
    assert (
        "production artifact acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert f"artifact_type must be {PACKET_ARTIFACT_TYPE}" in result["rejected"]
    assert f"schema_version must be {PACKET_SCHEMA_VERSION}" in result["rejected"]
    assert "template_only must be false" in result["rejected"]
    assert "evidence_status must be supplied_shape_only" in result["rejected"]
    assert any("must reference a real production artifact" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_fake_claimable_and_score100_language() -> None:
    payload = _valid_packet()
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["strict_bhs_run_refs"]["claimable_100"] = True
    payload["strict_bhs_run_refs"]["official_bhs_score"] = 100
    payload["manual_review_refs"]["status"] = "approved"
    payload["blocker_inventory_closure_refs"]["notes"] = (
        "approved score100 claimable"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "strict_bhs_run_refs.claimable_100 must be false" in result["rejected"]
    assert (
        "strict_bhs_run_refs.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("manual_review_refs.status must be one of" in item for item in result["rejected"])
    assert any("status must not claim acceptance" in item for item in result["rejected"])
    assert any("fake accepted, approved, score100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_local_only_production_artifact_refs() -> None:
    payload = _valid_packet()
    first = payload["production_artifact_acceptance"]["argocd-gitops"]
    first["artifact"]["artifact_ref"] = "http://localhost:9000/production.json"
    first["command_transcript"]["command_ref"] = (
        "out/phase20/argocd-validation.txt"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any(
        "artifact.artifact_ref must not reference local/mock/dev/localhost"
        in item
        for item in result["rejected"]
    )
    assert any(
        "command_transcript.command_ref must not reference local/mock/dev/localhost"
        in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_stale_freshness() -> None:
    payload = _valid_packet()
    first = payload["production_artifact_acceptance"]["argocd-gitops"]
    first["authentication"]["reviewed_at"] = "2026-04-01T00:00:00Z"
    first["freshness"]["fresh_as_of"] = "2026-04-01T00:00:00Z"
    first["freshness"]["max_age_hours"] = 24
    first["freshness"]["expires_at"] = "2026-05-23T00:00:00Z"

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("authentication.reviewed_at is stale" in item for item in result["rejected"])
    assert any("freshness.fresh_as_of is stale" in item for item in result["rejected"])
    assert any(
        "freshness.expires_at must be after validation time" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_bad_digest() -> None:
    payload = _valid_packet()
    payload["production_artifact_acceptance"]["argocd-gitops"]["artifact"][
        "artifact_sha256"
    ] = "not-a-digest"
    payload["strict_bhs_run_refs"]["manifest_sha256"] = "0" * 64

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("artifact.artifact_sha256 must be SHA-256" in item for item in result["rejected"])
    assert "strict_bhs_run_refs.manifest_sha256 must be SHA-256" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_stale_commit_and_range() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    payload["review_subject"]["current_commit_sha"] = stale_sha
    payload["review_subject"]["reviewed_commit_range"] = f"{BASE_SHA}..{stale_sha}"
    payload["strict_bhs_run_refs"]["reviewed_commit_sha"] = stale_sha
    payload["strict_bhs_run_refs"]["reviewed_commit_range"] = (
        f"{BASE_SHA}..{stale_sha}"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "review_subject.reviewed_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match current range" in (
        result["rejected"]
    )
    assert "strict_bhs_run_refs.reviewed_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "strict_bhs_run_refs.reviewed_commit_range does not match current range" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase20_artifact_acceptance_rejects_secret_like_keys_and_values() -> None:
    payload = _valid_packet()
    payload["manual_review_refs"]["api_key"] = "redacted"
    payload["strict_bhs_run_refs"]["review_ref"] = (
        "evidence://phase20/Authorization: Bearer abc123"
    )

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert any("manual_review_refs.api_key must not appear" in item for item in result["rejected"])
    assert any("strict_bhs_run_refs.review_ref must not contain secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return validate_phase20_production_artifact_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        now=NOW,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "supplied_shape_only"
    payload["template_notice"] = (
        "This supplied packet is local shape validation only and cannot raise "
        "official BHS."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-30-19-20-33-42",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T11:00:00Z",
        "binding_status": "current_head_range_bound",
    }
    payload["remaining_blockers"] = [
        "external production artifact authentication pending",
        "independent manual review acceptance pending",
        "official BHS score remains 0 and claimable_100 remains false",
    ]
    for evidence_class, item in payload["production_artifact_acceptance"].items():
        base_ref = f"evidence://phase20/production/{evidence_class}"
        item["status"] = "pending_external_acceptance"
        item["artifact"] = {
            "artifact_ref": f"{base_ref}/artifact.json",
            "artifact_sha256": f"sha256:{SHA_A}",
            "artifact_type": "edc_translation_production_evidence",
            "artifact_requirement": evidence_class,
            "environment": "approved_staging",
        }
        item["authentication"] = {
            "artifact_signature_ref": f"{base_ref}/artifact.sigstore.json",
            "artifact_signature_sha256": f"sha256:{SHA_B}",
            "reviewer_attestation_ref": f"{base_ref}/reviewer-attestation.json",
            "reviewer_attestation_sha256": f"sha256:{SHA_C}",
            "reviewer_id": f"phase20-reviewer-{evidence_class}",
            "independent": True,
            "separation": "different-platform",
            "reviewed_at": "2026-05-24T10:15:00Z",
        }
        item["freshness"] = {
            "freshness_ref": f"{base_ref}/freshness.json",
            "freshness_sha256": f"sha256:{SHA_D}",
            "fresh_as_of": "2026-05-24T10:30:00Z",
            "max_age_hours": 168,
            "expires_at": "2026-05-31T10:30:00Z",
        }
        item["redaction"] = {
            "redaction_ref": f"{base_ref}/redaction.json",
            "redaction_sha256": f"sha256:{SHA_E}",
            "secret_scan_ref": f"{base_ref}/scan.json",
            "secret_scan_sha256": f"sha256:{SHA_A}",
            "contains_secret_values": False,
            "scan_passed": True,
        }
        item["retention"] = {
            "retention_ref": f"{base_ref}/retention.json",
            "retention_sha256": f"sha256:{SHA_B}",
            "retention_policy_ref": f"{base_ref}/retention-policy.json",
            "retention_policy_sha256": f"sha256:{SHA_C}",
            "legal_hold_ref": f"{base_ref}/legal-hold.json",
            "legal_hold_sha256": f"sha256:{SHA_D}",
        }
        item["source_tier"] = {
            "source_tier": "authoritative-spec",
            "source_tier_ref": f"{base_ref}/source-tier.json",
            "source_tier_sha256": f"sha256:{SHA_E}",
            "source_review_ref": f"{base_ref}/source-review.json",
            "source_review_sha256": f"sha256:{SHA_A}",
            "production_allowed": True,
        }
        item["current_commit"] = {
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
        }
        item["command_transcript"] = {
            "command_ref": f"{base_ref}/validation-command.txt",
            "command_sha256": f"sha256:{SHA_B}",
        }
    payload["strict_bhs_run_refs"] = {
        "status": "real_ref_supplied",
        "manifest_ref": "evidence://phase20/strict-bhs-run/manifest.json",
        "manifest_sha256": f"sha256:{SHA_A}",
        "command_transcript_ref": (
            "evidence://phase20/strict-bhs-run/command.txt"
        ),
        "command_transcript_sha256": f"sha256:{SHA_B}",
        "review_ref": "evidence://phase20/strict-bhs-run/review.json",
        "review_sha256": f"sha256:{SHA_C}",
        "exit_code": 1,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "claimable_100": False,
        "official_bhs_score": 0,
        "blockers": ["external production artifacts and manual review pending"],
    }
    payload["aggregate_ledger_refs"] = {
        "status": "real_ref_supplied",
        "aggregate_breakdown_ref": "evidence://phase20/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
        "bhs_ledger_ref": "evidence://phase20/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": f"sha256:{SHA_B}",
        "ledger_delta_ref": "evidence://phase20/ledger/delta.json",
        "ledger_delta_sha256": f"sha256:{SHA_C}",
        "ledger_review_ref": "evidence://phase20/ledger/review.json",
        "ledger_review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["source_tier_refs"] = {
        "status": "real_ref_supplied",
        "rule_ref": "evidence://phase20/source-tier/rule.yaml",
        "rule_sha256": f"sha256:{SHA_A}",
        "research_source_ledger_ref": "evidence://phase20/source-tier/ledger.jsonl",
        "research_source_ledger_sha256": f"sha256:{SHA_B}",
        "source_tier_check_ref": "evidence://phase20/source-tier/check.json",
        "source_tier_check_sha256": f"sha256:{SHA_C}",
        "production_allowed_tiers": [
            "authoritative-spec",
            "peer-reviewed",
            "vendor-doc",
        ],
        "review_ref": "evidence://phase20/source-tier/review.json",
        "review_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["pr_check_refs"] = {
        "status": "recorded_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/20",
        "head_sha": HEAD_SHA,
        "commit_range": COMMIT_RANGE,
        "pr_body_ref": "evidence://phase20/pr/body.md",
        "pr_body_sha256": f"sha256:{SHA_A}",
        "hosted_ci_ref": "https://github.com/acme/edc-translation/actions/runs/20",
        "hosted_ci_sha256": f"sha256:{SHA_B}",
        "check_run_summary_ref": "evidence://phase20/pr/check-summary.json",
        "check_run_summary_sha256": f"sha256:{SHA_C}",
        "checks": [
            {
                "name": "focused-phase20-artifact-acceptance-pytest",
                "status": "recorded_shape_only",
                "check_ref": "evidence://phase20/pr/checks/focused-pytest.txt",
                "check_sha256": f"sha256:{SHA_D}",
                "exit_code": 0,
            }
        ],
    }
    payload["manual_review_refs"] = {
        "status": "real_ref_supplied",
        "review_ref": "evidence://phase20/manual-review/review.json",
        "review_sha256": f"sha256:{SHA_A}",
        "score_artifact_ref": "evidence://phase20/manual-review/score.json",
        "score_artifact_sha256": f"sha256:{SHA_B}",
        "reviewer_id": "phase20-independent-reviewer",
        "reviewer_independence_ref": (
            "evidence://phase20/manual-review/independence.json"
        ),
        "reviewer_independence_sha256": f"sha256:{SHA_C}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    payload["blocker_inventory_closure_refs"] = {
        "status": "closure_refs_supplied",
        "blocker_inventory_ref": "evidence://phase20/blockers/inventory.json",
        "blocker_inventory_sha256": f"sha256:{SHA_A}",
        "blocker_closure_ref": "evidence://phase20/blockers/closure.json",
        "blocker_closure_sha256": f"sha256:{SHA_B}",
        "closure_review_ref": "evidence://phase20/blockers/closure-review.json",
        "closure_review_sha256": f"sha256:{SHA_C}",
        "unresolved_blockers_ref": "evidence://phase20/blockers/unresolved.json",
        "unresolved_blockers_sha256": f"sha256:{SHA_D}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "open_blockers": [],
    }
    payload["command_transcript_refs"] = {
        "status": "real_ref_supplied",
        "strict_bhs_run_transcript_ref": "evidence://phase20/commands/bhs-run.txt",
        "strict_bhs_run_transcript_sha256": f"sha256:{SHA_A}",
        "production_artifact_validation_bundle_ref": (
            "evidence://phase20/commands/production-validation-bundle.zip"
        ),
        "production_artifact_validation_bundle_sha256": f"sha256:{SHA_B}",
        "aggregate_recompute_transcript_ref": (
            "evidence://phase20/commands/aggregate-recompute.txt"
        ),
        "aggregate_recompute_transcript_sha256": f"sha256:{SHA_C}",
        "pr_check_transcript_ref": "evidence://phase20/commands/pr-checks.txt",
        "pr_check_transcript_sha256": f"sha256:{SHA_D}",
        "manual_review_transcript_ref": (
            "evidence://phase20/commands/manual-review.txt"
        ),
        "manual_review_transcript_sha256": f"sha256:{SHA_E}",
        "blocker_closure_transcript_ref": (
            "evidence://phase20/commands/blocker-closure.txt"
        ),
        "blocker_closure_transcript_sha256": f"sha256:{SHA_A}",
    }
    return payload
