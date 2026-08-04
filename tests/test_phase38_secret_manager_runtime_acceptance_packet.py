from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.secret_manager_runtime_acceptance_packet import (
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    RUNTIME_EVIDENCE_FAMILIES,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_secret_manager_runtime_acceptance_packet,
    phase38_secret_manager_runtime_acceptance_packet_blockers,
    phase38_secret_manager_runtime_acceptance_packet_contract,
    secret_manager_runtime_acceptance_packet_template,
    summarize_secret_manager_runtime_acceptance_packet,
    validate_phase38_secret_manager_runtime_acceptance_packet,
    validate_secret_manager_runtime_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "secret-manager-runtime-acceptance-packet.template.json"
)
HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
BASE_SHA = "fedcba9876543210fedcba9876543210fedcba98"
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
NOW = "2026-05-24T13:00:00Z"
OBSERVED = "2026-05-24T12:00:00Z"
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
SHA_E = "e" * 64
SHA_F = "f" * 64


def test_contract_is_fail_closed_and_nonclaiming() -> None:
    contract = phase38_secret_manager_runtime_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-38"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["required_bhk_version"] == "3.7.1"
    assert contract["local_shape_only"] is True
    assert contract["helper_verifies_artifact_existence"] is False
    assert contract["secret_manager_runtime_acceptance_verified"] is False
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["rejects_templates_as_evidence"] is True
    assert contract["rejects_placeholders"] is True
    assert contract["rejects_plaintext_secret_values"] is True
    assert contract["rejects_missing_controller_status"] is True
    assert contract["rejects_missing_secret_store_status"] is True
    assert contract["rejects_missing_rotation_proof"] is True
    assert contract["rejects_missing_rendered_no_plaintext_scan"] is True
    assert contract["rejects_missing_command_transcript_digests"] is True
    assert contract["rejects_missing_aggregate_ledger_pr_check_refs"] is True
    assert contract["rejects_self_review"] is True
    assert contract["rejects_stale_runtime_data"] is True
    assert contract["rejects_bhs_or_production_completion_overclaims"] is True
    assert contract["required_runtime_evidence_families"] == list(
        RUNTIME_EVIDENCE_FAMILIES
    )
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase38_secret_manager_runtime_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = validate_secret_manager_runtime_acceptance_packet(
        _template_payload()
    )
    helper_result = validate_secret_manager_runtime_acceptance_packet(
        secret_manager_runtime_acceptance_packet_template()
    )

    for result in (file_result, helper_result):
        assert result["template_shape_valid"] is True
        assert result["packet_shape_valid"] is False
        assert (
            result["supplied_secret_manager_runtime_acceptance_shape_valid"]
            is False
        )
        assert result["official_bhs_score"] == 0
        assert result["claimable_100"] is False
        assert result["claimable_bhs_100"] is False
        assert result["missing_runtime_families"] == []
        assert result["missing"] == []
        assert result["rejected"] == []


