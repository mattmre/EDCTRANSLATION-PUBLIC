from __future__ import annotations

import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from edc_translation.contracts import canonical_json_sha256
from edc_translation.governance import (
    Glossary,
    GlossaryAlreadyExistsError,
    GlossaryRepository,
    InstructionSet,
    InstructionSetRepository,
    TenantPolicy,
    TenantPolicyRepository,
    default_instruction_set,
    instruction_allows_target_language,
    resolve_governance_snapshot,
)
from edc_translation.jobs import InMemoryTranslationJobRepository, TranslationWorkItem
from edc_translation.postgres_backend import (
    POSTGRES_GOVERNANCE_REVIEW_SQL,
    PostgresGlossaryRepository,
    PostgresInstructionSetRepository,
    PostgresJobRepository,
    PostgresMigrationRunner,
    PostgresTenantPolicyRepository,
    PostgresQueueSettings,
    PostgresReviewRepository,
    PostgresSubmitWorkQueue,
    PostgresWorkQueue,
    connect,
)
from edc_translation.review import ReviewDecisionKind, ReviewRepository
from edc_translation.service import (
    get_certification_projection,
    record_review_decision,
)
from edc_translation.worker import TranslationWorker


FIXTURES = Path(__file__).resolve().parent / "fixtures" / "edc_contracts"


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def _governance_repositories():
    return TenantPolicyRepository(), GlossaryRepository(), InstructionSetRepository()


def test_in_memory_governance_is_versioned_digest_bound_and_tombstoned() -> None:
    policies, glossaries, instructions = _governance_repositories()

    first = policies.get("tenant-a")
    second = policies.update(
        "tenant-a",
        {"retention_policy": "operator-approved-retention"},
        actor="alice",
        reference="ticket://policy-17",
    )

    assert (first.record_version, second.record_version) == (1, 2)
    assert first.content_sha256 != second.content_sha256
    assert second.created_by == "alice"
    assert second.reference == "ticket://policy-17"
    assert policies.get("tenant-a", version=1).retention_policy == "process_local_only"
    returned = policies.get("tenant-a")
    returned.allowed_provider_families.append("untrusted")
    assert "untrusted" not in policies.get("tenant-a").allowed_provider_families
    candidate = TenantPolicy(tenant_id="tenant-b")
    policies.set(candidate, actor="alice")
    candidate.allowed_provider_families.append("mutated-after-write")
    assert (
        "mutated-after-write" not in policies.get("tenant-b").allowed_provider_families
    )

    created = glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal",
            source_language="en",
            target_language="fr",
            entries={"contract": "contrat"},
            approved=True,
        ),
        actor="alice",
    )
    deleted = glossaries.delete("legal", tenant_id="tenant-a", actor="bob")
    assert (created.record_version, deleted.record_version) == (1, 2)
    assert deleted.deleted is True
    assert len(glossaries.history("legal", tenant_id="tenant-a")) == 2
    with pytest.raises(KeyError):
        glossaries.get("legal", tenant_id="tenant-a")

    tenant_instruction = instructions.get(
        "baseline-legal-neutral", tenant_id="tenant-a"
    )
    assert tenant_instruction.tenant_id == "tenant-a"
    assert tenant_instruction.record_version == 1


def test_worker_executes_bound_snapshot_after_governance_changes() -> None:
    policies, glossaries, instructions = _governance_repositories()
    glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal",
            source_language="en",
            target_language="fr",
            entries={"Hello": "Bonjour"},
            approved=True,
        ),
        actor="api-user",
    )
    snapshot = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="fr",
        glossary_ids=["legal"],
        instruction_set_id=None,
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_snapshot",
        work_id="work_snapshot",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        glossary_ids=["legal"],
        instruction_set_id=str(snapshot.instruction_set["instruction_set_id"]),
        governance_snapshot=snapshot.to_dict(),
        metadata={"governance_snapshot_required": True},
    )
    message = item.to_message()
    message_snapshot = message["governance_snapshot"]
    assert isinstance(message_snapshot, dict)
    message_snapshot["tenant_id"] = "tampered-copy"
    item.validate(require_governance_snapshot=True)
    message = item.to_message()

    # A later API edit is a new immutable version. It cannot alter queued work.
    glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal changed",
            source_language="en",
            target_language="fr",
            entries={"different": "different"},
            approved=True,
        ),
        actor="later-api-user",
    )

    restored = TranslationWorkItem.from_message(
        message,
        require_governance_snapshot=True,
    )
    result = TranslationWorker().process(restored)
    assert result.status == "succeeded"
    assert result.translation_bundle is not None
    assert result.translation_bundle["glossary_hits"] == ["legal:Hello"]
    assert (
        restored.governance_snapshot["snapshot_sha256"]  # type: ignore[index]
        == snapshot.snapshot_sha256
    )

    tampered = json.loads(json.dumps(message))
    tampered["governance_snapshot"]["glossaries"][0]["entries"] = {"x": "y"}
    with pytest.raises(ValueError, match="content_sha256"):
        TranslationWorkItem.from_message(
            tampered,
            require_governance_snapshot=True,
        )
    message.pop("governance_snapshot")
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationWorkItem.from_message(
            message,
            require_governance_snapshot=True,
        )


