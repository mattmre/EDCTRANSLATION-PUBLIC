from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.ct2_model_directory_runtime_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_SCHEMA_VERSION,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    ct2_model_directory_runtime_acceptance_packet_contract,
    ct2_model_directory_runtime_acceptance_packet_summary,
    ct2_model_directory_runtime_acceptance_packet_template,
    load_ct2_model_directory_runtime_acceptance_packet,
    load_ct2_model_directory_runtime_acceptance_packet_template,
    phase23_ct2_model_directory_runtime_acceptance_packet_blockers,
    phase23_ct2_model_directory_runtime_acceptance_packet_contract,
    validate_ct2_model_directory_runtime_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "ct2-model-directory-runtime-acceptance-packet.template.json"
)
HEAD_SHA = "1234567890abcdef1234567890abcdef12345678"
BASE_SHA = "abcdef0123456789abcdef0123456789abcdef01"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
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


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = ct2_model_directory_runtime_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-23"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["requires_approved_model_directory_artifact"] is True
    assert contract["requires_model_digests_and_provenance"] is True
    assert contract["requires_license_security_review"] is True
    assert contract["requires_non_mock_ct2_runtime_load"] is True
    assert contract["requires_translation_smoke"] is True
    assert contract["requires_registry_activation_swap_refs"] is True
    assert contract["requires_command_transcripts_and_digests"] is True
    assert contract["requires_aggregate_ledger_refs"] is True
    assert contract["requires_pr_check_refs"] is True
    assert contract["rejects_placeholders_tbd"] is True
    assert contract["rejects_non_production_runtime_proof"] is True
    assert contract["rejects_secret_like_keys_and_values"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["local_shape_validation_can_raise_official_bhs"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase23_ct2_model_directory_runtime_acceptance_packet_blockers()
    )


def test_phase23_contract_alias_matches_base_contract() -> None:
    alias = phase23_ct2_model_directory_runtime_acceptance_packet_contract()
    base = ct2_model_directory_runtime_acceptance_packet_contract()

    assert alias == base
    assert alias["phase"] == "PHASE-23"
    assert alias["official_bhs_score"] == 0
    assert alias["claimable_100"] is False


def test_load_packet_from_file_validates_shape_only(tmp_path: Path) -> None:
    packet = _valid_packet()
    packet_path = tmp_path / "phase23-ct2-acceptance-packet.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    result = load_ct2_model_directory_runtime_acceptance_packet(
        packet_path,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_load_packet_from_file_rejects_stale_commit(tmp_path: Path) -> None:
    packet = _valid_packet()
    packet_path = tmp_path / "phase23-ct2-acceptance-packet.json"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    result = load_ct2_model_directory_runtime_acceptance_packet(
        packet_path,
        current_commit_sha=OTHER_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_template_file_validates_as_non_evidence() -> None:
    result = load_ct2_model_directory_runtime_acceptance_packet_template(TEMPLATE)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["acceptance_refs_complete"] is False
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["missing"] == []
    assert result["rejected"] == []


def test_generated_template_matches_checked_in_contract() -> None:
    generated = ct2_model_directory_runtime_acceptance_packet_template()
    checked_in = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    assert generated["artifact_type"] == checked_in["artifact_type"]
    assert generated["schema_version"] == checked_in["schema_version"]
    assert generated["brutal_honesty_kit"]["version"] == "3.7.1"
    assert generated["claimability_guardrails"]["official_bhs_score"] == 0
    assert generated["claimability_guardrails"]["claimable_100"] is False
    assert sorted(generated["acceptance_rules"]) == sorted(
        checked_in["acceptance_rules"]
    )


def test_valid_local_packet_validates_shape_only_and_summary_stays_zero() -> None:
    packet = _valid_packet()
    result = _validate(packet)
    summary = ct2_model_directory_runtime_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["acceptance_refs_complete"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["model_id"] == "madlad-400-ct2-approved"
    assert result["engine_id"] == "local_ct2_madlad"
    assert result["model_dir_ref"] == (
        "evidence://phase23-acceptance/model-dir/directory-manifest.json"
    )
    assert result["runtime_smoke_ref"] == (
        "evidence://phase23-acceptance/runtime/translation-smoke.json"
    )
    assert result["registry_record_ref"] == (
        "evidence://phase23-acceptance/registry/record.json"
    )
    assert result["aggregate_breakdown_ref"] == (
        "evidence://phase23-acceptance/aggregate/breakdown.json"
    )
    assert result["bhs_ledger_ref"] == (
        "evidence://phase23-acceptance/ledger/bhs-ledger.jsonl"
    )
    assert result["pr_ref"] == "https://github.com/acme/edc-translation/pull/23"
    assert result["reviewer_id"] == "phase23-independent-reviewer"
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert summary["status"] == "shape_ready_for_local_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_template_as_supplied_evidence() -> None:
    template_payload = json.loads(TEMPLATE.read_text(encoding="utf-8"))

    result = _validate(template_payload)

    assert result["packet_shape_valid"] is False
    assert any("template must not be used as evidence" in item for item in result["rejected"])
    assert "template_only must be false for supplied packets" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_placeholders_missing_digests_and_license_provenance() -> None:
    packet = _valid_packet()
    packet["model_directory_artifact"]["model_dir_ref"] = "<model-dir-ref>"
    del packet["model_digest_provenance"]["weights_sha256"]
    packet["model_digest_provenance"]["provenance_reviewed"] = False
    packet["license_security_review"]["license_id"] = "CC-BY-NC-4.0"
    packet["license_security_review"]["license_approved_for_production"] = False

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "model_digest_provenance.weights_sha256" in result["missing"]
    assert any("model_dir_ref must not contain placeholder" in item for item in result["rejected"])
    assert (
        "model_digest_provenance.provenance_reviewed must be true"
        in result["rejected"]
    )
    assert any("must not be non-commercial" in item for item in result["rejected"])
    assert (
        "license_security_review.license_approved_for_production must be true"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_stale_or_non_production_runtime_proof() -> None:
    packet = _valid_packet()
    packet["runtime_load_translation_smoke"]["runtime_environment"] = "ci"
    packet["runtime_load_translation_smoke"]["production_runtime"] = False
    packet["runtime_load_translation_smoke"]["mock_runtime"] = True
    packet["runtime_load_translation_smoke"]["loaded_model_weights_sha256"] = SHA_7
    packet["review_subject"]["current_commit_sha"] = OTHER_SHA
    packet["aggregate_ledger_refs"]["current_commit_sha"] = OTHER_SHA

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert any("runtime_environment must be" in item for item in result["rejected"])
    assert (
        "runtime_load_translation_smoke.production_runtime must be true"
        in result["rejected"]
    )
    assert (
        "runtime_load_translation_smoke.mock_runtime must be false"
        in result["rejected"]
    )
    assert any("loaded_model_weights_sha256" in item for item in result["rejected"])
    assert "review_subject.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.current_commit_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert result["claimable_100"] is False


def test_rejects_missing_command_aggregate_ledger_pr_check_refs() -> None:
    packet = _valid_packet()
    del packet["command_transcripts_digests"]["runtime_load_transcript_sha256"]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["pr_check_refs"]["hosted_checks_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "command_transcripts_digests.runtime_load_transcript_sha256" in (
        result["missing"]
    )
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "pr_check_refs.hosted_checks_ref" in result["missing"]
    assert result["official_bhs_score"] == 0


def test_rejects_official_bhs_and_production_completion_overclaims() -> None:
    packet = _valid_packet()
    packet["evidence_status"] = "production_validated"
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    packet["remaining_blockers"] = ["production completion bhs 100"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "evidence_status must be local_acceptance_shape_only" in result["rejected"]
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert (
        "claimability_guardrails.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert any("official-BHS claim wording" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_secret_like_values_and_self_review() -> None:
    packet = _valid_packet()
    packet["runtime_load_translation_smoke"]["api_key"] = "redacted"
    packet["command_transcripts_digests"]["registry_command_ref"] = (
        "evidence://phase23-acceptance/commands/registry?token=abc"
    )
    packet["independent_review_refs"]["reviewer_id"] = "codex-worker-phase23"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "runtime_load_translation_smoke.api_key must not contain secret-like keys" in (
        result["rejected"]
    )
    assert any("secret-like values" in item for item in result["rejected"])
    assert (
        "independent_review_refs.reviewer_id must differ from implementer_id"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def _validate(payload: dict) -> dict:
    return validate_ct2_model_directory_runtime_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    packet = deepcopy(_template_payload())
    packet["artifact_type"] = PACKET_ARTIFACT_TYPE
    packet["schema_version"] = PACKET_SCHEMA_VERSION
    packet["template_only"] = False
    packet["evidence_status"] = "local_acceptance_shape_only"
    packet["generated_at"] = "2026-05-24T17:30:00Z"
    packet["template_notice"] = (
        "Supplied packet validates local shape only and does not raise BHS."
    )
    packet["review_subject"] = {
        "repository": "https://github.com/acme/edc-translation",
        "branch": "codex/phase23-ct2-runtime-acceptance",
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T17:30:00Z",
        "acceptance_scope": "PHASE-23 CT2 model directory runtime/load",
    }
    packet["model_directory_artifact"] = {
        "model_dir_ref": (
            "evidence://phase23-acceptance/model-dir/directory-manifest.json"
        ),
        "model_dir_sha256": SHA_A,
        "model_manifest_ref": (
            "evidence://phase23-acceptance/model-dir/file-manifest.json"
        ),
        "model_manifest_sha256": SHA_B,
        "model_id": "madlad-400-ct2-approved",
        "engine_id": "local_ct2_madlad",
        "engine_family": "ct2_nmt",
        "required_files": [
            "model.bin",
            "config.json",
            "source.spm",
            "target.spm",
            "provenance.json",
        ],
        "file_manifest_sha256": SHA_C,
        "approved_artifact": True,
        "directory_validated": True,
    }
    packet["model_digest_provenance"] = {
        "weights_sha256": SHA_D,
        "config_sha256": SHA_E,
        "source_spm_sha256": SHA_F,
        "target_spm_sha256": SHA_1,
        "provenance_ref": "evidence://phase23-acceptance/model/provenance.json",
        "provenance_sha256": SHA_2,
        "sbom_ref": "evidence://phase23-acceptance/model/sbom.json",
        "sbom_sha256": SHA_3,
        "slsa_provenance_ref": "evidence://phase23-acceptance/model/slsa.json",
        "intoto_attestation_sha256": SHA_4,
        "source_model_id": "google/madlad400-3b-mt",
        "source_revision": "0f123456789abcdef0123456789abcdef012345",
        "provenance_reviewed": True,
    }
    packet["license_security_review"] = {
        "license_id": "Apache-2.0",
        "license_ref": "evidence://phase23-acceptance/license/license.txt",
        "license_sha256": SHA_5,
        "acquisition_ref": "evidence://phase23-acceptance/license/acquisition.json",
        "acquisition_sha256": SHA_6,
        "security_review_ref": "evidence://phase23-acceptance/security/review.json",
        "security_review_sha256": SHA_7,
        "license_review_ref": "evidence://phase23-acceptance/license/review.json",
        "license_review_sha256": SHA_A,
        "license_approved_for_production": True,
        "security_approved": True,
        "non_commercial_use": False,
        "reviewer_approved": True,
    }
    packet["runtime_load_translation_smoke"] = {
        "runtime_kind": "ctranslate2_model_directory",
        "provider_id": "local_ct2_madlad",
        "runtime_version_ref": "evidence://phase23-acceptance/runtime/version.txt",
        "runtime_version_sha256": SHA_B,
        "model_load_result_ref": "evidence://phase23-acceptance/runtime/load.json",
        "model_load_result_sha256": SHA_C,
        "translation_smoke_ref": (
            "evidence://phase23-acceptance/runtime/translation-smoke.json"
        ),
        "translation_smoke_sha256": SHA_D,
        "request_artifact_ref": (
            "evidence://phase23-acceptance/runtime/request.redacted.json"
        ),
        "request_artifact_sha256": SHA_E,
        "response_artifact_ref": (
            "evidence://phase23-acceptance/runtime/response.redacted.json"
        ),
        "response_artifact_sha256": SHA_F,
        "normalized_response_sha256": SHA_1,
        "loaded_model_weights_sha256": SHA_D,
        "exit_code": 0,
        "model_loaded": True,
        "translation_executed": True,
        "non_mock_runtime": True,
        "mock_runtime": False,
        "production_runtime": True,
        "runtime_environment": "approved_staging",
    }
    packet["registry_activation_swap"] = {
        "registry_record_ref": "evidence://phase23-acceptance/registry/record.json",
        "registry_record_sha256": SHA_2,
        "activation_ref": "evidence://phase23-acceptance/registry/activation.json",
        "activation_sha256": SHA_3,
        "rollback_ref": "evidence://phase23-acceptance/registry/rollback.json",
        "rollback_sha256": SHA_4,
        "model_id": "madlad-400-ct2-approved",
        "engine_id": "local_ct2_madlad",
        "active_model_id": "madlad-400-ct2-approved",
        "previous_model_id": "madlad-400-ct2-previous",
        "registry_activation_reviewed": True,
        "swap_executed_or_planned": True,
        "rollback_path_reviewed": True,
        "production_registry": True,
    }
    packet["command_transcripts_digests"] = {
        "model_directory_command_ref": (
            "evidence://phase23-acceptance/commands/model-dir-command.txt"
        ),
        "model_directory_command_sha256": SHA_5,
        "model_directory_transcript_ref": (
            "evidence://phase23-acceptance/commands/model-dir-transcript.jsonl"
        ),
        "model_directory_transcript_sha256": SHA_6,
        "runtime_load_command_ref": (
            "evidence://phase23-acceptance/commands/runtime-load-command.txt"
        ),
        "runtime_load_command_sha256": SHA_7,
        "runtime_load_transcript_ref": (
            "evidence://phase23-acceptance/commands/runtime-load-transcript.jsonl"
        ),
        "runtime_load_transcript_sha256": SHA_A,
        "registry_command_ref": (
            "evidence://phase23-acceptance/commands/registry-command.txt"
        ),
        "registry_command_sha256": SHA_B,
        "registry_transcript_ref": (
            "evidence://phase23-acceptance/commands/registry-transcript.jsonl"
        ),
        "registry_transcript_sha256": SHA_C,
        "captured_at": "2026-05-24T17:31:00Z",
        "exit_code": 0,
    }
    packet["aggregate_ledger_refs"] = {
        "aggregate_breakdown_ref": (
            "evidence://phase23-acceptance/aggregate/breakdown.json"
        ),
        "aggregate_breakdown_sha256": SHA_D,
        "bhs_ledger_ref": "evidence://phase23-acceptance/ledger/bhs-ledger.jsonl",
        "bhs_ledger_sha256": SHA_E,
        "phase23_ledger_entry_ref": (
            "evidence://phase23-acceptance/ledger/phase23-row.json"
        ),
        "phase23_ledger_entry_sha256": SHA_F,
        "refs_bind_current_commit": True,
        "current_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    packet["pr_check_refs"] = {
        "pr_ref": "https://github.com/acme/edc-translation/pull/23",
        "pr_head_sha": HEAD_SHA,
        "required_checks_ref": "https://github.com/acme/edc-translation/checks/23",
        "required_checks_sha256": SHA_1,
        "hosted_checks_ref": (
            "https://github.com/acme/edc-translation/actions/runs/2300"
        ),
        "hosted_checks_sha256": SHA_2,
        "focused_test_result_ref": (
            "https://github.com/acme/edc-translation/actions/runs/2300#phase23"
        ),
        "focused_test_result_sha256": SHA_3,
    }
    packet["independent_review_refs"] = {
        "reviewer_id": "phase23-independent-reviewer",
        "reviewer_identity_ref": "evidence://phase23-acceptance/review/identity.json",
        "reviewer_identity_sha256": SHA_4,
        "reviewer_authority_ref": "evidence://phase23-acceptance/review/authority.json",
        "reviewer_authority_sha256": SHA_5,
        "reviewer_separation_ref": "evidence://phase23-acceptance/review/separation.json",
        "reviewer_separation_sha256": SHA_6,
        "authority_scope": "PHASE-23 local acceptance shape review only",
        "reviewed_at": "2026-05-24T17:35:00Z",
        "review_status": "reviewed_local_acceptance_shape_only",
        "independent": True,
        "no_self_review": True,
        "implementer_id": "codex-worker-phase23",
    }
    packet["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_bhs_claimed": False,
        "phase23_bhs_100_claimed": False,
        "helper_claims_runtime_load_success": False,
        "helper_verifies_artifact_existence": False,
        "references_verified_by_helper": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "official_score_authority_attached": False,
    }
    packet["remaining_blockers"] = [
        "shape-only validation cannot authenticate refs or reviewer authority",
        "official BHS remains 0 until real CT2 runtime evidence is reviewed",
    ]
    return packet
