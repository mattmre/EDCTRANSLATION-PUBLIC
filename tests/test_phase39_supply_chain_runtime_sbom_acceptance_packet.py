from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.supply_chain_runtime_sbom_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_supply_chain_runtime_sbom_acceptance_packet_template,
    phase39_supply_chain_runtime_sbom_acceptance_packet_blockers,
    supply_chain_runtime_sbom_acceptance_packet_contract,
    supply_chain_runtime_sbom_acceptance_packet_summary,
    supply_chain_runtime_sbom_acceptance_packet_template,
    validate_supply_chain_runtime_sbom_acceptance_packet,
    validate_supply_chain_runtime_sbom_acceptance_packet_template,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "supply-chain-runtime-sbom-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMAGE_DIGEST = "sha256:" + "1" * 64
IMAGE_REF = f"registry.edc.internal/edc-translation@{IMAGE_DIGEST}"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64
SHA_1 = "1" * 64
SHA_2 = "2" * 64
SHA_3 = "3" * 64
SHA_4 = "4" * 64
SHA_5 = "5" * 64
SHA_6 = "6" * 64


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = supply_chain_runtime_sbom_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-39"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_reviewed_sbom"] is True
    assert contract["requires_immutable_image_digest_signature"] is True
    assert contract["requires_vulnerability_scan"] is True
    assert contract["requires_slsa_build_provenance"] is True
    assert contract["requires_model_provenance"] is True
    assert contract["requires_gpu_runtime_provenance"] is True
    assert contract["requires_registry_attestation"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_review"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_production_live_official_bhs_claims"] is True
    assert contract["rejects_claimable_100_overclaims"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase39_supply_chain_runtime_sbom_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = load_supply_chain_runtime_sbom_acceptance_packet_template(TEMPLATE)
    helper_payload = supply_chain_runtime_sbom_acceptance_packet_template()
    helper_result = validate_supply_chain_runtime_sbom_acceptance_packet_template(
        helper_payload
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["acceptance_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_local_packet_validates_shape_only_and_summary_stays_zero() -> None:
    packet = _valid_packet()
    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )
    summary = supply_chain_runtime_sbom_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["image_ref"] == IMAGE_REF
    assert result["image_digest"] == IMAGE_DIGEST
    assert result["sbom_ref"] == "evidence://phase39-runtime-sbom/sbom.spdx.json"
    assert result["model_artifact_ref"] == (
        "oci://registry.edc.internal/models/translation@sha256:"
        + "2" * 64
    )
    assert result["gpu_runtime_ref"] == (
        "evidence://phase39-runtime-sbom/gpu/runtime-provenance.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase39-runtime-sbom/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase39-runtime-sbom/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/39"
    assert result["reviewer_id"] == "phase39-independent-runtime-sbom-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_local_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


@pytest.mark.parametrize(
    ("section", "field"),
    [
        ("reviewed_sbom_refs", "sbom_ref"),
        ("image_signature_refs", "signature_ref"),
        ("vulnerability_scan_refs", "scan_ref"),
        ("slsa_build_provenance_refs", "build_provenance_ref"),
        ("model_provenance_refs", "model_artifact_ref"),
        ("gpu_runtime_provenance_refs", "runtime_provenance_ref"),
        ("registry_attestation_refs", "registry_attestation_ref"),
        ("command_transcripts_digests", "transcript_bundle_ref"),
        ("aggregate_ledger_refs", "bhs_ledger_ref"),
        ("pr_check_refs", "hosted_ci_check_ref"),
        ("independent_review_refs", "manual_review_ref"),
    ],
)
def test_rejects_missing_required_refs(section: str, field: str) -> None:
    packet = _valid_packet()
    del packet[section][field]

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert f"{section}.{field}" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_template_as_packet_evidence() -> None:
    template_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        template_payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "PHASE-39 runtime SBOM acceptance packet template must not be used as evidence"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_mutable_image_and_template_or_mock_refs() -> None:
    packet = _valid_packet()
    packet["review_subject"]["image_ref"] = "registry.edc.internal/edc-translation:latest"
    packet["reviewed_sbom_refs"]["sbom_ref"] = (
        "template://phase39-runtime-sbom/sbom.json"
    )
    packet["gpu_runtime_provenance_refs"]["runtime_provenance_ref"] = (
        "evidence://phase39-runtime-sbom/mock/runtime.json"
    )

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert any("mutable latest tag" in item for item in result["rejected"])
    assert any("immutable sha256 digest" in item for item in result["rejected"])
    assert any("template artifact" in item for item in result["rejected"])
    assert any("placeholder, mock, or local proof" in item for item in result["rejected"])
    assert result["claimable_100"] is False


def test_rejects_invalid_digest_and_unreviewed_sections() -> None:
    packet = _valid_packet()
    packet["reviewed_sbom_refs"]["sbom_sha256"] = "not-sha"
    packet["image_signature_refs"]["signature_verified"] = False
    packet["image_signature_refs"]["verified_digest"] = "sha256:not-digest"
    packet["vulnerability_scan_refs"]["critical_count"] = 1
    packet["slsa_build_provenance_refs"]["slsa_level"] = "SLSA-L1"
    packet["model_provenance_refs"]["model_id"] = "fixture-model"
    packet["gpu_runtime_provenance_refs"]["non_mock_runtime"] = False
    packet["registry_attestation_refs"]["reviewed"] = False

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "reviewed_sbom_refs.sbom_sha256 must be SHA-256" in result["rejected"]
    assert "image_signature_refs.signature_verified must be true" in result["rejected"]
    assert "image_signature_refs.verified_digest must be sha256:<64 hex chars>" in (
        result["rejected"]
    )
    assert "vulnerability_scan_refs.critical_count must be 0" in result["rejected"]
    assert "slsa_build_provenance_refs.slsa_level must be SLSA-L2 or higher" in (
        result["rejected"]
    )
    assert "model_provenance_refs.model_id must not be mock or fixture" in (
        result["rejected"]
    )
    assert "gpu_runtime_provenance_refs.non_mock_runtime must be true" in (
        result["rejected"]
    )
    assert "registry_attestation_refs.reviewed must be true" in result["rejected"]


def test_rejects_stale_head_range_and_self_review() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_commit_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["aggregate_ledger_refs"]["current_commit_sha"] = stale_sha
    packet["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    packet["pr_check_refs"]["pr_head_sha"] = stale_sha
    packet["independent_review_refs"]["reviewer_id"] = "codex-worker-phase39"

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "pr_check_refs.pr_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "independent_review_refs.reviewer_id must differ from implementer_id" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_official_bhs_and_production_live_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "passed"
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["claimable_bhs_100"] = True
    packet["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    packet["remaining_blockers"] = ["production validated bhs 100"]

    result = validate_supply_chain_runtime_sbom_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "evidence_status must be local_supply_chain_runtime_sbom_shape_only"
        in result["rejected"]
    )
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.claimable_bhs_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.production_or_live_bhs_claimed must be false" in (
        result["rejected"]
    )
    assert any("official-BHS claim wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _valid_packet() -> dict:
    packet = deepcopy(supply_chain_runtime_sbom_acceptance_packet_template())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_supply_chain_runtime_sbom_shape_only"
    packet["template_notice"] = (
        "Supplied shape only; local validation does not prove runtime SBOM "
        "evidence or raise official BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/bhs-lowest-26-27-32-39-40",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "image_ref": IMAGE_REF,
        "image_digest": IMAGE_DIGEST,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "PHASE-39 runtime SBOM acceptance",
    }
    packet["reviewed_sbom_refs"] = {
        "sbom_ref": "evidence://phase39-runtime-sbom/sbom.spdx.json",
        "sbom_sha256": SHA_A,
        "sbom_format": "SPDX-2.3",
        "package_count": 128,
        "reviewed_by": "phase39-sbom-reviewer",
        "review_ref": "evidence://phase39-runtime-sbom/sbom-review.json",
        "review_sha256": SHA_B,
        "reviewed": True,
    }
    packet["image_signature_refs"] = {
        "image_ref": IMAGE_REF,
        "image_digest": IMAGE_DIGEST,
        "signature_ref": "evidence://phase39-runtime-sbom/signature/cosign.bundle",
        "signature_sha256": SHA_C,
        "signing_identity_ref": "evidence://phase39-runtime-sbom/signing-identity.json",
        "verified_digest": IMAGE_DIGEST,
        "verification_transcript_ref": (
            "evidence://phase39-runtime-sbom/signature/verify.txt"
        ),
        "immutable_digest": True,
        "signature_verified": True,
        "reviewed": True,
    }
    packet["vulnerability_scan_refs"] = {
        "scanner": "trivy",
        "scanner_version": "0.52.0",
        "scan_ref": "evidence://phase39-runtime-sbom/scan/trivy.json",
        "scan_sha256": SHA_D,
        "scanned_image_ref": IMAGE_REF,
        "scanned_digest": IMAGE_DIGEST,
        "critical_count": 0,
        "high_count_reviewed": True,
        "policy_result": "reviewed-policy-accepted",
        "reviewed": True,
    }
    packet["slsa_build_provenance_refs"] = {
        "build_provenance_ref": "evidence://phase39-runtime-sbom/slsa/build.json",
        "build_provenance_sha256": SHA_E,
        "slsa_attestation_ref": "evidence://phase39-runtime-sbom/slsa/attestation.json",
        "slsa_attestation_sha256": SHA_F,
        "slsa_level": "SLSA-L3",
        "builder_identity_ref": "evidence://phase39-runtime-sbom/slsa/builder.json",
        "build_subject_digest": IMAGE_DIGEST,
        "reviewed": True,
    }
    packet["model_provenance_refs"] = {
        "model_id": "approved-translation-runtime-model",
        "model_artifact_ref": (
            "oci://registry.edc.internal/models/translation@sha256:" + "2" * 64
        ),
        "model_artifact_sha256": SHA_1,
        "model_license_ref": "evidence://phase39-runtime-sbom/model/license.txt",
        "model_license_sha256": SHA_2,
        "model_sbom_ref": "evidence://phase39-runtime-sbom/model/sbom.spdx.json",
        "model_sbom_sha256": SHA_3,
        "model_review_ref": "evidence://phase39-runtime-sbom/model/review.json",
        "reviewed": True,
    }
    packet["gpu_runtime_provenance_refs"] = {
        "cluster_context_ref": "evidence://phase39-runtime-sbom/gpu/cluster.json",
        "worker_pod_ref": "evidence://phase39-runtime-sbom/gpu/worker-pod.json",
        "gpu_node_ref": "evidence://phase39-runtime-sbom/gpu/node.json",
        "gpu_inventory_ref": "evidence://phase39-runtime-sbom/gpu/inventory.json",
        "runtime_provenance_ref": (
            "evidence://phase39-runtime-sbom/gpu/runtime-provenance.json"
        ),
        "runtime_provenance_sha256": SHA_4,
        "gpu_driver_version_ref": "evidence://phase39-runtime-sbom/gpu/driver.txt",
        "gpu_driver_version_sha256": SHA_5,
        "non_mock_runtime": True,
        "gpu_scheduled": True,
        "reviewed": True,
    }
    packet["registry_attestation_refs"] = {
        "registry_ref": "oci://registry.edc.internal/edc-translation",
        "registry_attestation_ref": (
            "evidence://phase39-runtime-sbom/registry/attestation.json"
        ),
        "registry_attestation_sha256": SHA_6,
        "immutable_tag_policy_ref": (
            "evidence://phase39-runtime-sbom/registry/immutable-policy.json"
        ),
        "admission_policy_ref": (
            "evidence://phase39-runtime-sbom/registry/admission-policy.json"
        ),
        "provenance_policy_ref": (
            "evidence://phase39-runtime-sbom/registry/provenance-policy.json"
        ),
        "reviewed": True,
    }
    packet["command_transcripts_digests"] = {
        "sbom_command_ref": "evidence://phase39-runtime-sbom/commands/sbom.txt",
        "sbom_command_sha256": SHA_A,
        "signature_command_ref": "evidence://phase39-runtime-sbom/commands/signature.txt",
        "signature_command_sha256": SHA_B,
        "scan_command_ref": "evidence://phase39-runtime-sbom/commands/scan.txt",
        "scan_command_sha256": SHA_C,
        "slsa_command_ref": "evidence://phase39-runtime-sbom/commands/slsa.txt",
        "slsa_command_sha256": SHA_D,
        "model_command_ref": "evidence://phase39-runtime-sbom/commands/model.txt",
        "model_command_sha256": SHA_E,
        "gpu_command_ref": "evidence://phase39-runtime-sbom/commands/gpu.txt",
        "gpu_command_sha256": SHA_F,
        "registry_command_ref": "evidence://phase39-runtime-sbom/commands/registry.txt",
        "registry_command_sha256": SHA_1,
        "transcript_bundle_ref": (
            "evidence://phase39-runtime-sbom/commands/redacted-transcripts.tgz"
        ),
        "transcript_bundle_sha256": SHA_2,
        "digest_algorithm": "sha256",
        "redacted": True,
        "captured_at": "2026-05-24T12:01:00Z",
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": (
            "evidence://phase39-runtime-sbom/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_3,
        "bhs_ledger_ref": "evidence://phase39-runtime-sbom/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_4,
        "ledger_delta_ref": "evidence://phase39-runtime-sbom/ledger/delta.json",
        "ledger_delta_sha256": SHA_5,
        "strict_bhs_run_ref": "evidence://phase39-runtime-sbom/bhs/strict-run.json",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "refs_bind_current_commit": True,
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/39",
        "pr_head_sha": HEAD_SHA,
        "hosted_ci_check_ref": "evidence://phase39-runtime-sbom/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_6,
        "required_checks_ref": "evidence://phase39-runtime-sbom/pr/checks.json",
        "required_checks_sha256": SHA_A,
        "checks_reviewed": True,
    }
    packet["independent_review_refs"] = {
        "reviewer_id": "phase39-independent-runtime-sbom-reviewer",
        "reviewer_identity_ref": "evidence://phase39-runtime-sbom/review/identity.json",
        "reviewer_identity_sha256": SHA_B,
        "manual_review_ref": "evidence://phase39-runtime-sbom/review/manual.json",
        "manual_review_sha256": SHA_C,
        "score_artifact_ref": "evidence://phase39-runtime-sbom/review/score.json",
        "score_artifact_sha256": SHA_D,
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase39",
        "review_status": "reviewed_local_shape_only",
        "blockers_acknowledged": True,
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase39_claimable_100": False,
        "local_shape_only": True,
        "helper_verifies_artifact_existence": False,
        "helper_authenticates_artifacts": False,
        "template_is_evidence": False,
        "production_or_live_bhs_claimed": False,
        "requires_real_reviewed_runtime_sbom": True,
    }
    packet["remaining_blockers"] = [
        "shape-only validation cannot authenticate refs or reviewer authority",
        "official BHS remains 0 until real runtime SBOM evidence is reviewed",
    ]
    return packet