def test_review_projection_is_closed_append_only_and_leaves_result_unchanged() -> None:
    jobs = InMemoryTranslationJobRepository()
    reviews = ReviewRepository()
    bundle = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-review",
        "certified": False,
    }
    job = jobs.create(
        document_id="doc-review",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "tenant-a", "submitted_by": "alice"},
    )
    jobs.mark_succeeded(job.job_id, translation_bundle=bundle)
    original_digest = canonical_json_sha256(bundle)

    with pytest.raises(ValueError):
        reviews.add(
            job_id=job.job_id,
            tenant_id="tenant-a",
            decision="free-form-value",
            reviewer="bob",
        )
    certified = record_review_decision(
        job.job_id,
        tenant_id="tenant-a",
        decision=ReviewDecisionKind.CERTIFIED.value,
        reviewer="bob",
        principal_subject="bob",
        repository=jobs,
        review_repository=reviews,
    )
    assert certified["result_ref"] == f"canonical_result:{job.job_id}"
    assert certified["result_content_sha256"] == original_digest
    bound = get_certification_projection(
        job.job_id,
        tenant_id="tenant-a",
        repository=jobs,
        review_repository=reviews,
    )
    assert bound["certified"] is True
    assert bound["result_binding_valid"] is True
    assert bound["result_ref"] == f"canonical_result:{job.job_id}"
    assert bound["result_content_sha256"] == original_digest

    record_review_decision(
        job.job_id,
        tenant_id="tenant-a",
        decision=ReviewDecisionKind.CERTIFICATION_REVOKED.value,
        reviewer="carol",
        principal_subject="carol",
        repository=jobs,
        review_repository=reviews,
    )
    projection = get_certification_projection(
        job.job_id,
        tenant_id="tenant-a",
        repository=jobs,
        review_repository=reviews,
    )

    assert certified["reviewer"] == "bob"
    assert projection["certified"] is False
    assert projection["review_count"] == 2
    assert (
        canonical_json_sha256(jobs.get(job.job_id).translation_bundle)
        == original_digest
    )


def test_certification_rejects_queued_failed_missing_and_cross_tenant() -> None:
    jobs = InMemoryTranslationJobRepository()
    reviews = ReviewRepository()
    queued = jobs.create(
        document_id="doc-q",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "tenant-a", "submitted_by": "alice"},
    )
    with pytest.raises(ValueError, match="terminal succeeded"):
        record_review_decision(
            queued.job_id,
            tenant_id="tenant-a",
            decision=ReviewDecisionKind.CERTIFIED.value,
            reviewer="bob",
            principal_subject="bob",
            repository=jobs,
            review_repository=reviews,
        )

    failed = jobs.create(
        document_id="doc-f",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "tenant-a", "submitted_by": "alice"},
    )
    jobs.mark_failed(failed.job_id, error={"code": "boom"})
    with pytest.raises(ValueError, match="terminal succeeded"):
        record_review_decision(
            failed.job_id,
            tenant_id="tenant-a",
            decision=ReviewDecisionKind.CERTIFIED.value,
            reviewer="bob",
            principal_subject="bob",
            repository=jobs,
            review_repository=reviews,
        )

    succeeded = jobs.create(
        document_id="doc-s",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "tenant-a", "submitted_by": "alice"},
    )
    jobs.mark_succeeded(
        succeeded.job_id,
        translation_bundle={
            "schema_version": "translation-bundle-v1",
            "document_id": "doc-s",
        },
    )
    with pytest.raises(KeyError):
        record_review_decision(
            succeeded.job_id,
            tenant_id="other-tenant",
            decision=ReviewDecisionKind.CERTIFIED.value,
            reviewer="bob",
            principal_subject="bob",
            repository=jobs,
            review_repository=reviews,
        )


