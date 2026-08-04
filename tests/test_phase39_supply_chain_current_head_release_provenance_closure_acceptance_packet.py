from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

import edc_translation.supply_chain_current_head_release_provenance_closure_acceptance_packet as lane


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "supply-chain-current-head-release-provenance-closure-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase39"
IMAGE_DIGEST = "sha256:" + "1" * 64
IMAGE_REF = f"registry.edc.internal/edc-translation@{IMAGE_DIGEST}"
SHA_A = "a1" * 32
SHA_B = "b2" * 32
SHA_C = "c3" * 32
SHA_D = "d4" * 32
SHA_E = "e5" * 32
SHA_F = "f6" * 32
SHA_1 = "10" * 32
SHA_2 = "21" * 32
SHA_3 = "32" * 32
SHA_4 = "43" * 32
SHA_5 = "54" * 32
SHA_6 = "65" * 32
SHA_7 = "76" * 32
SHA_8 = "87" * 32
SHA_9 = "98" * 32


def test_contract_is_fail_closed_current_head_and_nonclaiming() -> None:
    contract = (
        lane.phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_contract()
    )

    assert contract["phase"] == "PHASE-39"
    assert contract["template_artifact_type"] == lane.TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == lane.PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == lane.TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == lane.PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_current_head_and_range"] is True
    assert contract["requires_reviewed_sbom"] is True
    assert contract["requires_immutable_image_digest_signature"] is True
    assert contract["requires_vulnerability_scan"] is True
    assert contract["requires_slsa_build_provenance"] is True
    assert contract["requires_model_provenance"] is True
    assert contract["requires_gpu_runtime_provenance"] is True
    assert contract["requires_registry_attestation"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["requires_independent_review"] is True
    assert contract["rejects_stale_data"] is True
    assert contract["rejects_mutable_tags"] is True
    assert contract["rejects_mock_scans"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["phase39_score_context"] == lane.CURRENT_PHASE39_SCORE_CONTEXT
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        lane.phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = (
        lane.load_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
            TEMPLATE
        )
    )
    helper_result = (
        lane.validate_supply_chain_current_head_release_provenance_closure_acceptance_packet_template(
            lane.supply_chain_current_head_release_provenance_closure_acceptance_packet_template()
        )
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert result["release_provenance_closure_refs_complete"] is False
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing"] == []
        assert result["rejected"] == []


def test_valid_current_head_packet_validates_shape_only() -> None:
    payload = _valid_packet()
    result = _validate(payload)
    summary = (
        lane.phase39_supply_chain_current_head_release_provenance_closure_acceptance_packet_summary(
            payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
        )
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["release_provenance_closure_refs_complete"] is True
    assert result["current_head_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["image_ref"] == IMAGE_REF
    assert result["image_digest"] == IMAGE_DIGEST
    assert result["sbom_ref"] == "evidence://phase39-release/sbom.spdx.json"
    assert result["signature_ref"] == "evidence://phase39-release/signature/cosign.bundle"
    assert result["vulnerability_scan_ref"] == (
        "evidence://phase39-release/scan/trivy.json"
    )
    assert result["slsa_attestation_ref"] == (
        "evidence://phase39-release/slsa/attestation.json"
    )
    assert result["model_provenance_ref"] == (
        "evidence://phase39-release/model/provenance.json"
    )
    assert result["gpu_runtime_provenance_ref"] == (
        "evidence://phase39-release/gpu/runtime-provenance.json"
    )
    assert result["registry_attestation_ref"] == (
        "evidence://phase39-release/registry/attestation.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase39-release/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == "evidence://phase39-release/ledger/bhs-ledger.jsonl"
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/39"
    assert result["reviewer_id"] == "phase39-independent-release-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["phase39_score_context"] == lane.CURRENT_PHASE39_SCORE_CONTEXT
    assert result["claimable_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_external_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_bhs_100"] is False


def test_rejects_missing_required_release_refs() -> None:
    payload = _valid_packet()
    del payload["reviewed_sbom_refs"]["sbom_ref"]
    del payload["image_digest_signature_refs"]["signature_ref"]
    del payload["vulnerability_scan_refs"]["scan_ref"]
    del payload["slsa_build_provenance_refs"]["slsa_attestation_ref"]
    del payload["model_provenance_refs"]["model_provenance_ref"]
    del payload["gpu_runtime_provenance_refs"]["runtime_provenance_ref"]
    del payload["registry_attestation_refs"]["registry_attestation_ref"]
    del payload["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del payload["pr_check_refs"]["hosted_ci_check_ref"]
    del payload["independent_review_refs"]["manual_review_ref"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "reviewed_sbom_refs.sbom_ref" in result["missing"]
    assert "image_digest_signature_refs.signature_ref" in result["missing"]
    assert "vulnerability_scan_refs.scan_ref" in result["missing"]
    assert "slsa_build_provenance_refs.slsa_attestation_ref" in result["missing"]
    assert "model_provenance_refs.model_provenance_ref" in result["missing"]
    assert "gpu_runtime_provenance_refs.runtime_provenance_ref" in result["missing"]
    assert "registry_attestation_refs.registry_attestation_ref" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_ci_check_ref" in result["missing"]
    assert "independent_review_refs.manual_review_ref" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_template_as_packet_placeholders_mutable_tags_and_mock_scans() -> None:
    template_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    template_result = _validate(template_payload)

    payload = _valid_packet()
    payload["release_subject"]["image_ref"] = "registry.edc.internal/app:latest"
    payload["reviewed_sbom_refs"]["sbom_ref"] = "<placeholder>"
    payload["vulnerability_scan_refs"]["scanner"] = "mock-scanner"
    payload["vulnerability_scan_refs"]["scan_ref"] = "http://localhost:8080/scan.json"
    payload["vulnerability_scan_refs"]["scan_environment"] = "mock"

    result = _validate(payload)

    assert template_result["packet_shape_valid"] is False
    assert (
        "PHASE-39 current-HEAD release provenance template must not be used as evidence"
        in template_result["rejected"]
    )
    assert result["packet_shape_valid"] is False
    assert any("mutable latest tag" in item for item in result["rejected"])
    assert any("immutable sha256 digest" in item for item in result["rejected"])
    assert any("template placeholders" in item for item in result["rejected"])
    assert "vulnerability_scan_refs.scanner must not be mock/fake" in result["rejected"]
    assert any("localhost" in item for item in result["rejected"])
    assert any("scan_environment" in item for item in result["rejected"])


def test_rejects_stale_current_head_range_and_freshness() -> None:
    payload = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    payload["release_subject"]["current_head_sha"] = stale_sha
    payload["reviewed_sbom_refs"]["current_head_sha"] = stale_sha
    payload["image_digest_signature_refs"]["reviewed_commit_range"] = stale_range
    payload["command_transcripts_digests"]["current_head_sha"] = stale_sha
    payload["aggregate_ledger_refs"]["reviewed_commit_range"] = stale_range
    payload["pr_check_refs"]["head_sha"] = stale_sha
    payload["independent_review_refs"]["reviewed_commit_range"] = stale_range
    payload["freshness_policy"]["oldest_artifact_captured_at"] = "2026-05-22T12:00:00Z"
    payload["freshness_policy"]["stale_after"] = "2026-05-24T12:01:00Z"
    payload["freshness_policy"]["all_artifact_refs_within_window"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "release_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "reviewed_sbom_refs.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert (
        "image_digest_signature_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert "command_transcripts_digests.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.reviewed_commit_range does not match reviewed range" in (
        result["rejected"]
    )
    assert "pr_check_refs.head_sha does not match current HEAD" in result["rejected"]
    assert (
        "independent_review_refs.reviewed_commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert (
        "freshness_policy.stale_after must be after current_head_checked_at"
        in result["rejected"]
    )
    assert (
        "freshness_policy.all_artifact_refs_within_window must be true"
        in result["rejected"]
    )
    assert any("oldest_artifact_captured_at is stale" in item for item in result["rejected"])


def test_rejects_invalid_digests_unreviewed_model_gpu_and_registry_gaps() -> None:
    payload = _valid_packet()
    payload["reviewed_sbom_refs"]["sbom_sha256"] = "bad"
    payload["image_digest_signature_refs"]["verified_digest"] = "sha256:not-digest"
    payload["vulnerability_scan_refs"]["critical_count"] = 1
    payload["slsa_build_provenance_refs"]["slsa_level"] = "SLSA-L1"
    payload["model_provenance_refs"]["model_id"] = "fixture-model"
    payload["model_provenance_refs"]["final_provenance_kind"] = "model_card_only"
    payload["gpu_runtime_provenance_refs"]["gpu_count"] = 0
    payload["gpu_runtime_provenance_refs"]["non_mock_runtime"] = False
    payload["registry_attestation_refs"]["reviewed"] = False

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert "reviewed_sbom_refs.sbom_sha256 must be SHA-256" in result["rejected"]
    assert (
        "image_digest_signature_refs.verified_digest must be sha256:<64 hex chars>"
        in result["rejected"]
    )
    assert "vulnerability_scan_refs.critical_count must be 0" in result["rejected"]
    assert "slsa_build_provenance_refs.slsa_level must be SLSA-L2 or higher" in (
        result["rejected"]
    )
    assert "model_provenance_refs.model_id must not be mock/fake" in result["rejected"]
    assert any("beyond a model card" in item for item in result["rejected"])
    assert "gpu_runtime_provenance_refs.gpu_count must be at least 1" in (
        result["rejected"]
    )
    assert "gpu_runtime_provenance_refs.non_mock_runtime must be true" in (
        result["rejected"]
    )
    assert "registry_attestation_refs.reviewed must be true" in result["rejected"]


def test_rejects_command_pr_reviewer_overclaim_secret_and_blocker_gaps() -> None:
    payload = _valid_packet()
    payload["command_transcripts_digests"]["items"][0]["transcript_sha256"] = "bad"
    payload["command_transcripts_digests"]["items"][1]["actual_exit_code"] = 1
    payload["command_transcripts_digests"]["items"][2]["redacted"] = False
    payload["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    payload["pr_check_refs"]["pr_ref"] = "https://example.com/pull/39"
    payload["pr_check_refs"]["required_checks_passed"] = False
    payload["independent_review_refs"]["reviewer_id"] = IMPLEMENTER_ID
    payload["independent_review_refs"]["independent"] = False
    payload["independent_review_refs"]["api_key"] = "redacted"
    payload["claimability_guardrails"]["official_bhs_score"] = 100
    payload["claimability_guardrails"]["claimable_100"] = True
    payload["claimability_guardrails"]["helper_runs_scanners"] = True
    payload["claimability_guardrails"]["notes"] = "claimable_100=true"
    payload["remaining_blockers"] = ["reviewed SBOM only"]

    result = _validate(payload)

    assert result["packet_shape_valid"] is False
    assert (
        "command_transcripts_digests.items[0].transcript_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "command_transcripts_digests.items[1].actual_exit_code must equal expected_exit_code"
        in result["rejected"]
    )
    assert "command_transcripts_digests.items[2].redacted must be true" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.refs_bind_current_commit must be true" in (
        result["rejected"]
    )
    assert "pr_check_refs.pr_ref must be a GitHub PR URL" in result["rejected"]
    assert "pr_check_refs.required_checks_passed must be true" in result["rejected"]
    assert "independent_review_refs.independent must be true" in result["rejected"]
    assert "independent_review_refs.reviewer_id must not match current worker" in (
        result["rejected"]
    )
    assert any("api_key must not contain secret-like keys" in item for item in result["rejected"])
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result["rejected"]
    assert "claimability_guardrails.helper_runs_scanners must be false" in (
        result["rejected"]
    )
    assert any("claimable wording" in item for item in result["rejected"])
    assert "remaining_blockers must acknowledge image digest/signature" in (
        result["rejected"]
    )
    assert "remaining_blockers must acknowledge official BHS nonclaiming boundary" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def _validate(payload: dict) -> dict:
    return (
        lane.validate_supply_chain_current_head_release_provenance_closure_acceptance_packet(
            payload,
            current_commit_sha=HEAD_SHA,
            current_commit_range=COMMIT_RANGE,
            implementer_id=IMPLEMENTER_ID,
        )
    )


def _valid_packet() -> dict:
    payload = deepcopy(json.loads(TEMPLATE.read_text(encoding="utf-8")))
    payload["artifact_type"] = lane.PACKET_ARTIFACT_TYPE
    payload["schema_version"] = lane.PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = "shape_only_not_official"
    payload["template_notice"] = "Supplied shape only; validator cannot raise official BHS."
    payload["release_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-33-35-39-40-44",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:10:00Z",
        "release_ref": "gh://acme/edc-translation/releases/current-head",
        "release_manifest_ref": "evidence://phase39-release/release/manifest.json",
        "release_manifest_sha256": SHA_A,
        "image_ref": IMAGE_REF,
        "image_digest": IMAGE_DIGEST,
        "binding_status": "current_head_range_bound_shape_only",
    }
    payload["reviewed_sbom_refs"] = {
        **_current_head_section(),
        "sbom_ref": "evidence://phase39-release/sbom.spdx.json",
        "sbom_sha256": SHA_B,
        "sbom_format": "SPDX-2.3",
        "image_ref": IMAGE_REF,
        "image_digest": IMAGE_DIGEST,
        "package_count": 128,
        "reviewer_ref": "evidence://phase39-release/sbom/reviewer.json",
        "review_ref": "evidence://phase39-release/sbom/review.json",
        "review_sha256": SHA_C,
        "reviewed": True,
    }
    payload["image_digest_signature_refs"] = {
        **_current_head_section(),
        "image_ref": IMAGE_REF,
        "image_digest": IMAGE_DIGEST,
        "signature_ref": "evidence://phase39-release/signature/cosign.bundle",
        "signature_sha256": SHA_D,
        "signing_identity_ref": "evidence://phase39-release/signature/identity.json",
        "verification_transcript_ref": (
            "evidence://phase39-release/signature/verify.redacted.txt"
        ),
        "verified_digest": IMAGE_DIGEST,
        "immutable_digest": True,
        "signature_verified": True,
        "reviewed": True,
    }
    payload["vulnerability_scan_refs"] = {
        **_current_head_section(),
        "scanner": "trivy",
        "scanner_version": "0.52.0",
        "scan_ref": "evidence://phase39-release/scan/trivy.json",
        "scan_sha256": SHA_E,
        "scanned_image_ref": IMAGE_REF,
        "scanned_digest": IMAGE_DIGEST,
        "critical_count": 0,
        "high_count": 2,
        "policy_result": "reviewed-policy-accepted",
        "scan_environment": "production",
        "review_ref": "evidence://phase39-release/scan/review.json",
        "review_sha256": SHA_F,
        "reviewed": True,
    }
    payload["slsa_build_provenance_refs"] = {
        **_current_head_section(),
        "build_provenance_ref": "evidence://phase39-release/slsa/build.json",
        "build_provenance_sha256": SHA_1,
        "slsa_attestation_ref": "evidence://phase39-release/slsa/attestation.json",
        "slsa_attestation_sha256": SHA_2,
        "slsa_level": "SLSA-L3",
        "builder_identity_ref": "evidence://phase39-release/slsa/builder.json",
        "source_repository_ref": "gh://acme/edc-translation",
        "build_subject_digest": IMAGE_DIGEST,
        "reviewed": True,
    }
    payload["model_provenance_refs"] = {
        **_current_head_section(),
        "model_id": "approved-translation-runtime-model",
        "model_artifact_ref": (
            "oci://registry.edc.internal/models/translation@sha256:" + "2" * 64
        ),
        "model_artifact_sha256": SHA_3,
        "model_provenance_ref": "evidence://phase39-release/model/provenance.json",
        "model_provenance_sha256": SHA_4,
        "weights_sha256": SHA_5,
        "model_sbom_ref": "evidence://phase39-release/model/sbom.spdx.json",
        "model_sbom_sha256": SHA_6,
        "model_license_review_ref": "evidence://phase39-release/model/license.json",
        "model_quality_ref": "evidence://phase39-release/model/quality.json",
        "model_card_ref": "evidence://phase39-release/model/model-card.md",
        "final_provenance_kind": "reviewed_weights_slsa_sbom",
        "reviewed": True,
    }
    payload["gpu_runtime_provenance_refs"] = {
        **_current_head_section(),
        "cluster_context_ref": "evidence://phase39-release/gpu/cluster.json",
        "namespace": "edc-translation",
        "worker_pod_ref": "evidence://phase39-release/gpu/worker-pod.json",
        "gpu_node_ref": "evidence://phase39-release/gpu/node.json",
        "gpu_model": "NVIDIA L4",
        "gpu_count": 1,
        "driver_version": "555.42",
        "device_plugin_version": "0.16.2",
        "nvidia_smi_ref": "evidence://phase39-release/gpu/nvidia-smi.txt",
        "nvidia_smi_sha256": SHA_7,
        "runtime_smoke_ref": "evidence://phase39-release/gpu/runtime-smoke.json",
        "runtime_smoke_sha256": SHA_8,
        "pod_spec_ref": "evidence://phase39-release/gpu/pod-spec.json",
        "runtime_provenance_ref": (
            "evidence://phase39-release/gpu/runtime-provenance.json"
        ),
        "runtime_provenance_sha256": SHA_9,
        "scheduled_with_gpu_limit": True,
        "non_mock_runtime": True,
        "gpu_runtime_reviewed": True,
    }
    payload["registry_attestation_refs"] = {
        **_current_head_section(),
        "registry_ref": "oci://registry.edc.internal/edc-translation",
        "registry_attestation_ref": (
            "evidence://phase39-release/registry/attestation.json"
        ),
        "registry_attestation_sha256": SHA_A,
        "registry_policy_ref": "evidence://phase39-release/registry/policy.json",
        "immutable_tag_policy_ref": (
            "evidence://phase39-release/registry/immutable-policy.json"
        ),
        "admission_policy_ref": (
            "evidence://phase39-release/registry/admission-policy.json"
        ),
        "registry_scan_ref": "evidence://phase39-release/registry/scan.json",
        "registry_review_ref": "evidence://phase39-release/registry/review.json",
        "reviewed": True,
    }
    payload["command_transcripts_digests"] = {
        **_current_head_section(),
        "items": [
            _command_item(name, index)
            for index, name in enumerate(lane.REQUIRED_COMMAND_NAMES)
        ],
    }
    payload["aggregate_ledger_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "aggregate_breakdown_ref": "evidence://phase39-release/aggregate/breakdown.json",
        "aggregate_breakdown_sha256": SHA_B,
        "bhs_ledger_ref": "evidence://phase39-release/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_C,
        "ledger_delta_ref": "evidence://phase39-release/ledger/delta.json",
        "ledger_delta_sha256": SHA_D,
        "strict_bhs_run_ref": "evidence://phase39-release/bhs/strict-run.json",
        "strict_bhs_run_sha256": SHA_E,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "refs_bind_current_commit": True,
        "captured_at": "2026-05-24T12:05:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "review_refs_supplied_shape_only",
        "pr_ref": "https://github.com/acme/edc-translation/pull/39",
        "branch_ref": "branch:codex/bhs-lowest-33-35-39-40-44",
        "head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "hosted_ci_check_ref": "evidence://phase39-release/pr/hosted-ci.json",
        "hosted_ci_check_sha256": SHA_F,
        "focused_pytest_ref": "evidence://phase39-release/pr/focused-pytest.txt",
        "focused_pytest_sha256": SHA_1,
        "ruff_check_ref": "evidence://phase39-release/pr/ruff.txt",
        "ruff_check_sha256": SHA_2,
        "py_compile_ref": "evidence://phase39-release/pr/py-compile.txt",
        "py_compile_sha256": SHA_3,
        "json_validation_ref": "evidence://phase39-release/pr/json-tool.txt",
        "json_validation_sha256": SHA_4,
        "checks_bind_current_commit": True,
        "required_checks_passed": True,
        "checks_reviewed": True,
        "captured_at": "2026-05-24T12:06:00Z",
    }
    payload["independent_review_refs"] = {
        "status": "shape_only_reviewed_with_blockers",
        "reviewer_id": "phase39-independent-release-reviewer",
        "reviewer_identity_ref": "evidence://phase39-release/review/identity.json",
        "reviewer_identity_sha256": SHA_5,
        "reviewer_authority_ref": "evidence://phase39-release/review/authority.json",
        "reviewer_authority_sha256": SHA_6,
        "reviewer_independence_ref": (
            "evidence://phase39-release/review/independence.json"
        ),
        "reviewer_independence_sha256": SHA_7,
        "manual_review_ref": "evidence://phase39-release/review/manual.json",
        "manual_review_sha256": SHA_8,
        "score_artifact_ref": "evidence://phase39-release/review/score.json",
        "score_artifact_sha256": SHA_9,
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "implementer_id": IMPLEMENTER_ID,
        "independent": True,
        "no_self_review": True,
        "blockers_acknowledged": True,
        "reviewer_accepts_shape_only": True,
        "reviewed_at": "2026-05-24T12:08:00Z",
    }
    payload["freshness_policy"] = {
        "generated_at": "2026-05-24T12:10:00Z",
        "current_head_checked_at": "2026-05-24T12:09:00Z",
        "oldest_artifact_captured_at": "2026-05-24T12:00:00Z",
        "newest_reviewed_at": "2026-05-24T12:08:00Z",
        "stale_after": "2026-05-25T12:10:00Z",
        "max_artifact_age_hours": 24,
        "max_review_age_hours": 72,
        "all_artifact_refs_within_window": True,
        "all_review_refs_within_window": True,
        "current_head_verified": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "phase39_score_context": lane.CURRENT_PHASE39_SCORE_CONTEXT,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "phase39_bhs_100_claimed": False,
        "production_or_live_bhs_claimed": False,
        "helper_verifies_artifact_existence": False,
        "helper_verifies_signatures": False,
        "helper_runs_scanners": False,
        "helper_queries_registry": False,
        "helper_queries_gpu_runtime": False,
        "helper_authenticates_reviewers": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "template_is_evidence": False,
        "real_release_evidence_accepted_by_official_bhs": False,
        "requires_real_reviewed_release_provenance": True,
    }
    payload["remaining_blockers"] = [
        "reviewed SBOM refs require external acceptance",
        "image digest/signature refs require external acceptance",
        "vulnerability scan refs require external acceptance",
        "SLSA/build provenance refs require external acceptance",
        "model provenance refs require external acceptance",
        "GPU runtime provenance refs require external acceptance",
        "registry attestation refs require external acceptance",
        "command transcripts/digests require external acceptance",
        "aggregate and ledger refs require external acceptance",
        "PR/check refs require external acceptance",
        "independent review refs require external authentication",
        "official BHS remains nonclaiming until real reviewed evidence is accepted",
    ]
    return payload


def _current_head_section() -> dict:
    return {
        "status": "real_ref_supplied",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "captured_at": "2026-05-24T12:00:00Z",
    }


def _command_item(name: str, index: int) -> dict:
    digest = [
        SHA_A,
        SHA_B,
        SHA_C,
        SHA_D,
        SHA_E,
        SHA_F,
        SHA_1,
        SHA_2,
        SHA_3,
        SHA_4,
    ][index]
    return {
        "name": name,
        "command_ref": f"evidence://phase39-release/commands/{name}.json",
        "command_sha256": digest,
        "transcript_ref": f"evidence://phase39-release/transcripts/{name}.txt",
        "transcript_sha256": digest,
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:04:00Z",
    }
