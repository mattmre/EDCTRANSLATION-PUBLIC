from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from edc_translation.governance import (
    GlossaryRepository,
    InstructionSetRepository,
    TenantPolicyRepository,
    resolve_governance_snapshot,
)
from edc_translation.outbox_contracts import (
    OutboxPublishError,
    OutboxPublisher,
    PersistentResultReassembler,
    build_outbox_event,
    build_result_message,
    build_segment_requested_outbox_event,
    message_idempotency_key,
)


ROOT = Path(__file__).resolve().parents[1]


def _governance_snapshot(tenant_id: str = "tenant-a") -> dict[str, Any]:
    return resolve_governance_snapshot(
        tenant_id=tenant_id,
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    ).to_dict()


class _OutboxStore:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.published: list[int] = []
        self.failed: list[tuple[int, bool]] = []

    def claim(
        self,
        *,
        owner_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        claimed: list[dict[str, Any]] = []
        for event in self.events[:limit]:
            event["publish_attempts"] = int(event.get("publish_attempts", 0)) + 1
            event["claimed_by"] = owner_id
            event["claim_token"] = f"token-{event['publish_attempts']}"
            claimed.append(dict(event))
        return claimed

    def _assert_fence(
        self,
        outbox_id: int,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
    ) -> None:
        event = next(value for value in self.events if value["outbox_id"] == outbox_id)
        if (
            event.get("claimed_by") != owner_id
            or event.get("claim_token") != claim_token
            or event.get("publish_attempts") != publish_attempts
        ):
            raise PermissionError("stale outbox claim fence")

    def mark_published(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
    ) -> None:
        self._assert_fence(outbox_id, owner_id, claim_token, publish_attempts)
        self.published.append(outbox_id)

    def mark_failed(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
        error: dict[str, Any],
        retry: bool = True,
    ) -> None:
        self._assert_fence(outbox_id, owner_id, claim_token, publish_attempts)
        assert error["code"] == "outbox_publish_failed"
        self.failed.append((outbox_id, retry))


class _Publisher:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.messages: list[tuple[str, str, dict[str, Any]]] = []

    def publish_message(
        self,
        *,
        topic: str,
        key: str,
        message: dict[str, Any],
    ) -> None:
        if self.fail:
            raise RuntimeError("broker unavailable")
        self.messages.append((topic, key, message))


class _ReassemblyStore:
    def __init__(self) -> None:
        self.results: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
        self.reassemblies: dict[str, tuple[str, dict[str, Any]]] = {}

    def put_segment_result(
        self,
        *,
        job_id: str,
        segment_id: str,
        idempotency_key: str,
        message: dict[str, Any],
    ) -> None:
        key = (job_id, segment_id)
        existing = self.results.get(key)
        if existing and existing[0] != idempotency_key:
            raise ValueError(
                f"conflicting duplicate result for segment_id: {segment_id}"
            )
        self.results[key] = (idempotency_key, message)

    def list_segment_results(self, *, job_id: str) -> list[dict[str, Any]]:
        return [
            message
            for (stored_job_id, _), (_, message) in self.results.items()
            if stored_job_id == job_id
        ]

    def put_reassembly(
        self,
        *,
        job_id: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> None:
        existing = self.reassemblies.get(job_id)
        if existing and existing[0] != idempotency_key:
            raise ValueError(f"conflicting reassembly for job_id: {job_id}")
        self.reassemblies[job_id] = (idempotency_key, payload)


def _outbox_event(*, attempts: int = 1) -> dict[str, Any]:
    governance = _governance_snapshot("tenant-a")
    event = build_segment_requested_outbox_event(
        job_id="trjob_outbox",
        work_id="trwork_outbox",
        segment_id="segment-000001",
        document_id="doc-1",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        text="hello",
        span_ids=["p1-s1"],
        glossary_ids=[],
        instruction_set_id=str(governance["instruction_set"]["instruction_set_id"]),
        governance_snapshot=governance,
    )
    return {"outbox_id": 7, "publish_attempts": attempts - 1, **event}


def _result(
    segment_id: str,
    text: str = "bonjour",
    *,
    expected: list[str] | None = None,
) -> dict[str, Any]:
    bundle = json.loads(
        (
            ROOT / "tests/fixtures/edc_contracts/translation-bundle-v1.valid.json"
        ).read_text(encoding="utf-8")
    )
    bundle["document_id"] = "doc-1"
    bundle["translated_spans"][0]["span_id"] = segment_id
    bundle["translated_spans"][0]["translated_text"] = text
    return build_result_message(
        job_id="trjob_outbox",
        work_id="trwork_outbox",
        segment_id=segment_id,
        document_id="doc-1",
        status="succeeded",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        translation_bundle=bundle,
        metadata={
            "expected_segment_ids": expected or ["segment-000001", "segment-000002"]
        },
    )


def test_outbox_marks_published_only_after_confirmed_delivery():
    store = _OutboxStore([_outbox_event()])
    publisher = _Publisher()

    summary = OutboxPublisher(store, publisher, owner_id="publisher-a").publish_once()

    assert summary.claimed == summary.published == 1
    assert store.published == [7]
    assert store.failed == []
    assert publisher.messages[0][:2] == ("translation-segments", "segment-000001")


def test_outbox_routes_whole_document_jobs_to_jobs_topic() -> None:
    event = build_outbox_event(
        job_id="trjob_document",
        tenant_id="tenant-a",
        event_type="translation.job.submitted",
        key="trjob_document:document",
        payload={"document_bundle": {}, "tenant_id": "tenant-a"},
    )
    store = _OutboxStore([{"outbox_id": 8, "publish_attempts": 0, **event}])
    publisher = _Publisher()

    OutboxPublisher(store, publisher, owner_id="publisher-a").publish_once()

    assert publisher.messages[0][:2] == (
        "translation-jobs",
        "trjob_document:document",
    )


@pytest.mark.parametrize("attempts,retry", [(1, True), (3, False)])
def test_outbox_records_retry_or_terminal_failure_and_raises(attempts, retry):
    store = _OutboxStore([_outbox_event(attempts=attempts)])

    with pytest.raises(OutboxPublishError, match="was not published"):
        OutboxPublisher(
            store,
            _Publisher(fail=True),
            max_attempts=3,
            owner_id="publisher-a",
        ).publish_once()

    assert store.published == []
    assert store.failed == [(7, retry)]


def test_outbox_terminal_failure_publishes_dlq_when_broker_accepts_dlq() -> None:
    """Terminal outbox failures emit a best-effort dead-letter message."""

    store = _OutboxStore([_outbox_event(attempts=3)])

    class _FailThenDlq(_Publisher):
        def publish_message(
            self,
            *,
            topic: str,
            key: str,
            message: dict[str, Any],
        ) -> None:
            if topic != "translation-dlq":
                raise RuntimeError("primary topic unavailable")
            self.messages.append((topic, key, message))

    publisher = _FailThenDlq()
    with pytest.raises(OutboxPublishError, match="was not published"):
        OutboxPublisher(
            store,
            publisher,
            max_attempts=3,
            owner_id="publisher-a",
        ).publish_once()

    assert store.failed == [(7, False)]
    assert len(publisher.messages) == 1
    topic, key, message = publisher.messages[0]
    assert topic == "translation-dlq"
    assert message["event_type"] == "translation.dead_letter.recorded"
    assert message["payload"]["error"]["code"] == "outbox_publish_failed"


def test_reclaimed_outbox_row_rejects_stale_owner_completion():
    store = _OutboxStore([_outbox_event()])
    stale = store.claim(owner_id="publisher-a")[0]
    current = store.claim(owner_id="publisher-b")[0]

    with pytest.raises(PermissionError, match="stale outbox claim fence"):
        store.mark_published(
            7,
            owner_id=stale["claimed_by"],
            claim_token=stale["claim_token"],
            publish_attempts=stale["publish_attempts"],
        )

    store.mark_published(
        7,
        owner_id=current["claimed_by"],
        claim_token=current["claim_token"],
        publish_attempts=current["publish_attempts"],
    )
    assert store.published == [7]


def test_publisher_cannot_complete_row_reclaimed_during_delivery():
    store = _OutboxStore([_outbox_event()])

    class _ReclaimingPublisher(_Publisher):
        current_claim: dict[str, Any] | None = None

        def publish_message(
            self,
            *,
            topic: str,
            key: str,
            message: dict[str, Any],
        ) -> None:
            super().publish_message(topic=topic, key=key, message=message)
            self.current_claim = store.claim(owner_id="publisher-b")[0]

    publisher = _ReclaimingPublisher()
    with pytest.raises(OutboxPublishError, match="lost its claim fence"):
        OutboxPublisher(
            store,
            publisher,
            owner_id="publisher-a",
        ).publish_once()

    assert publisher.current_claim is not None
    current = publisher.current_claim
    store.mark_published(
        7,
        owner_id=current["claimed_by"],
        claim_token=current["claim_token"],
        publish_attempts=current["publish_attempts"],
    )
    assert store.published == [7]


def test_reassembly_persists_idempotently_only_after_all_segments_succeed():
    store = _ReassemblyStore()
    reassembler = PersistentResultReassembler(store)
    expected = ["segment-000001", "segment-000002"]

    first = reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000001", expected=expected),
    )
    duplicate = reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000001", expected=expected),
    )
    complete = reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000002"),
    )

    assert first["ready"] is duplicate["ready"] is False
    assert complete["ready"] is True
    assert [
        span["span_id"] for span in complete["translation_bundle"]["translated_spans"]
    ] == expected
    assert len(store.results) == 2
    assert list(store.reassemblies) == ["trjob_outbox"]


