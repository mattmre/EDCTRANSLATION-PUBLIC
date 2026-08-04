"""Durable evidence and custody append/idempotency fail-closed tests."""

from __future__ import annotations


import pytest

from edc_translation.custody import (
    AppendOnlyCustodyLedger,
    CustodyConflictError,
    record_job_custody,
)
from edc_translation.jobs import TranslationJob
from edc_translation.postgres_backend import (
    SAVE_EVIDENCE_BUNDLE_SQL,
    PostgresEvidenceStore,
)
from edc_translation.stores import EvidenceConflictError, InMemoryEvidenceStore
from tests.test_postgres_backend import FakeConnection


def test_evidence_save_is_idempotent_for_identical_payload() -> None:
    store = InMemoryEvidenceStore()
    bundle = {"schema_version": "translation-evidence-bundle-v1", "job_id": "j1"}
    first = store.save("j1", bundle)
    second = store.save("j1", bundle)
    assert first["content_sha256"] == second["content_sha256"]
    assert store.get("j1")["job_id"] == "j1"


def test_evidence_save_rejects_conflicting_overwrite() -> None:
    store = InMemoryEvidenceStore()
    store.save("j1", {"job_id": "j1", "status": "succeeded"})
    with pytest.raises(EvidenceConflictError):
        store.save("j1", {"job_id": "j1", "status": "failed"})


def test_postgres_evidence_conflict_uses_conditional_update() -> None:
    """Postgres adapter raises when ON CONFLICT returns no row (digest mismatch)."""

    connection = FakeConnection(rows=[])  # no RETURNING row => conflict
    store = PostgresEvidenceStore(connection)
    with pytest.raises(EvidenceConflictError):
        store.save("trjob_conflict", {"job_id": "trjob_conflict", "status": "a"})
    assert connection.executed[0][0] == SAVE_EVIDENCE_BUNDLE_SQL
    assert "WHERE evidence_bundles.evidence_bundle = EXCLUDED.evidence_bundle" in (
        SAVE_EVIDENCE_BUNDLE_SQL
    )
    # FakeConnection does not commit on exception paths.
    assert connection.executed


def test_custody_ledger_is_append_only_and_idempotent() -> None:
    ledger = AppendOnlyCustodyLedger()
    first = ledger.append(
        job_id="trjob_1",
        tenant_id="tenant-a",
        actor="tester",
        payload={"status": "succeeded"},
        custody_chain_head="head-1",
        source_bundle_sha256="a" * 64,
        translation_bundle_sha256="b" * 64,
        result_ref="canonical_result:trjob_1",
        governance_snapshot_sha256="c" * 64,
    )
    same = ledger.append(
        job_id="trjob_1",
        tenant_id="tenant-a",
        actor="tester",
        payload={"status": "succeeded"},
        custody_chain_head="head-1",
        source_bundle_sha256="a" * 64,
        translation_bundle_sha256="b" * 64,
        result_ref="canonical_result:trjob_1",
        governance_snapshot_sha256="c" * 64,
    )
    assert same.record_version == first.record_version
    with pytest.raises(CustodyConflictError):
        ledger.append(
            job_id="trjob_1",
            tenant_id="tenant-a",
            actor="tester",
            payload={"status": "tampered"},
            custody_chain_head="head-1",
            source_bundle_sha256="a" * 64,
            translation_bundle_sha256="d" * 64,
            result_ref="canonical_result:trjob_1",
            governance_snapshot_sha256="c" * 64,
        )
    advanced = ledger.append(
        job_id="trjob_1",
        tenant_id="tenant-a",
        actor="tester",
        payload={"status": "succeeded", "note": "rebind"},
        custody_chain_head="head-2",
        source_bundle_sha256="a" * 64,
        translation_bundle_sha256="b" * 64,
        result_ref="canonical_result:trjob_1",
        governance_snapshot_sha256="c" * 64,
    )
    assert advanced.record_version == first.record_version + 1
    assert len(ledger.history("trjob_1")) == 2