def test_certification_does_not_silently_cover_replaced_result() -> None:
    jobs = InMemoryTranslationJobRepository()
    reviews = ReviewRepository()
    job = jobs.create(
        document_id="doc-bind",
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"tenant_id": "tenant-a", "submitted_by": "alice"},
    )
    original = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-bind",
        "v": 1,
    }
    jobs.mark_succeeded(job.job_id, translation_bundle=original)
    original_digest = canonical_json_sha256(original)
    decision = record_review_decision(
        job.job_id,
        tenant_id="tenant-a",
        decision=ReviewDecisionKind.CERTIFIED.value,
        reviewer="bob",
        principal_subject="bob",
        repository=jobs,
        review_repository=reviews,
    )
    assert decision["result_content_sha256"] == original_digest

    # Later local replacement must not remain silently certified.
    replacement = {
        "schema_version": "translation-bundle-v1",
        "document_id": "doc-bind",
        "v": 2,
    }
    jobs.mark_succeeded(job.job_id, translation_bundle=replacement)
    assert (
        canonical_json_sha256(jobs.get(job.job_id).translation_bundle)
        != original_digest
    )
    projection = get_certification_projection(
        job.job_id,
        tenant_id="tenant-a",
        repository=jobs,
        review_repository=reviews,
    )
    assert projection["ledger_certified"] is True
    assert projection["certified"] is False
    assert projection["result_binding_valid"] is False
    assert projection["result_content_sha256"] == original_digest
    assert projection["current_result_content_sha256"] == canonical_json_sha256(
        replacement
    )


def test_glossary_create_is_create_only_including_tombstones() -> None:
    glossaries = GlossaryRepository()
    draft = Glossary(
        tenant_id="tenant-a",
        glossary_id="legal",
        name="Legal",
        source_language="en",
        target_language="fr",
        entries={"a": "1"},
        approved=False,
    )
    created = glossaries.create(draft, actor="alice")
    assert created.record_version == 1
    with pytest.raises(GlossaryAlreadyExistsError, match="already exists"):
        glossaries.create(draft, actor="bob")
    glossaries.delete("legal", tenant_id="tenant-a", actor="alice")
    # Tombstone history still blocks create-only resurrection.
    with pytest.raises(GlossaryAlreadyExistsError, match="already exists"):
        glossaries.create(draft, actor="resurrector")
    # Privileged upsert path may still append after a tombstone.
    resurrected = glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal resurrected",
            source_language="en",
            target_language="fr",
            entries={"a": "2"},
            approved=False,
        ),
        actor="admin",
    )
    assert resurrected.record_version == 3
    assert resurrected.deleted is False
    # Cross-tenant same glossary_id remains independent (no existence leak).
    other = glossaries.create(
        Glossary(
            tenant_id="tenant-b",
            glossary_id="legal",
            name="Other tenant legal",
            source_language="en",
            target_language="fr",
            entries={"x": "y"},
            approved=False,
        ),
        actor="other",
    )
    assert other.tenant_id == "tenant-b"
    assert other.record_version == 1


@pytest.mark.parametrize(
    "invalid_update",
    [
        {"tenant_id": " "},
        {"glossary_id": " "},
        {"name": " "},
        {"source_language": " "},
        {"target_language": " "},
        {"entries": {1: "value"}},
        {"entries": {"term": 1}},
        {"entries": ["not", "an", "object"]},
    ],
)
def test_glossary_domain_rejects_invalid_durable_records(
    invalid_update: dict[str, object],
) -> None:
    repository = GlossaryRepository()
    payload: dict[str, object] = {
        "tenant_id": "tenant-a",
        "glossary_id": "valid-id",
        "name": "Valid name",
        "source_language": "en",
        "target_language": "fr",
        "entries": {"term": "terme"},
    }
    payload.update(invalid_update)

    with pytest.raises(ValueError, match="glossary"):
        repository.create(Glossary(**payload), actor="invalid")  # type: ignore[arg-type]

    assert repository.list(tenant_id="tenant-a") == []