def test_reassembly_is_deterministic_when_results_arrive_out_of_order():
    store = _ReassemblyStore()
    reassembler = PersistentResultReassembler(store)
    expected = ["segment-000001", "segment-000002"]

    reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000002", text="deux"),
    )
    complete = reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000001", text="un"),
    )

    spans = complete["translation_bundle"]["translated_spans"]
    assert [(span["span_id"], span["translated_text"]) for span in spans] == [
        ("segment-000001", "un"),
        ("segment-000002", "deux"),
    ]


def test_reassembly_rejects_conflicting_duplicate_and_unexpected_segment():
    store = _ReassemblyStore()
    reassembler = PersistentResultReassembler(store)
    expected = ["segment-000001"]
    reassembler.record(
        job_id="trjob_outbox",
        tenant_id="tenant-a",
        expected_segment_ids=expected,
        result_message=_result("segment-000001", expected=expected),
    )

    with pytest.raises(ValueError, match="conflicting duplicate"):
        reassembler.record(
            job_id="trjob_outbox",
            tenant_id="tenant-a",
            expected_segment_ids=expected,
            result_message=_result(
                "segment-000001", text="different", expected=expected
            ),
        )
    with pytest.raises(ValueError, match="unexpected segment_id"):
        reassembler.record(
            job_id="trjob_outbox",
            tenant_id="tenant-a",
            expected_segment_ids=expected,
            result_message=_result("segment-999999", expected=expected),
        )


def test_reassembly_rejects_cross_tenant_result_before_persistence():
    store = _ReassemblyStore()
    message = _result("segment-000001", expected=["segment-000001"])
    message["tenant_id"] = "other-tenant"
    message["idempotency_key"] = message_idempotency_key(message)

    with pytest.raises(ValueError, match="tenant_id does not match"):
        PersistentResultReassembler(store).record(
            job_id="trjob_outbox",
            tenant_id="tenant-a",
            expected_segment_ids=["segment-000001"],
            result_message=message,
        )

    assert store.results == {}