def test_record_job_custody_binds_job_digests() -> None:
    job = TranslationJob(
        job_id="trjob_custody",
        status="succeeded",
        document_id="doc-1",
        target_language="fr",
        provider_id="deterministic_ci",
        created_at="2026-07-14T00:00:00Z",
        updated_at="2026-07-14T00:00:00Z",
        completed_at="2026-07-14T00:00:01Z",
        metadata={
            "tenant_id": "tenant-a",
            "governance_snapshot_sha256": "e" * 64,
        },
        translation_bundle={
            "schema_version": "translation-bundle-v1",
            "document_id": "doc-1",
            "source_bundle_sha256": "a" * 64,
            "custody_chain_head": "head-x",
            "artifact_manifest": {"artifacts": []},
        },
        result_ref="canonical_result:trjob_custody",
    )
    ledger = AppendOnlyCustodyLedger()
    record = record_job_custody(job, actor="tester", ledger=ledger)
    assert record["job_id"] == "trjob_custody"
    assert record["record_version"] == 1
    assert record["custody_chain_head"] == "head-x"
    assert len(record["content_sha256"]) == 64


def test_product_submit_wires_custody_and_evidence(monkeypatch) -> None:
    """submit_text_job must record custody + persist evidence (not unit-only ledger)."""
    from edc_translation.jobs import InMemoryTranslationJobRepository
    from edc_translation.service import (
        finalize_job_custody_and_evidence,
        get_evidence_bundle,
        submit_text_job,
    )

    ledger = AppendOnlyCustodyLedger()
    evidence_store = InMemoryEvidenceStore()
    repository = InMemoryTranslationJobRepository()
    monkeypatch.setattr(
        "edc_translation.service.DEFAULT_CUSTODY_LEDGER", ledger
    )
    monkeypatch.setattr(
        "edc_translation.custody.DEFAULT_CUSTODY_LEDGER", ledger
    )
    monkeypatch.setattr(
        "edc_translation.service.DEFAULT_EVIDENCE_STORE", evidence_store
    )

    submitted = submit_text_job(
        "Product custody must bind on real submit completion.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-custody-wire",
        repository=repository,
    )
    job_id = submitted["job_id"]
    assert submitted["status"] == "succeeded"

    tip = ledger.tip(job_id)
    assert tip.record_version == 1
    assert tip.tenant_id == "tenant-custody-wire"
    assert tip.actor == "submit"
    assert tip.custody_chain_head is not None

    stored = evidence_store.get(job_id)
    assert stored["job_id"] == job_id
    assert stored["status"] == "succeeded"
    assert stored["custody_record"]["content_sha256"] == tip.content_sha256
    assert stored["custody_record"]["record_version"] == 1

    evidence = get_evidence_bundle(
        job_id, repository=repository, evidence_store=evidence_store
    )
    assert evidence["custody_record"]["content_sha256"] == tip.content_sha256

    # Identical re-finalize is idempotent.
    job = repository.get(job_id)
    again = finalize_job_custody_and_evidence(
        job, actor="submit", ledger=ledger, evidence_store=evidence_store
    )
    assert again["custody_record"]["record_version"] == 1
    assert len(ledger.history(job_id)) == 1


def test_product_failed_submit_records_custody(monkeypatch) -> None:
    """Failure path also appends custody/evidence (authz/failure durable path)."""
    from edc_translation.jobs import InMemoryTranslationJobRepository
    from edc_translation.service import get_evidence_bundle, submit_text_job

    for name in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(name, raising=False)

    ledger = AppendOnlyCustodyLedger()
    evidence_store = InMemoryEvidenceStore()
    repository = InMemoryTranslationJobRepository()
    monkeypatch.setattr("edc_translation.service.DEFAULT_CUSTODY_LEDGER", ledger)
    monkeypatch.setattr("edc_translation.custody.DEFAULT_CUSTODY_LEDGER", ledger)
    monkeypatch.setattr(
        "edc_translation.service.DEFAULT_EVIDENCE_STORE", evidence_store
    )

    submitted = submit_text_job(
        "This requires an unavailable auto route.",
        source_language="en",
        target_language="fr",
        provider_id="auto",
        tenant_id="tenant-custody-fail",
        repository=repository,
    )
    assert submitted["status"] == "failed"
    job_id = submitted["job_id"]
    tip = ledger.tip(job_id)
    assert tip.record_version == 1
    assert tip.payload["status"] == "failed"
    evidence = get_evidence_bundle(
        job_id, repository=repository, evidence_store=evidence_store
    )
    assert evidence["status"] == "failed"
    assert evidence["custody_record"]["content_sha256"] == tip.content_sha256
