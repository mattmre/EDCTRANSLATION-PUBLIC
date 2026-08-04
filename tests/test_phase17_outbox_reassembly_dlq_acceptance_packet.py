from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from edc_translation.outbox_reassembly_dlq_acceptance_packet import (
    CURRENT_LOCAL_BHS_SCORE_CONTEXT,
    EXPECTED_DLQ_TABLE,
    EXPECTED_DLQ_TOPIC,
    EXPECTED_OUTBOX_TABLE,
    EXPECTED_PUBLISHER_DAEMON,
    EXPECTED_RESULT_SINK,
    EXPECTED_RESULT_TOPIC,
    EXPECTED_SEGMENT_TOPIC,
    PACKET_ARTIFACT_TYPE,
    PACKET_EVIDENCE_STATUS,
    PACKET_SCHEMA_VERSION,
    REQUIRED_COMMAND_NAMES,
    REQUIRED_EVIDENCE_FAMILIES,
    REQUIRED_TOPICS,
    TEMPLATE_ARTIFACT_TYPE,
    TEMPLATE_SCHEMA_VERSION,
    load_phase17_outbox_reassembly_dlq_acceptance_packet_template,
    phase17_outbox_reassembly_dlq_acceptance_packet_blockers,
    phase17_outbox_reassembly_dlq_acceptance_packet_contract,
    phase17_outbox_reassembly_dlq_acceptance_packet_summary,
    phase17_outbox_reassembly_dlq_acceptance_packet_template,
    validate_phase17_outbox_reassembly_dlq_acceptance_packet,
)


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (
    ROOT
    / "docs"
    / "evidence-templates"
    / "outbox-reassembly-dlq-acceptance-packet.template.json"
)
HEAD_SHA = "f" * 40
BASE_SHA = "a" * 40
COMMIT_RANGE = f"{BASE_SHA}..{HEAD_SHA}"
IMPLEMENTER_ID = "codex-worker-phase17"