def test_glossary_create_concurrent_same_id_exactly_one_succeeds() -> None:
    glossaries = GlossaryRepository()
    barrier = Barrier(2)
    outcomes: list[str] = []

    def _attempt(actor: str) -> None:
        barrier.wait(timeout=5)
        try:
            glossaries.create(
                Glossary(
                    tenant_id="tenant-a",
                    glossary_id="race-create",
                    name="Race",
                    source_language="en",
                    target_language="fr",
                    entries={"k": actor},
                    approved=False,
                ),
                actor=actor,
            )
            outcomes.append("ok")
        except GlossaryAlreadyExistsError:
            outcomes.append("conflict")

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_attempt, "alice")
        second = pool.submit(_attempt, "bob")
        first.result(timeout=5)
        second.result(timeout=5)

    assert sorted(outcomes) == ["conflict", "ok"]
    history = list(glossaries.history("race-create", tenant_id="tenant-a"))
    assert len(history) == 1
    assert history[0].record_version == 1


def test_tenant_policy_rejects_string_blocked_families_and_string_bools() -> None:
    """Type confusion must not unblock llm_cloud or truthily enable NC.

    list("llm_cloud") expands to character tokens so family membership fails
    open; bool("false") is True. Both require policy:write but invert disable
    intent (C9 GOV-TENANT-POLICY-LIST-STRING-UNBLOCKS-FAMILY /
    GOV-PG-TENANT-POLICY-BOOL-NO-COERCE parity on construct).
    """

    policies = TenantPolicyRepository()
    policies.set(
        TenantPolicy(
            tenant_id="tenant-types",
            allow_nc_licensed=False,
            blocked_provider_families=["llm_cloud"],
            allowed_provider_families=["passthrough", "llm_cloud"],
        ),
        actor="bootstrap",
    )
    with pytest.raises(ValueError, match="blocked_provider_families must be a list"):
        policies.update(
            "tenant-types",
            {"blocked_provider_families": "llm_cloud"},
            actor="automation",
        )
    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        policies.update(
            "tenant-types",
            {"allow_nc_licensed": "false"},
            actor="automation",
        )
    with pytest.raises(ValueError, match="blocked_provider_families must be a list"):
        TenantPolicy(
            tenant_id="tenant-types",
            blocked_provider_families="llm_cloud",  # type: ignore[arg-type]
        )
    # Valid list update still lands and keeps full family id membership.
    updated = policies.update(
        "tenant-types",
        {"blocked_provider_families": ["llm_cloud", "llm_local"]},
        actor="automation",
    )
    assert updated.blocked_provider_families == ["llm_cloud", "llm_local"]
    assert "llm_cloud" in updated.blocked_provider_families
    assert updated.allow_nc_licensed is False


def test_tenant_policy_rejects_non_string_default_provider_and_retention() -> None:
    """default_provider_id / retention_policy must be non-empty strings.

    C10 residual after C8/C9 bool+list coerce: list/int/null default_provider_id
    persisted and broke tenant_default engine resolution (TypeError/KeyError →
    HTTP 500 on sync translate).
    """

    policies = TenantPolicyRepository()
    policies.set(TenantPolicy(tenant_id="tenant-str"), actor="bootstrap")
    for bad in (["passthrough"], 99, None, {"x": 1}, "", "   "):
        with pytest.raises(ValueError, match="default_provider_id must be"):
            policies.update(
                "tenant-str",
                {"default_provider_id": bad},
                actor="automation",
            )
    for bad in ({"x": 1}, 1, None, "", "  "):
        with pytest.raises(ValueError, match="retention_policy must be"):
            policies.update(
                "tenant-str",
                {"retention_policy": bad},
                actor="automation",
            )
    with pytest.raises(ValueError, match="default_provider_id must be"):
        TenantPolicy(tenant_id="tenant-str", default_provider_id=["x"])  # type: ignore[arg-type]
    updated = policies.update(
        "tenant-str",
        {
            "default_provider_id": "  deterministic_ci  ",
            "retention_policy": " process_local_only ",
        },
        actor="automation",
    )
    assert updated.default_provider_id == "deterministic_ci"
    assert updated.retention_policy == "process_local_only"


