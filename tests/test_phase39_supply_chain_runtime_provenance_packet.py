from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import pytest

from edc_translation.supply_chain_runtime_provenance_packet import (
    PHASE_ID,
    REAL_ARTIFACT_TYPE,
    REAL_SCHEMA_VERSION,
    REQUIRED_SECTIONS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    phase39_supply_chain_runtime_provenance_packet_blockers,
    phase39_supply_chain_runtime_provenance_packet_contract,
    validate_phase39_supply_chain_runtime_provenance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "supply-chain-runtime-provenance-packet.template.json"
)
CURRENT_COMMIT = "b" * 40
BASE_COMMIT = "a" * 40
CURRENT_RANGE = f"{BASE_COMMIT}..{CURRENT_COMMIT}"
IMAGE_DIGEST = "sha256:" + "1" * 64
BASE_IMAGE_DIGEST = "sha256:" + "2" * 64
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
SHA_8 = "8" * 64
SHA_9 = "9" * 64


def test_phase39_runtime_provenance_contract_is_nonclaiming() -> None:
    contract = phase39_supply_chain_runtime_provenance_packet_contract()

    assert contract["phase"] == PHASE_ID
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["real_artifact_type"] == REAL_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["real_schema_version"] == REAL_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["shells_out"] is False
    assert contract["runs_scanners"] is False
    assert contract["verifies_signatures"] is False
    assert contract["queries_gpu_runtime"] is False
    assert contract["authenticates_reviewers"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["required_sections"] == list(REQUIRED_SECTIONS)
    assert "score100" in contract["claiming_statuses_rejected"]
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase39_supply_chain_runtime_provenance_packet_blockers()
    )