def test_contract_is_fail_closed_and_phase17_focused() -> None:
    contract = phase17_outbox_reassembly_dlq_acceptance_packet_contract()

    assert contract["phase"] == "PHASE-17"
    assert contract["template_artifact_type"] == TEMPLATE_ARTIFACT_TYPE
    assert contract["packet_artifact_type"] == PACKET_ARTIFACT_TYPE
    assert contract["template_schema_version"] == TEMPLATE_SCHEMA_VERSION
    assert contract["packet_schema_version"] == PACKET_SCHEMA_VERSION
    assert contract["current_local_bhs_score_context"] == (
        CURRENT_LOCAL_BHS_SCORE_CONTEXT
    )
    assert contract["required_topics"] == list(REQUIRED_TOPICS)
    assert contract["expected_outbox_table"] == EXPECTED_OUTBOX_TABLE
    assert contract["expected_dlq_table"] == EXPECTED_DLQ_TABLE
    assert contract["expected_result_sink"] == EXPECTED_RESULT_SINK
    assert contract["expected_publisher_daemon"] == EXPECTED_PUBLISHER_DAEMON
    assert contract["required_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert contract["required_command_names"] == sorted(REQUIRED_COMMAND_NAMES)
    assert contract["requires_outbox_publisher_daemon_refs"] is True
    assert contract["requires_postgres_outbox_claim_publish_failure_refs"] is True
    assert contract["requires_persisted_reassembly_refs"] is True
    assert contract["requires_idempotency_key_refs"] is True
    assert contract["requires_retry_to_dlq_refs"] is True
    assert contract["requires_result_sink_refs"] is True
    assert contract["requires_topic_refs_when_applicable"] is True
    assert contract["requires_independent_reviewer_approval"] is True
    assert contract["rejects_template_as_evidence"] is True
    assert contract["rejects_secret_like_values"] is True
    assert contract["official_bhs_score"] == 0
    assert contract["claimable_100"] is False
    assert contract["claimable_bhs_100"] is False
    assert contract["remaining_blockers_for_bhs_100"] == (
        phase17_outbox_reassembly_dlq_acceptance_packet_blockers()
    )


def test_template_file_and_helper_validate_as_non_evidence() -> None:
    file_result = load_phase17_outbox_reassembly_dlq_acceptance_packet_template(
        TEMPLATE
    )
    helper_template = phase17_outbox_reassembly_dlq_acceptance_packet_template()
    packet_mode_result = validate_phase17_outbox_reassembly_dlq_acceptance_packet(
        helper_template,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert file_result["template_shape_valid"] is True
    assert file_result["packet_shape_valid"] is False
    assert file_result["missing"] == []
    assert file_result["rejected"] == []
    assert file_result["official_bhs_score"] == 0
    assert file_result["claimable_100"] is False
    assert packet_mode_result["packet_shape_valid"] is False
    assert "artifact_type must be the PHASE-17 packet type" in (
        packet_mode_result["rejected"]
    )
    assert "template_only must be false for supplied packets" in (
        packet_mode_result["rejected"]
    )
    assert packet_mode_result["official_bhs_score"] == 0


def test_valid_packet_shape_keeps_official_bhs_nonclaiming() -> None:
    packet = _valid_packet()

    result = _validate(packet)
    summary = phase17_outbox_reassembly_dlq_acceptance_packet_summary(
        packet,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )

    assert result["template_shape_valid"] is False
    assert result["packet_shape_valid"] is True
    assert result["supplied_runtime_refs_complete"] is True
    assert result["validated_evidence_families"] == list(REQUIRED_EVIDENCE_FAMILIES)
    assert result["reviewed_commit_sha"] == HEAD_SHA
    assert result["reviewed_commit_range"] == COMMIT_RANGE
    assert result["outbox_publisher_daemon_ref"] == (
        "evidence://phase17/outbox-publisher-daemon.json"
    )
    assert result["postgres_outbox_claim_ref"] == (
        "evidence://phase17/postgres-outbox-claim.txt"
    )
    assert result["persisted_reassembly_ref"] == (
        "evidence://phase17/persisted-result.json"
    )
    assert result["idempotency_key_ref"] == (
        "evidence://phase17/idempotency-scheme.json"
    )
    assert result["retry_to_dlq_ref"] == "evidence://phase17/retry-to-dlq.txt"
    assert result["result_sink_ref"] == "evidence://phase17/result-sink.json"
    assert result["topic_ref"] == "evidence://phase17/topics.json"
    assert sorted(result["command_transcript_names"]) == sorted(REQUIRED_COMMAND_NAMES)
    assert result["missing"] == []
    assert result["rejected"] == []
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False
    assert result["claimable_bhs_100"] is False
    assert result["local_shape_validation_can_raise_official_bhs"] is False
    assert summary["status"] == (
        "outbox_reassembly_dlq_refs_supplied_for_external_review"
    )
    assert summary["official_bhs_score"] == 0
    assert summary["claimable_100"] is False


def test_rejects_missing_refs_and_missing_digests() -> None:
    packet = _valid_packet()
    del packet["outbox_publisher_daemon_refs"]
    del packet["postgres_outbox_refs"]["claim_transcript_sha256"]
    del packet["aggregate_ledger_refs"]["bhs_ledger_ref"]
    del packet["command_transcripts_digests"]["items"][0]["transcript_ref"]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "outbox_publisher_daemon_refs" in result["missing"]
    assert "postgres_outbox_refs.claim_transcript_sha256" in result["missing"]
    assert "aggregate_ledger_refs.bhs_ledger_ref" in result["missing"]
    assert "command_transcripts_digests.items[0].transcript_ref" in result["missing"]
    assert "evidence_family.outbox_publisher_daemon" in result["missing"]
    assert result["official_bhs_score"] == 0
    assert result["claimable_100"] is False


def test_rejects_stale_head_and_range_binding() -> None:
    packet = _valid_packet()
    stale_sha = "e" * 40
    stale_range = f"{BASE_SHA}..{stale_sha}"
    packet["review_subject"]["current_head_sha"] = stale_sha
    packet["review_subject"]["reviewed_commit_range"] = stale_range
    packet["current_commit_range_refs"]["current_head_sha"] = stale_sha
    packet["current_commit_range_refs"]["current_commit_range"] = stale_range

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert "review_subject.reviewed_commit_range does not match current range" in (
        result["rejected"]
    )
    assert "current_commit_range_refs.current_head_sha does not match current HEAD" in (
        result["rejected"]
    )
    assert any(
        "current_commit_range_refs.reviewed_commit_range does not match current range"
        in item
        for item in result["rejected"]
    )


def test_rejects_local_mock_dev_or_template_refs() -> None:
    packet = _valid_packet()
    packet["review_subject"]["environment"] = "local"
    packet["outbox_publisher_daemon_refs"]["daemon_deployment_ref"] = (
        "local://outbox-publisher"
    )
    packet["postgres_outbox_refs"]["claim_sql_ref"] = (
        "docs/evidence-templates/outbox-reassembly-dlq-acceptance-packet.template.json"
    )
    packet["retry_to_dlq_refs"]["dlq_record_ref"] = "mock://translation-dlq"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "review_subject.environment must not be local, dev, mock, or test" in (
        result["rejected"]
    )
    assert any(
        "outbox_publisher_daemon_refs.daemon_deployment_ref" in item
        for item in result["rejected"]
    )
    assert any(
        "postgres_outbox_refs.claim_sql_ref must not reference a template"
        in item
        for item in result["rejected"]
    )
    assert any(
        "retry_to_dlq_refs.dlq_record_ref" in item for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0


def test_rejects_invalid_segment_result_idempotency_and_dlq_counts() -> None:
    packet = _valid_packet()
    packet["persisted_reassembly_refs"]["expected_segments"] = 3
    packet["persisted_reassembly_refs"]["received_results"] = 2
    packet["persisted_reassembly_refs"]["persisted_segments"] = 2
    packet["persisted_reassembly_refs"]["duplicate_result_count"] = 1
    packet["idempotency_key_refs"]["unique_idempotency_key_count"] = 1
    packet["idempotency_key_refs"]["duplicate_attempt_count"] = 0
    packet["idempotency_key_refs"]["duplicate_publish_count"] = 1
    packet["retry_to_dlq_refs"]["source_topic"] = EXPECTED_RESULT_TOPIC
    packet["retry_to_dlq_refs"]["dlq_topic"] = EXPECTED_SEGMENT_TOPIC
    packet["retry_to_dlq_refs"]["attempts_observed"] = 1
    packet["retry_to_dlq_refs"]["max_retries"] = 3
    packet["retry_to_dlq_refs"]["dlq_record_count"] = 0
    packet["retry_to_dlq_refs"]["terminal_failure_recorded"] = False
    packet["result_sink_refs"]["published_results"] = 1
    packet["result_sink_refs"]["sinked_results"] = 1
    packet["result_sink_refs"]["reassembled_result_count"] = 0
    packet["topic_refs"]["observed_topics"] = [EXPECTED_SEGMENT_TOPIC]

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert (
        "persisted_reassembly_refs.received_results must match expected_segments"
        in result["rejected"]
    )
    assert (
        "persisted_reassembly_refs.persisted_segments must match expected_segments"
        in result["rejected"]
    )
    assert "persisted_reassembly_refs.duplicate_result_count must be 0" in (
        result["rejected"]
    )
    assert any("unique_idempotency_key_count must match" in item for item in result["rejected"])
    assert "idempotency_key_refs.duplicate_attempt_count must be positive" in (
        result["rejected"]
    )
    assert "idempotency_key_refs.duplicate_publish_count must be 0" in (
        result["rejected"]
    )
    assert f"retry_to_dlq_refs.source_topic must be {EXPECTED_SEGMENT_TOPIC}" in (
        result["rejected"]
    )
    assert f"retry_to_dlq_refs.dlq_topic must be {EXPECTED_DLQ_TOPIC}" in (
        result["rejected"]
    )
    assert "retry_to_dlq_refs.attempts_observed must meet max_retries" in (
        result["rejected"]
    )
    assert "retry_to_dlq_refs.dlq_record_count must be positive" in (
        result["rejected"]
    )
    assert "retry_to_dlq_refs.terminal_failure_recorded must be true" in (
        result["rejected"]
    )
    assert "result_sink_refs.published_results must match expected_results" in (
        result["rejected"]
    )
    assert "result_sink_refs.sinked_results must match expected_results" in (
        result["rejected"]
    )
    assert "result_sink_refs.reassembled_result_count must be positive" in (
        result["rejected"]
    )
    assert f"topic_refs.observed_topics.{EXPECTED_RESULT_TOPIC}" in result["missing"]
    assert f"topic_refs.observed_topics.{EXPECTED_DLQ_TOPIC}" in result["missing"]


def test_rejects_official_bhs_claims_and_self_review() -> None:
    packet = _valid_packet()
    packet["claimability_guardrails"]["official_bhs_score"] = 100
    packet["claimability_guardrails"]["claimable_100"] = True
    packet["claimability_guardrails"]["phase17_bhs_100_claimed"] = True
    packet["claimability_guardrails"][
        "local_shape_validation_can_raise_official_bhs"
    ] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_official_bhs"] = True
    packet["aggregate_ledger_refs"]["aggregate_claims_claimable_100"] = True
    packet["independent_review_refs"]["reviewer_id"] = IMPLEMENTER_ID
    packet["independent_review_refs"]["candidate_implementer_id"] = IMPLEMENTER_ID
    packet["independent_review_refs"]["no_self_review"] = False
    packet["outbox_publisher_daemon_refs"]["status"] = "passed"

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "claimability_guardrails.official_bhs_score must be 0" in (
        result["rejected"]
    )
    assert "claimability_guardrails.claimable_100 must be false" in (
        result["rejected"]
    )
    assert "claimability_guardrails.phase17_bhs_100_claimed must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_claims_official_bhs must be false" in (
        result["rejected"]
    )
    assert "aggregate_ledger_refs.aggregate_claims_claimable_100 must be false" in (
        result["rejected"]
    )
    assert "independent_review_refs.reviewer_id must not match implementer_id" in (
        result["rejected"]
    )
    assert "independent_review_refs.no_self_review must be true" in (
        result["rejected"]
    )
    assert any(
        "outbox_publisher_daemon_refs.status must not claim" in item
        for item in result["rejected"]
    )
    assert result["official_bhs_score"] == 0
    assert result["claimable_bhs_100"] is False


def test_rejects_secret_looking_keys_and_values() -> None:
    packet = _valid_packet()
    packet["outbox_publisher_daemon_refs"]["operator_token"] = "redacted"
    packet["postgres_outbox_refs"]["claim_transcript_ref"] = (
        "evidence://phase17/postgres-outbox?password=cleartext"
    )

    result = _validate(packet)

    assert result["packet_shape_valid"] is False
    assert "outbox_publisher_daemon_refs.operator_token must not contain secret-like keys" in (
        result["rejected"]
    )
    assert any("must not contain secret-like values" in item for item in result["rejected"])
    assert result["official_bhs_score"] == 0


def _validate(payload: dict) -> dict:
    return validate_phase17_outbox_reassembly_dlq_acceptance_packet(
        payload,
        current_commit_sha=HEAD_SHA,
        current_commit_range=COMMIT_RANGE,
        implementer_id=IMPLEMENTER_ID,
    )


def _template_payload() -> dict:
    return json.loads(TEMPLATE.read_text(encoding="utf-8"))


def _valid_packet() -> dict:
    payload = deepcopy(_template_payload())
    payload["artifact_type"] = PACKET_ARTIFACT_TYPE
    payload["schema_version"] = PACKET_SCHEMA_VERSION
    payload["template_only"] = False
    payload["evidence_status"] = PACKET_EVIDENCE_STATUS
    payload["template_notice"] = (
        "Supplied local shape-only packet; not official score evidence."
    )
    payload["review_subject"] = {
        "repository": "D:/GITHUB/EDC_TRANSLATION",
        "branch": "codex/bhs-lowest-45-49-36-41-17",
        "environment": "approved-staging",
        "current_head_sha": HEAD_SHA,
        "reviewed_commit_range": COMMIT_RANGE,
        "generated_at": "2026-05-24T12:00:00Z",
        "acceptance_scope": "outbox_reassembly_dlq_shape_only",
    }
    payload["outbox_publisher_daemon_refs"] = {
        "status": "daemon_refs_supplied",
        "daemon_name": EXPECTED_PUBLISHER_DAEMON,
        "daemon_deployment_ref": "evidence://phase17/outbox-publisher-daemon.json",
        "daemon_deployment_sha256": _digest("1"),
        "daemon_health_ref": "evidence://phase17/outbox-publisher-health.json",
        "daemon_health_sha256": _digest("2"),
        "claim_loop_transcript_ref": "evidence://phase17/outbox-claim-loop.txt",
        "claim_loop_transcript_sha256": _digest("3"),
        "graceful_shutdown_ref": "evidence://phase17/outbox-shutdown.json",
        "graceful_shutdown_sha256": _digest("4"),
        "outbox_table": EXPECTED_OUTBOX_TABLE,
        "captured_at": "2026-05-24T12:01:00Z",
    }
    payload["postgres_outbox_refs"] = {
        "status": "postgres_refs_supplied",
        "outbox_table": EXPECTED_OUTBOX_TABLE,
        "claim_sql_ref": "evidence://phase17/postgres-claim.sql",
        "claim_sql_sha256": _digest("5"),
        "publish_sql_ref": "evidence://phase17/postgres-publish.sql",
        "publish_sql_sha256": _digest("6"),
        "failure_sql_ref": "evidence://phase17/postgres-failure.sql",
        "failure_sql_sha256": _digest("7"),
        "claim_transcript_ref": "evidence://phase17/postgres-outbox-claim.txt",
        "claim_transcript_sha256": _digest("8"),
        "publish_transcript_ref": "evidence://phase17/postgres-outbox-publish.txt",
        "publish_transcript_sha256": _digest("9"),
        "failure_transcript_ref": "evidence://phase17/postgres-outbox-failure.txt",
        "failure_transcript_sha256": _digest("a"),
        "claimed_rows": 4,
        "published_rows": 3,
        "failed_rows": 1,
        "retryable_failed_rows": 0,
        "captured_at": "2026-05-24T12:02:00Z",
    }
    payload["persisted_reassembly_refs"] = {
        "status": "reassembly_refs_supplied",
        "reassembly_store_ref": "evidence://phase17/reassembly-store.json",
        "reassembly_store_sha256": _digest("b"),
        "reassembly_write_transcript_ref": "evidence://phase17/reassembly-write.txt",
        "reassembly_write_transcript_sha256": _digest("c"),
        "expected_segments": 3,
        "received_results": 3,
        "persisted_segments": 3,
        "persisted_result_ref": "evidence://phase17/persisted-result.json",
        "persisted_result_sha256": _digest("d"),
        "duplicate_result_count": 0,
        "missing_segment_count": 0,
        "failed_segment_count": 0,
        "captured_at": "2026-05-24T12:03:00Z",
    }
    payload["idempotency_key_refs"] = {
        "status": "idempotency_refs_supplied",
        "idempotency_key_scheme_ref": "evidence://phase17/idempotency-scheme.json",
        "idempotency_key_scheme_sha256": _digest("e"),
        "dedupe_transcript_ref": "evidence://phase17/idempotency-dedupe.txt",
        "dedupe_transcript_sha256": _digest("f"),
        "idempotency_collision_ref": "evidence://phase17/idempotency-collision.json",
        "idempotency_collision_sha256": _digest("1"),
        "idempotency_key_count": 3,
        "unique_idempotency_key_count": 3,
        "duplicate_attempt_count": 1,
        "duplicate_publish_count": 0,
        "captured_at": "2026-05-24T12:04:00Z",
    }
    payload["retry_to_dlq_refs"] = {
        "status": "dlq_refs_supplied",
        "dlq_table_ref": "evidence://phase17/dlq-table.json",
        "dlq_table_sha256": _digest("2"),
        "retry_policy_ref": "evidence://phase17/retry-policy.json",
        "retry_policy_sha256": _digest("3"),
        "retry_transcript_ref": "evidence://phase17/retry-to-dlq.txt",
        "retry_transcript_sha256": _digest("4"),
        "dlq_record_ref": "evidence://phase17/dlq-record.json",
        "dlq_record_sha256": _digest("5"),
        "source_topic": EXPECTED_SEGMENT_TOPIC,
        "dlq_topic": EXPECTED_DLQ_TOPIC,
        "attempts_observed": 3,
        "max_retries": 3,
        "dlq_record_count": 1,
        "terminal_failure_recorded": True,
        "captured_at": "2026-05-24T12:05:00Z",
    }
    payload["result_sink_refs"] = {
        "status": "result_sink_refs_supplied",
        "result_sink_name": EXPECTED_RESULT_SINK,
        "result_sink_ref": "evidence://phase17/result-sink.json",
        "result_sink_sha256": _digest("6"),
        "result_publish_transcript_ref": "evidence://phase17/result-publish.txt",
        "result_publish_transcript_sha256": _digest("7"),
        "result_sink_query_ref": "evidence://phase17/result-sink-query.json",
        "result_sink_query_sha256": _digest("8"),
        "expected_results": 3,
        "published_results": 3,
        "sinked_results": 3,
        "reassembled_result_count": 1,
        "captured_at": "2026-05-24T12:06:00Z",
    }
    payload["topic_refs"] = {
        "status": "topic_refs_supplied",
        "topics_applicable": True,
        "topic_contract_ref": "evidence://phase17/topics.json",
        "topic_contract_sha256": _digest("9"),
        "topic_describe_ref": "evidence://phase17/topic-describe.json",
        "topic_describe_sha256": _digest("a"),
        "required_topics": list(REQUIRED_TOPICS),
        "observed_topics": list(REQUIRED_TOPICS),
        "captured_at": "2026-05-24T12:07:00Z",
    }
    payload["current_commit_range_refs"] = {
        "status": "real_ref_supplied",
        "current_head_sha": HEAD_SHA,
        "current_commit_range": COMMIT_RANGE,
        "repository_remote_ref": "https://github.com/acme/edc-translation",
        "git_status_ref": "evidence://phase17/git-status.txt",
        "git_status_sha256": _digest("b"),
        "evidence_bundle_ref": "evidence://phase17/outbox-evidence-bundle.json",
        "evidence_bundle_sha256": _digest("c"),
        "range_review_ref": "evidence://phase17/range-review.json",
        "range_review_sha256": _digest("d"),
        "refs_bind_current_commit": True,
        "captured_at": "2026-05-24T12:08:00Z",
    }
    payload["aggregate_ledger_refs"] = {
        "status": "aggregate_refs_supplied",
        "aggregate_breakdown_ref": "evidence://phase17/aggregate-breakdown.json",
        "aggregate_breakdown_sha256": _digest("e"),
        "bhs_ledger_ref": "evidence://phase17/bhs-ledger.jsonl",
        "bhs_ledger_sha256": _digest("f"),
        "ledger_integrity_ref": "evidence://phase17/ledger-integrity.json",
        "ledger_integrity_sha256": _digest("1"),
        "phase_scorecard_ref": "evidence://phase17/phase-scorecard.md",
        "strict_bhs_run_ref": "evidence://phase17/strict-bhs-run.json",
        "aggregate_claims_official_bhs": False,
        "aggregate_claims_claimable_100": False,
        "refs_bind_current_commit": True,
        "captured_at": "2026-05-24T12:09:00Z",
    }
    payload["pr_check_refs"] = {
        "status": "pr_refs_supplied",
        "pr_ref": "https://github.com/acme/edc-translation/pull/17",
        "hosted_ci_check_ref": "evidence://phase17/hosted-ci.json",
        "hosted_ci_check_sha256": _digest("2"),
        "pr_body_validation_ref": "evidence://phase17/pr-body-validation.txt",
        "pr_body_validation_sha256": _digest("3"),
        "strict_bhk_gate_check_ref": "evidence://phase17/strict-bhk.txt",
        "strict_bhk_gate_check_sha256": _digest("4"),
        "review_ref": "evidence://phase17/pr-review.json",
        "review_sha256": _digest("5"),
        "checks_bind_current_commit": True,
        "captured_at": "2026-05-24T12:10:00Z",
    }
    payload["command_transcripts_digests"] = {
        "status": "transcript_digest_refs_supplied",
        "items": [
            _command_item(name, index)
            for index, name in enumerate(sorted(REQUIRED_COMMAND_NAMES), start=1)
        ],
    }
    payload["independent_review_refs"] = {
        "status": "reviewer_refs_supplied",
        "reviewer_id": "phase17-independent-reviewer",
        "candidate_implementer_id": IMPLEMENTER_ID,
        "reviewer_identity_ref": "evidence://phase17/reviewer-identity.json",
        "reviewer_identity_sha256": _digest("6"),
        "reviewer_independence_ref": "evidence://phase17/reviewer-independence.json",
        "reviewer_independence_sha256": _digest("7"),
        "reviewer_separation_ref": "evidence://phase17/reviewer-separation.json",
        "reviewer_separation_sha256": _digest("8"),
        "approval_artifact_ref": "evidence://phase17/reviewer-approval.json",
        "approval_artifact_sha256": _digest("9"),
        "approval_transcript_ref": "evidence://phase17/reviewer-approval.txt",
        "approval_transcript_sha256": _digest("a"),
        "disproof_attempt_ref": "evidence://phase17/disproof.json",
        "disproof_attempt_sha256": _digest("b"),
        "approval_status": "reviewed_local_shape_only",
        "reviewed_at": "2026-05-24T12:11:00Z",
        "independent": True,
        "no_self_review": True,
    }
    payload["claimability_guardrails"] = {
        "official_bhs_score": 0,
        "claimable_100": False,
        "claimable_bhs_100": False,
        "production_or_live_evidence_claimed": False,
        "phase17_bhs_100_claimed": False,
        "helper_authenticates_reviewed_runtime_evidence": False,
        "helper_verifies_artifact_existence": False,
        "template_is_evidence": False,
        "local_shape_validation_can_raise_official_bhs": False,
        "real_reviewed_runtime_evidence_complete": False,
        "official_score_authority_attached": False,
    }
    payload["remaining_blockers"] = (
        phase17_outbox_reassembly_dlq_acceptance_packet_blockers()
    )
    return payload


def _command_item(name: str, index: int) -> dict:
    digit = f"{index % 16:x}"
    return {
        "name": name,
        "command_ref": f"evidence://phase17/commands/{name}.json",
        "command_sha256": _digest(digit),
        "transcript_ref": f"evidence://phase17/transcripts/{name}.txt",
        "transcript_sha256": _digest(digit),
        "digest_algorithm": "sha256",
        "expected_exit_code": 0,
        "actual_exit_code": 0,
        "redacted": True,
        "captured_at": "2026-05-24T12:12:00Z",
    }


def _digest(char: str) -> str:
    return char * 64