def test_tenant_policy_concurrent_disjoint_updates_preserve_both_fields() -> None:
    policies = TenantPolicyRepository()
    policies.set(
        TenantPolicy(
            tenant_id="tenant-race",
            retention_policy="baseline",
            cloud_residency_evidence_required=False,
        ),
        actor="bootstrap",
    )
    barrier = Barrier(2)

    def _update_retention() -> None:
        barrier.wait(timeout=5)
        policies.update(
            "tenant-race",
            {"retention_policy": "retained-a"},
            actor="writer-a",
        )

    def _update_residency() -> None:
        barrier.wait(timeout=5)
        policies.update(
            "tenant-race",
            {"cloud_residency_evidence_required": True},
            actor="writer-b",
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_update_retention)
        second = pool.submit(_update_residency)
        first.result(timeout=5)
        second.result(timeout=5)

    history = policies.history("tenant-race")
    versions = [record.record_version for record in history]
    assert versions == sorted(versions)
    assert versions == list(range(1, len(history) + 1))
    # Both field updates must survive: lost-update would keep only one of them.
    final = policies.get("tenant-race")
    assert final.retention_policy == "retained-a"
    assert final.cloud_residency_evidence_required is True
    assert final.record_version == history[-1].record_version


def test_atomic_glossary_approval_cannot_overwrite_concurrent_edit() -> None:
    glossaries = GlossaryRepository()
    created = glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal",
            source_language="en",
            target_language="fr",
            entries={"a": "1"},
            approved=False,
        ),
        actor="alice",
    )
    # Concurrent content edit advances the version.
    edited = glossaries.upsert(
        Glossary(
            tenant_id="tenant-a",
            glossary_id="legal",
            name="Legal edited",
            source_language="en",
            target_language="fr",
            entries={"a": "2", "b": "3"},
            approved=False,
        ),
        actor="editor",
    )
    assert edited.record_version == created.record_version + 1
    with pytest.raises(Exception):
        glossaries.set_approval(
            "legal",
            approved=True,
            tenant_id="tenant-a",
            actor="approver",
            expected_version=created.record_version,
        )
    approved = glossaries.set_approval(
        "legal",
        approved=True,
        tenant_id="tenant-a",
        actor="approver",
        expected_version=edited.record_version,
    )
    assert approved.approved is True
    assert approved.entries == {"a": "2", "b": "3"}
    assert approved.record_version == edited.record_version + 1
    assert approved.created_by == "approver"


def test_worker_requires_snapshot_independent_of_metadata() -> None:
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_no_snap",
        work_id="work_no_snap",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        metadata={},  # no governance_snapshot_required flag
    )
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationWorker().process(item)


def test_fanout_and_segment_message_require_and_propagate_snapshot() -> None:
    from edc_translation.kafka_backend import TranslationSegmentMessage
    from edc_translation.outbox_contracts import build_document_segment_fanout

    policies, glossaries, instructions = _governance_repositories()
    snapshot = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_fanout_snap",
        work_id="work_fanout_snap",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        instruction_set_id=str(snapshot.instruction_set["instruction_set_id"]),
        governance_snapshot=snapshot.to_dict(),
    )
    events = build_document_segment_fanout(item)
    payload = events[0]["payload"]["payload"]
    assert payload["governance_snapshot"]["snapshot_sha256"] == snapshot.snapshot_sha256
    # Root-only v1: metadata must not carry a duplicated governance_snapshot.
    assert "governance_snapshot" not in dict(payload.get("metadata") or {})
    segment = TranslationSegmentMessage.from_payload(payload)
    assert segment.governance_snapshot is not None
    assert segment.governance_snapshot["snapshot_sha256"] == snapshot.snapshot_sha256

    bare = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="bare",
        work_id="bare",
        target_language="fr",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
    )
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        build_document_segment_fanout(bare)
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationSegmentMessage.from_work_item(bare)

    tampered = json.loads(json.dumps(payload))
    tampered["governance_snapshot"]["glossaries"] = [
        {
            "tenant_id": "tenant-a",
            "glossary_id": "x",
            "name": "x",
            "source_language": "en",
            "target_language": "fr",
            "entries": {},
            "approved": True,
            "deleted": False,
            "record_version": 1,
            "content_sha256": "0" * 64,
            "created_by": "t",
            "created_at": "2020-01-01T00:00:00Z",
        }
    ]
    with pytest.raises(ValueError):
        TranslationSegmentMessage.from_payload(tampered)

    # Nested metadata.governance_snapshot alone is not accepted (root-only).
    nested_only = json.loads(json.dumps(payload))
    nested_only["metadata"] = {
        "governance_snapshot": nested_only.pop("governance_snapshot")
    }
    with pytest.raises(ValueError, match="requires governance_snapshot"):
        TranslationSegmentMessage.from_payload(nested_only)