def test_phase39_runtime_provenance_template_file_is_valid_non_evidence() -> None:
    result = validate_phase39_supply_chain_runtime_provenance_packet(
        _template_payload()
    )

    assert result["template_shape_valid"] is True
    assert result["provenance_packet_shape_valid"] is False
    assert result["shape_only_valid"] is False
    assert result["helper_claims_production_or_live_evidence"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False
    assert result["validated_sections"] == list(REQUIRED_SECTIONS)
    assert result["missing"] == []
    assert result["rejected"] == []


def test_phase39_runtime_provenance_accepts_valid_local_packet_shape_only() -> None:
    result = _validate(_valid_local_packet())

    assert result["template_shape_valid"] is False
    assert result["provenance_packet_shape_valid"] is True
    assert result["shape_only_valid"] is True
    assert result["image_digest"] == IMAGE_DIGEST
    assert result["signature_ref"] == "evidence://phase39/image-signature.bundle"
    assert result["model_provenance_ref"] == (
        "evidence://phase39/model-provenance.json"
    )
    assert result["gpu_runtime_provenance_ref"] == (
        "evidence://phase39/gpu-runtime-provenance.json"
    )
    assert result["reviewer_id"] == "tier-b-supply-chain-reviewer-20260524"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["summary"]["claimable_bhs_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


@pytest.mark.parametrize(
    ("section", "field", "expected_missing"),
    [
        ("reviewed_sbom_refs", "sbom_ref", "sections.reviewed_sbom_refs.sbom_ref"),
        (
            "image_digest_signature_refs",
            "signature_ref",
            "sections.image_digest_signature_refs.signature_ref",
        ),
        (
            "vulnerability_scan_refs",
            "scan_ref",
            "sections.vulnerability_scan_refs.scan_ref",
        ),
        (
            "model_provenance_refs",
            "model_provenance_ref",
            "sections.model_provenance_refs.model_provenance_ref",
        ),
        (
            "gpu_runtime_provenance_refs",
            "runtime_provenance_ref",
            "sections.gpu_runtime_provenance_refs.runtime_provenance_ref",
        ),
        (
            "independent_reviewer_refs",
            "reviewer_id",
            "sections.independent_reviewer_refs.reviewer_id",
        ),
    ],
)
def test_phase39_runtime_provenance_rejects_missing_required_refs(
    section: str,
    field: str,
    expected_missing: str,
) -> None:
    payload = _valid_local_packet()
    del payload["sections"][section][field]

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert expected_missing in result["missing"]


def test_phase39_runtime_provenance_rejects_template_as_evidence() -> None:
    payload = _template_payload()
    payload["template_only"] = False

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert f"artifact_type must be {REAL_ARTIFACT_TYPE}" in result["rejected"]
    assert f"schema_version must be {REAL_SCHEMA_VERSION}" in result["rejected"]
    assert "template_notice is not allowed in supplied packets" in result["rejected"]
    assert any("placeholder" in item for item in result["rejected"])
    assert any("template" in item for item in result["rejected"])


def test_phase39_runtime_provenance_rejects_fake_claimable_language() -> None:
    payload = _valid_local_packet()
    payload["official_bhs_score"] = 100
    payload["claimable_100"] = True
    payload["sections"]["image_digest_signature_refs"]["status"] = "signed"
    payload["sections"]["vulnerability_scan_refs"]["policy_result"] = "passed"
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["required_before_phase39_close"] = ["score100 claimable"]

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert "official_bhs_score must not be 100" in result["rejected"]
    assert "claimable_100 must not be true" in result["rejected"]
    assert any("status" in item and "claim" in item for item in result["rejected"])
    assert (
        "sections.vulnerability_scan_refs.policy_result must be reviewed, not a bare pass"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert (
        "claimability_guardrails.official_bhs_score must be null or 0"
        in result["rejected"]
    )
    assert any("claimability" in item for item in result["rejected"])
    assert result["summary"]["official_bhs_score"] == 0
    assert result["summary"]["claimable_100"] is False


def test_phase39_runtime_provenance_rejects_latest_or_mutable_image_refs() -> None:
    payload = _valid_local_packet()
    payload["image_ref"] = "registry.edc.internal/edc-translation:latest"
    payload["sections"]["image_digest_signature_refs"]["image_ref"] = (
        "registry.edc.internal/edc-translation:2026-05-24"
    )

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert any("latest tag" in item for item in result["rejected"])
    assert any("pinned by immutable sha256 digest" in item for item in result["rejected"])


def test_phase39_runtime_provenance_rejects_model_card_only_final_proof() -> None:
    payload = _valid_local_packet()
    model = payload["sections"]["model_provenance_refs"]
    model["final_provenance_kind"] = "model_card_only"
    model["model_provenance_ref"] = model["model_card_ref"]

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert (
        "sections.model_provenance_refs.final_provenance_kind must not be model_card_only"
        in result["rejected"]
    )
    assert (
        "sections.model_provenance_refs.model_provenance_ref must not be only the model card"
        in result["rejected"]
    )


def test_phase39_runtime_provenance_rejects_local_mock_dev_scan_refs() -> None:
    payload = _valid_local_packet()
    scan = payload["sections"]["vulnerability_scan_refs"]
    scan["scan_environment"] = "local"
    scan["scan_ref"] = "local://phase39/vulnerability-scan.json"
    scan["scan_review_ref"] = "mock://phase39/vulnerability-scan-review.json"

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert (
        "sections.vulnerability_scan_refs.scan_environment must not be local, mock, test, or dev"
        in result["rejected"]
    )
    assert any("scan_ref" in item and "local" in item for item in result["rejected"])
    assert any("scan_review_ref" in item and "mock" in item for item in result["rejected"])


def test_phase39_runtime_provenance_rejects_bad_digest() -> None:
    payload = _valid_local_packet()
    payload["image_digest"] = "sha256:not-a-digest"
    payload["sections"]["reviewed_sbom_refs"]["sbom_sha256"] = "bad"
    payload["sections"]["gpu_runtime_provenance_refs"][
        "runtime_provenance_sha256"
    ] = "bad"

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert "image_digest must be sha256:<64 hex chars>" in result["rejected"]
    assert "sections.reviewed_sbom_refs.sbom_sha256 must be SHA-256" in result[
        "rejected"
    ]
    assert (
        "sections.gpu_runtime_provenance_refs.runtime_provenance_sha256 must be SHA-256"
        in result["rejected"]
    )


def test_phase39_runtime_provenance_rejects_stale_commit_range() -> None:
    payload = _valid_local_packet()
    payload["current_commit_sha"] = "c" * 40
    payload["current_commit_range"] = f"{BASE_COMMIT}..{'c' * 40}"
    payload["sections"]["current_commit_range_refs"]["current_commit_sha"] = "c" * 40
    payload["sections"]["independent_reviewer_refs"]["reviewed_commit_range"] = (
        f"{BASE_COMMIT}..{'c' * 40}"
    )

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert "top-level.current_commit_sha does not match current HEAD" in result[
        "rejected"
    ]
    assert "top-level.current_commit_range does not match current range" in result[
        "rejected"
    ]
    assert any("current_commit_sha does not match" in item for item in result["rejected"])
    assert any("reviewed_commit_range does not match" in item for item in result["rejected"])


def test_phase39_runtime_provenance_rejects_secret_like_keys() -> None:
    payload = _valid_local_packet()
    payload["sections"]["registry_attestation_refs"]["api_key"] = "redacted"
    payload["sections"]["model_provenance_refs"]["client_secret"] = "redacted"

    result = _validate(payload)

    assert result["provenance_packet_shape_valid"] is False
    assert any("api_key must not contain secret-like metadata" in item for item in result["rejected"])
    assert any("client_secret must not contain secret-like metadata" in item for item in result["rejected"])


def _validate(payload: dict) -> dict:
    return validate_phase39_supply_chain_runtime_provenance_packet(
        payload,
        current_commit_sha=CURRENT_COMMIT,
        current_commit_range=CURRENT_RANGE,
    )


def _template_payload() -> dict:
    return deepcopy(json.loads(TEMPLATE_PATH.read_text(encoding="utf-8")))


def _common_section(slot_type: str, artifact_name: str) -> dict:
    return {
        "slot_type": slot_type,
        "status": "reviewed-approved",
        "artifact_ref": f"evidence://phase39/{artifact_name}.json",
        "review_ref": f"evidence://phase39/{artifact_name}-review.json",
        "required_real_artifacts": ["reviewed retained PHASE-39 artifact"],
        "acceptance_checks": ["local shape and reviewed references pass"],
    }


def _command_item(name: str, digest: str) -> dict:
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
        "captured_at": "2026-05-24T15:10:00Z",
    }


def _valid_local_packet() -> dict:
    image_ref = f"registry.edc.internal/edc-translation@{IMAGE_DIGEST}"
    base_image_ref = f"registry.edc.internal/library/python@{BASE_IMAGE_DIGEST}"
    return {
        "artifact_type": REAL_ARTIFACT_TYPE,
        "schema_version": REAL_SCHEMA_VERSION,
        "phase_id": PHASE_ID,
        "template_only": False,
        "evidence_status": "local_runtime_provenance_packet_shape_only",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "environment": "production",
        "repository_revision": CURRENT_COMMIT,
        "reviewed_range": CURRENT_RANGE,
        "current_commit_sha": CURRENT_COMMIT,
        "current_commit_range": CURRENT_RANGE,
        "image_ref": image_ref,
        "image_digest": IMAGE_DIGEST,
        "captured_at": "2026-05-24T15:00:00Z",
        "freshness_checked_at": "2026-05-24T15:20:00Z",
        "sections": {
            "reviewed_sbom_refs": {
                **_common_section("reviewed_image_sbom", "sbom"),
                "sbom_ref": "evidence://phase39/sbom.spdx.json",
                "sbom_sha256": f"sha256:{SHA_A}",
                "sbom_format": "SPDX-2.3",
                "image_digest": IMAGE_DIGEST,
                "generated_by": "syft-1.2.3",
                "package_count": 42,
                "sbom_reviewed": True,
                "reviewer_ref": "evidence://phase39/sbom-reviewer.json",
                "reviewed_by": "supply-chain-reviewer",
                "reviewed_at": "2026-05-24T15:01:00Z",
            },
            "image_digest_signature_refs": {
                **_common_section("reviewed_image_signature", "image-signature"),
                "status": "verified-reviewed",
                "image_ref": image_ref,
                "image_digest": IMAGE_DIGEST,
                "signature_ref": "evidence://phase39/image-signature.bundle",
                "signature_sha256": f"sha256:{SHA_B}",
                "signing_identity_ref": "evidence://phase39/signing-identity.json",
                "signature_verification_ref": "evidence://phase39/signature-verification.json",
                "verification_transcript_ref": "evidence://phase39/signature-command.txt",
                "verified_digest": IMAGE_DIGEST,
                "signature_reviewed": True,
                "verified_at": "2026-05-24T15:02:00Z",
                "verified_by": "signature-reviewer",
            },
            "vulnerability_scan_refs": {
                **_common_section("reviewed_vulnerability_scan", "vulnerability-scan"),
                "status": "scan-reviewed",
                "scan_ref": "evidence://phase39/vulnerability-scan.json",
                "scan_sha256": f"sha256:{SHA_C}",
                "scanner": "trivy",
                "scanner_version": "0.52.0",
                "scan_environment": "production",
                "scanned_image_ref": image_ref,
                "scanned_digest": IMAGE_DIGEST,
                "critical_count": 0,
                "high_count": 0,
                "policy_result": "passed-reviewed",
                "scan_review_ref": "evidence://phase39/vulnerability-scan-review.json",
                "scan_reviewed": True,
                "scanned_at": "2026-05-24T15:03:00Z",
                "reviewed_by": "scanner-reviewer",
            },
            "build_provenance_slsa_refs": {
                **_common_section("reviewed_build_provenance_slsa", "build-provenance"),
                "build_provenance_ref": "evidence://phase39/build-provenance.intoto.jsonl",
                "build_provenance_sha256": f"sha256:{SHA_D}",
                "slsa_attestation_ref": "evidence://phase39/slsa-attestation.json",
                "slsa_attestation_sha256": f"sha256:{SHA_E}",
                "slsa_level": "SLSA-L3",
                "builder_identity_ref": "evidence://phase39/builder-identity.json",
                "source_repository_ref": "https://github.com/acme/edc-translation",
                "build_subject_digest": IMAGE_DIGEST,
                "build_reviewed": True,
                "reviewed_at": "2026-05-24T15:04:00Z",
            },
            "base_image_digest_refs": {
                **_common_section("reviewed_base_image_digest", "base-image"),
                "base_image_ref": base_image_ref,
                "base_image_digest": BASE_IMAGE_DIGEST,
                "base_sbom_ref": "evidence://phase39/base-sbom.spdx.json",
                "base_signature_ref": "evidence://phase39/base-signature.bundle",
                "base_vulnerability_scan_ref": "evidence://phase39/base-scan.json",
                "base_review_ref": "evidence://phase39/base-image-review.json",
                "base_image_reviewed": True,
                "reviewed_at": "2026-05-24T15:05:00Z",
            },
            "model_provenance_refs": {
                **_common_section("reviewed_model_provenance", "model-provenance"),
                "model_id": "approved-runtime-model",
                "model_artifact_ref": "oci://registry.edc.internal/models/runtime@sha256:abc",
                "model_provenance_ref": "evidence://phase39/model-provenance.json",
                "model_provenance_sha256": f"sha256:{SHA_F}",
                "weights_sha256": f"sha256:{SHA_1}",
                "model_sbom_ref": "evidence://phase39/model-sbom.spdx.json",
                "model_sbom_sha256": f"sha256:{SHA_2}",
                "model_license_review_ref": "evidence://phase39/model-license-review.json",
                "model_quality_ref": "evidence://phase39/model-quality-review.json",
                "source_model_ref": "oci://registry.edc.internal/models/source@sha256:def",
                "model_card_ref": "https://models.vendor.invalid/cards/approved-runtime-model",
                "final_provenance_kind": "reviewed_weights_slsa_sbom",
                "model_provenance_reviewed": True,
                "reviewed_at": "2026-05-24T15:06:00Z",
                "reviewed_by": "model-reviewer",
            },
            "gpu_runtime_provenance_refs": {
                **_common_section("reviewed_gpu_runtime_provenance", "gpu-runtime-provenance"),
                "cluster_context_ref": "evidence://phase39/cluster-context.json",
                "namespace": "edc-translation",
                "worker_pod_ref": "evidence://phase39/worker-pod.json",
                "gpu_node_ref": "evidence://phase39/gpu-node.json",
                "gpu_model": "NVIDIA L4",
                "gpu_count": 1,
                "driver_version": "555.42",
                "device_plugin_version": "0.16.0",
                "nvidia_smi_ref": "evidence://phase39/nvidia-smi.txt",
                "runtime_smoke_ref": "evidence://phase39/runtime-smoke.json",
                "pod_spec_ref": "evidence://phase39/worker-pod-spec.json",
                "runtime_provenance_ref": "evidence://phase39/gpu-runtime-provenance.json",
                "runtime_provenance_sha256": f"sha256:{SHA_3}",
                "scheduled_with_gpu_limit": True,
                "non_mock_runtime": True,
                "gpu_runtime_reviewed": True,
                "reviewed_at": "2026-05-24T15:07:00Z",
                "reviewed_by": "gpu-runtime-reviewer",
            },
            "registry_attestation_refs": {
                **_common_section("reviewed_registry_attestation", "registry-attestation"),
                "registry": "registry.edc.internal",
                "registry_attestation_ref": "evidence://phase39/registry-attestation.json",
                "registry_attestation_sha256": f"sha256:{SHA_4}",
                "registry_policy_ref": "evidence://phase39/registry-policy.json",
                "immutable_tag_policy_ref": "evidence://phase39/immutable-policy.json",
                "admission_policy_ref": "evidence://phase39/admission-policy.json",
                "registry_scan_ref": "evidence://phase39/registry-scan.json",
                "registry_attestation_reviewed": True,
                "reviewed_at": "2026-05-24T15:08:00Z",
            },
            "current_commit_range_refs": {
                **_common_section("current_commit_range_binding", "current-commit-range"),
                "current_commit_sha": CURRENT_COMMIT,
                "current_commit_range": CURRENT_RANGE,
                "repository_remote_ref": "https://github.com/acme/edc-translation",
                "git_status_ref": "evidence://phase39/git-status.txt",
                "range_binding_ref": "evidence://phase39/current-commit-range.json",
                "range_binding_sha256": f"sha256:{SHA_5}",
                "range_includes_current_commit": True,
                "reviewed_at": "2026-05-24T15:09:00Z",
            },
            "pr_check_refs": {
                **_common_section("reviewed_pr_check_refs", "pr-checks"),
                "pr_ref": "https://github.com/acme/edc-translation/pull/39",
                "pr_review_ref": "evidence://phase39/pr-review.json",
                "check_run_ref": "evidence://phase39/check-run.json",
                "required_checks_ref": "evidence://phase39/required-checks.json",
                "checks_summary_sha256": f"sha256:{SHA_6}",
                "checks_passed": True,
                "checks_reviewed": True,
                "reviewed_at": "2026-05-24T15:10:00Z",
            },
            "aggregate_ledger_refs": {
                **_common_section("aggregate_and_ledger_binding", "aggregate-ledger"),
                "aggregate_breakdown_ref": "evidence://phase39/bhs-aggregate-breakdown.json",
                "aggregate_breakdown_sha256": f"sha256:{SHA_7}",
                "bhs_ledger_ref": "evidence://phase39/bhs-ledger.jsonl",
                "bhs_ledger_sha256": f"sha256:{SHA_8}",
                "ledger_delta_ref": "evidence://phase39/ledger-delta.json",
                "ledger_review_ref": "evidence://phase39/ledger-review.json",
                "strict_bhs_run_ref": "evidence://phase39/strict-bhs-run.json",
                "refs_bind_current_commit": True,
                "reviewed_at": "2026-05-24T15:11:00Z",
            },
            "source_tier_refs": {
                **_common_section("reviewed_source_tier_refs", "source-tier"),
                "source_tier_ref": "evidence://phase39/source-tier.json",
                "source_tier_sha256": f"sha256:{SHA_9}",
                "backing_rule_ref": "evidence://phase39/source-tier-backing-rule.yaml",
                "backing_rule_sha256": f"sha256:{SHA_A}",
                "reviewed_sources_ref": "evidence://phase39/reviewed-sources.json",
                "source_tier_reviewed": True,
                "reviewed_at": "2026-05-24T15:12:00Z",
            },
            "retention_refs": {
                **_common_section("reviewed_retention_refs", "retention"),
                "retention_policy_ref": "evidence://phase39/retention-policy.json",
                "retention_manifest_ref": "evidence://phase39/retention-manifest.json",
                "retention_manifest_sha256": f"sha256:{SHA_B}",
                "artifact_storage_ref": "evidence://phase39/artifact-storage.json",
                "expires_at": "2027-05-24T15:12:00Z",
                "retention_review_ref": "evidence://phase39/retention-review.json",
                "immutable_retention": True,
                "retention_reviewed": True,
                "reviewed_at": "2026-05-24T15:13:00Z",
            },
            "command_transcripts_digests": {
                **_common_section(
                    "redacted_command_transcript_digest_index",
                    "command-transcripts",
                ),
                "items": [
                    _command_item("aggregate_ledger_binding", SHA_A),
                    _command_item("base_image_digest_review", SHA_B),
                    _command_item("build_provenance_slsa_review", SHA_C),
                    _command_item("current_commit_range_binding", SHA_D),
                    _command_item("gpu_runtime_provenance_review", SHA_E),
                    _command_item("image_signature_verification", SHA_F),
                    _command_item("independent_reviewer_review", SHA_1),
                    _command_item("model_provenance_review", SHA_2),
                    _command_item("pr_check_review", SHA_3),
                    _command_item("redaction_scan", SHA_4),
                    _command_item("registry_attestation_review", SHA_5),
                    _command_item("retention_review", SHA_6),
                    _command_item("sbom_generation_review", SHA_7),
                    _command_item("source_tier_review", SHA_8),
                    _command_item("vulnerability_scan_review", SHA_9),
                ],
            },
            "redaction_scan_refs": {
                **_common_section("reviewed_redaction_scan", "redaction-scan"),
                "redaction_scan_ref": "evidence://phase39/redaction-scan.json",
                "redaction_scan_sha256": f"sha256:{SHA_C}",
                "scanned_refs": [
                    "evidence://phase39/supply-chain-runtime-provenance-packet.json",
                    "evidence://phase39/command-transcripts.json",
                ],
                "scan_result": "reviewed-clean",
                "no_secret_like_keys_found": True,
                "scanner_version": "redaction-scan-2026.05",
                "scanned_at": "2026-05-24T15:14:00Z",
            },
            "independent_reviewer_refs": {
                **_common_section("independent_reviewer_binding", "independent-reviewer"),
                "status": "manual-reviewed",
                "reviewer_id": "tier-b-supply-chain-reviewer-20260524",
                "reviewer_identity_ref": "evidence://phase39/reviewer-identity.json",
                "reviewer_independent": True,
                "reviewer_separation": "different-model",
                "no_self_review": True,
                "reviewed_commit_sha": CURRENT_COMMIT,
                "reviewed_commit_range": CURRENT_RANGE,
                "manual_review_ref": "evidence://phase39/manual-review.json",
                "manual_review_sha256": f"sha256:{SHA_D}",
                "score_artifact_ref": "evidence://phase39/manual-score.json",
                "score_artifact_sha256": f"sha256:{SHA_E}",
                "blockers_acknowledged": True,
                "disproof_attempt_summary": (
                    "Reviewer attempted to disprove SBOM, signature, scan, build, "
                    "base image, model, GPU runtime, registry, commit, PR, ledger, "
                    "source tier, retention, transcript, and redaction bindings."
                ),
                "reviewed_at": "2026-05-24T15:15:00Z",
            },
        },
        "claimability_guardrails": {
            "claimable_100": False,
            "claimable_bhs_100": False,
            "official_bhs_score": 0,
            "phase39_score_claimed": None,
            "production_or_live_evidence_claimed": False,
            "supply_chain_claimed": False,
            "model_gpu_provenance_claimed": False,
            "independent_review_claimed": False,
            "aggregate_ledger_score_claimed": False,
            "contains_secret_values": False,
            "requires_real_reviewed_supply_chain_artifacts": True,
            "requires_model_gpu_runtime_provenance": True,
            "requires_independent_manual_review": True,
            "reject_template_as_evidence": True,
            "reject_placeholders_as_evidence": True,
            "reject_mutable_image_refs": True,
            "reject_model_card_only_final_provenance": True,
            "reject_local_mock_dev_scans": True,
            "redaction_scan_required": True,
            "shape_only_validation": True,
        },
        "required_before_phase39_close": [
            "attach reviewed SBOM, signature, vulnerability, build, base image, registry, PR, source tier, retention, transcript, redaction, and reviewer artifacts",
            "attach reviewed model provenance and GPU runtime provenance artifacts",
            "keep official score and claimability closed until independent review accepts real retained evidence",
        ],
    }