def test_template_is_rejected_when_supplied_packet_is_required() -> None:
    result = validate_secret_manager_runtime_acceptance_packet(
        _template_payload(),
        require_supplied_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert (
        "a supplied PHASE-38 secret-manager runtime packet is required"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_synthetic_complete_packet_shape_stays_score_zero() -> None:
    packet = _packet()
    result = _validate(packet)
    summary = summarize_secret_manager_runtime_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_secret_manager_runtime_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing_runtime_families"] == []
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["helper_verifies_artifact_existence"] is False
    assert result["secret_manager_runtime_acceptance_verified"] is False
    assert summary["status"] == "shape_ready_for_local_acceptance_review"
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_missing_required_runtime_families() -> None:
    packet = _packet()
    del packet["runtime_evidence_families"]["external_secrets_controller_status"]
    del packet["runtime_evidence_families"]["secret_store_runtime_status"]
    del packet["runtime_evidence_families"]["rotation_proof"]
    del packet["runtime_evidence_families"]["rendered_no_plaintext_scan"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert result["missing_runtime_families"] == [
        "external_secrets_controller_status",
        "secret_store_runtime_status",
        "rotation_proof",
        "rendered_no_plaintext_scan",
    ]
    assert "runtime_evidence_families.rotation_proof" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_runtime_status_rotation_and_render_scan_gaps() -> None:
    packet = _packet()
    families = packet["runtime_evidence_families"]
    families["external_secrets_controller_status"]["controller_ready"] = False
    families["external_secrets_controller_status"][
        "controller_available_replicas"
    ] = 0
    families["externalsecret_runtime_status"]["target_secret_created"] = False
    families["externalsecret_runtime_status"]["synced_condition"] = False
    families["secret_store_runtime_status"]["status_condition"] = "False"
    families["secret_store_runtime_status"]["ready_condition"] = False
    families["rotation_proof"]["rotation_policy_reviewed"] = False
    families["rotation_proof"]["newer_version_observed"] = False
    families["rotation_proof"]["rotation_test_passed"] = False
    families["rendered_no_plaintext_scan"]["scanned_rendered_manifests"] = False
    families["rendered_no_plaintext_scan"]["plaintext_secret_values_found"] = True
    families["rendered_no_plaintext_scan"]["findings"] = ["literal found"]

    result = _validate(packet)

    assert (
        "runtime_evidence_families.external_secrets_controller_status.controller_ready must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.external_secrets_controller_status.controller_available_replicas must be an integer >= 1"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.externalsecret_runtime_status.target_secret_created must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.externalsecret_runtime_status.synced_condition must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.secret_store_runtime_status.status_condition must be Ready"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.secret_store_runtime_status.ready_condition must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.rotation_policy_reviewed must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.newer_version_observed must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.rotation_test_passed must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rendered_no_plaintext_scan.scanned_rendered_manifests must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rendered_no_plaintext_scan.plaintext_secret_values_found must be false"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rendered_no_plaintext_scan.findings must be empty"
        in result["rejected"]
    )


def test_rejects_placeholders_plaintext_local_refs_and_missing_digests() -> None:
    packet = _packet()
    families = packet["runtime_evidence_families"]
    families["external_secrets_controller_status"][
        "proof_ref"
    ] = "http://localhost:8080/dev-cluster/controller.json"
    families["externalsecret_runtime_status"][
        "command_transcript_ref"
    ] = "<reviewed-command-transcript>"
    families["secret_store_runtime_status"]["kubectl_get_store_sha256"] = "not-sha"
    families["rotation_proof"]["review_ref"] = (
        "review://phase38/rotation?token=super-secret-value"
    )
    families["rendered_no_plaintext_scan"]["password"] = "not-allowed"

    result = _validate(packet)

    assert (
        "runtime_evidence_families.external_secrets_controller_status.proof_ref must not reference local/mock/dev proof"
        in result["rejected"]
    )
    assert (
        "packet.runtime_evidence_families.externalsecret_runtime_status.command_transcript_ref must not contain template placeholders"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.secret_store_runtime_status.kubectl_get_store_sha256 must be SHA-256"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.review_ref must not contain secret-looking values"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rendered_no_plaintext_scan.password must not contain secret-like keys"
        in result["rejected"]
    )


def test_rejects_stale_commit_refs_ledger_pr_refs_and_self_review() -> None:
    packet = _packet()
    packet["current_commit_binding"]["commit_sha"] = "a" * 40
    packet["current_commit_binding"]["commit_range"] = f"{'b' * 40}..{'a' * 40}"
    packet["aggregate_ledger_refs"]["refs_bind_current_commit"] = False
    packet["aggregate_ledger_refs"]["bhs_ledger_sha256"] = "not-sha"
    packet["pr_check_refs"]["pr_head_sha"] = "b" * 40
    packet["independent_review_artifacts"]["reviewer_id"] = "same-person"
    packet["independent_review_artifacts"]["evidence_author_id"] = "same-person"
    packet["independent_review_artifacts"]["independent_reviewer"] = False
    packet["runtime_evidence_families"]["rotation_proof"][
        "observed_at"
    ] = "2026-05-20T12:00:00Z"
    packet["staleness_policy"]["all_runtime_artifacts_within_window"] = False

    result = _validate(packet)

    assert (
        "current_commit_binding.commit_sha does not match current revision"
        in result["rejected"]
    )
    assert (
        "current_commit_binding.commit_range does not match reviewed range"
        in result["rejected"]
    )
    assert (
        "aggregate_ledger_refs.refs_bind_current_commit must be true"
        in result["rejected"]
    )
    assert "aggregate_ledger_refs.bhs_ledger_sha256 must be SHA-256" in result[
        "rejected"
    ]
    assert "pr_check_refs.pr_head_sha does not match current revision" in result[
        "rejected"
    ]
    assert (
        "independent_review_artifacts.reviewer_id must differ from evidence_author_id"
        in result["rejected"]
    )
    assert (
        "independent_review_artifacts.independent_reviewer must be true"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.observed_at is stale; runtime evidence must be <= 48 hours old"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.observed_at is older than oldest_allowed_observed_at"
        in result["rejected"]
    )
    assert (
        "staleness_policy.all_runtime_artifacts_within_window must be true"
        in result["rejected"]
    )


def test_rejects_bhs_and_production_completion_overclaims() -> None:
    packet = _packet()
    packet["evidence_status"] = "score100"
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["phase38_claimable_100"] = True
    packet["claimability_guardrails"]["claimable_bhs_100"] = True
    packet["claimability_guardrails"]["production_or_live_bhs_claimed"] = True
    packet["claimability_guardrails"]["production_completion_claimed"] = True
    packet["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = True
    packet["runtime_evidence_families"]["rotation_proof"]["status"] = "accepted"
    packet["score100"] = True

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert f"evidence_status must be {PACKET_EVIDENCE_STATUS}" in result[
        "rejected"
    ]
    assert "claimability_guardrails.official_bhs_score must be 0" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.official_bhs_score must not claim official BHS > 0"
        in result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in result[
        "rejected"
    ]
    assert (
        "claimability_guardrails.phase38_claimable_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.claimable_bhs_100 must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.production_or_live_bhs_claimed must be false"
        in result["rejected"]
    )
    assert (
        "claimability_guardrails.production_completion_claimed must be false"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.status must be shape_only_reviewed"
        in result["rejected"]
    )
    assert (
        "runtime_evidence_families.rotation_proof.status must not claim accepted"
        in result["rejected"]
    )
    assert "evidence_status must not claim score100" in result["rejected"]
    assert "score100 must not claim BHS 100" in result["rejected"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_template_file_from_path_validates_as_non_evidence_shape(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "secret-manager-runtime-acceptance-template.json"
    packet_path.write_text(
        json.dumps(secret_manager_runtime_acceptance_packet_template()),
        encoding="utf-8",
    )

    result = load_secret_manager_runtime_acceptance_packet(packet_path)

    assert result["template_shape_valid"] is True
    assert result["packet_shape_valid"] is False
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_packet_file_passes_commit_bindings_through(tmp_path: Path) -> None:
    packet_path = tmp_path / "secret-manager-runtime-acceptance-packet.json"
    packet_path.write_text(json.dumps(_packet()), encoding="utf-8")

    result = load_secret_manager_runtime_acceptance_packet(
        str(packet_path),
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_secret_manager_runtime_acceptance_shape_valid"] is True
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_load_packet_file_surfaces_mismatched_commit_binding(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "secret-manager-runtime-acceptance-packet.json"
    packet_path.write_text(json.dumps(_packet()), encoding="utf-8")

    result = load_secret_manager_runtime_acceptance_packet(
        packet_path,
        current_commit_sha="a" * 40,
        current_commit_range=f"{'b' * 40}..{'a' * 40}",
        current_time=NOW,
    )

    assert result["packet_shape_valid"] is False
    assert (
        "current_commit_binding.commit_sha does not match current revision"
        in result["rejected"]
    )


def test_load_template_file_is_rejected_when_supplied_packet_required(
    tmp_path: Path,
) -> None:
    packet_path = tmp_path / "secret-manager-runtime-acceptance-template.json"
    packet_path.write_text(
        json.dumps(secret_manager_runtime_acceptance_packet_template()),
        encoding="utf-8",
    )

    result = load_secret_manager_runtime_acceptance_packet(
        packet_path,
        require_supplied_packet=True,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is False
    assert (
        "a supplied PHASE-38 secret-manager runtime packet is required"
        in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_phase38_validator_alias_matches_core_validator() -> None:
    packet = _packet()

    alias_result = validate_phase38_secret_manager_runtime_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )
    core_result = _validate(packet)

    assert alias_result == core_result
    assert alias_result["packet_shape_valid"] is True
    assert alias_result["official_bhs_score"] == 0
    assert alias_result["claimable_100"] is False


def test_phase38_validator_alias_passes_require_supplied_packet_through() -> None:
    alias_result = validate_phase38_secret_manager_runtime_acceptance_packet(
        _template_payload(),
        require_supplied_packet=True,
    )

    assert alias_result["template_shape_valid"] is False
    assert (
        "a supplied PHASE-38 secret-manager runtime packet is required"
        in alias_result["rejected"]
    )
    assert alias_result["official_bhs_score"] == 0
    assert alias_result["claimable_100"] is False


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _validate(packet: dict) -> dict:
    return validate_secret_manager_runtime_acceptance_packet(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        current_time=NOW,
    )


def _packet() -> dict:
    return {
        "artifact_type": PACKET_ARTIFACT_TYPE,
        "schema_version": PACKET_SCHEMA_VERSION,
        "phase_id": "PHASE-38",
        "template_only": False,
        "evidence_status": PACKET_EVIDENCE_STATUS,
        "generated_at": OBSERVED,
        "template_notice": "Supplied packet; local validator checks required refs only.",
        "brutal_honesty_kit": {
            "name": "Brutal Honesty Kit",
            "version": "3.7.1",
        },
        "subject": {
            "repository": "EDC_TRANSLATION",
            "phase_id": "PHASE-38",
            "packet_scope": "local_shape_only",
            "runtime_acceptance_scope": (
                "requires_real_secret_manager_runtime_artifacts"
            ),
        },
        "runtime_evidence_families": {
            "external_secrets_controller_status": _family(
                "external_secrets_controller_status",
                controller_namespace="external-secrets",
                controller_deployment_ref=(
                    "evidence://phase38-secret-manager/controller/deployment.json"
                ),
                controller_deployment_sha256=SHA_D,
                external_secrets_operator_version="0.10.5",
                controller_ready=True,
                controller_available_replicas=2,
                controller_pod_status_ref=(
                    "evidence://phase38-secret-manager/controller/pods.json"
                ),
                controller_pod_status_sha256=SHA_E,
                webhook_ready=True,
                cert_controller_ready=True,
            ),
            "externalsecret_runtime_status": _family(
                "externalsecret_runtime_status",
                api_version="external-secrets.io/v1",
                kind="ExternalSecret",
                namespace="edc-translation-prod",
                name="edc-translation-auth",
                target_secret_name="edc-translation-auth",
                target_secret_created=True,
                target_secret_metadata_ref=(
                    "evidence://phase38-secret-manager/externalsecret/target-secret-metadata.json"
                ),
                target_secret_metadata_sha256=SHA_D,
                synced_condition=True,
                refresh_interval="1h",
                secret_store_ref_kind="ClusterSecretStore",
                secret_store_ref_name="edc-translation-production-secrets",
                remote_ref_count=3,
                jwt_ref_present=True,
                ldap_bind_dn_ref_present=True,
                ldap_bind_password_ref_present=True,
            ),
            "secret_store_runtime_status": _family(
                "secret_store_runtime_status",
                kind="ClusterSecretStore",
                name="edc-translation-production-secrets",
                namespace_or_scope="cluster",
                provider="aws-secrets-manager",
                status_condition="Ready",
                ready_condition=True,
                access_policy_ref=(
                    "evidence://phase38-secret-manager/store/access-policy.json"
                ),
                access_policy_sha256=SHA_D,
                kubectl_get_store_ref=(
                    "evidence://phase38-secret-manager/store/clustersecretstore.json"
                ),
                kubectl_get_store_sha256=SHA_E,
                runtime_identity_ref=(
                    "evidence://phase38-secret-manager/store/runtime-identity.json"
                ),
                runtime_identity_sha256=SHA_F,
                referenced_by_externalsecret=True,
            ),
            "rotation_proof": _family(
                "rotation_proof",
                refresh_interval="1h",
                rotation_policy_ref=(
                    "evidence://phase38-secret-manager/rotation/policy.json"
                ),
                rotation_policy_sha256=SHA_D,
                rotation_policy_reviewed=True,
                old_version_ref="provider-version-redacted-before",
                old_version_sha256=SHA_E,
                new_version_ref="provider-version-redacted-after",
                new_version_sha256=SHA_F,
                last_refresh_time="2026-05-24T12:10:00Z",
                target_secret_version_before="resource-version-120",
                target_secret_version_after="resource-version-121",
                newer_version_observed=True,
                rotation_test_passed=True,
                target_secret_values_redacted=True,
            ),
            "rendered_no_plaintext_scan": _family(
                "rendered_no_plaintext_scan",
                helm_template_command_ref=(
                    "evidence://phase38-secret-manager/render/helm-template-command.txt"
                ),
                helm_template_command_sha256=SHA_D,
                values_files=["values.yaml", "values-production.yaml"],
                rendered_manifest_ref=(
                    "evidence://phase38-secret-manager/render/rendered.yaml"
                ),
                rendered_manifest_sha256=SHA_E,
                scanner="secret-scan-reviewed",
                scanner_version="1.0.0",
                scanner_status="clean",
                scanned_rendered_manifests=True,
                plaintext_secret_values_found=False,
                findings=[],
                no_secret_kind_rendered=True,
                no_string_data_rendered=True,
                redaction_reviewed=True,
            ),
        },
        "current_commit_binding": {
            "repository": "EDC_TRANSLATION",
            "branch": "codex/phase38-secret-manager-runtime",
            "commit_sha": HEAD_SHA,
            "commit_range": COMMIT_RANGE,
            "git_status_ref": "evidence://phase38-secret-manager/git-status.txt",
            "git_status_sha256": SHA_A,
        },
        "aggregate_ledger_refs": {
            "aggregate_breakdown_ref": (
                "evidence://phase38-secret-manager/aggregate/breakdown.json"
            ),
            "aggregate_breakdown_sha256": SHA_B,
            "bhs_ledger_ref": (
                "evidence://phase38-secret-manager/ledger/bhs-ledger.jsonl"
            ),
            "bhs_ledger_sha256": SHA_C,
            "phase38_ledger_entry_ref": (
                "evidence://phase38-secret-manager/ledger/phase38-entry.json"
            ),
            "phase38_ledger_entry_sha256": SHA_D,
            "refs_bind_current_commit": True,
        },
        "pr_check_refs": {
            "pr_ref": "https://github.com/acme/edc-translation/pull/38",
            "pr_head_sha": HEAD_SHA,
            "required_checks_ref": (
                "evidence://phase38-secret-manager/checks/required.json"
            ),
            "required_checks_sha256": SHA_E,
            "hosted_checks_ref": (
                "evidence://phase38-secret-manager/checks/hosted.json"
            ),
            "hosted_checks_sha256": SHA_F,
            "focused_test_result_ref": (
                "evidence://phase38-secret-manager/checks/focused-pytest.txt"
            ),
            "focused_test_result_sha256": SHA_A,
        },
        "independent_review_artifacts": {
            "reviewer_id": "phase38-independent-secret-manager-reviewer",
            "evidence_author_id": "phase38-runtime-evidence-author",
            "reviewer_identity_ref": (
                "review://phase38-secret-manager/reviewer-identity.json"
            ),
            "reviewer_identity_sha256": SHA_B,
            "secret_manager_runtime_acceptance_review_ref": (
                "review://phase38-secret-manager/runtime-acceptance-review.json"
            ),
            "secret_manager_runtime_acceptance_review_sha256": SHA_C,
            "review_notes_ref": "review://phase38-secret-manager/review-notes.md",
            "review_notes_sha256": SHA_D,
            "reviewed_at": "2026-05-24T12:30:00Z",
            "review_status": "shape_only_reviewed",
            "independent_reviewer": True,
            "reviewer_not_author": True,
            "accepted_for_shape_only": True,
        },
        "acceptance_rules": {
            "requires_external_secrets_controller_status": True,
            "requires_externalsecret_runtime_status": True,
            "requires_secret_store_runtime_status": True,
            "requires_rotation_proof": True,
            "requires_rendered_no_plaintext_scan": True,
            "requires_command_transcripts_and_digests": True,
            "requires_current_commit_binding": True,
            "requires_aggregate_ledger_refs": True,
            "requires_pr_check_refs": True,
            "requires_independent_review_acceptance": True,
            "rejects_plaintext_secret_values": True,
            "rejects_placeholders": True,
            "rejects_stale_runtime_data": True,
        },
        "staleness_policy": {
            "max_artifact_age_hours": 48,
            "oldest_allowed_observed_at": "2026-05-22T13:00:00Z",
            "all_runtime_artifacts_within_window": True,
        },
        "claimability_guardrails": {
            "official_bhs_score": 0,
            "claimable_100": False,
            "phase38_claimable_100": False,
            "claimable_bhs_100": False,
            "production_or_live_bhs_claimed": False,
            "production_completion_claimed": False,
            "helper_verifies_artifact_existence": False,
            "references_verified_by_helper": False,
            "local_shape_only": True,
            "local_shape_validation_can_raise_official_bhs": False,
            "synthetic_packet_is_evidence": False,
            "requires_real_secret_manager_runtime_acceptance": True,
        },
        "remaining_blockers": [
            "shape-only validation does not verify referenced PHASE-38 artifacts",
            "real reviewed External Secrets runtime acceptance remains required",
        ],
    }


def _family(family: str, **extra: object) -> dict:
    item = {
        "family": family,
        "status": "shape_only_reviewed",
        "source_environment": "production_cluster",
        "proof_ref": f"evidence://phase38-secret-manager/{family}/proof.json",
        "proof_sha256": SHA_A,
        "review_ref": f"review://phase38-secret-manager/{family}/review.json",
        "review_sha256": SHA_B,
        "command_transcript_ref": (
            f"evidence://phase38-secret-manager/{family}/command.txt"
        ),
        "command_transcript_sha256": SHA_C,
        "observed_at": OBSERVED,
        "reviewed_commit_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
    }
    item.update(deepcopy(extra))
    return item