def test_governance_migration_declares_immutable_ledgers() -> None:
    for table in (
        "tenant_policy_versions",
        "glossary_versions",
        "instruction_set_versions",
        "translation_review_decisions",
    ):
        assert f"CREATE TABLE {table}" in POSTGRES_GOVERNANCE_REVIEW_SQL
        assert f"ON {table}" in POSTGRES_GOVERNANCE_REVIEW_SQL
        assert f"BEFORE TRUNCATE ON {table}" in POSTGRES_GOVERNANCE_REVIEW_SQL
    assert (
        "immutable ledger rows cannot be updated or deleted"
        in POSTGRES_GOVERNANCE_REVIEW_SQL
    )
    assert (
        "immutable ledger tables cannot be truncated" in POSTGRES_GOVERNANCE_REVIEW_SQL
    )
    assert "result_content_sha256" in POSTGRES_GOVERNANCE_REVIEW_SQL
    assert "certification_revoked" in POSTGRES_GOVERNANCE_REVIEW_SQL
    assert (
        "translation_review_decisions_certified_result_binding"
        in POSTGRES_GOVERNANCE_REVIEW_SQL
    )
    admin_html = (
        Path(__file__).resolve().parent.parent
        / "edc_translation"
        / "static"
        / "admin.html"
    ).read_text(encoding="utf-8")
    assert "data.approved = false;" in admin_html


def _integration_dsn() -> str:
    return os.environ.get(
        "EDC_TRANSLATION_POSTGRES_DSN",
        "postgresql://postgres:postgres@127.0.0.1:15432/edc_translation",
    )


