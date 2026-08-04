from __future__ import annotations

from edc_translation.postgres_backend import (
    CATALOG_POSTCONDITION_SQL,
    durable_sql_contract,
    migration_sql,
    postgres_ledger_evidence_contract,
    queue_sql_contract,
)


def test_phase13_contract_is_local_static_evidence_not_production_proof():
    contract = postgres_ledger_evidence_contract()

    assert contract.evidence_scope == "local_static_sql_contract"
    assert contract.production_evidence is False
    assert contract.migration_table == "edc_schema_migrations"
    assert contract.migration_marker in migration_sql()
    assert contract.remaining_blockers == (
        "No production or approved-staging CNPG/Postgres deployment evidence.",
        "No production backup schedule artifact tied to this schema.",
        "No restore drill proving recovery of the durable ledger tables.",
        "No live production traffic or operational SLO evidence for this ledger.",
    )


def test_phase13_contract_tables_exist_in_actual_schema_sql():
    contract = postgres_ledger_evidence_contract()
    rendered_migrations = migration_sql()

    for table in contract.durable_tables:
        assert (
            f"CREATE TABLE IF NOT EXISTS {table}" in rendered_migrations
            or f"CREATE TABLE {table}" in rendered_migrations
        )

    # tenant_id may be introduced by later ALTER migrations (e.g. migration004
    # for model_registry/current_model_state). Verify cumulative catalog truth
    # via postcondition SQL rather than immutable baseline POSTGRES_SCHEMA_SQL.
    for tenant_table in contract.tenant_tables:
        assert (
            f"schema postcondition failed: column {tenant_table}.tenant_id"
            in CATALOG_POSTCONDITION_SQL
        )

    for index_name in contract.index_names:
        assert (
            f"CREATE INDEX IF NOT EXISTS {index_name}" in rendered_migrations
            or f"CREATE INDEX {index_name}" in rendered_migrations
        )


def test_phase13_contract_job_lifecycle_and_result_operations_are_mapped():
    contract = postgres_ledger_evidence_contract()
    durable = durable_sql_contract()

    for operation in contract.lifecycle_operations:
        assert operation in durable

    assert "INSERT INTO translation_jobs" in durable["insert_translation_job"]
    assert "SET status = 'running'" in durable["mark_job_running"]
    assert "SET status = 'succeeded'" in durable["mark_job_succeeded"]
    assert "SET status = 'failed'" in durable["mark_job_failed"]
    assert "completed_at = now()" in durable["mark_job_succeeded"]
    assert "completed_at = now()" in durable["mark_job_failed"]

    for operation in contract.result_operations:
        assert operation in durable

    assert "INSERT INTO translation_results" in durable["save_result"]
    assert "ON CONFLICT (job_id) DO UPDATE" in durable["save_result"]


def test_phase13_contract_queue_ack_nack_outbox_and_dead_letter_are_mapped():
    contract = postgres_ledger_evidence_contract()
    queue = queue_sql_contract()
    durable = durable_sql_contract()

    for operation in (
        "enqueue_work_item",
        "claim_work",
        "mark_work_succeeded",
        "mark_work_failed",
    ):
        assert operation in queue

    assert "FOR UPDATE SKIP LOCKED" in queue["claim_work"]
    assert "locked_by = %(worker_id)s" in queue["claim_work"]
    assert "SET status = 'succeeded'" in queue["mark_work_succeeded"]
    assert "WHEN attempts >= %(max_attempts)s THEN 'failed'" in queue["mark_work_failed"]
    assert "ELSE 'queued'" in queue["mark_work_failed"]

    for operation in contract.outbox_operations:
        assert operation in durable

    assert "INSERT INTO translation_outbox" in durable["enqueue_outbox_event"]
    assert "FOR UPDATE SKIP LOCKED" in durable["claim_outbox_events"]
    assert "SET status = 'published'" in durable["mark_outbox_published"]
    assert "ELSE 'failed'" in durable["mark_outbox_failed"]

    assert "insert_dead_letter" in contract.queue_operations
    assert "INSERT INTO translation_dead_letters" in durable["insert_dead_letter"]


def test_phase13_contract_security_model_and_evidence_tables_are_mapped():
    contract = postgres_ledger_evidence_contract()
    durable = durable_sql_contract()

    for operation in (
        *contract.security_operations,
        *contract.model_operations,
        *contract.evidence_operations,
    ):
        assert operation in durable

    assert "INSERT INTO auth_tokens" in durable["save_token"]
    assert "INSERT INTO audit_events" in durable["save_audit_event"]
    assert "INSERT INTO model_registry" in durable["save_model_status"]
    assert "INSERT INTO current_model_state" in durable["upsert_current_model_state"]
    assert "INSERT INTO evidence_bundles" in durable["save_evidence_bundle"]

    exported = contract.as_dict()
    assert exported["production_evidence"] is False
    assert exported["durable_tables"] == list(contract.durable_tables)
