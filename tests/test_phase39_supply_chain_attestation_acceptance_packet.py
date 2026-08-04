from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.supply_chain_attestation_acceptance_packet import (
    ATTESTATION_FAMILIES,
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase39_supply_chain_attestation_acceptance_packet_blockers,
    phase39_supply_chain_attestation_acceptance_packet_contract,
    phase39_supply_chain_attestation_acceptance_packet_summary,
    phase39_supply_chain_attestation_acceptance_packet_template,
    validate_phase39_supply_chain_attestation_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "supply-chain-attestation-acceptance-packet.template.json"
)
HEAD_SHA = "b" * 40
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
SHA_7 = "7" * 64


def test_phase39_attestation_acceptance_contract_metadata() -> None:
    contract = phase39_supply_chain_attestation_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-39"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["shells_out"] is False
    assert contract["runs_scanners"] is False
    assert contract["verifies_signatures"] is False
    assert contract["queries_registry"] is False
    assert contract["queries_gpu_runtime"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["attestation_families"] == list(ATTESTATION_FAMILIES)
    assert contract["required_command_names"] == list(REQUIRED_COMMAND_NAMES)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase39_supply_chain_attestation_acceptance_packet_blockers()
    )


def test_phase39_attestation_acceptance_template_file_and_helper_are_valid() -> None:
    file_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    helper_payload = phase39_supply_chain_attestation_acceptance_packet_template()

    for payload in (file_payload, helper_payload):
        result = validate_phase39_supply_chain_attestation_acceptance_packet(payload)
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["supplied_attestation_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["validated_attestation_families"] == list(ATTESTATION_FAMILIES)
        assert result["missing"] == []
        assert result["rejected"] == []


def test_phase39_attestation_acceptance_accepts_synthetic_complete_shape_only() -> None:
    packet = _packet()
    result = _validate(packet)
    summary = phase39_supply_chain_attestation_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_attestation_refs_complete"] is True
    assert result["shape_only_valid"] is True
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["helper_authenticates_attestations"] is False
    assert result["missing_attestation_families"] == []
    assert result["validated_attestation_families"] == list(ATTESTATION_FAMILIES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "attestation_refs_shape_supplied"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_phase39_attestation_acceptance_rejects_stale_mismatched_commit() -> None:
    packet = _packet()
    stale_sha = "c" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["subject"]["current_commit_sha"] = stale_sha
    packet["subject"]["current_commit_range"] = stale_range
    packet["attestation_families"]["reviewed_sbom"]["reviewed_commit_sha"] = stale_sha
    packet["attestation_families"]["reviewed_sbom"][
        "reviewed_commit_range"
    ] = stale_range
    packet["independent_review_artifacts"]["reviewed_commit_sha"] = stale_sha
    packet["independent_review_artifacts"]["reviewed_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "subject.current_commit_sha does not match current revision" in (
        result["rejected"]
    )
    assert "subject.current_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert any("reviewed_sbom.current_commit_sha" in item for item in result["rejected"])
    assert any(
        "independent_review_artifacts.current_commit_range" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase39_attestation_acceptance_rejects_mutable_placeholder_local_proof() -> None:
    packet = _packet()
    packet["subject"]["image_ref"] = "registry.edc.internal/edc-translation:latest"
    packet["attestation_families"]["reviewed_sbom"]["artifact_ref"] = (
        "<path-to-reviewed-sbom>"
    )
    packet["attestation_families"]["image_digest_signature"][
        "image_ref"
    ] = "registry.edc.internal/edc-translation:2026-05-24"
    packet["attestation_families"]["image_digest_signature"][
        "signature_ref"
    ] = "file://tmp/signature.bundle"
    packet["attestation_families"]["vulnerability_scan"][
        "scan_ref"
    ] = "http://localhost:8080/scan.json"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("mutable latest tag" in item for item in result["rejected"])
    assert any("immutable sha256 digest" in item for item in result["rejected"])
    assert any("artifact_ref" in item and "real reviewed" in item for item in result["rejected"])
    assert any("signature_ref" in item and "local/mock/dev/file" in item for item in result["rejected"])
    assert any("scan_ref" in item and "non-local" in item for item in result["rejected"])


def test_phase39_attestation_acceptance_rejects_missing_attestation_families() -> None:
    packet = _packet()
    del packet["attestation_families"]["model_provenance"]
    del packet["attestation_families"]["registry_attestation"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert result["missing_attestation_families"] == [
        "model_provenance",
        "registry_attestation",
    ]
    assert "attestation_families.model_provenance" in result["missing"]
    assert "attestation_families.registry_attestation" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase39_attestation_acceptance_rejects_invalid_digest_and_signature_refs() -> None:
    packet = _packet()
    signature = packet["attestation_families"]["image_digest_signature"]
    signature["signature_sha256"] = "not-a-sha"
    signature["verified_digest"] = "sha256:not-a-digest"
    signature["signature_ref"] = "local://phase39/signature.bundle"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "attestation_families.image_digest_signature.signature_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "attestation_families.image_digest_signature.verified_digest must be SHA-256"
        in result["rejected"]
    )
    assert any("signature_ref" in item and "local/mock/dev/file" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase39_attestation_acceptance_rejects_score_100_overclaims() -> None:
    packet = _packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["phase39_claimable_100"] = True
    packet["claimability_guardrails"]["synthetic_packet_is_evidence"] = True
    packet["attestation_families"]["registry_attestation"]["status"] = "approved"
    packet["phase39_score_claimed"] = 100
    packet["bhs_100_statement"] = "BHS 100 achieved"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.phase39_claimable_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.synthetic_packet_is_evidence must be false"
        in result["rejected"]
    )
    assert any("must not be 100" in item for item in result["rejected"])
    assert any("must not claim BHS 100" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(packet: dict) -> dict:
    return validate_phase39_supply_chain_attestation_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _packet() -> dict:
    packet = {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": "PHASE-39",
        "template_only": False,
        "evidence_status": "local_supply_chain_attestation_acceptance_shape_only",
        "generated_at": "2026-05-24T12:00:00Z",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "subject": {
            "repository": "https://github.com/acme/edc-translation",
            "branch": "codex/bhs-phase39-attestation",
            "current_commit_sha": HEAD_SHA,
            "current_commit_range": COMMIT_RANGE,
            "image_ref": IMAGE_REF,
            "image_digest": IMAGE_DIGEST,
            "packet_scope": "phase39_supply_chain_attestation_acceptance",
        },
        "attestation_families": _attestation_families(),
        "command_transcripts_digests": {
            "items": [_command_item(name, index) for index, name in enumerate(REQUIRED_COMMAND_NAMES)]
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": "evidence://phase39/aggregate-breakdown.json",
            "aggregate_breakdown_sha256": f"sha256:{SHA_A}",
            "bhs_ledger_ref": "evidence://phase39/bhs-ledger.jsonl",
            "bhs_ledger_sha256": f"sha256:{SHA_B}",
            "ledger_delta_ref": "evidence://phase39/ledger-delta.json",
            "strict_bhs_run_ref": "evidence://phase39/strict-bhs-run.json",
            "refs_bind_current_commit": True,
        },
        "pr_check_refs": {
            "pr_ref": "https://github.com/acme/edc-translation/pull/39",
            "pr_head_sha": HEAD_SHA,
            "required_checks_ref": "evidence://phase39/required-checks.json",
            "checks_sha256": f"sha256:{SHA_C}",
            "checks_passed": True,
            "checks_reviewed": True,
        },
        "independent_review_artifacts": {
            "reviewer_id": "tier-b-supply-chain-reviewer-20260524",
            "reviewer_identity_ref": "evidence://phase39/reviewer-identity.json",
            "reviewer_identity_sha256": f"sha256:{SHA_D}",
            "manual_review_ref": "evidence://phase39/manual-review.json",
            "manual_review_sha256": f"sha256:{SHA_E}",
            "score_artifact_ref": "evidence://phase39/manual-score.json",
            "score_artifact_sha256": f"sha256:{SHA_F}",
            "independent_reviewer": True,
            "reviewer_not_author": True,
            "reviewed_commit_sha": HEAD_SHA,
            "reviewed_commit_range": COMMIT_RANGE,
            "blockers_acknowledged": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "claimable_bhs_100": False,
            "phase39_claimable_100": False,
            "local_shape_only": True,
            "helper_verifies_artifact_existence": False,
            "helper_authenticates_attestations": False,
            "synthetic_packet_is_evidence": False,
            "production_or_live_bhs_claimed": False,
            "requires_real_reviewed_attestations": True,
        },
        "remaining_blockers": (
            phase39_supply_chain_attestation_acceptance_packet_blockers()
        ),
    }
    return deepcopy(packet)


def _family_base(family: str, status: str = "reviewed-approved") -> dict:
    return {
        "family": family,
        "status": status,
        "source_environment": "production",
        "artifact_ref": f"evidence://phase39/{family}.json",
        "artifact_sha256": f"sha256:{SHA_A}",
        "review_ref": f"evidence://phase39/{family}-review.json",
        "review_sha256": f"sha256:{SHA_B}",
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:05:00Z",
    }


def _attestation_families() -> dict:
    return {
        "reviewed_sbom": {
            **_family_base("reviewed_sbom"),
            "sbom_ref": "evidence://phase39/sbom.spdx.json",
            "sbom_sha256": f"sha256:{SHA_C}",
            "sbom_format": "SPDX-2.3",
            "image_ref": IMAGE_REF,
            "image_digest": IMAGE_DIGEST,
            "package_count": 42,
            "reviewed_by": "sbom-reviewer",
        },
        "image_digest_signature": {
            **_family_base("image_digest_signature", "verified-reviewed"),
            "image_ref": IMAGE_REF,
            "image_digest": IMAGE_DIGEST,
            "signature_ref": "evidence://phase39/signature.bundle",
            "signature_sha256": f"sha256:{SHA_D}",
            "signing_identity_ref": "evidence://phase39/signing-identity.json",
            "verified_digest": IMAGE_DIGEST,
            "verification_transcript_ref": "evidence://phase39/cosign-verify.txt",
            "signature_reviewed": True,
        },
        "vulnerability_scan": {
            **_family_base("vulnerability_scan", "scan-reviewed"),
            "scanner": "trivy",
            "scanner_version": "0.52.0",
            "scan_ref": "evidence://phase39/vulnerability-scan.json",
            "scan_sha256": f"sha256:{SHA_E}",
            "scanned_image_ref": IMAGE_REF,
            "scanned_digest": IMAGE_DIGEST,
            "critical_count": 0,
            "policy_result": "passed-reviewed",
            "scan_reviewed": True,
        },
        "build_slsa_provenance": {
            **_family_base("build_slsa_provenance", "provenance-reviewed"),
            "build_provenance_ref": "evidence://phase39/build-provenance.intoto.jsonl",
            "build_provenance_sha256": f"sha256:{SHA_F}",
            "slsa_attestation_ref": "evidence://phase39/slsa-attestation.json",
            "slsa_attestation_sha256": f"sha256:{SHA_1}",
            "slsa_level": "SLSA-L3",
            "builder_identity_ref": "evidence://phase39/builder-identity.json",
            "build_subject_digest": IMAGE_DIGEST,
            "build_reviewed": True,
        },
        "model_provenance": {
            **_family_base("model_provenance", "provenance-reviewed"),
            "model_id": "approved-runtime-model",
            "model_artifact_ref": "oci://registry.edc.internal/models/runtime@sha256:abc",
            "model_provenance_ref": "evidence://phase39/model-provenance.json",
            "model_provenance_sha256": f"sha256:{SHA_2}",
            "weights_sha256": f"sha256:{SHA_3}",
            "model_sbom_ref": "evidence://phase39/model-sbom.spdx.json",
            "model_sbom_sha256": f"sha256:{SHA_4}",
            "model_review_ref": "evidence://phase39/model-review.json",
            "model_reviewed": True,
        },
        "gpu_runtime_provenance": {
            **_family_base("gpu_runtime_provenance", "provenance-reviewed"),
            "source_environment": "production_cluster",
            "cluster_context_ref": "evidence://phase39/cluster-context.json",
            "worker_pod_ref": "evidence://phase39/worker-pod.json",
            "gpu_node_ref": "evidence://phase39/gpu-node.json",
            "gpu_model": "NVIDIA L4",
            "gpu_count": 1,
            "driver_version": "555.42",
            "runtime_provenance_ref": "evidence://phase39/gpu-runtime.json",
            "runtime_provenance_sha256": f"sha256:{SHA_5}",
            "non_mock_runtime": True,
            "scheduled_with_gpu_limit": True,
            "gpu_runtime_reviewed": True,
        },
        "registry_attestation": {
            **_family_base("registry_attestation", "attested-reviewed"),
            "registry": "registry.edc.internal",
            "registry_attestation_ref": "evidence://phase39/registry-attestation.json",
            "registry_attestation_sha256": f"sha256:{SHA_6}",
            "immutable_tag_policy_ref": "evidence://phase39/immutable-policy.json",
            "admission_policy_ref": "evidence://phase39/admission-policy.json",
            "registry_review_ref": "evidence://phase39/registry-review.json",
            "registry_reviewed": True,
        },
    }


def _command_item(name: str, index: int) -> dict:
    digest = [SHA_A, SHA_B, SHA_C, SHA_D, SHA_E, SHA_F, SHA_1, SHA_2, SHA_3, SHA_4][
        index
    ]
    return {
        "name": name,
        "command_ref": f"evidence://phase39/commands/{name}.json",
        "command_sha256": f"sha256:{digest}",
        "transcript_ref": f"evidence://phase39/transcripts/{name}.txt",
        "transcript_sha256": f"sha256:{digest}",
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
    }