def _has_real_postgres() -> bool:
    try:
        connection = connect(_integration_dsn())
        connection.close()
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _has_real_postgres(), reason="local Postgres is unavailable")
def test_live_postgres_cross_process_governance_and_review_restart() -> None:
    schema = f"governance_{uuid.uuid4().hex}"
    admin = connect(_integration_dsn())
    admin.cursor().execute(f'CREATE SCHEMA "{schema}"')
    admin.commit()
    connections = []

    def new_connection():
        connection = connect(
            _integration_dsn(),
            options=f"-c search_path={schema}",
        )
        connections.append(connection)
        return connection

    try:
        migration = new_connection()
        PostgresMigrationRunner(migration).apply()

        policies = PostgresTenantPolicyRepository(new_connection())
        glossaries = PostgresGlossaryRepository(new_connection())
        instructions = PostgresInstructionSetRepository(new_connection())
        glossaries.upsert(
            Glossary(
                tenant_id="tenant-pg",
                glossary_id="legal",
                name="Legal",
                source_language="en",
                target_language="fr",
                entries={"Hello": "Bonjour"},
                approved=True,
            ),
            actor="api-user",
            reference="api://glossaries",
        )
        snapshot = resolve_governance_snapshot(
            tenant_id="tenant-pg",
            source_language="en",
            target_language="fr",
            glossary_ids=["legal"],
            instruction_set_id=None,
            policy_repository=policies,
            glossary_repository=glossaries,
            instruction_repository=instructions,
        )
        item = TranslationWorkItem.from_document_bundle(
            _document_bundle(),
            job_id="trjob_governance_pg",
            work_id="work_governance_pg",
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="tenant-pg",
            glossary_ids=["legal"],
            instruction_set_id=str(snapshot.instruction_set["instruction_set_id"]),
            governance_snapshot=snapshot.to_dict(),
            metadata={
                "job_id": "trjob_governance_pg",
                "tenant_id": "tenant-pg",
                "submitted_by": "alice",
                "governance_snapshot_required": True,
            },
        )
        PostgresSubmitWorkQueue(new_connection()).submit(
            item,
            repository=None,
            executor=None,
            error_mapper=None,
        )

        # Later governance is visible through a new adapter, while queued work
        # remains bound to the earlier immutable record version.
        PostgresGlossaryRepository(new_connection()).upsert(
            Glossary(
                tenant_id="tenant-pg",
                glossary_id="legal",
                name="Changed",
                source_language="en",
                target_language="fr",
                entries={"different": "different"},
                approved=True,
            ),
            actor="later-api-user",
        )
        queue = PostgresWorkQueue(
            new_connection(),
            settings=PostgresQueueSettings(worker_id="worker-separate-process"),
        )
        polled = queue.poll()
        assert polled is not None
        result = TranslationWorker().process(polled.item)
        assert result.status == "succeeded"
        assert result.translation_bundle is not None
        assert result.translation_bundle["glossary_hits"] == ["legal:Hello"]
        queue.ack(polled, result)

        restarted_jobs = PostgresJobRepository(new_connection())
        canonical = restarted_jobs.get("trjob_governance_pg").translation_bundle
        assert canonical is not None
        canonical_digest = canonical_json_sha256(canonical)

        def append(decision: ReviewDecisionKind, reviewer: str):
            return record_review_decision(
                "trjob_governance_pg",
                tenant_id="tenant-pg",
                decision=decision.value,
                reviewer=reviewer,
                principal_subject=reviewer,
                repository=PostgresJobRepository(new_connection()),
                review_repository=PostgresReviewRepository(new_connection()),
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            decisions = list(
                pool.map(
                    lambda pair: append(*pair),
                    (
                        (ReviewDecisionKind.CERTIFIED, "bob"),
                        (ReviewDecisionKind.CERTIFICATION_REVOKED, "carol"),
                    ),
                )
            )
        assert len({decision["sequence"] for decision in decisions}) == 2
        restarted_reviews = PostgresReviewRepository(new_connection())
        first_read = restarted_reviews.list(
            job_id="trjob_governance_pg", tenant_id="tenant-pg"
        )
        second_read = PostgresReviewRepository(new_connection()).list(
            job_id="trjob_governance_pg", tenant_id="tenant-pg"
        )
        assert [value.sequence for value in first_read] == [
            value.sequence for value in second_read
        ]
        projection = get_certification_projection(
            "trjob_governance_pg",
            tenant_id="tenant-pg",
            repository=restarted_jobs,
            review_repository=restarted_reviews,
        )
        assert projection["effective_decision"] == first_read[-1].decision
        assert (
            canonical_json_sha256(
                restarted_jobs.get("trjob_governance_pg").translation_bundle
            )
            == canonical_digest
        )

        with pytest.raises(ValueError):
            restarted_reviews.add(
                tenant_id="tenant-pg",
                job_id="trjob_governance_pg",
                decision="invalid",
                reviewer="mallory",
            )

        # Queued / missing-result certification is rejected.
        queued_only = restarted_jobs.create(
            document_id="doc-queued",
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={
                "job_id": "trjob_queued_cert",
                "tenant_id": "tenant-pg",
                "submitted_by": "alice",
            },
        )
        with pytest.raises(
            ValueError, match="terminal succeeded|canonical translation"
        ):
            record_review_decision(
                queued_only.job_id,
                tenant_id="tenant-pg",
                decision=ReviewDecisionKind.CERTIFIED.value,
                reviewer="bob",
                principal_subject="bob",
                repository=restarted_jobs,
                review_repository=restarted_reviews,
            )

        # Concurrent edit + approve CAS semantics.
        head = glossaries.get("legal", tenant_id="tenant-pg")
        glossaries.upsert(
            Glossary(
                tenant_id="tenant-pg",
                glossary_id="legal",
                name="Edited under CAS",
                source_language="en",
                target_language="fr",
                entries={"Hello": "Salut"},
                approved=False,
            ),
            actor="editor",
        )
        with pytest.raises(Exception):
            glossaries.set_approval(
                "legal",
                approved=True,
                tenant_id="tenant-pg",
                actor="approver",
                expected_version=head.record_version,
            )
        current = glossaries.get("legal", tenant_id="tenant-pg")
        approved = glossaries.set_approval(
            "legal",
            approved=True,
            tenant_id="tenant-pg",
            actor="approver",
            expected_version=current.record_version,
        )
        assert approved.entries == {"Hello": "Salut"}
        assert approved.approved is True

        # Production/staging reads fail closed for unknown governance.
        prod_policy_conn = new_connection()
        try:
            monkey_env = os.environ.get("EDC_DEPLOYMENT_ENV")
            os.environ["EDC_DEPLOYMENT_ENV"] = "production"
            with pytest.raises(KeyError):
                PostgresTenantPolicyRepository(prod_policy_conn).get(
                    "unknown-tenant-prod"
                )
            with pytest.raises(KeyError):
                PostgresInstructionSetRepository(prod_policy_conn).get(
                    "baseline-legal-neutral", tenant_id="unknown-tenant-prod"
                )
        finally:
            if monkey_env is None:
                os.environ.pop("EDC_DEPLOYMENT_ENV", None)
            else:
                os.environ["EDC_DEPLOYMENT_ENV"] = monkey_env

        # Local bootstrap still works.
        os.environ["EDC_DEPLOYMENT_ENV"] = "local"
        try:
            bootstrapped = PostgresTenantPolicyRepository(new_connection()).get(
                "local-boot-tenant"
            )
            assert bootstrapped.tenant_id == "local-boot-tenant"
        finally:
            if monkey_env is None:
                os.environ.pop("EDC_DEPLOYMENT_ENV", None)
            else:
                os.environ["EDC_DEPLOYMENT_ENV"] = monkey_env

        immutable = new_connection()
        with pytest.raises(Exception) as exc_info:
            immutable.cursor().execute(
                "UPDATE glossary_versions SET created_by = 'tampered'"
            )
        assert getattr(exc_info.value, "sqlstate", None) == "55000"
        immutable.rollback()
        with pytest.raises(Exception) as truncate_info:
            immutable.cursor().execute("TRUNCATE glossary_versions")
        assert getattr(truncate_info.value, "sqlstate", None) == "55000"
        immutable.rollback()
    finally:
        for connection in connections:
            connection.close()
        admin.cursor().execute(f'DROP SCHEMA "{schema}" CASCADE')
        admin.commit()
        admin.close()


def _fr_only_instruction(*, tenant_id: str = "tenant-a") -> InstructionSet:
    baseline = default_instruction_set(tenant_id=tenant_id)
    return InstructionSet(
        tenant_id=tenant_id,
        instruction_set_id="fr-only-legal",
        version="1.0.0",
        allowed_engine_families=list(baseline.allowed_engine_families),
        document_classes=list(baseline.document_classes),
        target_language_constraints=["fr"],
        template=baseline.template,
        deterministic_settings=dict(baseline.deterministic_settings),
        safety_constraints=list(baseline.safety_constraints),
        approval=dict(baseline.approval),
    )


def test_resolve_governance_snapshot_rejects_target_outside_constraints() -> None:
    policies, glossaries, instructions = _governance_repositories()
    instructions.upsert(_fr_only_instruction(), actor="test")
    policies.update(
        "tenant-a",
        {"approved_instruction_set_ids": ["fr-only-legal"]},
        actor="test",
    )

    with pytest.raises(ValueError, match="target language 'de' is not allowed"):
        resolve_governance_snapshot(
            tenant_id="tenant-a",
            source_language="en",
            target_language="de",
            glossary_ids=[],
            instruction_set_id="fr-only-legal",
            policy_repository=policies,
            glossary_repository=glossaries,
            instruction_repository=instructions,
        )


def test_resolve_governance_snapshot_allows_case_insensitive_and_wildcard() -> None:
    policies, glossaries, instructions = _governance_repositories()
    instructions.upsert(_fr_only_instruction(), actor="test")
    policies.update(
        "tenant-a",
        {
            "approved_instruction_set_ids": [
                "fr-only-legal",
                "baseline-legal-neutral",
            ]
        },
        actor="test",
    )

    fr_snapshot = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="FR",
        glossary_ids=[],
        instruction_set_id="fr-only-legal",
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    assert fr_snapshot.instruction_set["instruction_set_id"] == "fr-only-legal"

    wildcard = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="de",
        glossary_ids=[],
        instruction_set_id="baseline-legal-neutral",
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    assert wildcard.instruction_set["target_language_constraints"] == ["*"]


def test_instruction_target_language_constraints_fail_closed_when_empty() -> None:
    assert not instruction_allows_target_language(
        {"target_language_constraints": []}, "fr"
    )


def test_work_item_validate_rejects_target_outside_snapshot_constraints() -> None:
    policies, glossaries, instructions = _governance_repositories()
    instructions.upsert(_fr_only_instruction(), actor="test")
    policies.update(
        "tenant-a",
        {"approved_instruction_set_ids": ["fr-only-legal"]},
        actor="test",
    )
    snapshot = resolve_governance_snapshot(
        tenant_id="tenant-a",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id="fr-only-legal",
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_lang_block",
        target_language="de",
        provider_id="deterministic_ci",
        tenant_id="tenant-a",
        instruction_set_id="fr-only-legal",
        governance_snapshot=snapshot.to_dict(),
    )
    with pytest.raises(ValueError, match="target language 'de' is not allowed"):
        item.validate(require_governance_snapshot=True)
