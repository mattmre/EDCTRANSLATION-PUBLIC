"""Postgres schema and SQL adapters for durable translation state.

This module intentionally does not import a Postgres driver. It defines the
schema and parameterized SQL contract that a psycopg/asyncpg adapter can execute,
while keeping local tests dependency-free.
"""

from __future__ import annotations

import builtins
import hashlib
import hmac
import json
import os
import re
from collections.abc import Iterator, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC
from time import time
from typing import TYPE_CHECKING, Any, Callable, Protocol
from uuid import uuid4

from edc_translation.auth import (
    ApiTokenRecord,
    AuditEvent,
    AuditOutcome,
    AuthError,
    Principal,
    api_token_v1_lookup_digest,
    audit_event,
    verify_api_token,
)
from edc_translation.contracts import canonical_json_sha256
from edc_translation.jobs import (
    IdempotencyConflictError,
    TranslationJob,
    TranslationWorkItem,
    utc_now_iso,
)
from edc_translation.deployment_policy import allow_local_governance_bootstrap
from edc_translation.governance import (
    DEFAULT_INSTRUCTION_SET_ID,
    Glossary,
    GlossaryAlreadyExistsError,
    GlossaryVersionConflictError,
    InstructionSet,
    TenantPolicy,
    apply_tenant_policy_content_updates,
    default_instruction_set,
)
from edc_translation.model_registry import (
    ModelBundleStatus,
    ModelLifecycleAction,
    ModelLifecycleConflict,
    ModelLifecycleError,
    ModelLifecycleState,
    ModelLifecycleTransition,
    model_lifecycle_target,
)
from edc_translation.review import ReviewDecision, ReviewDecisionKind
from edc_translation.postgres_runtime import (
    connection_scope as _runtime_connection_scope,
)
from edc_translation.stores import ResultRecord

if TYPE_CHECKING:
    from edc_translation.worker import TranslationWorkerResult

BASELINE_SCHEMA_VERSION = "2026_05_16_001"
LIFECYCLE_SCHEMA_VERSION = "2026_07_10_002"
KAFKA_SCHEMA_VERSION = "2026_07_10_003"
MODEL_APPROVAL_SCHEMA_VERSION = "2026_07_11_004"
GOVERNANCE_SCHEMA_VERSION = "2026_07_11_005"
AUTH_TOKEN_SCHEMA_VERSION = "2026_07_12_006"
LEASE_FENCING_SCHEMA_VERSION = "2026_07_12_007"
SCHEMA_VERSION = LEASE_FENCING_SCHEMA_VERSION
CATALOG_SHAPE_SQLSTATES = frozenset({"42703", "42830", "42P01"})
RESULT_SUBMISSION_DIGEST_METADATA_KEY = "submission_message_sha256"


POSTGRES_SCHEMA_SQL = f"""
-- EDC_TRANSLATION durable backend baseline {BASELINE_SCHEMA_VERSION}
CREATE TABLE IF NOT EXISTS edc_schema_migrations (
    version text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS translation_jobs (
    job_id text PRIMARY KEY,
    document_id text NOT NULL,
    status text NOT NULL,
    target_language text NOT NULL,
    provider_id text NOT NULL,
    tenant_id text NOT NULL DEFAULT 'standalone',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    error jsonb,
    result_ref text
);

CREATE TABLE IF NOT EXISTS translation_work_queue (
    work_id text PRIMARY KEY,
    job_id text NOT NULL REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'queued',
    priority integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now(),
    locked_by text,
    locked_at timestamptz,
    attempts integer NOT NULL DEFAULT 0,
    payload jsonb NOT NULL,
    last_error jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_translation_work_queue_claim
    ON translation_work_queue(status, priority DESC, available_at, created_at);

CREATE INDEX IF NOT EXISTS idx_translation_work_queue_job
    ON translation_work_queue(job_id);

CREATE TABLE IF NOT EXISTS translation_results (
    job_id text PRIMARY KEY REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    document_id text NOT NULL,
    status text NOT NULL,
    translation_bundle jsonb,
    result_ref text,
    error jsonb,
    metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS auth_tokens (
    token_id text PRIMARY KEY,
    token_hash text NOT NULL,
    tenant_id text NOT NULL,
    scopes jsonb NOT NULL,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz,
    revoked_at timestamptz,
    last_used_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_auth_tokens_tenant
    ON auth_tokens(tenant_id);

CREATE TABLE IF NOT EXISTS audit_events (
    audit_id bigserial PRIMARY KEY,
    event_type text NOT NULL,
    outcome text NOT NULL,
    tenant_id text NOT NULL,
    subject text NOT NULL,
    resource text NOT NULL,
    details jsonb NOT NULL DEFAULT '{{}}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_audit_events_tenant_created
    ON audit_events(tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS model_registry (
    model_id text PRIMARY KEY,
    path text NOT NULL,
    valid boolean NOT NULL,
    approved boolean NOT NULL,
    errors jsonb NOT NULL DEFAULT '[]'::jsonb,
    provenance jsonb,
    engine_family text,
    license text,
    vram_profile text,
    cache_location text,
    quality_evidence_ref text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS current_model_state (
    model_id text PRIMARY KEY REFERENCES model_registry(model_id) ON DELETE CASCADE,
    state text NOT NULL,
    worker_id text,
    model_profile text,
    loaded_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    metadata jsonb NOT NULL DEFAULT '{{}}'::jsonb
);

CREATE TABLE IF NOT EXISTS evidence_bundles (
    job_id text PRIMARY KEY REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    evidence_bundle jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS translation_outbox (
    outbox_id bigserial PRIMARY KEY,
    aggregate_type text NOT NULL,
    aggregate_id text NOT NULL,
    event_type text NOT NULL,
    payload jsonb NOT NULL,
    status text NOT NULL DEFAULT 'pending',
    created_at timestamptz NOT NULL DEFAULT now(),
    published_at timestamptz,
    last_error jsonb
);

CREATE INDEX IF NOT EXISTS idx_translation_outbox_pending
    ON translation_outbox(status, created_at);

CREATE TABLE IF NOT EXISTS translation_dead_letters (
    dead_letter_id bigserial PRIMARY KEY,
    work_id text NOT NULL,
    job_id text NOT NULL REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    payload jsonb NOT NULL,
    error jsonb NOT NULL,
    attempts integer NOT NULL,
    worker_id text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_translation_dead_letters_job
    ON translation_dead_letters(job_id, created_at);

INSERT INTO edc_schema_migrations (version)
VALUES ('{BASELINE_SCHEMA_VERSION}')
ON CONFLICT (version) DO NOTHING;
""".strip()


POSTGRES_LIFECYCLE_INDEXES_SQL = """
-- Bounded tenant/status lookups used by the durable adapters and operator drills.
CREATE INDEX IF NOT EXISTS idx_translation_jobs_tenant_created
    ON translation_jobs(tenant_id, created_at DESC, job_id);

CREATE INDEX IF NOT EXISTS idx_translation_jobs_status_updated
    ON translation_jobs(status, updated_at, job_id);

CREATE INDEX IF NOT EXISTS idx_auth_tokens_tenant_expiry
    ON auth_tokens(tenant_id, expires_at, token_id);

CREATE INDEX IF NOT EXISTS idx_translation_outbox_status_created
    ON translation_outbox(status, created_at, outbox_id);
""".strip()


POSTGRES_KAFKA_OUTBOX_REASSEMBLY_SQL = """
ALTER TABLE translation_outbox
    ADD COLUMN publish_attempts integer NOT NULL DEFAULT 0;
ALTER TABLE translation_outbox
    ADD COLUMN claimed_at timestamptz;
ALTER TABLE translation_outbox
    ADD COLUMN claimed_by text;
ALTER TABLE translation_outbox
    ADD COLUMN claim_token text;

CREATE TABLE translation_segment_results (
    job_id text NOT NULL REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    segment_id text NOT NULL,
    idempotency_key text NOT NULL,
    message jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (job_id, segment_id)
);

CREATE TABLE translation_reassemblies (
    job_id text PRIMARY KEY REFERENCES translation_jobs(job_id) ON DELETE CASCADE,
    idempotency_key text NOT NULL,
    payload jsonb NOT NULL,
    completed_at timestamptz NOT NULL DEFAULT now()
);
""".strip()


POSTGRES_GOVERNANCE_REVIEW_SQL = """
CREATE TABLE tenant_policy_versions (
    tenant_id text NOT NULL,
    record_version integer NOT NULL CHECK (record_version > 0),
    content jsonb NOT NULL,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    reference text NOT NULL,
    PRIMARY KEY (tenant_id, record_version)
);

CREATE INDEX idx_tenant_policy_versions_latest
    ON tenant_policy_versions(tenant_id, record_version DESC);

CREATE TABLE glossary_versions (
    tenant_id text NOT NULL,
    glossary_id text NOT NULL,
    record_version integer NOT NULL CHECK (record_version > 0),
    content jsonb NOT NULL,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    reference text NOT NULL,
    PRIMARY KEY (tenant_id, glossary_id, record_version)
);

CREATE INDEX idx_glossary_versions_latest
    ON glossary_versions(tenant_id, glossary_id, record_version DESC);

CREATE TABLE instruction_set_versions (
    tenant_id text NOT NULL,
    instruction_set_id text NOT NULL,
    record_version integer NOT NULL CHECK (record_version > 0),
    content jsonb NOT NULL,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    created_by text NOT NULL,
    created_at timestamptz NOT NULL,
    reference text NOT NULL,
    PRIMARY KEY (tenant_id, instruction_set_id, record_version)
);

CREATE INDEX idx_instruction_set_versions_latest
    ON instruction_set_versions(tenant_id, instruction_set_id, record_version DESC);

CREATE TABLE translation_review_decisions (
    sequence_id bigserial PRIMARY KEY,
    review_id text NOT NULL UNIQUE,
    tenant_id text NOT NULL,
    job_id text NOT NULL REFERENCES translation_jobs(job_id) ON DELETE RESTRICT,
    decision text NOT NULL CHECK (
        decision IN (
            'needs_review',
            'approved',
            'rejected',
            'changes_requested',
            'certified',
            'certification_revoked'
        )
    ),
    reviewer text NOT NULL,
    display_name text,
    notes text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL,
    reference text NOT NULL,
    result_ref text,
    result_content_sha256 text,
    content_sha256 text NOT NULL CHECK (content_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT translation_review_decisions_certified_result_binding CHECK (
        decision <> 'certified'
        OR (
            result_ref IS NOT NULL
            AND btrim(result_ref) <> ''
            AND result_content_sha256 IS NOT NULL
            AND result_content_sha256 ~ '^[0-9a-f]{64}$'
        )
    ),
    CONSTRAINT translation_review_decisions_result_binding_pair CHECK (
        (result_ref IS NULL AND result_content_sha256 IS NULL)
        OR (
            result_ref IS NOT NULL
            AND btrim(result_ref) <> ''
            AND result_content_sha256 IS NOT NULL
            AND result_content_sha256 ~ '^[0-9a-f]{64}$'
        )
    )
);

CREATE INDEX idx_translation_review_decisions_job
    ON translation_review_decisions(tenant_id, job_id, sequence_id);

CREATE OR REPLACE FUNCTION edc_reject_immutable_record_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'immutable ledger rows cannot be updated or deleted'
        USING ERRCODE = '55000';
END;
$$;

CREATE OR REPLACE FUNCTION edc_reject_immutable_ledger_truncate()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'immutable ledger tables cannot be truncated'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER tenant_policy_versions_immutable
BEFORE UPDATE OR DELETE ON tenant_policy_versions
FOR EACH ROW EXECUTE FUNCTION edc_reject_immutable_record_mutation();

CREATE TRIGGER glossary_versions_immutable
BEFORE UPDATE OR DELETE ON glossary_versions
FOR EACH ROW EXECUTE FUNCTION edc_reject_immutable_record_mutation();

CREATE TRIGGER instruction_set_versions_immutable
BEFORE UPDATE OR DELETE ON instruction_set_versions
FOR EACH ROW EXECUTE FUNCTION edc_reject_immutable_record_mutation();

CREATE TRIGGER translation_review_decisions_immutable
BEFORE UPDATE OR DELETE ON translation_review_decisions
FOR EACH ROW EXECUTE FUNCTION edc_reject_immutable_record_mutation();

CREATE TRIGGER tenant_policy_versions_no_truncate
BEFORE TRUNCATE ON tenant_policy_versions
FOR EACH STATEMENT EXECUTE FUNCTION edc_reject_immutable_ledger_truncate();

CREATE TRIGGER glossary_versions_no_truncate
BEFORE TRUNCATE ON glossary_versions
FOR EACH STATEMENT EXECUTE FUNCTION edc_reject_immutable_ledger_truncate();

CREATE TRIGGER instruction_set_versions_no_truncate
BEFORE TRUNCATE ON instruction_set_versions
FOR EACH STATEMENT EXECUTE FUNCTION edc_reject_immutable_ledger_truncate();

CREATE TRIGGER translation_review_decisions_no_truncate
BEFORE TRUNCATE ON translation_review_decisions
FOR EACH STATEMENT EXECUTE FUNCTION edc_reject_immutable_ledger_truncate();
""".strip()


POSTGRES_INDEXED_AUTH_TOKEN_SQL = """
ALTER TABLE auth_tokens
    ADD COLUMN token_version integer NOT NULL DEFAULT 0;
ALTER TABLE auth_tokens
    ADD COLUMN lookup_digest text;
ALTER TABLE auth_tokens
    ADD COLUMN revision bigint NOT NULL DEFAULT 0;

ALTER TABLE auth_tokens
    ADD CONSTRAINT auth_tokens_token_version_lookup_check
    CHECK (
        (token_version = 0 AND lookup_digest IS NULL)
        OR (
            token_version = 1
            AND lookup_digest ~ '^[0-9a-f]{64}$'
        )
    );
ALTER TABLE auth_tokens
    ADD CONSTRAINT auth_tokens_revision_check CHECK (revision >= 0);

CREATE UNIQUE INDEX uq_auth_tokens_lookup_digest
    ON auth_tokens (lookup_digest);
""".strip()


POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL = """
ALTER TABLE model_registry
    ADD COLUMN tenant_id text NOT NULL DEFAULT 'standalone';
ALTER TABLE model_registry
    ADD COLUMN lifecycle_state text NOT NULL DEFAULT 'candidate';
ALTER TABLE model_registry
    ADD COLUMN lifecycle_version bigint NOT NULL DEFAULT 0;
ALTER TABLE current_model_state
    ADD COLUMN tenant_id text NOT NULL DEFAULT 'standalone';

-- Pre-lifecycle approved=true values came from technical validation and are not
-- attributable operator approvals. Migrate them fail-closed as candidates.
UPDATE model_registry
SET approved = false,
    lifecycle_state = 'candidate',
    lifecycle_version = 0,
    updated_at = now();
UPDATE current_model_state
SET state = 'inactive_candidate',
    metadata = metadata || '{"lifecycle_migration":"approval_required"}'::jsonb,
    updated_at = now();

DO $$
DECLARE
    constraint_name text;
BEGIN
    SELECT conname INTO constraint_name
    FROM pg_constraint
    WHERE conrelid = 'current_model_state'::regclass
      AND confrelid = 'model_registry'::regclass
      AND contype = 'f';
    IF constraint_name IS NULL THEN
        RAISE EXCEPTION 'current_model_state model registry foreign key is missing';
    END IF;
    EXECUTE format(
        'ALTER TABLE current_model_state DROP CONSTRAINT %I', constraint_name
    );

    SELECT conname INTO constraint_name
    FROM pg_constraint
    WHERE conrelid = 'current_model_state'::regclass AND contype = 'p';
    IF constraint_name IS NULL THEN
        RAISE EXCEPTION 'current_model_state primary key is missing';
    END IF;
    EXECUTE format(
        'ALTER TABLE current_model_state DROP CONSTRAINT %I', constraint_name
    );

    SELECT conname INTO constraint_name
    FROM pg_constraint
    WHERE conrelid = 'model_registry'::regclass AND contype = 'p';
    IF constraint_name IS NULL THEN
        RAISE EXCEPTION 'model_registry primary key is missing';
    END IF;
    EXECUTE format('ALTER TABLE model_registry DROP CONSTRAINT %I', constraint_name);
END $$;

ALTER TABLE model_registry
    ADD CONSTRAINT model_registry_pkey PRIMARY KEY (tenant_id, model_id);
ALTER TABLE model_registry
    ADD CONSTRAINT model_registry_tenant_model_nonempty
    CHECK (btrim(tenant_id) <> '' AND btrim(model_id) <> '');
ALTER TABLE model_registry
    ADD CONSTRAINT model_registry_lifecycle_state_check
    CHECK (lifecycle_state IN ('candidate', 'approved', 'active', 'revoked'));
ALTER TABLE model_registry
    ADD CONSTRAINT model_registry_lifecycle_version_check
    CHECK (lifecycle_version >= 0);
ALTER TABLE model_registry
    ADD CONSTRAINT model_registry_approved_state_check
    CHECK (
        (approved AND lifecycle_state IN ('approved', 'active'))
        OR (NOT approved AND lifecycle_state IN ('candidate', 'revoked'))
    );

ALTER TABLE current_model_state
    ADD CONSTRAINT current_model_state_pkey PRIMARY KEY (tenant_id, model_id);
ALTER TABLE current_model_state
    ADD CONSTRAINT current_model_state_model_registry_fkey
    FOREIGN KEY (tenant_id, model_id)
    REFERENCES model_registry (tenant_id, model_id) ON DELETE CASCADE;

CREATE TABLE model_registry_transition_audit (
    transition_id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    model_id text NOT NULL,
    action text NOT NULL,
    from_state text NOT NULL,
    to_state text NOT NULL,
    actor text NOT NULL,
    reference text NOT NULL,
    reason text NOT NULL,
    lifecycle_version bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT model_registry_transition_action_check
        CHECK (action IN ('approve', 'activate', 'revoke', 'reactivate', 'rollback')),
    CONSTRAINT model_registry_transition_state_check
        CHECK (
            from_state IN ('candidate', 'approved', 'active', 'revoked')
            AND to_state IN ('candidate', 'approved', 'active', 'revoked')
        ),
    CONSTRAINT model_registry_transition_attribution_nonempty
        CHECK (
            btrim(actor) <> '' AND btrim(reference) <> '' AND btrim(reason) <> ''
        ),
    CONSTRAINT model_registry_transition_model_fkey
        FOREIGN KEY (tenant_id, model_id)
        REFERENCES model_registry (tenant_id, model_id) ON DELETE RESTRICT
);

CREATE INDEX idx_model_registry_tenant_state
    ON model_registry (tenant_id, lifecycle_state, model_id);
CREATE INDEX idx_model_transition_tenant_model_created
    ON model_registry_transition_audit
    (tenant_id, model_id, created_at, transition_id);

CREATE FUNCTION reject_model_registry_transition_mutation()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'model registry transition audit is append-only';
END;
$$;
CREATE TRIGGER model_registry_transition_append_only
BEFORE UPDATE OR DELETE ON model_registry_transition_audit
FOR EACH ROW EXECUTE FUNCTION reject_model_registry_transition_mutation();
CREATE TRIGGER model_registry_transition_no_truncate
BEFORE TRUNCATE ON model_registry_transition_audit
FOR EACH STATEMENT EXECUTE FUNCTION reject_model_registry_transition_mutation();
""".strip()



POSTGRES_LEASE_FENCING_SQL = """
-- EDC_TRANSLATION queue lease fencing 2026_07_12_007
ALTER TABLE translation_work_queue
    ADD COLUMN IF NOT EXISTS lease_token text,
    ADD COLUMN IF NOT EXISTS lease_generation bigint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS lease_expires_at timestamptz;

-- Normalize legacy running rows: assign a disposable token + generation + expiry
-- while retaining attempts, payload, governance snapshot, and job identity.
UPDATE translation_work_queue
SET lease_token = COALESCE(
        lease_token,
        replace(gen_random_uuid()::text, '-', '')
    ),
    lease_generation = CASE
        WHEN lease_generation IS NULL OR lease_generation < 1 THEN 1
        ELSE lease_generation
    END,
    lease_expires_at = COALESCE(
        lease_expires_at,
        COALESCE(locked_at, clock_timestamp()) + interval '15 minutes'
    ),
    locked_by = COALESCE(locked_by, 'legacy-lease-normalize'),
    locked_at = COALESCE(locked_at, clock_timestamp()),
    updated_at = clock_timestamp()
WHERE status = 'running';

-- Non-running rows must not carry active lease control state.
UPDATE translation_work_queue
SET lease_token = NULL,
    lease_expires_at = NULL,
    locked_by = CASE WHEN status = 'running' THEN locked_by ELSE NULL END,
    locked_at = CASE WHEN status = 'running' THEN locked_at ELSE NULL END,
    updated_at = clock_timestamp()
WHERE status IS DISTINCT FROM 'running';

ALTER TABLE translation_work_queue
    DROP CONSTRAINT IF EXISTS translation_work_queue_lease_consistency;
ALTER TABLE translation_work_queue
    ADD CONSTRAINT translation_work_queue_lease_consistency
    CHECK (
        (
            status = 'running'
            AND lease_token IS NOT NULL
            AND btrim(lease_token) <> ''
            AND lease_generation > 0
            AND lease_expires_at IS NOT NULL
            AND locked_by IS NOT NULL
            AND btrim(locked_by) <> ''
        )
        OR (
            status IS DISTINCT FROM 'running'
            AND lease_token IS NULL
            AND lease_expires_at IS NULL
        )
    );

CREATE INDEX IF NOT EXISTS idx_translation_work_queue_lease_expiry
    ON translation_work_queue (status, lease_expires_at)
    WHERE status = 'running';
""".strip()


@dataclass(frozen=True)
class PostgresMigration:
    """One immutable forward migration in the embedded schema lifecycle."""

    version: str
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


POSTGRES_MIGRATIONS = (
    PostgresMigration(
        version=BASELINE_SCHEMA_VERSION,
        name="durable_backend_baseline",
        sql=POSTGRES_SCHEMA_SQL,
    ),
    PostgresMigration(
        version=LIFECYCLE_SCHEMA_VERSION,
        name="durable_lifecycle_indexes",
        sql=POSTGRES_LIFECYCLE_INDEXES_SQL,
    ),
    PostgresMigration(
        version=KAFKA_SCHEMA_VERSION,
        name="kafka_outbox_reassembly",
        sql=POSTGRES_KAFKA_OUTBOX_REASSEMBLY_SQL,
    ),
    PostgresMigration(
        version=MODEL_APPROVAL_SCHEMA_VERSION,
        name="model_approval_lifecycle",
        sql=POSTGRES_MODEL_APPROVAL_LIFECYCLE_SQL,
    ),
    PostgresMigration(
        version=GOVERNANCE_SCHEMA_VERSION,
        name="durable_governance_and_review_ledgers",
        sql=POSTGRES_GOVERNANCE_REVIEW_SQL,
    ),
    PostgresMigration(
        version=AUTH_TOKEN_SCHEMA_VERSION,
        name="indexed_versioned_auth_tokens",
        sql=POSTGRES_INDEXED_AUTH_TOKEN_SQL,
    ),
    PostgresMigration(
        version=LEASE_FENCING_SCHEMA_VERSION,
        name="queue_lease_fencing",
        sql=POSTGRES_LEASE_FENCING_SQL,
    ),
)

MIGRATION_LOCK_SQL = (
    "SELECT pg_advisory_xact_lock(hashtext('edc_translation_schema_migrations'));"
)
MIGRATION_METADATA_SQL = """
CREATE TABLE IF NOT EXISTS edc_schema_migrations (
    version text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now(),
    name text,
    checksum text
);
ALTER TABLE edc_schema_migrations ADD COLUMN IF NOT EXISTS name text;
ALTER TABLE edc_schema_migrations ADD COLUMN IF NOT EXISTS checksum text;
""".strip()
LIST_APPLIED_MIGRATIONS_SQL = """
SELECT version, name, checksum
FROM edc_schema_migrations
ORDER BY version;
""".strip()
RECORD_MIGRATION_SQL = """
INSERT INTO edc_schema_migrations (version, name, checksum)
VALUES (%(version)s, %(name)s, %(checksum)s)
ON CONFLICT (version) DO UPDATE
SET name = EXCLUDED.name,
    checksum = EXCLUDED.checksum;
""".strip()

# PostgreSQL-normalized catalog expectations. A migration marker is accepted
# only when these postconditions hold; CREATE IF NOT EXISTS is never treated as
# proof that a pre-existing object has the expected shape.
_CATALOG_COLUMNS: tuple[tuple[str, str, str, bool, str | None], ...] = (
    ("edc_schema_migrations", "version", "text", True, None),
    ("edc_schema_migrations", "applied_at", "timestamp with time zone", True, "now()"),
    ("edc_schema_migrations", "name", "text", False, None),
    ("edc_schema_migrations", "checksum", "text", False, None),
    ("translation_jobs", "job_id", "text", True, None),
    ("translation_jobs", "document_id", "text", True, None),
    ("translation_jobs", "status", "text", True, None),
    ("translation_jobs", "target_language", "text", True, None),
    ("translation_jobs", "provider_id", "text", True, None),
    ("translation_jobs", "tenant_id", "text", True, "'standalone'::text"),
    ("translation_jobs", "created_at", "timestamp with time zone", True, "now()"),
    ("translation_jobs", "updated_at", "timestamp with time zone", True, "now()"),
    ("translation_jobs", "completed_at", "timestamp with time zone", False, None),
    ("translation_jobs", "metadata", "jsonb", True, "'{}'::jsonb"),
    ("translation_jobs", "error", "jsonb", False, None),
    ("translation_jobs", "result_ref", "text", False, None),
    ("translation_work_queue", "work_id", "text", True, None),
    ("translation_work_queue", "job_id", "text", True, None),
    ("translation_work_queue", "status", "text", True, "'queued'::text"),
    ("translation_work_queue", "priority", "integer", True, "0"),
    (
        "translation_work_queue",
        "available_at",
        "timestamp with time zone",
        True,
        "now()",
    ),
    ("translation_work_queue", "locked_by", "text", False, None),
    ("translation_work_queue", "locked_at", "timestamp with time zone", False, None),
    ("translation_work_queue", "attempts", "integer", True, "0"),
    ("translation_work_queue", "lease_token", "text", False, None),
    (
        "translation_work_queue",
        "lease_generation",
        "bigint",
        True,
        "0",
    ),
    (
        "translation_work_queue",
        "lease_expires_at",
        "timestamp with time zone",
        False,
        None,
    ),
    ("translation_work_queue", "payload", "jsonb", True, None),
    ("translation_work_queue", "last_error", "jsonb", False, None),
    ("translation_work_queue", "created_at", "timestamp with time zone", True, "now()"),
    ("translation_work_queue", "updated_at", "timestamp with time zone", True, "now()"),
    ("translation_results", "job_id", "text", True, None),
    ("translation_results", "document_id", "text", True, None),
    ("translation_results", "status", "text", True, None),
    ("translation_results", "translation_bundle", "jsonb", False, None),
    ("translation_results", "result_ref", "text", False, None),
    ("translation_results", "error", "jsonb", False, None),
    ("translation_results", "metadata", "jsonb", True, "'{}'::jsonb"),
    ("translation_results", "created_at", "timestamp with time zone", True, "now()"),
    ("translation_results", "updated_at", "timestamp with time zone", True, "now()"),
    ("auth_tokens", "token_id", "text", True, None),
    ("auth_tokens", "token_hash", "text", True, None),
    ("auth_tokens", "tenant_id", "text", True, None),
    ("auth_tokens", "scopes", "jsonb", True, None),
    ("auth_tokens", "created_by", "text", True, None),
    ("auth_tokens", "created_at", "timestamp with time zone", True, "now()"),
    ("auth_tokens", "expires_at", "timestamp with time zone", False, None),
    ("auth_tokens", "revoked_at", "timestamp with time zone", False, None),
    ("auth_tokens", "last_used_at", "timestamp with time zone", False, None),
    ("auth_tokens", "token_version", "integer", True, "0"),
    ("auth_tokens", "lookup_digest", "text", False, None),
    ("auth_tokens", "revision", "bigint", True, "0"),
    ("audit_events", "audit_id", "bigint", True, "@owned_sequence_nextval"),
    ("audit_events", "event_type", "text", True, None),
    ("audit_events", "outcome", "text", True, None),
    ("audit_events", "tenant_id", "text", True, None),
    ("audit_events", "subject", "text", True, None),
    ("audit_events", "resource", "text", True, None),
    ("audit_events", "details", "jsonb", True, "'{}'::jsonb"),
    ("audit_events", "created_at", "timestamp with time zone", True, "now()"),
    ("model_registry", "model_id", "text", True, None),
    ("model_registry", "tenant_id", "text", True, "'standalone'::text"),
    ("model_registry", "path", "text", True, None),
    ("model_registry", "valid", "boolean", True, None),
    ("model_registry", "approved", "boolean", True, None),
    ("model_registry", "errors", "jsonb", True, "'[]'::jsonb"),
    ("model_registry", "provenance", "jsonb", False, None),
    ("model_registry", "engine_family", "text", False, None),
    ("model_registry", "license", "text", False, None),
    ("model_registry", "vram_profile", "text", False, None),
    ("model_registry", "cache_location", "text", False, None),
    ("model_registry", "quality_evidence_ref", "text", False, None),
    ("model_registry", "lifecycle_state", "text", True, "'candidate'::text"),
    ("model_registry", "lifecycle_version", "bigint", True, "0"),
    ("model_registry", "updated_at", "timestamp with time zone", True, "now()"),
    ("current_model_state", "model_id", "text", True, None),
    ("current_model_state", "tenant_id", "text", True, "'standalone'::text"),
    ("current_model_state", "state", "text", True, None),
    ("current_model_state", "worker_id", "text", False, None),
    ("current_model_state", "model_profile", "text", False, None),
    ("current_model_state", "loaded_at", "timestamp with time zone", False, None),
    ("current_model_state", "updated_at", "timestamp with time zone", True, "now()"),
    ("current_model_state", "metadata", "jsonb", True, "'{}'::jsonb"),
    (
        "model_registry_transition_audit",
        "transition_id",
        "bigint",
        True,
        "@owned_sequence_nextval",
    ),
    ("model_registry_transition_audit", "tenant_id", "text", True, None),
    ("model_registry_transition_audit", "model_id", "text", True, None),
    ("model_registry_transition_audit", "action", "text", True, None),
    ("model_registry_transition_audit", "from_state", "text", True, None),
    ("model_registry_transition_audit", "to_state", "text", True, None),
    ("model_registry_transition_audit", "actor", "text", True, None),
    ("model_registry_transition_audit", "reference", "text", True, None),
    ("model_registry_transition_audit", "reason", "text", True, None),
    (
        "model_registry_transition_audit",
        "lifecycle_version",
        "bigint",
        True,
        None,
    ),
    (
        "model_registry_transition_audit",
        "created_at",
        "timestamp with time zone",
        True,
        "now()",
    ),
    ("evidence_bundles", "job_id", "text", True, None),
    ("evidence_bundles", "evidence_bundle", "jsonb", True, None),
    ("evidence_bundles", "created_at", "timestamp with time zone", True, "now()"),
    (
        "translation_outbox",
        "outbox_id",
        "bigint",
        True,
        "@owned_sequence_nextval",
    ),
    ("translation_outbox", "aggregate_type", "text", True, None),
    ("translation_outbox", "aggregate_id", "text", True, None),
    ("translation_outbox", "event_type", "text", True, None),
    ("translation_outbox", "payload", "jsonb", True, None),
    ("translation_outbox", "status", "text", True, "'pending'::text"),
    ("translation_outbox", "publish_attempts", "integer", True, "0"),
    ("translation_outbox", "claimed_at", "timestamp with time zone", False, None),
    ("translation_outbox", "claimed_by", "text", False, None),
    ("translation_outbox", "claim_token", "text", False, None),
    ("translation_outbox", "created_at", "timestamp with time zone", True, "now()"),
    ("translation_outbox", "published_at", "timestamp with time zone", False, None),
    ("translation_outbox", "last_error", "jsonb", False, None),
    ("translation_segment_results", "job_id", "text", True, None),
    ("translation_segment_results", "segment_id", "text", True, None),
    ("translation_segment_results", "idempotency_key", "text", True, None),
    ("translation_segment_results", "message", "jsonb", True, None),
    (
        "translation_segment_results",
        "created_at",
        "timestamp with time zone",
        True,
        "now()",
    ),
    ("translation_reassemblies", "job_id", "text", True, None),
    ("translation_reassemblies", "idempotency_key", "text", True, None),
    ("translation_reassemblies", "payload", "jsonb", True, None),
    (
        "translation_reassemblies",
        "completed_at",
        "timestamp with time zone",
        True,
        "now()",
    ),
    (
        "translation_dead_letters",
        "dead_letter_id",
        "bigint",
        True,
        "@owned_sequence_nextval",
    ),
    ("translation_dead_letters", "work_id", "text", True, None),
    ("translation_dead_letters", "job_id", "text", True, None),
    ("translation_dead_letters", "payload", "jsonb", True, None),
    ("translation_dead_letters", "error", "jsonb", True, None),
    ("translation_dead_letters", "attempts", "integer", True, None),
    ("translation_dead_letters", "worker_id", "text", True, None),
    (
        "translation_dead_letters",
        "created_at",
        "timestamp with time zone",
        True,
        "now()",
    ),
    ("tenant_policy_versions", "tenant_id", "text", True, None),
    ("tenant_policy_versions", "record_version", "integer", True, None),
    ("tenant_policy_versions", "content", "jsonb", True, None),
    ("tenant_policy_versions", "content_sha256", "text", True, None),
    ("tenant_policy_versions", "created_by", "text", True, None),
    (
        "tenant_policy_versions",
        "created_at",
        "timestamp with time zone",
        True,
        None,
    ),
    ("tenant_policy_versions", "reference", "text", True, None),
    ("glossary_versions", "tenant_id", "text", True, None),
    ("glossary_versions", "glossary_id", "text", True, None),
    ("glossary_versions", "record_version", "integer", True, None),
    ("glossary_versions", "content", "jsonb", True, None),
    ("glossary_versions", "content_sha256", "text", True, None),
    ("glossary_versions", "created_by", "text", True, None),
    (
        "glossary_versions",
        "created_at",
        "timestamp with time zone",
        True,
        None,
    ),
    ("glossary_versions", "reference", "text", True, None),
    ("instruction_set_versions", "tenant_id", "text", True, None),
    ("instruction_set_versions", "instruction_set_id", "text", True, None),
    ("instruction_set_versions", "record_version", "integer", True, None),
    ("instruction_set_versions", "content", "jsonb", True, None),
    ("instruction_set_versions", "content_sha256", "text", True, None),
    ("instruction_set_versions", "created_by", "text", True, None),
    (
        "instruction_set_versions",
        "created_at",
        "timestamp with time zone",
        True,
        None,
    ),
    ("instruction_set_versions", "reference", "text", True, None),
    (
        "translation_review_decisions",
        "sequence_id",
        "bigint",
        True,
        "@owned_sequence_nextval",
    ),
    ("translation_review_decisions", "review_id", "text", True, None),
    ("translation_review_decisions", "tenant_id", "text", True, None),
    ("translation_review_decisions", "job_id", "text", True, None),
    ("translation_review_decisions", "decision", "text", True, None),
    ("translation_review_decisions", "reviewer", "text", True, None),
    ("translation_review_decisions", "display_name", "text", False, None),
    ("translation_review_decisions", "notes", "text", True, "''::text"),
    (
        "translation_review_decisions",
        "created_at",
        "timestamp with time zone",
        True,
        None,
    ),
    ("translation_review_decisions", "reference", "text", True, None),
    ("translation_review_decisions", "result_ref", "text", False, None),
    ("translation_review_decisions", "result_content_sha256", "text", False, None),
    ("translation_review_decisions", "content_sha256", "text", True, None),
)

# Trigger catalog: (table, name, events, for_each, function_name)
# events is a frozenset of PostgreSQL event labels used for tgtype checks.
_CATALOG_IMMUTABLE_TRIGGERS: tuple[tuple[str, str, frozenset[str], str, str], ...] = (
    (
        "tenant_policy_versions",
        "tenant_policy_versions_immutable",
        frozenset({"UPDATE", "DELETE"}),
        "ROW",
        "edc_reject_immutable_record_mutation",
    ),
    (
        "glossary_versions",
        "glossary_versions_immutable",
        frozenset({"UPDATE", "DELETE"}),
        "ROW",
        "edc_reject_immutable_record_mutation",
    ),
    (
        "instruction_set_versions",
        "instruction_set_versions_immutable",
        frozenset({"UPDATE", "DELETE"}),
        "ROW",
        "edc_reject_immutable_record_mutation",
    ),
    (
        "translation_review_decisions",
        "translation_review_decisions_immutable",
        frozenset({"UPDATE", "DELETE"}),
        "ROW",
        "edc_reject_immutable_record_mutation",
    ),
    (
        "tenant_policy_versions",
        "tenant_policy_versions_no_truncate",
        frozenset({"TRUNCATE"}),
        "STATEMENT",
        "edc_reject_immutable_ledger_truncate",
    ),
    (
        "glossary_versions",
        "glossary_versions_no_truncate",
        frozenset({"TRUNCATE"}),
        "STATEMENT",
        "edc_reject_immutable_ledger_truncate",
    ),
    (
        "instruction_set_versions",
        "instruction_set_versions_no_truncate",
        frozenset({"TRUNCATE"}),
        "STATEMENT",
        "edc_reject_immutable_ledger_truncate",
    ),
    (
        "translation_review_decisions",
        "translation_review_decisions_no_truncate",
        frozenset({"TRUNCATE"}),
        "STATEMENT",
        "edc_reject_immutable_ledger_truncate",
    ),
)

# Protective reject functions: (proname, exact pg_get_functiondef body after
# stripping "<current_schema>." qualification). CREATE OR REPLACE same-name
# pass-through / no-op bodies must fail the catalog postcondition.
_CATALOG_REJECT_FUNCTIONS: tuple[tuple[str, str], ...] = (
    (
        "edc_reject_immutable_record_mutation",
        "CREATE OR REPLACE FUNCTION edc_reject_immutable_record_mutation()\n"
        " RETURNS trigger\n"
        " LANGUAGE plpgsql\n"
        " AS $function$\n"
        "BEGIN\n"
        "    RAISE EXCEPTION 'immutable ledger rows cannot be updated or deleted'\n"
        "        USING ERRCODE = '55000';\n"
        "END;\n"
        "$function$\n",
    ),
    (
        "edc_reject_immutable_ledger_truncate",
        "CREATE OR REPLACE FUNCTION edc_reject_immutable_ledger_truncate()\n"
        " RETURNS trigger\n"
        " LANGUAGE plpgsql\n"
        " AS $function$\n"
        "BEGIN\n"
        "    RAISE EXCEPTION 'immutable ledger tables cannot be truncated'\n"
        "        USING ERRCODE = '55000';\n"
        "END;\n"
        "$function$\n",
    ),
)

# CHECK constraints: (table, name, pg_get_constraintdef expression).
# Expressions match PostgreSQL 16's normalized form from embedded migrations
# (ANY arrays, ::text casts, explicit null checks). Whitespace/case are
# collapsed at compare time; CHECK(TRUE) never matches these expressions.
_CATALOG_CHECK_CONSTRAINTS: tuple[tuple[str, str, str], ...] = (
    (
        "translation_work_queue",
        "translation_work_queue_lease_consistency",
        "CHECK ((((status = 'running'::text) AND (lease_token IS NOT NULL) AND "
        "(btrim(lease_token) <> ''::text) AND (lease_generation > 0) AND "
        "(lease_expires_at IS NOT NULL) AND (locked_by IS NOT NULL) AND "
        "(btrim(locked_by) <> ''::text)) OR ((status IS DISTINCT FROM 'running'::text) "
        "AND (lease_token IS NULL) AND (lease_expires_at IS NULL))))",
    ),
    (
        "auth_tokens",
        "auth_tokens_token_version_lookup_check",
        "CHECK ((((token_version = 0) AND (lookup_digest IS NULL)) OR ("
        "(token_version = 1) AND "
        "(lookup_digest ~ '^[0-9a-f]{64}$'::text))))",
    ),
    (
        "auth_tokens",
        "auth_tokens_revision_check",
        "CHECK ((revision >= 0))",
    ),
    # Migration 005 governance version ledgers.
    (
        "tenant_policy_versions",
        "tenant_policy_versions_record_version_check",
        "CHECK ((record_version > 0))",
    ),
    (
        "tenant_policy_versions",
        "tenant_policy_versions_content_sha256_check",
        "CHECK ((content_sha256 ~ '^[0-9a-f]{64}$'::text))",
    ),
    (
        "glossary_versions",
        "glossary_versions_record_version_check",
        "CHECK ((record_version > 0))",
    ),
    (
        "glossary_versions",
        "glossary_versions_content_sha256_check",
        "CHECK ((content_sha256 ~ '^[0-9a-f]{64}$'::text))",
    ),
    (
        "instruction_set_versions",
        "instruction_set_versions_record_version_check",
        "CHECK ((record_version > 0))",
    ),
    (
        "instruction_set_versions",
        "instruction_set_versions_content_sha256_check",
        "CHECK ((content_sha256 ~ '^[0-9a-f]{64}$'::text))",
    ),
    # Migration 005 review decision CHECKs.
    (
        "translation_review_decisions",
        "translation_review_decisions_decision_check",
        "CHECK ((decision = ANY (ARRAY["
        "'needs_review'::text, 'approved'::text, 'rejected'::text, "
        "'changes_requested'::text, 'certified'::text, "
        "'certification_revoked'::text])))",
    ),
    (
        "translation_review_decisions",
        "translation_review_decisions_certified_result_binding",
        "CHECK (((decision <> 'certified'::text) OR ("
        "(result_ref IS NOT NULL) AND (btrim(result_ref) <> ''::text) AND "
        "(result_content_sha256 IS NOT NULL) AND "
        "(result_content_sha256 ~ '^[0-9a-f]{64}$'::text)"
        ")))",
    ),
    (
        "translation_review_decisions",
        "translation_review_decisions_result_binding_pair",
        # Exact pg_get_constraintdef() form on PG16 (live catalog dump).
        "CHECK ((((result_ref IS NULL) AND (result_content_sha256 IS NULL)) OR ("
        "(result_ref IS NOT NULL) AND (btrim(result_ref) <> ''::text) AND "
        "(result_content_sha256 IS NOT NULL) AND "
        "(result_content_sha256 ~ '^[0-9a-f]{64}$'::text))))",
    ),
    (
        "translation_review_decisions",
        "translation_review_decisions_content_sha256_check",
        "CHECK ((content_sha256 ~ '^[0-9a-f]{64}$'::text))",
    ),
    # Migration 004 model_registry CHECKs (exact pg_get_constraintdef on PG16).
    (
        "model_registry",
        "model_registry_tenant_model_nonempty",
        "CHECK (((btrim(tenant_id) <> ''::text) AND " "(btrim(model_id) <> ''::text)))",
    ),
    (
        "model_registry",
        "model_registry_lifecycle_state_check",
        "CHECK ((lifecycle_state = ANY (ARRAY["
        "'candidate'::text, 'approved'::text, 'active'::text, "
        "'revoked'::text])))",
    ),
    (
        "model_registry",
        "model_registry_lifecycle_version_check",
        "CHECK ((lifecycle_version >= 0))",
    ),
    (
        "model_registry",
        "model_registry_approved_state_check",
        "CHECK (((approved AND (lifecycle_state = ANY (ARRAY["
        "'approved'::text, 'active'::text]))) OR "
        "((NOT approved) AND (lifecycle_state = ANY (ARRAY["
        "'candidate'::text, 'revoked'::text])))))",
    ),
)


def _normalize_catalog_sql_fragment(expression: str) -> str:
    """Collapse whitespace and case for semantic catalog SQL comparison."""

    return "".join(expression.lower().split())


def _normalize_check_constraint_expression(expression: str) -> str:
    """Collapse whitespace and case for semantic CHECK comparison."""

    return _normalize_catalog_sql_fragment(expression)


def _trigger_tgtype_predicates(events: frozenset[str], for_each: str) -> list[str]:
    """Build SQL predicates that enforce exact trigger operation/level bits.

    PostgreSQL tgtype bit layout (see catalog-pg-trigger):
      0=ROW, 1=BEFORE, 2=INSERT, 3=DELETE, 4=UPDATE, 5=TRUNCATE, 6=INSTEAD
    """

    predicates = [
        # BEFORE only (not AFTER / INSTEAD OF)
        "(t.tgtype & 2) <> 0",
        "(t.tgtype & 64) = 0",
    ]
    if for_each == "ROW":
        predicates.append("(t.tgtype & 1) <> 0")
    elif for_each == "STATEMENT":
        predicates.append("(t.tgtype & 1) = 0")
    else:
        raise ValueError(f"unsupported trigger for_each: {for_each!r}")
    event_bits = {
        "INSERT": 4,
        "DELETE": 8,
        "UPDATE": 16,
        "TRUNCATE": 32,
    }
    for event, bit in event_bits.items():
        if event in events:
            predicates.append(f"(t.tgtype & {bit}) <> 0")
        else:
            predicates.append(f"(t.tgtype & {bit}) = 0")
    return predicates


_CATALOG_PRIMARY_KEYS = {
    "edc_schema_migrations": ("version",),
    "translation_jobs": ("job_id",),
    "translation_work_queue": ("work_id",),
    "translation_results": ("job_id",),
    "auth_tokens": ("token_id",),
    "audit_events": ("audit_id",),
    "model_registry": ("tenant_id", "model_id"),
    "current_model_state": ("tenant_id", "model_id"),
    "model_registry_transition_audit": ("transition_id",),
    "evidence_bundles": ("job_id",),
    "translation_outbox": ("outbox_id",),
    "translation_segment_results": ("job_id", "segment_id"),
    "translation_reassemblies": ("job_id",),
    "translation_dead_letters": ("dead_letter_id",),
    "tenant_policy_versions": ("tenant_id", "record_version"),
    "glossary_versions": ("tenant_id", "glossary_id", "record_version"),
    "instruction_set_versions": (
        "tenant_id",
        "instruction_set_id",
        "record_version",
    ),
    "translation_review_decisions": ("sequence_id",),
}

_CATALOG_FOREIGN_KEYS = (
    ("translation_work_queue", ("job_id",), "translation_jobs", ("job_id",), "c"),
    ("translation_results", ("job_id",), "translation_jobs", ("job_id",), "c"),
    (
        "current_model_state",
        ("tenant_id", "model_id"),
        "model_registry",
        ("tenant_id", "model_id"),
        "c",
    ),
    (
        "model_registry_transition_audit",
        ("tenant_id", "model_id"),
        "model_registry",
        ("tenant_id", "model_id"),
        "r",
    ),
    ("evidence_bundles", ("job_id",), "translation_jobs", ("job_id",), "c"),
    (
        "translation_segment_results",
        ("job_id",),
        "translation_jobs",
        ("job_id",),
        "c",
    ),
    (
        "translation_reassemblies",
        ("job_id",),
        "translation_jobs",
        ("job_id",),
        "c",
    ),
    (
        "translation_dead_letters",
        ("job_id",),
        "translation_jobs",
        ("job_id",),
        "c",
    ),
    (
        "translation_review_decisions",
        ("job_id",),
        "translation_jobs",
        ("job_id",),
        "r",
    ),
)

_CATALOG_INDEXES = (
    (
        "idx_translation_work_queue_claim",
        "translation_work_queue",
        ("status", "priority", "available_at", "created_at"),
        (False, True, False, False),
    ),
    ("idx_translation_work_queue_job", "translation_work_queue", ("job_id",), (False,)),
    ("idx_auth_tokens_tenant", "auth_tokens", ("tenant_id",), (False,)),
    (
        "idx_audit_events_tenant_created",
        "audit_events",
        ("tenant_id", "created_at"),
        (False, True),
    ),
    (
        "idx_translation_outbox_pending",
        "translation_outbox",
        ("status", "created_at"),
        (False, False),
    ),
    (
        "idx_translation_dead_letters_job",
        "translation_dead_letters",
        ("job_id", "created_at"),
        (False, False),
    ),
    (
        "idx_translation_jobs_tenant_created",
        "translation_jobs",
        ("tenant_id", "created_at", "job_id"),
        (False, True, False),
    ),
    (
        "idx_translation_jobs_status_updated",
        "translation_jobs",
        ("status", "updated_at", "job_id"),
        (False, False, False),
    ),
    (
        "idx_auth_tokens_tenant_expiry",
        "auth_tokens",
        ("tenant_id", "expires_at", "token_id"),
        (False, False, False),
    ),
    (
        "idx_translation_outbox_status_created",
        "translation_outbox",
        ("status", "created_at", "outbox_id"),
        (False, False, False),
    ),
    (
        "idx_tenant_policy_versions_latest",
        "tenant_policy_versions",
        ("tenant_id", "record_version"),
        (False, True),
    ),
    (
        "idx_glossary_versions_latest",
        "glossary_versions",
        ("tenant_id", "glossary_id", "record_version"),
        (False, False, True),
    ),
    (
        "idx_instruction_set_versions_latest",
        "instruction_set_versions",
        ("tenant_id", "instruction_set_id", "record_version"),
        (False, False, True),
    ),
    (
        "idx_translation_review_decisions_job",
        "translation_review_decisions",
        ("tenant_id", "job_id", "sequence_id"),
        (False, False, False),
    ),
    (
        "idx_model_registry_tenant_state",
        "model_registry",
        ("tenant_id", "lifecycle_state", "model_id"),
        (False, False, False),
    ),
    (
        "idx_model_transition_tenant_model_created",
        "model_registry_transition_audit",
        ("tenant_id", "model_id", "created_at", "transition_id"),
        (False, False, False, False),
    ),
)

_CATALOG_UNIQUE_INDEXES = (
    ("uq_auth_tokens_lookup_digest", "auth_tokens", ("lookup_digest",)),
)


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _text_array(values: tuple[str, ...]) -> str:
    return "ARRAY[" + ", ".join(_sql_literal(value) for value in values) + "]"


def _bool_array(values: tuple[bool, ...]) -> str:
    return "ARRAY[" + ", ".join("true" if value else "false" for value in values) + "]"


def _render_catalog_postcondition_sql() -> str:
    checks: list[str] = []
    tables = tuple(dict.fromkeys(table for table, *_ in _CATALOG_COLUMNS))
    for table in tables:
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_class WHERE oid = "
            f"to_regclass({_sql_literal(table)}) AND relkind IN ('r', 'p')) THEN "
            f"RAISE EXCEPTION 'schema postcondition failed: table {table}'; END IF;"
        )
    for table, column, data_type, not_null, default_fragment in _CATALOG_COLUMNS:
        default_check = "d.adbin IS NULL"
        if default_fragment == "@owned_sequence_nextval":
            default_check = (
                "d.adbin IS NOT NULL AND "
                "pg_get_expr(d.adbin, d.adrelid) ~ "
                "'^nextval\\(''.+''::regclass\\)$' AND "
                "(SELECT count(*) FROM pg_depend default_dependency "
                "JOIN pg_class sequence_class ON sequence_class.oid = "
                "default_dependency.refobjid AND sequence_class.relkind = 'S' "
                "JOIN pg_depend ownership ON ownership.classid = 'pg_class'::regclass "
                "AND ownership.objid = sequence_class.oid "
                "AND ownership.refclassid = 'pg_class'::regclass "
                "AND ownership.refobjid = a.attrelid "
                "AND ownership.refobjsubid = a.attnum "
                "AND ownership.deptype IN ('a', 'i') "
                "WHERE default_dependency.classid = 'pg_attrdef'::regclass "
                "AND default_dependency.objid = d.oid "
                "AND default_dependency.refclassid = 'pg_class'::regclass "
                "AND default_dependency.deptype = 'n') = 1"
            )
        elif default_fragment is not None:
            default_check = (
                "d.adbin IS NOT NULL AND pg_get_expr(d.adbin, d.adrelid) = "
                f"{_sql_literal(default_fragment)}"
            )
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_attribute a "
            "LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum "
            f"WHERE a.attrelid = to_regclass({_sql_literal(table)}) "
            f"AND a.attname = {_sql_literal(column)} AND a.attnum > 0 "
            "AND NOT a.attisdropped "
            f"AND format_type(a.atttypid, a.atttypmod) = {_sql_literal(data_type)} "
            f"AND a.attnotnull = {'true' if not_null else 'false'} "
            f"AND {default_check}) THEN RAISE EXCEPTION "
            f"'schema postcondition failed: column {table}.{column}'; END IF;"
        )
    for table, primary_key_columns in _CATALOG_PRIMARY_KEYS.items():
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.contype = 'p' "
            f"AND c.conrelid = to_regclass({_sql_literal(table)}) AND "
            "c.convalidated AND NOT c.condeferrable AND "
            "ARRAY(SELECT a.attname::text FROM unnest(c.conkey::smallint[]) "
            "WITH ORDINALITY AS key(attnum, position) JOIN pg_attribute a "
            "ON a.attrelid = c.conrelid AND a.attnum = key.attnum "
            f"ORDER BY key.position) = {_text_array(primary_key_columns)}) "
            "THEN RAISE EXCEPTION "
            f"'schema postcondition failed: primary key {table}'; END IF;"
        )
    for table, columns, ref_table, ref_columns, delete_action in _CATALOG_FOREIGN_KEYS:
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.contype = 'f' "
            f"AND c.conrelid = to_regclass({_sql_literal(table)}) "
            f"AND c.confrelid = to_regclass({_sql_literal(ref_table)}) "
            f"AND c.confdeltype = '{delete_action}' AND c.confupdtype = 'a' "
            "AND c.confmatchtype = 's' AND c.convalidated AND NOT c.condeferrable AND "
            "ARRAY(SELECT a.attname::text FROM unnest(c.conkey::smallint[]) "
            "WITH ORDINALITY AS key(attnum, position) JOIN pg_attribute a "
            "ON a.attrelid = c.conrelid AND a.attnum = key.attnum "
            f"ORDER BY key.position) = {_text_array(columns)} AND "
            "ARRAY(SELECT a.attname::text FROM unnest(c.confkey::smallint[]) "
            "WITH ORDINALITY AS key(attnum, position) JOIN pg_attribute a "
            "ON a.attrelid = c.confrelid AND a.attnum = key.attnum "
            f"ORDER BY key.position) = {_text_array(ref_columns)}) THEN "
            "RAISE EXCEPTION 'schema postcondition failed: foreign key "
            f"{table}.{','.join(columns)}'; "
            "END IF;"
        )
    for index, table, index_columns, descending in _CATALOG_INDEXES:
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_index i "
            "JOIN pg_class index_class ON index_class.oid = i.indexrelid "
            "JOIN pg_am access_method ON access_method.oid = index_class.relam "
            "WHERE i.indexrelid = "
            f"to_regclass({_sql_literal(index)}) AND i.indrelid = "
            f"to_regclass({_sql_literal(table)}) AND i.indisvalid AND i.indisready "
            "AND access_method.amname = 'btree' "
            f"AND i.indnkeyatts = {len(index_columns)} "
            f"AND i.indnatts = {len(index_columns)} AND NOT i.indisunique "
            "AND i.indpred IS NULL AND i.indexprs IS NULL AND "
            "ARRAY(SELECT a.attname::text FROM unnest(i.indkey::smallint[]) "
            "WITH ORDINALITY AS key(attnum, position) JOIN pg_attribute a "
            "ON a.attrelid = i.indrelid AND a.attnum = key.attnum "
            f"ORDER BY key.position) = {_text_array(index_columns)} AND "
            "ARRAY(SELECT (option & 1) = 1 FROM unnest(i.indoption::smallint[]) "
            "WITH ORDINALITY AS item(option, position) ORDER BY item.position) = "
            f"{_bool_array(descending)} AND "
            "ARRAY(SELECT (option & 2) = 2 FROM unnest(i.indoption::smallint[]) "
            "WITH ORDINALITY AS item(option, position) ORDER BY item.position) = "
            f"{_bool_array(descending)}) THEN RAISE EXCEPTION "
            f"'schema postcondition failed: index {index}'; END IF;"
        )
    for index, table, index_columns in _CATALOG_UNIQUE_INDEXES:
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_index i "
            "JOIN pg_class index_class ON index_class.oid = i.indexrelid "
            "JOIN pg_am access_method ON access_method.oid = index_class.relam "
            "WHERE i.indexrelid = "
            f"to_regclass({_sql_literal(index)}) AND i.indrelid = "
            f"to_regclass({_sql_literal(table)}) AND i.indisvalid AND i.indisready "
            "AND access_method.amname = 'btree' "
            f"AND i.indnkeyatts = {len(index_columns)} "
            f"AND i.indnatts = {len(index_columns)} AND i.indisunique "
            "AND i.indpred IS NULL AND i.indexprs IS NULL AND "
            "ARRAY(SELECT a.attname::text FROM unnest(i.indkey::smallint[]) "
            "WITH ORDINALITY AS key(attnum, position) JOIN pg_attribute a "
            "ON a.attrelid = i.indrelid AND a.attnum = key.attnum "
            f"ORDER BY key.position) = {_text_array(index_columns)}) THEN "
            "RAISE EXCEPTION "
            f"'schema postcondition failed: unique index {index}'; END IF;"
        )
    for function_name, expected_definition in _CATALOG_REJECT_FUNCTIONS:
        expected_normalized = _normalize_catalog_sql_fragment(expected_definition)
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = current_schema() "
            f"AND p.proname = {_sql_literal(function_name)} "
            "AND p.prorettype = 'trigger'::regtype "
            "AND p.pronargs = 0 "
            # Compare protective body via pg_get_functiondef; strip the
            # search_path schema qualifier so disposable schemas still match.
            "AND lower(regexp_replace("
            "replace(pg_get_functiondef(p.oid), current_schema() || '.', ''), "
            "'\\s+', '', 'g')) "
            f"= {_sql_literal(expected_normalized)}) THEN "
            "RAISE EXCEPTION 'schema postcondition failed: reject function "
            f"{function_name}'; END IF;"
        )
    for (
        table,
        trigger_name,
        events,
        for_each,
        function_name,
    ) in _CATALOG_IMMUTABLE_TRIGGERS:
        tgtype_predicates = " AND ".join(_trigger_tgtype_predicates(events, for_each))
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_trigger t "
            "JOIN pg_class c ON c.oid = t.tgrelid "
            "JOIN pg_proc p ON p.oid = t.tgfoid "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE NOT t.tgisinternal "
            # Normal-origin / always only. Disabled (D) and replica-only (R)
            # are not protective for ordinary sessions.
            "AND t.tgenabled IN ('O', 'A') "
            # Unconditional: WHEN (false) stores a non-NULL tgqual and must fail.
            "AND t.tgqual IS NULL "
            f"AND c.oid = to_regclass({_sql_literal(table)}) "
            f"AND t.tgname = {_sql_literal(trigger_name)} "
            f"AND p.proname = {_sql_literal(function_name)} "
            "AND n.nspname = current_schema() "
            f"AND {tgtype_predicates}) THEN "
            "RAISE EXCEPTION 'schema postcondition failed: immutability trigger "
            f"{table}.{trigger_name}'; END IF;"
        )
    for table, constraint_name, expected_expression in _CATALOG_CHECK_CONSTRAINTS:
        expected_normalized = _normalize_check_constraint_expression(
            expected_expression
        )
        checks.append(
            "IF NOT EXISTS (SELECT 1 FROM pg_constraint c "
            "WHERE c.contype = 'c' AND c.convalidated AND NOT c.condeferrable "
            f"AND c.conrelid = to_regclass({_sql_literal(table)}) "
            f"AND c.conname = {_sql_literal(constraint_name)} "
            # Reject name-only matches that are CHECK (TRUE) or any other drift.
            "AND lower(regexp_replace(pg_get_constraintdef(c.oid), '\\s+', '', 'g')) "
            f"= {_sql_literal(expected_normalized)}) THEN "
            "RAISE EXCEPTION 'schema postcondition failed: check constraint "
            f"{table}.{constraint_name}'; END IF;"
        )
    return "DO $$ BEGIN\n    " + "\n    ".join(checks) + "\nEND $$;"


CATALOG_POSTCONDITION_SQL = _render_catalog_postcondition_sql()


INSERT_TRANSLATION_JOB_SQL = """
INSERT INTO translation_jobs (
    job_id, document_id, status, target_language, provider_id, tenant_id, metadata
)
VALUES (
    %(job_id)s,
    %(document_id)s,
    'queued',
    %(target_language)s,
    %(provider_id)s,
    %(tenant_id)s,
    %(metadata)s::jsonb
)
RETURNING job_id, status, document_id, target_language, provider_id,
          created_at, updated_at, completed_at, metadata, error, result_ref;
""".strip()


INSERT_TRANSLATION_JOB_IDEMPOTENT_SQL = """
INSERT INTO translation_jobs (
    job_id, document_id, status, target_language, provider_id, tenant_id, metadata
)
VALUES (
    %(job_id)s,
    %(document_id)s,
    'queued',
    %(target_language)s,
    %(provider_id)s,
    %(tenant_id)s,
    %(metadata)s::jsonb
)
ON CONFLICT (job_id) DO NOTHING
RETURNING job_id, status, document_id, target_language, provider_id,
          created_at, updated_at, completed_at, metadata, error, result_ref;
""".strip()


ENQUEUE_WORK_ITEM_SQL = """
INSERT INTO translation_work_queue (
    work_id, job_id, status, priority, payload
)
VALUES (
    %(work_id)s,
    %(job_id)s,
    'queued',
    %(priority)s,
    %(payload)s::jsonb
)
RETURNING work_id, job_id, payload, attempts;
""".strip()


GET_WORK_ITEM_BY_WORK_ID_SQL = """
SELECT work_id, job_id, payload
FROM translation_work_queue
WHERE work_id = %(work_id)s;
""".strip()


GET_TRANSLATION_JOB_SQL = """
SELECT job_id, status, document_id, target_language, provider_id,
       created_at, updated_at, completed_at, metadata, error, result_ref
FROM translation_jobs
WHERE job_id = %(job_id)s;
""".strip()


GET_TRANSLATION_JOB_FOR_TENANT_SQL = """
SELECT job_id, status, document_id, target_language, provider_id,
       created_at, updated_at, completed_at, metadata, error, result_ref
FROM translation_jobs
WHERE job_id = %(job_id)s AND tenant_id = %(tenant_id)s;
""".strip()


LIST_TRANSLATION_JOBS_SQL = """
SELECT job_id, status, document_id, target_language, provider_id,
       created_at, updated_at, completed_at, metadata, error, result_ref
FROM translation_jobs
ORDER BY created_at, job_id;
""".strip()


LIST_TRANSLATION_JOBS_BY_TENANT_SQL = """
SELECT job_id, status, document_id, target_language, provider_id,
       created_at, updated_at, completed_at, metadata, error, result_ref
FROM translation_jobs
WHERE tenant_id = %(tenant_id)s
ORDER BY created_at, job_id;
""".strip()


MARK_JOB_RUNNING_SQL = """
UPDATE translation_jobs
SET status = 'running',
    updated_at = now()
WHERE job_id = %(job_id)s
  AND status NOT IN ('succeeded', 'failed')
RETURNING job_id, status, document_id, target_language, provider_id,
          created_at, updated_at, completed_at, metadata, error, result_ref;
""".strip()


MARK_JOB_SUCCEEDED_SQL = """
UPDATE translation_jobs
SET status = 'succeeded',
    updated_at = now(),
    completed_at = now(),
    error = NULL,
    result_ref = %(result_ref)s
WHERE job_id = %(job_id)s
  AND status <> 'failed'
RETURNING job_id, status, document_id, target_language, provider_id,
          created_at, updated_at, completed_at, metadata, error, result_ref;
""".strip()


MARK_JOB_FAILED_SQL = """
UPDATE translation_jobs
SET status = 'failed',
    updated_at = now(),
    completed_at = now(),
    error = %(error)s::jsonb
WHERE job_id = %(job_id)s
  AND status NOT IN ('succeeded', 'failed')
RETURNING job_id, status, document_id, target_language, provider_id,
          created_at, updated_at, completed_at, metadata, error, result_ref;
""".strip()


CLAIM_WORK_SQL = """
WITH next_work AS (
    SELECT work_id
    FROM translation_work_queue
    WHERE (
        status = 'queued'
        AND available_at <= clock_timestamp()
        AND attempts < %(max_attempts)s
    )
    OR (
        status = 'running'
        AND lease_expires_at IS NOT NULL
        AND lease_expires_at < clock_timestamp()
        AND attempts < %(max_attempts)s
    )
    ORDER BY priority DESC, created_at
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
UPDATE translation_work_queue q
SET status = 'running',
    locked_by = %(worker_id)s,
    locked_at = clock_timestamp(),
    lease_token = %(lease_token)s,
    lease_generation = lease_generation + 1,
    lease_expires_at = clock_timestamp()
        + make_interval(secs => %(lease_ttl_seconds)s),
    attempts = attempts + 1,
    updated_at = clock_timestamp()
FROM next_work
WHERE q.work_id = next_work.work_id
RETURNING q.work_id, q.job_id, q.payload, q.attempts,
          q.lease_token, q.lease_generation, q.lease_expires_at, q.locked_by;
""".strip()


RENEW_WORK_LEASE_SQL = """
UPDATE translation_work_queue
SET lease_expires_at = clock_timestamp()
        + make_interval(secs => %(lease_ttl_seconds)s),
    locked_at = clock_timestamp(),
    updated_at = clock_timestamp()
WHERE work_id = %(work_id)s
  AND status = 'running'
  AND locked_by = %(worker_id)s
  AND lease_token = %(lease_token)s
  AND lease_generation = %(lease_generation)s
RETURNING work_id, lease_token, lease_generation, lease_expires_at;
""".strip()


MARK_WORK_SUCCEEDED_SQL = """
UPDATE translation_work_queue
SET status = 'succeeded',
    locked_by = NULL,
    locked_at = NULL,
    lease_token = NULL,
    lease_expires_at = NULL,
    updated_at = clock_timestamp()
WHERE work_id = %(work_id)s
  AND status = 'running'
  AND locked_by = %(worker_id)s
  AND lease_token = %(lease_token)s
  AND lease_generation = %(lease_generation)s
RETURNING work_id;
""".strip()


MARK_WORK_FAILED_SQL = """
UPDATE translation_work_queue
SET status = CASE
        WHEN attempts >= %(max_attempts)s THEN 'failed'
        ELSE 'queued'
    END,
    available_at = CASE
        WHEN attempts >= %(max_attempts)s THEN clock_timestamp()
        ELSE clock_timestamp() + make_interval(secs => %(retry_delay_seconds)s)
    END,
    last_error = %(error)s::jsonb,
    locked_by = NULL,
    locked_at = NULL,
    lease_token = NULL,
    lease_expires_at = NULL,
    updated_at = clock_timestamp()
WHERE work_id = %(work_id)s
  AND status = 'running'
  AND locked_by = %(worker_id)s
  AND lease_token = %(lease_token)s
  AND lease_generation = %(lease_generation)s
RETURNING status, attempts;
""".strip()


REAP_EXPIRED_MAX_ATTEMPT_WORK_SQL = """
WITH expired AS (
    SELECT work_id
    FROM translation_work_queue
    WHERE status = 'running'
      AND lease_expires_at IS NOT NULL
      AND lease_expires_at < clock_timestamp()
      AND attempts >= %(max_attempts)s
    ORDER BY lease_expires_at, created_at
    FOR UPDATE SKIP LOCKED
    LIMIT %(batch_limit)s
)
UPDATE translation_work_queue q
SET status = 'failed',
    last_error = %(error)s::jsonb,
    locked_by = NULL,
    locked_at = NULL,
    lease_token = NULL,
    lease_expires_at = NULL,
    updated_at = clock_timestamp()
FROM expired
WHERE q.work_id = expired.work_id
RETURNING q.work_id, q.job_id, q.payload, q.attempts;
""".strip()


SAVE_RESULT_SQL = """
INSERT INTO translation_results (
    job_id, document_id, status, translation_bundle, result_ref, error, metadata
)
VALUES (
    %(job_id)s,
    %(document_id)s,
    %(status)s,
    %(translation_bundle)s::jsonb,
    %(result_ref)s,
    %(error)s::jsonb,
    %(metadata)s::jsonb
)
ON CONFLICT (job_id) DO UPDATE
SET document_id = EXCLUDED.document_id,
    status = EXCLUDED.status,
    translation_bundle = EXCLUDED.translation_bundle,
    result_ref = EXCLUDED.result_ref,
    error = EXCLUDED.error,
    metadata = EXCLUDED.metadata,
    updated_at = now()
RETURNING job_id, document_id, status, result_ref, translation_bundle,
          error, metadata, created_at, updated_at;
""".strip()


GET_RESULT_SQL = """
SELECT job_id, document_id, status, result_ref, translation_bundle,
       error, metadata, created_at, updated_at
FROM translation_results
WHERE job_id = %(job_id)s;
""".strip()


LIST_RESULTS_SQL = """
SELECT job_id, document_id, status, result_ref, translation_bundle,
       error, metadata, created_at, updated_at
FROM translation_results
ORDER BY created_at, job_id;
""".strip()


SAVE_EVIDENCE_BUNDLE_SQL = """
INSERT INTO evidence_bundles (
    job_id, evidence_bundle
)
VALUES (
    %(job_id)s,
    %(evidence_bundle)s::jsonb
)
ON CONFLICT (job_id) DO UPDATE
SET evidence_bundle = EXCLUDED.evidence_bundle
WHERE evidence_bundles.evidence_bundle = EXCLUDED.evidence_bundle
RETURNING job_id, evidence_bundle, created_at;
""".strip()


GET_EVIDENCE_BUNDLE_SQL = """
SELECT job_id, evidence_bundle, created_at
FROM evidence_bundles
WHERE job_id = %(job_id)s;
""".strip()


SAVE_AUDIT_EVENT_SQL = """
INSERT INTO audit_events (
    event_type, outcome, tenant_id, subject, resource, details, created_at
)
VALUES (
    %(event_type)s,
    %(outcome)s,
    %(tenant_id)s,
    %(subject)s,
    %(resource)s,
    %(details)s::jsonb,
    to_timestamp(%(timestamp)s)
);
""".strip()


LIST_AUDIT_EVENTS_SQL = """
SELECT event_type, outcome, tenant_id, subject, resource, details,
       extract(epoch from created_at)::bigint AS timestamp
FROM audit_events
WHERE (%(tenant_id)s::text IS NULL OR tenant_id = %(tenant_id)s)
  AND (%(event_type)s::text IS NULL OR event_type = %(event_type)s)
ORDER BY created_at, audit_id;
""".strip()


SAVE_TOKEN_SQL = """
INSERT INTO auth_tokens (
    token_id, token_hash, tenant_id, scopes, created_by, created_at,
    expires_at, revoked_at, last_used_at, token_version, lookup_digest, revision
)
VALUES (
    %(token_id)s,
    %(token_hash)s,
    %(tenant_id)s,
    %(scopes)s::jsonb,
    %(created_by)s,
    to_timestamp(%(created_at)s),
    CASE WHEN %(expires_at)s::bigint IS NULL THEN NULL ELSE to_timestamp(%(expires_at)s::bigint) END,
    CASE WHEN %(revoked_at)s::bigint IS NULL THEN NULL ELSE to_timestamp(%(revoked_at)s::bigint) END,
    CASE WHEN %(last_used_at)s::bigint IS NULL THEN NULL ELSE to_timestamp(%(last_used_at)s::bigint) END,
    %(token_version)s,
    %(lookup_digest)s,
    %(revision)s
);
""".strip()


GET_TOKEN_SQL = """
SELECT token_id, token_hash, tenant_id, scopes, created_by,
       extract(epoch from created_at)::bigint AS created_at,
       extract(epoch from expires_at)::bigint AS expires_at,
       extract(epoch from revoked_at)::bigint AS revoked_at,
       extract(epoch from last_used_at)::bigint AS last_used_at,
       token_version, lookup_digest, revision
FROM auth_tokens
WHERE token_id = %(token_id)s;
""".strip()


LIST_TOKENS_SQL = """
SELECT token_id, token_hash, tenant_id, scopes, created_by,
       extract(epoch from created_at)::bigint AS created_at,
       extract(epoch from expires_at)::bigint AS expires_at,
       extract(epoch from revoked_at)::bigint AS revoked_at,
       extract(epoch from last_used_at)::bigint AS last_used_at,
       token_version, lookup_digest, revision
FROM auth_tokens
WHERE (%(tenant_id)s::text IS NULL OR tenant_id = %(tenant_id)s)
ORDER BY created_at, token_id;
""".strip()


AUTHENTICATE_TOKEN_SQL = """
SELECT token_id, token_hash, tenant_id, scopes, created_by,
       extract(epoch from created_at)::bigint AS created_at,
       extract(epoch from expires_at)::bigint AS expires_at,
       extract(epoch from revoked_at)::bigint AS revoked_at,
       extract(epoch from last_used_at)::bigint AS last_used_at,
       token_version, lookup_digest, revision
FROM auth_tokens
WHERE token_version = 1
  AND lookup_digest = %(lookup_digest)s
LIMIT 1
FOR UPDATE;
""".strip()


MARK_TOKEN_USED_SQL = """
UPDATE auth_tokens
SET last_used_at = to_timestamp(%(last_used_at)s),
    revision = revision + 1
WHERE token_id = %(token_id)s
  AND revision = %(revision)s
RETURNING token_id, revision;
""".strip()


LOCK_TOKEN_FOR_REVOCATION_SQL = """
SELECT token_id, token_hash, tenant_id, scopes, created_by,
       extract(epoch from created_at)::bigint AS created_at,
       extract(epoch from expires_at)::bigint AS expires_at,
       extract(epoch from revoked_at)::bigint AS revoked_at,
       extract(epoch from last_used_at)::bigint AS last_used_at,
       token_version, lookup_digest, revision
FROM auth_tokens
WHERE token_id = %(token_id)s
  AND tenant_id = %(tenant_id)s
FOR UPDATE;
""".strip()


REVOKE_TOKEN_SQL = """
UPDATE auth_tokens
SET revoked_at = COALESCE(revoked_at, to_timestamp(%(revoked_at)s)),
    revision = revision + 1
WHERE token_id = %(token_id)s
  AND tenant_id = %(tenant_id)s
  AND revision = %(revision)s
RETURNING token_id, token_hash, tenant_id, scopes, created_by,
          extract(epoch from created_at)::bigint AS created_at,
          extract(epoch from expires_at)::bigint AS expires_at,
          extract(epoch from revoked_at)::bigint AS revoked_at,
          extract(epoch from last_used_at)::bigint AS last_used_at,
          token_version, lookup_digest, revision;
""".strip()


SAVE_MODEL_STATUS_SQL = """
INSERT INTO model_registry (
    tenant_id, model_id, path, valid, approved, errors, provenance,
    engine_family, license, vram_profile, cache_location, quality_evidence_ref,
    lifecycle_state, lifecycle_version, updated_at
)
VALUES (
    %(tenant_id)s,
    %(model_id)s,
    %(path)s,
    %(valid)s,
    false,
    %(errors)s::jsonb,
    %(provenance)s::jsonb,
    %(engine_family)s,
    %(license)s,
    %(vram_profile)s,
    %(cache_location)s,
    %(quality_evidence_ref)s,
    'candidate',
    0,
    now()
)
ON CONFLICT (tenant_id, model_id) DO UPDATE
SET path = EXCLUDED.path,
    valid = EXCLUDED.valid,
    approved = false,
    errors = EXCLUDED.errors,
    provenance = EXCLUDED.provenance,
    engine_family = EXCLUDED.engine_family,
    license = EXCLUDED.license,
    vram_profile = EXCLUDED.vram_profile,
    cache_location = EXCLUDED.cache_location,
    quality_evidence_ref = EXCLUDED.quality_evidence_ref,
    lifecycle_state = 'candidate',
    lifecycle_version = model_registry.lifecycle_version + 1,
    updated_at = now()
WHERE model_registry.lifecycle_state = 'candidate'
RETURNING tenant_id, model_id, path, valid, approved, errors, provenance,
          engine_family, license, vram_profile, cache_location,
          quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at;
""".strip()


GET_MODEL_STATUS_SQL = """
SELECT tenant_id, model_id, path, valid, approved, errors, provenance,
       engine_family, license, vram_profile, cache_location,
       quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at
FROM model_registry
WHERE tenant_id = %(tenant_id)s AND model_id = %(model_id)s;
""".strip()


GET_MODEL_STATUS_FOR_UPDATE_SQL = """
SELECT tenant_id, model_id, path, valid, approved, errors, provenance,
       engine_family, license, vram_profile, cache_location,
       quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at
FROM model_registry
WHERE tenant_id = %(tenant_id)s AND model_id = %(model_id)s
FOR UPDATE;
""".strip()


LIST_MODEL_STATUSES_SQL = """
SELECT tenant_id, model_id, path, valid, approved, errors, provenance,
       engine_family, license, vram_profile, cache_location,
       quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at
FROM model_registry
WHERE (%(tenant_id)s::text IS NULL OR tenant_id = %(tenant_id)s)
ORDER BY tenant_id, model_id;
""".strip()


UPSERT_CURRENT_MODEL_STATE_SQL = """
INSERT INTO current_model_state (
    tenant_id, model_id, state, worker_id, model_profile, loaded_at, metadata
)
SELECT
    %(tenant_id)s,
    %(model_id)s,
    %(state)s,
    %(worker_id)s,
    %(model_profile)s,
    CASE
        WHEN %(loaded_at)s::bigint IS NULL THEN NULL
        ELSE to_timestamp(%(loaded_at)s::bigint)
    END,
    %(metadata)s::jsonb
FROM model_registry
WHERE tenant_id = %(tenant_id)s
  AND model_id = %(model_id)s
  AND valid
  AND approved
  AND lifecycle_state = 'active'
ON CONFLICT (tenant_id, model_id) DO UPDATE
SET state = EXCLUDED.state,
    worker_id = EXCLUDED.worker_id,
    model_profile = EXCLUDED.model_profile,
    loaded_at = EXCLUDED.loaded_at,
    metadata = EXCLUDED.metadata,
    updated_at = now()
RETURNING tenant_id, model_id;
""".strip()


MODEL_LIFECYCLE_TENANT_LOCK_SQL = """
SELECT pg_advisory_xact_lock(hashtext('model-lifecycle:' || %(tenant_id)s));
""".strip()


TRANSITION_MODEL_LIFECYCLE_SQL = """
UPDATE model_registry
SET lifecycle_state = %(to_state)s,
    approved = %(approved)s,
    lifecycle_version = lifecycle_version + 1,
    updated_at = now()
WHERE tenant_id = %(tenant_id)s
  AND model_id = %(model_id)s
  AND lifecycle_version = %(expected_version)s
  AND lifecycle_state = %(from_state)s
  AND (%(requires_valid)s = false OR valid)
  AND (
      %(to_state)s <> 'active'
      OR NOT EXISTS (
          SELECT 1 FROM model_registry other
          WHERE other.tenant_id = %(tenant_id)s
            AND other.model_id <> %(model_id)s
            AND other.lifecycle_state = 'active'
      )
  )
RETURNING tenant_id, model_id, path, valid, approved, errors, provenance,
          engine_family, license, vram_profile, cache_location,
          quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at;
""".strip()


ROLLBACK_DEACTIVATE_MODEL_SQL = """
UPDATE model_registry
SET lifecycle_state = 'approved',
    approved = true,
    lifecycle_version = lifecycle_version + 1,
    updated_at = now()
WHERE tenant_id = %(tenant_id)s
  AND model_id = %(active_model_id)s
  AND lifecycle_version = %(expected_active_version)s
  AND lifecycle_state = 'active'
  AND approved
  AND valid
RETURNING tenant_id, model_id, path, valid, approved, errors, provenance,
          engine_family, license, vram_profile, cache_location,
          quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at;
""".strip()


ROLLBACK_ACTIVATE_MODEL_SQL = """
UPDATE model_registry
SET lifecycle_state = 'active',
    approved = true,
    lifecycle_version = lifecycle_version + 1,
    updated_at = now()
WHERE tenant_id = %(tenant_id)s
  AND model_id = %(rollback_model_id)s
  AND lifecycle_version = %(expected_rollback_version)s
  AND lifecycle_state = 'approved'
  AND approved
  AND valid
  AND NOT EXISTS (
      SELECT 1 FROM model_registry other
      WHERE other.tenant_id = %(tenant_id)s
        AND other.model_id <> %(rollback_model_id)s
        AND other.lifecycle_state = 'active'
  )
RETURNING tenant_id, model_id, path, valid, approved, errors, provenance,
          engine_family, license, vram_profile, cache_location,
          quality_evidence_ref, lifecycle_state, lifecycle_version, updated_at;
""".strip()


INSERT_MODEL_TRANSITION_SQL = """
INSERT INTO model_registry_transition_audit (
    tenant_id, model_id, action, from_state, to_state, actor, reference,
    reason, lifecycle_version
)
VALUES (
    %(tenant_id)s, %(model_id)s, %(action)s, %(from_state)s, %(to_state)s,
    %(actor)s, %(reference)s, %(reason)s, %(lifecycle_version)s
)
RETURNING tenant_id, model_id, action, from_state, to_state, actor,
          reference, reason, lifecycle_version, created_at;
""".strip()


LIST_MODEL_TRANSITIONS_SQL = """
SELECT tenant_id, model_id, action, from_state, to_state, actor,
       reference, reason, lifecycle_version, created_at
FROM model_registry_transition_audit
WHERE tenant_id = %(tenant_id)s
  AND (%(model_id)s::text IS NULL OR model_id = %(model_id)s)
ORDER BY created_at, transition_id;
""".strip()


SYNC_MODEL_LIFECYCLE_CURRENT_STATE_SQL = """
INSERT INTO current_model_state (tenant_id, model_id, state, metadata)
VALUES (
    %(tenant_id)s,
    %(model_id)s,
    %(state)s,
    %(metadata)s::jsonb
)
ON CONFLICT (tenant_id, model_id) DO UPDATE
SET state = EXCLUDED.state,
    worker_id = NULL,
    model_profile = NULL,
    loaded_at = NULL,
    metadata = EXCLUDED.metadata,
    updated_at = now();
""".strip()


ENQUEUE_OUTBOX_EVENT_SQL = """
INSERT INTO translation_outbox (
    aggregate_type, aggregate_id, event_type, payload
)
VALUES (
    %(aggregate_type)s,
    %(aggregate_id)s,
    %(event_type)s,
    %(payload)s::jsonb
)
RETURNING outbox_id, aggregate_type, aggregate_id, event_type, payload,
          status, publish_attempts, claimed_at, claimed_by, claim_token,
          created_at, published_at, last_error;
""".strip()


GET_JOB_SUBMISSION_OUTBOX_SQL = """
SELECT outbox_id, aggregate_type, aggregate_id, event_type, payload,
       status, publish_attempts, claimed_at, claimed_by, claim_token,
       created_at, published_at, last_error
FROM translation_outbox
WHERE aggregate_type = 'translation_job'
  AND aggregate_id = %(job_id)s
  AND event_type = 'translation.job.submitted'
  AND payload ->> 'tenant_id' = %(tenant_id)s
ORDER BY outbox_id
LIMIT 1;
""".strip()


CLAIM_OUTBOX_EVENTS_SQL = """
UPDATE translation_outbox o
SET status = 'publishing',
    publish_attempts = o.publish_attempts + 1,
    claimed_at = now(),
    claimed_by = %(owner_id)s,
    claim_token = %(claim_token)s
WHERE o.outbox_id IN (
    SELECT outbox_id
    FROM translation_outbox
    WHERE status = 'pending'
       OR (status = 'publishing' AND claimed_at < now() - interval '5 minutes')
    ORDER BY created_at, outbox_id
    FOR UPDATE SKIP LOCKED
    LIMIT %(limit)s
)
RETURNING outbox_id, aggregate_type, aggregate_id, event_type, payload,
          status, publish_attempts, claimed_at, claimed_by, claim_token,
          created_at, published_at, last_error;
""".strip()


MARK_OUTBOX_PUBLISHED_SQL = """
UPDATE translation_outbox
SET status = 'published',
    published_at = now(),
    claimed_at = NULL,
    claimed_by = NULL,
    claim_token = NULL,
    last_error = NULL
WHERE outbox_id = %(outbox_id)s
  AND status = 'publishing'
  AND claimed_by = %(owner_id)s
  AND claim_token = %(claim_token)s
  AND publish_attempts = %(publish_attempts)s
RETURNING outbox_id;
""".strip()


MARK_OUTBOX_FAILED_SQL = """
UPDATE translation_outbox
SET status = CASE
        WHEN %(retry)s THEN 'pending'
        ELSE 'failed'
    END,
    published_at = NULL,
    claimed_at = NULL,
    claimed_by = NULL,
    claim_token = NULL,
    last_error = %(error)s::jsonb
WHERE outbox_id = %(outbox_id)s
  AND status = 'publishing'
  AND claimed_by = %(owner_id)s
  AND claim_token = %(claim_token)s
  AND publish_attempts = %(publish_attempts)s
RETURNING outbox_id;
""".strip()


UPSERT_SEGMENT_RESULT_SQL = """
INSERT INTO translation_segment_results (
    job_id, segment_id, idempotency_key, message
)
VALUES (
    %(job_id)s, %(segment_id)s, %(idempotency_key)s, %(message)s::jsonb
)
ON CONFLICT (job_id, segment_id) DO UPDATE
SET idempotency_key = translation_segment_results.idempotency_key
WHERE translation_segment_results.idempotency_key = EXCLUDED.idempotency_key
RETURNING job_id, segment_id, idempotency_key, message, created_at;
""".strip()


LIST_SEGMENT_RESULTS_SQL = """
SELECT job_id, segment_id, idempotency_key, message, created_at
FROM translation_segment_results
WHERE job_id = %(job_id)s
ORDER BY segment_id;
""".strip()

GET_JOB_SEGMENT_OUTBOX_SQL = """
SELECT outbox_id, aggregate_type, aggregate_id, event_type, payload,
       status, publish_attempts, claimed_at, claimed_by, claim_token,
       created_at, published_at, last_error
FROM translation_outbox
WHERE aggregate_type = 'translation_job'
  AND aggregate_id = %(job_id)s
  AND event_type = 'translation.segment.requested'
ORDER BY outbox_id;
""".strip()

GET_SEGMENT_RESULT_SQL = """
SELECT job_id, segment_id, idempotency_key, message, created_at
FROM translation_segment_results
WHERE job_id = %(job_id)s AND segment_id = %(segment_id)s;
""".strip()


UPSERT_REASSEMBLY_SQL = """
INSERT INTO translation_reassemblies (
    job_id, idempotency_key, payload
)
VALUES (
    %(job_id)s, %(idempotency_key)s, %(payload)s::jsonb
)
ON CONFLICT (job_id) DO UPDATE
SET idempotency_key = translation_reassemblies.idempotency_key
WHERE translation_reassemblies.idempotency_key = EXCLUDED.idempotency_key
RETURNING job_id, idempotency_key, payload, completed_at;
""".strip()


INSERT_DEAD_LETTER_SQL = """
INSERT INTO translation_dead_letters (
    work_id, job_id, payload, error, attempts, worker_id
)
SELECT
    work_id,
    job_id,
    payload,
    %(error)s::jsonb,
    attempts,
    %(worker_id)s
FROM translation_work_queue
WHERE work_id = %(work_id)s;
""".strip()


@dataclass(frozen=True)
class PostgresQueueSettings:
    worker_id: str
    max_attempts: int = 3
    retry_delay_seconds: int = 30
    visibility_timeout_seconds: int = 900
    lease_ttl_seconds: int | None = None
    reap_batch_limit: int = 32

    @property
    def effective_lease_ttl_seconds(self) -> int:
        ttl = self.lease_ttl_seconds
        if ttl is None:
            ttl = self.visibility_timeout_seconds
        if ttl < 1:
            raise ValueError("lease_ttl_seconds must be at least 1")
        return int(ttl)

    def claim_params(self, *, lease_token: str) -> dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "lease_token": lease_token,
            "lease_ttl_seconds": self.effective_lease_ttl_seconds,
            "max_attempts": int(self.max_attempts),
            # retained for operator familiarity / evidence search
            "visibility_timeout_seconds": self.effective_lease_ttl_seconds,
        }

    def fence_params(
        self,
        *,
        work_id: str,
        lease_token: str,
        lease_generation: int,
    ) -> dict[str, Any]:
        return {
            "work_id": work_id,
            "worker_id": self.worker_id,
            "lease_token": lease_token,
            "lease_generation": int(lease_generation),
            "lease_ttl_seconds": self.effective_lease_ttl_seconds,
        }

    def fail_params(
        self,
        *,
        work_id: str,
        error_json: str,
        lease_token: str,
        lease_generation: int,
    ) -> dict[str, Any]:
        params = self.fence_params(
            work_id=work_id,
            lease_token=lease_token,
            lease_generation=lease_generation,
        )
        params.update(
            {
                "error": error_json,
                "max_attempts": self.max_attempts,
                "retry_delay_seconds": self.retry_delay_seconds,
            }
        )
        return params


@dataclass(frozen=True)
class PostgresLedgerEvidenceContract:
    """Static, dependency-free evidence inventory for the Postgres job ledger."""

    schema_version: str
    evidence_scope: str
    production_evidence: bool
    migration_table: str
    migration_marker: str
    durable_tables: tuple[str, ...]
    lifecycle_operations: tuple[str, ...]
    queue_operations: tuple[str, ...]
    result_operations: tuple[str, ...]
    security_operations: tuple[str, ...]
    model_operations: tuple[str, ...]
    evidence_operations: tuple[str, ...]
    outbox_operations: tuple[str, ...]
    tenant_tables: tuple[str, ...]
    index_names: tuple[str, ...]
    adapter_classes: tuple[str, ...]
    remaining_blockers: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "evidence_scope": self.evidence_scope,
            "production_evidence": self.production_evidence,
            "migration_table": self.migration_table,
            "migration_marker": self.migration_marker,
            "durable_tables": list(self.durable_tables),
            "lifecycle_operations": list(self.lifecycle_operations),
            "queue_operations": list(self.queue_operations),
            "result_operations": list(self.result_operations),
            "security_operations": list(self.security_operations),
            "model_operations": list(self.model_operations),
            "evidence_operations": list(self.evidence_operations),
            "outbox_operations": list(self.outbox_operations),
            "tenant_tables": list(self.tenant_tables),
            "index_names": list(self.index_names),
            "adapter_classes": list(self.adapter_classes),
            "remaining_blockers": list(self.remaining_blockers),
        }


def migration_sql() -> str:
    """Render the guarded forward plan for execution by ``psql``.

    The renderer uses the psql ``gexec`` meta-command so already-recorded
    migrations are never replayed. Runtime startup uses
    :class:`PostgresMigrationRunner` directly.
    """
    statements = [
        "BEGIN;",
        MIGRATION_LOCK_SQL,
        MIGRATION_METADATA_SQL,
        _render_history_guard_sql(),
    ]
    for index, migration in enumerate(POSTGRES_MIGRATIONS):
        version = migration.version.replace("'", "''")
        tag = f"$edc_migration_{index}$"
        statements.append(
            f"SELECT {tag}\n{migration.sql}\n{tag}\n"
            "WHERE NOT EXISTS (SELECT 1 FROM edc_schema_migrations "
            f"WHERE version = '{version}')\n\\gexec"
        )
    statements.append(CATALOG_POSTCONDITION_SQL)
    baseline = POSTGRES_MIGRATIONS[0]
    statements.append(
        "UPDATE edc_schema_migrations SET "
        f"name = {_sql_literal(baseline.name)}, "
        f"checksum = {_sql_literal(baseline.checksum)} "
        f"WHERE version = {_sql_literal(baseline.version)} AND checksum IS NULL;"
    )
    for migration in POSTGRES_MIGRATIONS[1:]:
        statements.append(
            "INSERT INTO edc_schema_migrations (version, name, checksum) "
            f"SELECT {_sql_literal(migration.version)}, "
            f"{_sql_literal(migration.name)}, {_sql_literal(migration.checksum)} "
            "WHERE NOT EXISTS (SELECT 1 FROM edc_schema_migrations "
            f"WHERE version = {_sql_literal(migration.version)});"
        )
    statements.append("COMMIT;")
    return "\n\n".join(statements)


def _render_history_guard_sql() -> str:
    escaped_versions = [
        migration.version.replace("'", "''") for migration in POSTGRES_MIGRATIONS
    ]
    versions = ", ".join(f"'{version}'" for version in escaped_versions)
    checks = [
        (
            "IF EXISTS (SELECT 1 FROM edc_schema_migrations "
            f"WHERE version NOT IN ({versions})) THEN "
            "RAISE EXCEPTION 'unknown or newer schema migration'; END IF;"
        )
    ]
    for index, migration in enumerate(POSTGRES_MIGRATIONS):
        version = migration.version.replace("'", "''")
        checksum = migration.checksum.replace("'", "''")
        checks.append(
            "IF EXISTS (SELECT 1 FROM edc_schema_migrations "
            f"WHERE version = '{version}' AND checksum IS NOT NULL "
            f"AND checksum <> '{checksum}') THEN "
            f"RAISE EXCEPTION 'checksum mismatch for schema migration {version}'; "
            "END IF;"
        )
        if index and migration.version != BASELINE_SCHEMA_VERSION:
            checks.append(
                "IF EXISTS (SELECT 1 FROM edc_schema_migrations "
                f"WHERE version = '{version}' AND checksum IS NULL) THEN "
                f"RAISE EXCEPTION 'missing checksum for schema migration {version}'; "
                "END IF;"
            )
        if index:
            previous = POSTGRES_MIGRATIONS[index - 1].version.replace("'", "''")
            checks.append(
                "IF EXISTS (SELECT 1 FROM edc_schema_migrations "
                f"WHERE version = '{version}') AND NOT EXISTS "
                "(SELECT 1 FROM edc_schema_migrations "
                f"WHERE version = '{previous}') THEN "
                "RAISE EXCEPTION 'schema migration history is not an ordered prefix'; "
                "END IF;"
            )
    return "DO $$ BEGIN\n    " + "\n    ".join(checks) + "\nEND $$;"


def queue_sql_contract() -> dict[str, str]:
    return {
        "enqueue_work_item": ENQUEUE_WORK_ITEM_SQL,
        "get_work_item_by_work_id": GET_WORK_ITEM_BY_WORK_ID_SQL,
        "claim_work": CLAIM_WORK_SQL,
        "renew_work_lease": RENEW_WORK_LEASE_SQL,
        "mark_work_succeeded": MARK_WORK_SUCCEEDED_SQL,
        "mark_work_failed": MARK_WORK_FAILED_SQL,
        "reap_expired_max_attempt_work": REAP_EXPIRED_MAX_ATTEMPT_WORK_SQL,
    }


def durable_sql_contract() -> dict[str, str]:
    return {
        "insert_translation_job": INSERT_TRANSLATION_JOB_SQL,
        "get_translation_job": GET_TRANSLATION_JOB_SQL,
        "list_translation_jobs": LIST_TRANSLATION_JOBS_SQL,
        "list_translation_jobs_by_tenant": LIST_TRANSLATION_JOBS_BY_TENANT_SQL,
        "mark_job_running": MARK_JOB_RUNNING_SQL,
        "mark_job_succeeded": MARK_JOB_SUCCEEDED_SQL,
        "mark_job_failed": MARK_JOB_FAILED_SQL,
        "save_result": SAVE_RESULT_SQL,
        "get_result": GET_RESULT_SQL,
        "list_results": LIST_RESULTS_SQL,
        "save_evidence_bundle": SAVE_EVIDENCE_BUNDLE_SQL,
        "get_evidence_bundle": GET_EVIDENCE_BUNDLE_SQL,
        "save_audit_event": SAVE_AUDIT_EVENT_SQL,
        "list_audit_events": LIST_AUDIT_EVENTS_SQL,
        "save_token": SAVE_TOKEN_SQL,
        "get_token": GET_TOKEN_SQL,
        "list_tokens": LIST_TOKENS_SQL,
        "authenticate_token": AUTHENTICATE_TOKEN_SQL,
        "mark_token_used": MARK_TOKEN_USED_SQL,
        "lock_token_for_revocation": LOCK_TOKEN_FOR_REVOCATION_SQL,
        "revoke_token": REVOKE_TOKEN_SQL,
        "save_model_status": SAVE_MODEL_STATUS_SQL,
        "get_model_status": GET_MODEL_STATUS_SQL,
        "list_model_statuses": LIST_MODEL_STATUSES_SQL,
        "upsert_current_model_state": UPSERT_CURRENT_MODEL_STATE_SQL,
        "transition_model_lifecycle": TRANSITION_MODEL_LIFECYCLE_SQL,
        "rollback_deactivate_model": ROLLBACK_DEACTIVATE_MODEL_SQL,
        "rollback_activate_model": ROLLBACK_ACTIVATE_MODEL_SQL,
        "insert_model_transition": INSERT_MODEL_TRANSITION_SQL,
        "list_model_transitions": LIST_MODEL_TRANSITIONS_SQL,
        "enqueue_outbox_event": ENQUEUE_OUTBOX_EVENT_SQL,
        "claim_outbox_events": CLAIM_OUTBOX_EVENTS_SQL,
        "mark_outbox_published": MARK_OUTBOX_PUBLISHED_SQL,
        "mark_outbox_failed": MARK_OUTBOX_FAILED_SQL,
        "upsert_segment_result": UPSERT_SEGMENT_RESULT_SQL,
        "get_segment_result": GET_SEGMENT_RESULT_SQL,
        "list_segment_results": LIST_SEGMENT_RESULTS_SQL,
        "upsert_reassembly": UPSERT_REASSEMBLY_SQL,
        "insert_dead_letter": INSERT_DEAD_LETTER_SQL,
    }


def postgres_ledger_evidence_contract() -> PostgresLedgerEvidenceContract:
    """Return local static evidence for durable Postgres ledger coverage.

    This intentionally describes code/schema coverage only. It is not proof that
    CNPG/Postgres is deployed, backed up, restored, or serving production traffic.
    """

    return PostgresLedgerEvidenceContract(
        schema_version=SCHEMA_VERSION,
        evidence_scope="local_static_sql_contract",
        production_evidence=False,
        migration_table="edc_schema_migrations",
        migration_marker=SCHEMA_VERSION,
        durable_tables=(
            "edc_schema_migrations",
            "translation_jobs",
            "translation_work_queue",
            "translation_results",
            "auth_tokens",
            "audit_events",
            "model_registry",
            "current_model_state",
            "model_registry_transition_audit",
            "evidence_bundles",
            "translation_outbox",
            "translation_segment_results",
            "translation_reassemblies",
            "translation_dead_letters",
        ),
        lifecycle_operations=(
            "insert_translation_job",
            "get_translation_job",
            "list_translation_jobs",
            "mark_job_running",
            "mark_job_succeeded",
            "mark_job_failed",
        ),
        queue_operations=(
            "enqueue_work_item",
            "claim_work",
            "mark_work_succeeded",
            "mark_work_failed",
            "insert_dead_letter",
        ),
        result_operations=("save_result", "get_result", "list_results"),
        security_operations=(
            "save_token",
            "get_token",
            "list_tokens",
            "authenticate_token",
            "mark_token_used",
            "lock_token_for_revocation",
            "revoke_token",
            "save_audit_event",
            "list_audit_events",
        ),
        model_operations=(
            "save_model_status",
            "get_model_status",
            "list_model_statuses",
            "upsert_current_model_state",
            "transition_model_lifecycle",
            "rollback_deactivate_model",
            "rollback_activate_model",
            "insert_model_transition",
            "list_model_transitions",
        ),
        evidence_operations=("save_evidence_bundle", "get_evidence_bundle"),
        outbox_operations=(
            "enqueue_outbox_event",
            "claim_outbox_events",
            "mark_outbox_published",
            "mark_outbox_failed",
            "upsert_segment_result",
            "list_segment_results",
            "upsert_reassembly",
        ),
        tenant_tables=(
            "translation_jobs",
            "auth_tokens",
            "audit_events",
            "model_registry",
            "current_model_state",
            "model_registry_transition_audit",
        ),
        index_names=(
            "idx_translation_work_queue_claim",
            "idx_translation_work_queue_job",
            "idx_auth_tokens_tenant",
            "idx_audit_events_tenant_created",
            "idx_translation_outbox_pending",
            "idx_translation_dead_letters_job",
            "idx_model_registry_tenant_state",
            "idx_model_transition_tenant_model_created",
        ),
        adapter_classes=(
            "PostgresJobRepository",
            "PostgresSubmitWorkQueue",
            "PostgresWorkQueue",
            "PostgresResultStore",
            "PostgresEvidenceStore",
            "PostgresAuditStore",
            "PostgresTokenStore",
            "PostgresModelRegistryStore",
            "PostgresOutbox",
            "PostgresReassemblyStore",
        ),
        remaining_blockers=(
            "No production or approved-staging CNPG/Postgres deployment evidence.",
            "No production backup schedule artifact tied to this schema.",
            "No restore drill proving recovery of the durable ledger tables.",
            "No live production traffic or operational SLO evidence for this ledger.",
        ),
    )


class DbCursor(Protocol):
    def execute(self, sql: str, params: dict[str, Any] | None = None) -> Any: ...

    def fetchone(self) -> Any: ...

    def fetchall(self) -> list[Any]: ...


class DbConnection(Protocol):
    def cursor(self) -> DbCursor: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...


@contextmanager
def _cursor_closing(connection: DbConnection | Any) -> Iterator[DbCursor]:
    """Close driver cursors deterministically while tolerating minimal test fakes."""

    cursor = connection.cursor()
    close = getattr(cursor, "close", None)
    try:
        yield cursor
    except BaseException as operation_error:
        if callable(close):
            try:
                close()
            except Exception as cleanup_error:
                operation_error.add_note(
                    "Postgres cursor.close also failed while preserving the active "
                    f"operation error: {type(cleanup_error).__name__}: {cleanup_error}"
                )
        raise
    else:
        if callable(close):
            try:
                close()
            except Exception as cleanup_error:
                cleanup_error.add_note(
                    "Postgres cursor.close failed after the operation completed."
                )
                raise


class _CursorClosingConnection:
    """Delegate a connection while registering every cursor with one operation stack."""

    def __init__(self, connection: DbConnection | Any, cursors: ExitStack) -> None:
        self._connection = connection
        self._cursors = cursors

    def cursor(self) -> DbCursor:
        return self._cursors.enter_context(_cursor_closing(self._connection))

    def commit(self) -> None:
        self._connection.commit()

    def rollback(self) -> None:
        self._connection.rollback()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)


@contextmanager
def connection_scope(connection_or_source: Any) -> Iterator[DbConnection]:
    """Lease once and close every operation cursor before returning the lease."""

    with _runtime_connection_scope(connection_or_source) as connection:
        if isinstance(connection, _CursorClosingConnection):
            # A composed adapter received the already-leased connection. Reuse
            # its cursor stack rather than acquiring or returning another lease.
            yield connection
            return
        with ExitStack() as cursors:
            yield _CursorClosingConnection(connection, cursors)


class PostgresMigrationStateError(RuntimeError):
    """Raised when recorded schema history cannot be upgraded safely."""


class PostgresMigrationRunner:
    """Apply the ordered embedded migration plan as one transaction.

    A transaction-scoped advisory lock serializes concurrent application
    startups. Unknown versions, non-prefix histories, and checksum drift fail
    closed before any forward migration runs.
    """

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def apply(self) -> None:
        if bool(getattr(self.connection, "autocommit", False)):
            raise PostgresMigrationStateError(
                "schema migrations require autocommit disabled for atomic rollback"
            )
        with _cursor_closing(self.connection) as cursor:
            try:
                cursor.execute(MIGRATION_LOCK_SQL)
                cursor.execute(MIGRATION_METADATA_SQL)
                cursor.execute(LIST_APPLIED_MIGRATIONS_SQL)
                applied = _applied_migration_rows(cursor.fetchall())
                expected = {
                    migration.version: migration for migration in POSTGRES_MIGRATIONS
                }

                unknown = sorted(set(applied) - set(expected))
                if unknown:
                    raise PostgresMigrationStateError(
                        "database contains unknown or newer schema migration(s): "
                        + ", ".join(unknown)
                    )

                expected_versions = [
                    migration.version for migration in POSTGRES_MIGRATIONS
                ]
                applied_versions = set(applied)
                expected_prefix = set(expected_versions[: len(applied_versions)])
                if applied_versions != expected_prefix:
                    raise PostgresMigrationStateError(
                        "database migration history is not an ordered prefix of this build: "
                        + ", ".join(sorted(applied_versions))
                    )

                for version, recorded_checksum in applied.items():
                    migration = expected[version]
                    if recorded_checksum is None and version != BASELINE_SCHEMA_VERSION:
                        raise PostgresMigrationStateError(
                            f"missing checksum for schema migration {version}"
                        )
                    if (
                        recorded_checksum is not None
                        and recorded_checksum != migration.checksum
                    ):
                        raise PostgresMigrationStateError(
                            f"checksum mismatch for schema migration {version}"
                        )

                missing = POSTGRES_MIGRATIONS[len(applied_versions) :]
                for migration in missing:
                    try:
                        cursor.execute(migration.sql)
                    except Exception as exc:
                        # Forward DDL may rely on every recorded migration's
                        # catalog shape. Normalize only SQLSTATEs that specifically
                        # prove missing tables/columns/keys; permission, timeout,
                        # resource, and connection failures keep their driver type.
                        sqlstate = str(
                            getattr(exc, "sqlstate", None)
                            or getattr(exc, "pgcode", None)
                            or ""
                        )
                        if applied and sqlstate in CATALOG_SHAPE_SQLSTATES:
                            raise PostgresMigrationStateError(
                                "schema postcondition failed before migration "
                                f"{migration.version}: recorded migration history "
                                "does not match an upgradeable catalog"
                            ) from exc
                        raise

                # A marker is written or historically adopted only after the
                # resulting PostgreSQL catalog proves the complete expected shape.
                cursor.execute(CATALOG_POSTCONDITION_SQL)

                if applied.get(BASELINE_SCHEMA_VERSION) is None and (
                    BASELINE_SCHEMA_VERSION in applied
                ):
                    cursor.execute(
                        RECORD_MIGRATION_SQL,
                        _migration_params(expected[BASELINE_SCHEMA_VERSION]),
                    )
                for migration in missing:
                    cursor.execute(RECORD_MIGRATION_SQL, _migration_params(migration))
            except Exception:
                self.connection.rollback()
                raise
            self.connection.commit()


def _applied_migration_rows(rows: list[Any]) -> dict[str, str | None]:
    applied: dict[str, str | None] = {}
    for row in rows:
        if isinstance(row, dict):
            version = str(row.get("version") or "")
            checksum_value = row.get("checksum")
        else:
            version = str(row[0]) if row else ""
            checksum_value = row[2] if len(row) > 2 else None
        if not version or version in applied:
            raise PostgresMigrationStateError(
                "database migration history contains an invalid or duplicate version"
            )
        applied[version] = None if checksum_value is None else str(checksum_value)
    return applied


def _migration_params(migration: PostgresMigration) -> dict[str, str]:
    return {
        "version": migration.version,
        "name": migration.name,
        "checksum": migration.checksum,
    }


GOVERNANCE_ADVISORY_LOCK_SQL = """
SELECT pg_advisory_xact_lock(hashtextextended(%(lock_key)s, 0));
""".strip()

GET_LATEST_TENANT_POLICY_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM tenant_policy_versions
WHERE tenant_id = %(tenant_id)s
ORDER BY record_version DESC
LIMIT 1;
""".strip()

GET_TENANT_POLICY_VERSION_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM tenant_policy_versions
WHERE tenant_id = %(tenant_id)s AND record_version = %(record_version)s;
""".strip()

LIST_TENANT_POLICY_HISTORY_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM tenant_policy_versions
WHERE tenant_id = %(tenant_id)s
ORDER BY record_version;
""".strip()

INSERT_TENANT_POLICY_VERSION_SQL = """
INSERT INTO tenant_policy_versions (
    tenant_id, record_version, content, content_sha256,
    created_by, created_at, reference
)
VALUES (
    %(tenant_id)s, %(record_version)s, %(content)s::jsonb, %(content_sha256)s,
    %(created_by)s, %(created_at)s::timestamptz, %(reference)s
)
RETURNING content, record_version, content_sha256, created_by, created_at, reference;
""".strip()

GET_LATEST_GLOSSARY_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM glossary_versions
WHERE tenant_id = %(tenant_id)s AND glossary_id = %(glossary_id)s
ORDER BY record_version DESC
LIMIT 1;
""".strip()

GET_GLOSSARY_VERSION_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM glossary_versions
WHERE tenant_id = %(tenant_id)s AND glossary_id = %(glossary_id)s
  AND record_version = %(record_version)s;
""".strip()

LIST_LATEST_GLOSSARIES_SQL = """
SELECT DISTINCT ON (glossary_id)
       content, record_version, content_sha256, created_by, created_at, reference
FROM glossary_versions
WHERE tenant_id = %(tenant_id)s
ORDER BY glossary_id, record_version DESC;
""".strip()

LIST_GLOSSARY_HISTORY_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM glossary_versions
WHERE tenant_id = %(tenant_id)s AND glossary_id = %(glossary_id)s
ORDER BY record_version;
""".strip()

INSERT_GLOSSARY_VERSION_SQL = """
INSERT INTO glossary_versions (
    tenant_id, glossary_id, record_version, content, content_sha256,
    created_by, created_at, reference
)
VALUES (
    %(tenant_id)s, %(glossary_id)s, %(record_version)s, %(content)s::jsonb,
    %(content_sha256)s, %(created_by)s, %(created_at)s::timestamptz, %(reference)s
)
RETURNING content, record_version, content_sha256, created_by, created_at, reference;
""".strip()

GET_LATEST_INSTRUCTION_SET_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM instruction_set_versions
WHERE tenant_id = %(tenant_id)s AND instruction_set_id = %(instruction_set_id)s
ORDER BY record_version DESC
LIMIT 1;
""".strip()

GET_INSTRUCTION_SET_VERSION_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM instruction_set_versions
WHERE tenant_id = %(tenant_id)s AND instruction_set_id = %(instruction_set_id)s
  AND record_version = %(record_version)s;
""".strip()

LIST_LATEST_INSTRUCTION_SETS_SQL = """
SELECT DISTINCT ON (instruction_set_id)
       content, record_version, content_sha256, created_by, created_at, reference
FROM instruction_set_versions
WHERE tenant_id = %(tenant_id)s
ORDER BY instruction_set_id, record_version DESC;
""".strip()

LIST_INSTRUCTION_SET_HISTORY_SQL = """
SELECT content, record_version, content_sha256, created_by, created_at, reference
FROM instruction_set_versions
WHERE tenant_id = %(tenant_id)s AND instruction_set_id = %(instruction_set_id)s
ORDER BY record_version;
""".strip()

INSERT_INSTRUCTION_SET_VERSION_SQL = """
INSERT INTO instruction_set_versions (
    tenant_id, instruction_set_id, record_version, content, content_sha256,
    created_by, created_at, reference
)
VALUES (
    %(tenant_id)s, %(instruction_set_id)s, %(record_version)s, %(content)s::jsonb,
    %(content_sha256)s, %(created_by)s, %(created_at)s::timestamptz, %(reference)s
)
RETURNING content, record_version, content_sha256, created_by, created_at, reference;
""".strip()

LOCK_REVIEW_JOB_SQL = """
SELECT job_id, tenant_id, status, result_ref
FROM translation_jobs
WHERE job_id = %(job_id)s
  AND tenant_id = %(tenant_id)s
FOR UPDATE;
""".strip()

LOCK_REVIEW_RESULT_SQL = """
SELECT job_id, document_id, status, result_ref, translation_bundle
FROM translation_results
WHERE job_id = %(job_id)s
FOR UPDATE;
""".strip()

INSERT_REVIEW_DECISION_SQL = """
INSERT INTO translation_review_decisions (
    review_id, tenant_id, job_id, decision, reviewer, display_name, notes,
    created_at, reference, result_ref, result_content_sha256, content_sha256
)
SELECT
    %(review_id)s, %(tenant_id)s, %(job_id)s, %(decision)s, %(reviewer)s,
    %(display_name)s, %(notes)s, %(created_at)s::timestamptz, %(reference)s,
    %(result_ref)s, %(result_content_sha256)s, %(content_sha256)s
FROM translation_jobs j
LEFT JOIN translation_results r ON r.job_id = j.job_id
WHERE j.job_id = %(job_id)s
  AND j.tenant_id = %(tenant_id)s
  AND (
    %(decision)s <> 'certified'
    OR (
        j.status = 'succeeded'
        AND r.status = 'succeeded'
        AND r.translation_bundle IS NOT NULL
        AND r.result_ref IS NOT NULL
        AND r.result_ref = %(result_ref)s
        AND r.result_ref = j.result_ref
    )
  )
RETURNING sequence_id, review_id, tenant_id, job_id, decision, reviewer,
          display_name, notes, created_at, reference, result_ref,
          result_content_sha256, content_sha256;
""".strip()

LIST_REVIEW_DECISIONS_SQL = """
SELECT sequence_id, review_id, tenant_id, job_id, decision, reviewer,
       display_name, notes, created_at, reference, result_ref,
       result_content_sha256, content_sha256
FROM translation_review_decisions
WHERE (%(job_id)s::text IS NULL OR job_id = %(job_id)s::text)
  AND (%(tenant_id)s::text IS NULL OR tenant_id = %(tenant_id)s::text)
ORDER BY sequence_id;
""".strip()


def _governance_row_payload(row: Any) -> dict[str, Any]:
    payload = _row_to_dict_with_keys(
        row,
        (
            "content",
            "record_version",
            "content_sha256",
            "created_by",
            "created_at",
            "reference",
        ),
    )
    content = dict(_decode_json_field(payload.get("content"), {}))
    content.update(
        {
            "record_version": int(payload["record_version"]),
            "content_sha256": str(payload["content_sha256"]),
            "created_by": str(payload["created_by"]),
            "created_at": _iso_timestamp(payload["created_at"]),
            "reference": str(payload["reference"]),
        }
    )
    return content


def _iso_timestamp(value: Any) -> str:
    if hasattr(value, "astimezone"):
        return (
            value.astimezone(UTC)
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
    return str(value)


def _next_version(row: Any) -> int:
    if row is None:
        return 1
    if isinstance(row, dict):
        return int(row["record_version"]) + 1
    return int(row[1]) + 1


def _governance_insert_params(record: Any) -> dict[str, Any]:
    return {
        "tenant_id": record.tenant_id,
        "record_version": record.record_version,
        "content": _json_param(record.content_payload()),
        "content_sha256": record.content_sha256,
        "created_by": record.created_by,
        "created_at": record.created_at,
        "reference": record.reference,
    }


class PostgresTenantPolicyRepository:
    """Append-only durable tenant-policy repository."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def get(
        self,
        tenant_id: str = "standalone",
        *,
        version: int | None = None,
    ) -> TenantPolicy:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                if version is not None:
                    cursor.execute(
                        GET_TENANT_POLICY_VERSION_SQL,
                        {"tenant_id": tenant_id, "record_version": version},
                    )
                else:
                    cursor.execute(
                        GET_LATEST_TENANT_POLICY_SQL,
                        {"tenant_id": tenant_id},
                    )
                row = cursor.fetchone()
                if row is None and version is not None:
                    raise KeyError((tenant_id, version))
                if row is None and not allow_local_governance_bootstrap():
                    raise KeyError(tenant_id)
                if row is None:
                    cursor.execute(
                        GOVERNANCE_ADVISORY_LOCK_SQL,
                        {"lock_key": f"tenant-policy:{tenant_id}"},
                    )
                    cursor.execute(
                        GET_LATEST_TENANT_POLICY_SQL,
                        {"tenant_id": tenant_id},
                    )
                    row = cursor.fetchone()
                if row is None:
                    record = TenantPolicy(
                        tenant_id=tenant_id,
                        record_version=1,
                        created_by="system-bootstrap",
                        reference=f"tenant-policy:{tenant_id}@1",
                    )
                    cursor.execute(
                        INSERT_TENANT_POLICY_VERSION_SQL,
                        _governance_insert_params(record),
                    )
                    row = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                raise RuntimeError("tenant policy bootstrap returned no row")
            return TenantPolicy.from_dict(_governance_row_payload(row))

    def set(
        self,
        policy: TenantPolicy,
        *,
        actor: str = "operator",
        reference: str | None = None,
    ) -> TenantPolicy:
        return self._append(policy.content_payload(), actor=actor, reference=reference)

    def update(
        self,
        tenant_id: str,
        updates: dict[str, Any],
        *,
        actor: str = "operator",
        reference: str | None = None,
    ) -> TenantPolicy:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GOVERNANCE_ADVISORY_LOCK_SQL,
                    {"lock_key": f"tenant-policy:{tenant_id}"},
                )
                cursor.execute(GET_LATEST_TENANT_POLICY_SQL, {"tenant_id": tenant_id})
                row = cursor.fetchone()
                current = (
                    TenantPolicy.from_dict(_governance_row_payload(row))
                    if row is not None
                    else TenantPolicy(tenant_id=tenant_id)
                )
                # Strict bool/list typing — same helper as in-memory repository
                # (GOV-TENANT-POLICY-LIST-STRING-UNBLOCKS-FAMILY /
                # GOV-PG-TENANT-POLICY-BOOL-NO-COERCE).
                content = apply_tenant_policy_content_updates(
                    current.content_payload(), updates
                )
                version = current.record_version + 1 if row is not None else 1
                record = TenantPolicy(
                    **content,
                    record_version=version,
                    created_by=actor,
                    reference=reference or f"tenant-policy:{tenant_id}@{version}",
                )
                cursor.execute(
                    INSERT_TENANT_POLICY_VERSION_SQL,
                    _governance_insert_params(record),
                )
                inserted = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if inserted is None:
                raise RuntimeError("tenant policy append returned no row")
            return TenantPolicy.from_dict(_governance_row_payload(inserted))

    def _append(
        self,
        content: dict[str, Any],
        *,
        actor: str,
        reference: str | None,
    ) -> TenantPolicy:
        with connection_scope(self.connection) as connection:
            tenant_id = str(content["tenant_id"])
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GOVERNANCE_ADVISORY_LOCK_SQL,
                    {"lock_key": f"tenant-policy:{tenant_id}"},
                )
                cursor.execute(GET_LATEST_TENANT_POLICY_SQL, {"tenant_id": tenant_id})
                version = _next_version(cursor.fetchone())
                record = TenantPolicy(
                    **content,
                    record_version=version,
                    created_by=actor,
                    reference=reference or f"tenant-policy:{tenant_id}@{version}",
                )
                cursor.execute(
                    INSERT_TENANT_POLICY_VERSION_SQL,
                    _governance_insert_params(record),
                )
                row = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                raise RuntimeError("tenant policy append returned no row")
            return TenantPolicy.from_dict(_governance_row_payload(row))

    def history(self, tenant_id: str) -> list[TenantPolicy]:
        rows = _execute_all(
            self.connection,
            LIST_TENANT_POLICY_HISTORY_SQL,
            {"tenant_id": tenant_id},
        )
        return [TenantPolicy.from_dict(_governance_row_payload(row)) for row in rows]


class PostgresGlossaryRepository:
    """Append-only durable glossary repository with tombstone deletion."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def get(
        self,
        glossary_id: str,
        *,
        tenant_id: str = "standalone",
        version: int | None = None,
    ) -> Glossary:
        sql = (
            GET_GLOSSARY_VERSION_SQL if version is not None else GET_LATEST_GLOSSARY_SQL
        )
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "glossary_id": glossary_id,
        }
        if version is not None:
            params["record_version"] = version
        row = _execute_optional(self.connection, sql, params)
        if row is None:
            raise KeyError((tenant_id, glossary_id, version))
        glossary = Glossary.from_dict(_governance_row_payload(row))
        if glossary.deleted:
            raise KeyError((tenant_id, glossary_id))
        return glossary

    def list(self, *, tenant_id: str = "standalone") -> list[Glossary]:
        rows = _execute_all(
            self.connection,
            LIST_LATEST_GLOSSARIES_SQL,
            {"tenant_id": tenant_id},
        )
        values = [Glossary.from_dict(_governance_row_payload(row)) for row in rows]
        return [value for value in values if not value.deleted]

    def create(
        self,
        glossary: Glossary,
        *,
        actor: str = "operator",
        reference: str | None = None,
    ) -> Glossary:
        """Create-only append under advisory lock; any history is a conflict."""

        with connection_scope(self.connection) as connection:
            if glossary.deleted:
                raise ValueError("use delete() to append a glossary tombstone")
            cursor = connection.cursor()
            key = f"glossary:{glossary.tenant_id}:{glossary.glossary_id}"
            try:
                cursor.execute(GOVERNANCE_ADVISORY_LOCK_SQL, {"lock_key": key})
                cursor.execute(
                    GET_LATEST_GLOSSARY_SQL,
                    {
                        "tenant_id": glossary.tenant_id,
                        "glossary_id": glossary.glossary_id,
                    },
                )
                if cursor.fetchone() is not None:
                    raise GlossaryAlreadyExistsError(
                        f"glossary {glossary.glossary_id!r} already exists"
                    )
                record = Glossary(
                    **glossary.content_payload(),
                    record_version=1,
                    created_by=actor,
                    reference=reference
                    or (f"glossary:{glossary.tenant_id}/" f"{glossary.glossary_id}@1"),
                )
                params = _governance_insert_params(record)
                params["glossary_id"] = glossary.glossary_id
                cursor.execute(INSERT_GLOSSARY_VERSION_SQL, params)
                row = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                raise RuntimeError("glossary create returned no row")
            return Glossary.from_dict(_governance_row_payload(row))

    def upsert(
        self,
        glossary: Glossary,
        *,
        actor: str = "operator",
        reference: str | None = None,
    ) -> Glossary:
        if glossary.deleted:
            raise ValueError("use delete() to append a glossary tombstone")
        return self._append(glossary, actor=actor, reference=reference)

    def set_approval(
        self,
        glossary_id: str,
        *,
        approved: bool,
        tenant_id: str = "standalone",
        actor: str = "operator",
        reference: str | None = None,
        expected_version: int | None = None,
    ) -> Glossary:
        """Atomic approval/revocation transition under the glossary advisory lock."""

        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GOVERNANCE_ADVISORY_LOCK_SQL,
                    {"lock_key": f"glossary:{tenant_id}:{glossary_id}"},
                )
                cursor.execute(
                    GET_LATEST_GLOSSARY_SQL,
                    {"tenant_id": tenant_id, "glossary_id": glossary_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise KeyError((tenant_id, glossary_id))
                current = Glossary.from_dict(_governance_row_payload(row))
                if current.deleted:
                    raise KeyError((tenant_id, glossary_id))
                if (
                    expected_version is not None
                    and current.record_version != expected_version
                ):
                    raise GlossaryVersionConflictError(
                        f"glossary {glossary_id!r} expected version "
                        f"{expected_version}, found {current.record_version}"
                    )
                content = current.content_payload()
                # Strict bool: string "false" must not approve (bool("false") is True).
                from edc_translation.governance import _coerce_strict_bool

                content["approved"] = _coerce_strict_bool(approved, field="approved")
                content["deleted"] = False
                version = current.record_version + 1
                record = Glossary(
                    **content,
                    record_version=version,
                    created_by=actor,
                    reference=reference
                    or f"glossary:{tenant_id}/{glossary_id}@{version}",
                )
                params = _governance_insert_params(record)
                params["glossary_id"] = glossary_id
                cursor.execute(INSERT_GLOSSARY_VERSION_SQL, params)
                inserted = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if inserted is None:
                raise RuntimeError("glossary approval append returned no row")
            return Glossary.from_dict(_governance_row_payload(inserted))

    def delete(
        self,
        glossary_id: str,
        *,
        tenant_id: str = "standalone",
        actor: str = "operator",
        reference: str | None = None,
    ) -> Glossary:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GOVERNANCE_ADVISORY_LOCK_SQL,
                    {"lock_key": f"glossary:{tenant_id}:{glossary_id}"},
                )
                cursor.execute(
                    GET_LATEST_GLOSSARY_SQL,
                    {"tenant_id": tenant_id, "glossary_id": glossary_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise KeyError((tenant_id, glossary_id))
                current = Glossary.from_dict(_governance_row_payload(row))
                if current.deleted:
                    raise KeyError((tenant_id, glossary_id))
                version = current.record_version + 1
                tombstone = Glossary(
                    **{
                        **current.content_payload(),
                        "approved": False,
                        "deleted": True,
                    },
                    record_version=version,
                    created_by=actor,
                    reference=reference
                    or f"glossary:{tenant_id}/{glossary_id}@{version}",
                )
                params = _governance_insert_params(tombstone)
                params["glossary_id"] = glossary_id
                cursor.execute(INSERT_GLOSSARY_VERSION_SQL, params)
                inserted = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if inserted is None:
                raise RuntimeError("glossary tombstone append returned no row")
            return Glossary.from_dict(_governance_row_payload(inserted))

    def _append(
        self,
        glossary: Glossary,
        *,
        actor: str,
        reference: str | None,
    ) -> Glossary:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            key = f"glossary:{glossary.tenant_id}:{glossary.glossary_id}"
            try:
                cursor.execute(GOVERNANCE_ADVISORY_LOCK_SQL, {"lock_key": key})
                cursor.execute(
                    GET_LATEST_GLOSSARY_SQL,
                    {
                        "tenant_id": glossary.tenant_id,
                        "glossary_id": glossary.glossary_id,
                    },
                )
                version = _next_version(cursor.fetchone())
                record = Glossary(
                    **glossary.content_payload(),
                    record_version=version,
                    created_by=actor,
                    reference=reference
                    or (
                        f"glossary:{glossary.tenant_id}/"
                        f"{glossary.glossary_id}@{version}"
                    ),
                )
                params = _governance_insert_params(record)
                params["glossary_id"] = glossary.glossary_id
                cursor.execute(INSERT_GLOSSARY_VERSION_SQL, params)
                row = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                raise RuntimeError("glossary append returned no row")
            return Glossary.from_dict(_governance_row_payload(row))

    def history(
        self,
        glossary_id: str,
        *,
        tenant_id: str = "standalone",
    ) -> Sequence[Glossary]:
        rows = _execute_all(
            self.connection,
            LIST_GLOSSARY_HISTORY_SQL,
            {"tenant_id": tenant_id, "glossary_id": glossary_id},
        )
        return [Glossary.from_dict(_governance_row_payload(row)) for row in rows]


class PostgresInstructionSetRepository:
    """Append-only durable instruction-set repository."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def get(
        self,
        instruction_set_id: str,
        *,
        tenant_id: str = "standalone",
        version: int | None = None,
    ) -> InstructionSet:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                result = self._get_with_cursor(
                    cursor,
                    instruction_set_id,
                    tenant_id=tenant_id,
                    version=version,
                )
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return result

    @staticmethod
    def _get_with_cursor(
        cursor: DbCursor,
        instruction_set_id: str,
        *,
        tenant_id: str,
        version: int | None,
    ) -> InstructionSet:
        sql = (
            GET_INSTRUCTION_SET_VERSION_SQL
            if version is not None
            else GET_LATEST_INSTRUCTION_SET_SQL
        )
        params: dict[str, Any] = {
            "tenant_id": tenant_id,
            "instruction_set_id": instruction_set_id,
        }
        if version is not None:
            params["record_version"] = version
        cursor.execute(sql, params)
        row = cursor.fetchone()
        may_bootstrap = (
            version is None
            and instruction_set_id == DEFAULT_INSTRUCTION_SET_ID
            and allow_local_governance_bootstrap()
        )
        if row is None and not may_bootstrap:
            raise KeyError((tenant_id, instruction_set_id, version))
        if row is None:
            cursor.execute(
                GOVERNANCE_ADVISORY_LOCK_SQL,
                {
                    "lock_key": (
                        f"instruction-set:{tenant_id}:{DEFAULT_INSTRUCTION_SET_ID}"
                    )
                },
            )
            cursor.execute(GET_LATEST_INSTRUCTION_SET_SQL, params)
            row = cursor.fetchone()
        if row is None:
            baseline = default_instruction_set(tenant_id=tenant_id)
            record = InstructionSet(
                **baseline.content_payload(),
                record_version=1,
                created_by="system-bootstrap",
                reference=(
                    f"instruction-set:{tenant_id}/{DEFAULT_INSTRUCTION_SET_ID}@1"
                ),
            )
            params = _governance_insert_params(record)
            params["instruction_set_id"] = record.instruction_set_id
            cursor.execute(INSERT_INSTRUCTION_SET_VERSION_SQL, params)
            row = cursor.fetchone()
        if row is None:
            raise RuntimeError("instruction-set bootstrap returned no row")
        return InstructionSet.from_dict(_governance_row_payload(row))

    def list(self, *, tenant_id: str = "standalone") -> list[InstructionSet]:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                if allow_local_governance_bootstrap():
                    self._get_with_cursor(
                        cursor,
                        DEFAULT_INSTRUCTION_SET_ID,
                        tenant_id=tenant_id,
                        version=None,
                    )
                cursor.execute(
                    LIST_LATEST_INSTRUCTION_SETS_SQL,
                    {"tenant_id": tenant_id},
                )
                rows = cursor.fetchall()
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return [
                InstructionSet.from_dict(_governance_row_payload(row)) for row in rows
            ]

    def upsert(
        self,
        instruction_set: InstructionSet,
        *,
        actor: str = "operator",
        reference: str | None = None,
    ) -> InstructionSet:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            key = (
                f"instruction-set:{instruction_set.tenant_id}:"
                f"{instruction_set.instruction_set_id}"
            )
            try:
                cursor.execute(GOVERNANCE_ADVISORY_LOCK_SQL, {"lock_key": key})
                cursor.execute(
                    GET_LATEST_INSTRUCTION_SET_SQL,
                    {
                        "tenant_id": instruction_set.tenant_id,
                        "instruction_set_id": instruction_set.instruction_set_id,
                    },
                )
                version = _next_version(cursor.fetchone())
                record = InstructionSet(
                    **instruction_set.content_payload(),
                    record_version=version,
                    created_by=actor,
                    reference=reference
                    or (
                        f"instruction-set:{instruction_set.tenant_id}/"
                        f"{instruction_set.instruction_set_id}@{version}"
                    ),
                )
                params = _governance_insert_params(record)
                params["instruction_set_id"] = record.instruction_set_id
                cursor.execute(INSERT_INSTRUCTION_SET_VERSION_SQL, params)
                row = cursor.fetchone()
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                raise RuntimeError("instruction-set append returned no row")
            return InstructionSet.from_dict(_governance_row_payload(row))

    def history(
        self,
        instruction_set_id: str,
        *,
        tenant_id: str = "standalone",
    ) -> Sequence[InstructionSet]:
        rows = _execute_all(
            self.connection,
            LIST_INSTRUCTION_SET_HISTORY_SQL,
            {"tenant_id": tenant_id, "instruction_set_id": instruction_set_id},
        )
        return [InstructionSet.from_dict(_governance_row_payload(row)) for row in rows]


class PostgresReviewRepository:
    """Append-only review ledger ordered by a database sequence."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def add(
        self,
        *,
        job_id: str,
        decision: str,
        reviewer: str,
        notes: str = "",
        display_name: str | None = None,
        tenant_id: str = "standalone",
        reference: str | None = None,
        result_ref: str | None = None,
        result_content_sha256: str | None = None,
    ) -> ReviewDecision:
        with connection_scope(self.connection) as connection:
            kind = ReviewDecisionKind(decision)
            review_id = f"review_{uuid4().hex}"
            cursor = connection.cursor()
            try:
                cursor.execute(
                    LOCK_REVIEW_JOB_SQL,
                    {"job_id": job_id, "tenant_id": tenant_id},
                )
                job_row = cursor.fetchone()
                if job_row is None:
                    connection.rollback()
                    raise KeyError({"tenant_id": tenant_id, "job_id": job_id})
                job_payload = _row_to_dict_with_keys(
                    job_row,
                    ("job_id", "tenant_id", "status", "result_ref"),
                )

                authoritative_result_ref = result_ref
                authoritative_digest = result_content_sha256
                if kind is ReviewDecisionKind.CERTIFIED:
                    cursor.execute(LOCK_REVIEW_RESULT_SQL, {"job_id": job_id})
                    result_row = cursor.fetchone()
                    if result_row is None:
                        connection.rollback()
                        raise ValueError(
                            "certification requires a tenant-owned terminal "
                            "succeeded job with a durable canonical result"
                        )
                    result_payload = _row_to_dict_with_keys(
                        result_row,
                        (
                            "job_id",
                            "document_id",
                            "status",
                            "result_ref",
                            "translation_bundle",
                        ),
                    )
                    job_status = str(job_payload.get("status") or "")
                    result_status = str(result_payload.get("status") or "")
                    durable_ref = str(result_payload.get("result_ref") or "").strip()
                    job_ref = (
                        None
                        if job_payload.get("result_ref") is None
                        else str(job_payload["result_ref"]).strip()
                    )
                    bundle = _decode_json_field(
                        result_payload.get("translation_bundle"), None
                    )
                    if (
                        job_status != "succeeded"
                        or result_status != "succeeded"
                        or not durable_ref
                        or job_ref != durable_ref
                        or not isinstance(bundle, dict)
                    ):
                        connection.rollback()
                        raise ValueError(
                            "certification requires a tenant-owned terminal "
                            "succeeded job with a durable canonical result "
                            "matching result_ref"
                        )
                    computed_digest = canonical_json_sha256(bundle)
                    supplied_ref = (result_ref or "").strip()
                    if supplied_ref and supplied_ref != durable_ref:
                        connection.rollback()
                        raise ValueError(
                            "certification result_ref does not match the durable "
                            "canonical result reference"
                        )
                    supplied_digest = (result_content_sha256 or "").strip().lower()
                    if supplied_digest and supplied_digest != computed_digest:
                        connection.rollback()
                        raise ValueError(
                            "certification result_content_sha256 does not match "
                            "the durable canonical translation-bundle digest"
                        )
                    # Authoritative binding is always recomputed under the lock.
                    authoritative_result_ref = durable_ref
                    authoritative_digest = computed_digest

                provisional = ReviewDecision(
                    review_id=review_id,
                    tenant_id=tenant_id,
                    job_id=job_id,
                    decision=kind.value,
                    reviewer=reviewer,
                    notes=notes,
                    display_name=display_name,
                    reference=reference or f"review:{tenant_id}/{job_id}/{review_id}",
                    result_ref=authoritative_result_ref,
                    result_content_sha256=authoritative_digest,
                )
                cursor.execute(
                    INSERT_REVIEW_DECISION_SQL,
                    {
                        "review_id": review_id,
                        "tenant_id": tenant_id,
                        "job_id": job_id,
                        "decision": kind.value,
                        "reviewer": reviewer,
                        "display_name": display_name,
                        "notes": notes,
                        "created_at": provisional.created_at,
                        "reference": provisional.reference,
                        "result_ref": provisional.result_ref,
                        "result_content_sha256": provisional.result_content_sha256,
                        "content_sha256": provisional.content_sha256,
                    },
                )
                row = cursor.fetchone()
                if row is None:
                    connection.rollback()
                    if kind is ReviewDecisionKind.CERTIFIED:
                        raise ValueError(
                            "certification requires a tenant-owned terminal "
                            "succeeded job with a durable canonical result "
                            "matching result_ref"
                        )
                    raise KeyError({"tenant_id": tenant_id, "job_id": job_id})
                connection.commit()
            except Exception:
                connection.rollback()
                raise
            return _review_from_row(row)

    def list(
        self,
        *,
        job_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[ReviewDecision]:
        rows = _execute_all(
            self.connection,
            LIST_REVIEW_DECISIONS_SQL,
            {"job_id": job_id, "tenant_id": tenant_id},
        )
        return [_review_from_row(row) for row in rows]


def _review_from_row(row: Any) -> ReviewDecision:
    payload = _row_to_dict_with_keys(
        row,
        (
            "sequence_id",
            "review_id",
            "tenant_id",
            "job_id",
            "decision",
            "reviewer",
            "display_name",
            "notes",
            "created_at",
            "reference",
            "result_ref",
            "result_content_sha256",
            "content_sha256",
        ),
    )
    return ReviewDecision(
        sequence=int(payload["sequence_id"]),
        review_id=str(payload["review_id"]),
        tenant_id=str(payload["tenant_id"]),
        job_id=str(payload["job_id"]),
        decision=str(payload["decision"]),
        reviewer=str(payload["reviewer"]),
        display_name=(
            None
            if payload.get("display_name") is None
            else str(payload["display_name"])
        ),
        notes=str(payload.get("notes") or ""),
        created_at=_iso_timestamp(payload["created_at"]),
        reference=str(payload["reference"]),
        result_ref=(
            None if payload.get("result_ref") is None else str(payload["result_ref"])
        ),
        result_content_sha256=(
            None
            if payload.get("result_content_sha256") is None
            else str(payload["result_content_sha256"])
        ),
        content_sha256=str(payload["content_sha256"]),
    )


class PostgresJobRepository:
    """Driver-neutral durable job ledger adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def create(
        self,
        *,
        document_id: str,
        target_language: str,
        provider_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> TranslationJob:
        metadata = metadata or {}
        params = {
            "job_id": str(metadata.get("job_id") or f"trjob_{uuid4().hex}"),
            "document_id": document_id,
            "target_language": target_language,
            "provider_id": provider_id,
            "tenant_id": str(metadata.get("tenant_id") or "standalone"),
            "metadata": _json_param(metadata),
        }
        return _execute_one_job(self.connection, INSERT_TRANSLATION_JOB_SQL, params)

    def mark_running(self, job_id: str) -> TranslationJob:
        # Sticky terminal CAS: do not revive succeeded/failed (force_fail race).
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(MARK_JOB_RUNNING_SQL, {"job_id": job_id})
                row = cursor.fetchone()
                if row is None:
                    cursor.execute(
                        "SELECT job_id, status, document_id, target_language, "
                        "provider_id, created_at, updated_at, completed_at, "
                        "metadata, error, result_ref FROM translation_jobs "
                        "WHERE job_id = %(job_id)s",
                        {"job_id": job_id},
                    )
                    row = cursor.fetchone()
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            if row is None:
                raise KeyError({"job_id": job_id})
            return _job_from_row(row)

    def mark_succeeded(
        self,
        job_id: str,
        *,
        translation_bundle: dict[str, Any],
    ) -> TranslationJob:
        with connection_scope(self.connection) as connection:
            result_ref = f"translation_results:{job_id}"
            cursor = connection.cursor()
            try:
                # Job status CAS first — never write succeeded results if
                # force_fail (or another terminal) already won.
                cursor.execute(
                    MARK_JOB_SUCCEEDED_SQL,
                    {"job_id": job_id, "result_ref": result_ref},
                )
                row = cursor.fetchone()
                if row is None:
                    # Sticky terminal: already succeeded/failed (force_fail race).
                    cursor.execute(
                        "SELECT job_id, status, document_id, target_language, "
                        "provider_id, created_at, updated_at, completed_at, "
                        "metadata, error, result_ref FROM translation_jobs "
                        "WHERE job_id = %(job_id)s",
                        {"job_id": job_id},
                    )
                    row = cursor.fetchone()
                else:
                    cursor.execute(
                        SAVE_RESULT_SQL,
                        {
                            "job_id": job_id,
                            "document_id": str(
                                translation_bundle.get("document_id") or job_id
                            ),
                            "status": "succeeded",
                            "translation_bundle": _json_param(translation_bundle),
                            "result_ref": result_ref,
                            "error": _json_param(None),
                            "metadata": _json_param(
                                {"source": "postgres_job_repository"}
                            ),
                        },
                    )
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            if row is None:
                raise KeyError({"job_id": job_id})
            job = _job_from_row(row)
            if job.status == "succeeded":
                job.translation_bundle = dict(translation_bundle)
            return job

    def mark_failed(self, job_id: str, *, error: dict[str, Any]) -> TranslationJob:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    MARK_JOB_FAILED_SQL,
                    {"job_id": job_id, "error": _json_param(error)},
                )
                row = cursor.fetchone()
                if row is None:
                    cursor.execute(
                        "SELECT job_id, status, document_id, target_language, "
                        "provider_id, created_at, updated_at, completed_at, "
                        "metadata, error, result_ref FROM translation_jobs "
                        "WHERE job_id = %(job_id)s",
                        {"job_id": job_id},
                    )
                    row = cursor.fetchone()
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            if row is None:
                raise KeyError({"job_id": job_id})
            return _job_from_row(row)

    def persist_whole_result_atomic(
        self,
        *,
        job_id: str,
        tenant_id: str,
        work_id: str,
        document_id: str,
        target_language: str,
        provider_id: str,
        status: str,
        translation_bundle: dict[str, Any] | None,
        error: dict[str, Any] | None,
    ) -> TranslationJob:
        """Lock and terminalize a non-segmented job exactly once."""

        with connection_scope(self.connection) as connection:
            if status not in {"succeeded", "failed"}:
                raise ValueError("whole result status must be terminal")
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GET_TRANSLATION_JOB_FOR_TENANT_SQL.rstrip(";") + " FOR UPDATE;",
                    {"job_id": job_id, "tenant_id": tenant_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise KeyError({"job_id": job_id, "tenant_id": tenant_id})
                job = _job_from_row(row)
                from edc_translation.governance import _coerce_strict_bool

                if _coerce_strict_bool(
                    job.metadata.get("segment_fanout", False), field="segment_fanout"
                ) or job.metadata.get("expected_segment_ids"):
                    raise ValueError("whole result cannot terminalize a segmented job")
                if job.document_id != document_id:
                    raise ValueError("result identity does not match durable job")
                if (
                    job.target_language != target_language
                    or job.provider_id != provider_id
                ):
                    raise ValueError(
                        "result execution contract does not match durable job"
                    )
                cursor.execute(
                    GET_JOB_SUBMISSION_OUTBOX_SQL,
                    {"job_id": job_id, "tenant_id": tenant_id},
                )
                submission_row = cursor.fetchone()
                if submission_row is None:
                    raise RuntimeError(
                        "durable job is missing its submission causation"
                    )
                submission_message = dict(
                    _outbox_event_from_row(submission_row).get("payload") or {}
                )
                submission_payload = dict(submission_message.get("payload") or {})
                expected_work_id = str(submission_payload.get("work_id") or "")
                submission_digest = str(submission_message.get("idempotency_key") or "")
                if not expected_work_id or work_id != expected_work_id:
                    raise ValueError(
                        "result work identity does not match durable submission"
                    )
                from edc_translation.outbox_contracts import message_idempotency_key

                if (
                    not submission_digest
                    or submission_digest != message_idempotency_key(submission_message)
                ):
                    raise RuntimeError("durable submission causation digest is invalid")
                result_ref = f"translation_results:{job_id}"
                if job.status in {"succeeded", "failed"}:
                    cursor.execute(GET_RESULT_SQL, {"job_id": job_id})
                    stored_row = cursor.fetchone()
                    if stored_row is None:
                        raise RuntimeError("terminal job is missing its durable result")
                    stored = _result_from_row(stored_row)
                    expected_ref = result_ref if stored.status == "succeeded" else None
                    if (
                        stored.document_id != document_id
                        or stored.status != job.status
                        or stored.result_ref != expected_ref
                    ):
                        raise RuntimeError("terminal job and durable result disagree")
                    stored_work_id = str(stored.metadata.get("work_id") or "")
                    stored_submission_digest = str(
                        stored.metadata.get(RESULT_SUBMISSION_DIGEST_METADATA_KEY) or ""
                    )
                    if (
                        stored_work_id != work_id
                        or stored_submission_digest != submission_digest
                    ):
                        raise RuntimeError(
                            "terminal result causation does not match durable submission"
                        )
                    incoming_digest = _terminal_result_digest(
                        status=status,
                        translation_bundle=translation_bundle,
                        error=error,
                    )
                    stored_digest = _terminal_result_digest(
                        status=stored.status,
                        translation_bundle=stored.translation_bundle,
                        error=stored.error,
                    )
                    if incoming_digest != stored_digest:
                        cursor.execute(
                            SAVE_AUDIT_EVENT_SQL,
                            {
                                "event_type": "translation.result.replay_conflict",
                                "outcome": AuditOutcome.DENIED.value,
                                "tenant_id": tenant_id,
                                "subject": "result-consumer",
                                "resource": job_id,
                                "timestamp": int(time()),
                                "details": _json_param(
                                    {
                                        "policy": "first_terminal_result_wins",
                                        "work_id": work_id,
                                        RESULT_SUBMISSION_DIGEST_METADATA_KEY: (
                                            submission_digest
                                        ),
                                        "accepted_result_sha256": stored_digest,
                                        "rejected_result_sha256": incoming_digest,
                                        "accepted_status": stored.status,
                                        "rejected_status": status,
                                    }
                                ),
                            },
                        )
                    connection.commit()
                    job.translation_bundle = (
                        dict(stored.translation_bundle)
                        if stored.translation_bundle is not None
                        else None
                    )
                    return job
                cursor.execute(
                    SAVE_RESULT_SQL,
                    {
                        "job_id": job_id,
                        "document_id": document_id,
                        "status": status,
                        "translation_bundle": _json_param(translation_bundle),
                        "result_ref": result_ref if status == "succeeded" else None,
                        "error": _json_param(error),
                        "metadata": _json_param(
                            {
                                "source": "kafka_result_consumer",
                                "work_id": work_id,
                                RESULT_SUBMISSION_DIGEST_METADATA_KEY: submission_digest,
                            }
                        ),
                    },
                )
                if cursor.fetchone() is None:
                    raise RuntimeError("whole result persistence returned no row")
                if status == "succeeded":
                    cursor.execute(
                        MARK_JOB_SUCCEEDED_SQL,
                        {"job_id": job_id, "result_ref": result_ref},
                    )
                else:
                    cursor.execute(
                        MARK_JOB_FAILED_SQL,
                        {"job_id": job_id, "error": _json_param(error)},
                    )
                terminal_row = cursor.fetchone()
                if terminal_row is None:
                    raise KeyError({"job_id": job_id})
                connection.commit()
                terminal = _job_from_row(terminal_row)
                terminal.translation_bundle = (
                    dict(translation_bundle) if translation_bundle is not None else None
                )
                return terminal
            except Exception:
                connection.rollback()
                raise

    def get(self, job_id: str) -> TranslationJob:
        return self._get_hydrated(
            GET_TRANSLATION_JOB_SQL,
            {"job_id": job_id},
        )

    def get_for_tenant(self, job_id: str, tenant_id: str) -> TranslationJob:
        """Resolve a job through the authoritative durable tenant column."""
        return self._get_hydrated(
            GET_TRANSLATION_JOB_FOR_TENANT_SQL,
            {"job_id": job_id, "tenant_id": tenant_id},
        )

    def _get_hydrated(
        self,
        sql: str,
        params: dict[str, Any],
    ) -> TranslationJob:
        """Read the job and canonical result in one leased transaction."""

        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(sql, params)
                row = cursor.fetchone()
                if row is None:
                    raise KeyError(params)
                job = self._hydrate_succeeded_result(_job_from_row(row), cursor=cursor)
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return job

    def _hydrate_succeeded_result(
        self,
        job: TranslationJob,
        *,
        cursor: DbCursor,
    ) -> TranslationJob:
        if job.status != "succeeded":
            return job
        cursor.execute(GET_RESULT_SQL, {"job_id": job.job_id})
        row = cursor.fetchone()
        if row is None:
            raise KeyError({"job_id": job.job_id})
        result = _result_from_row(row)
        expected_ref = f"translation_results:{job.job_id}"
        if (
            result.status != "succeeded"
            or result.document_id != job.document_id
            or result.result_ref != expected_ref
            or not isinstance(result.translation_bundle, dict)
        ):
            raise RuntimeError("succeeded job has an invalid durable result")
        job.translation_bundle = dict(result.translation_bundle)
        job.result_ref = str(result.result_ref)
        return job

    def persist_segment_result_atomic(
        self,
        *,
        result_message: dict[str, Any],
        expected_segment_ids: list[str],
    ) -> dict[str, Any]:
        """Serialize segment persistence and parent terminalization on the job row."""
        with connection_scope(self.connection) as connection:
            from edc_translation.outbox_contracts import (
                assemble_translation_bundle,
                message_idempotency_key,
                reassembly_readiness,
            )
            from edc_translation.contracts import (
                TRANSLATION_BUNDLE_SCHEMA,
                validate_payload,
            )

            payload = dict(result_message["payload"])
            job_id = str(payload["job_id"])
            tenant_id = str(payload["tenant_id"])
            segment_id = str(payload["segment_id"])
            cursor = connection.cursor()
            try:
                cursor.execute(
                    GET_TRANSLATION_JOB_FOR_TENANT_SQL.rstrip(";") + " FOR UPDATE;",
                    {"job_id": job_id, "tenant_id": tenant_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise KeyError({"job_id": job_id, "tenant_id": tenant_id})
                job = _job_from_row(row)
                established = job.metadata.get("expected_segment_ids")
                if job.document_id != str(payload.get("document_id")):
                    raise ValueError("result identity does not match durable job")
                if job.target_language != str(
                    payload.get("target_language")
                ) or job.provider_id != str(payload.get("provider_id")):
                    raise ValueError(
                        "result execution contract does not match durable job"
                    )
                if segment_id not in expected_segment_ids:
                    raise ValueError("segment_id is outside expected_segment_ids")
                if established is None:
                    raise ValueError(
                        "durable job has no trusted expected_segment_ids contract"
                    )
                if established != expected_segment_ids:
                    raise ValueError(
                        "expected_segment_ids conflicts with durable job contract"
                    )
                if job.status in {"succeeded", "failed"}:
                    if established is None:
                        raise ValueError(
                            "terminal job has no durable segment reassembly contract"
                        )
                    cursor.execute(
                        GET_SEGMENT_RESULT_SQL,
                        {"job_id": job_id, "segment_id": segment_id},
                    )
                    stored_row = cursor.fetchone()
                    if stored_row is None:
                        if job.status != "failed":
                            raise ValueError(
                                "terminal segment replay has no durable segment result"
                            )
                        # A failure may terminalize the parent before results from
                        # other segment partitions arrive. Persist those
                        # contract-valid late messages so their offsets can be
                        # acknowledged, without allowing them to rewrite the
                        # canonical failed parent state.
                        cursor.execute(
                            UPSERT_SEGMENT_RESULT_SQL,
                            {
                                "job_id": job_id,
                                "segment_id": segment_id,
                                "idempotency_key": message_idempotency_key(
                                    result_message
                                ),
                                "message": _json_param(result_message),
                            },
                        )
                        if cursor.fetchone() is None:
                            raise ValueError(
                                f"conflicting duplicate result for segment_id: {segment_id}"
                            )
                        connection.commit()
                        return {
                            "ready": False,
                            "job_id": job_id,
                            "job_terminal_status": "failed",
                            "replayed": False,
                            "late_segment_persisted": True,
                        }
                    stored = _row_to_dict_with_keys(
                        stored_row,
                        (
                            "job_id",
                            "segment_id",
                            "idempotency_key",
                            "message",
                            "created_at",
                        ),
                    )
                    stored_message = dict(_decode_json_field(stored.get("message"), {}))
                    incoming_key = message_idempotency_key(result_message)
                    if (
                        str(stored.get("idempotency_key")) != incoming_key
                        or stored_message != result_message
                    ):
                        raise ValueError("conflicting terminal segment replay")
                    connection.commit()
                    return {
                        "ready": job.status == "succeeded",
                        "job_id": job_id,
                        "job_terminal_status": job.status,
                        "replayed": True,
                    }

                cursor.execute(
                    UPSERT_SEGMENT_RESULT_SQL,
                    {
                        "job_id": job_id,
                        "segment_id": segment_id,
                        "idempotency_key": message_idempotency_key(result_message),
                        "message": _json_param(result_message),
                    },
                )
                if cursor.fetchone() is None:
                    raise ValueError(
                        f"conflicting duplicate result for segment_id: {segment_id}"
                    )
                cursor.execute(LIST_SEGMENT_RESULTS_SQL, {"job_id": job_id})
                results = [
                    dict(
                        _decode_json_field(
                            _row_to_dict_with_keys(
                                item,
                                (
                                    "job_id",
                                    "segment_id",
                                    "idempotency_key",
                                    "message",
                                    "created_at",
                                ),
                            ).get("message"),
                            {},
                        )
                    )
                    for item in cursor.fetchall()
                ]
                readiness = reassembly_readiness(
                    job_id=job_id,
                    expected_segment_ids=expected_segment_ids,
                    result_messages=results,
                )
                failed = [
                    dict(item["payload"])
                    for item in results
                    if dict(item["payload"]).get("status") == "failed"
                ]
                if failed:
                    # Parent state is canonical regardless of which failed segment
                    # arrives first. Detailed failures remain durable in the
                    # individual translation_segment_results messages.
                    error = {
                        "code": "segment_failed",
                        "message": "one or more translation segments failed",
                    }
                    cursor.execute(
                        MARK_JOB_FAILED_SQL,
                        {"job_id": job_id, "error": _json_param(error)},
                    )
                    if cursor.fetchone() is None:
                        raise KeyError({"job_id": job_id})
                    terminal = "failed"
                elif readiness["ready"]:
                    bundle = assemble_translation_bundle(
                        job_id=job_id,
                        tenant_id=tenant_id,
                        expected_segment_ids=expected_segment_ids,
                        result_messages=results,
                    )
                    validate_payload(bundle, TRANSLATION_BUNDLE_SCHEMA)
                    completion = {
                        "contract_version": "translation-kafka-v1",
                        "job_id": job_id,
                        "tenant_id": tenant_id,
                        "expected_segment_ids": sorted(expected_segment_ids),
                        "result_messages": sorted(
                            results,
                            key=lambda value: str(
                                value["payload"]["segment_id"]  # type: ignore[index]
                            ),
                        ),
                        "translation_bundle": bundle,
                    }
                    cursor.execute(
                        UPSERT_REASSEMBLY_SQL,
                        {
                            "job_id": job_id,
                            "idempotency_key": message_idempotency_key(completion),
                            "payload": _json_param(completion),
                        },
                    )
                    if cursor.fetchone() is None:
                        raise ValueError(f"conflicting reassembly for job_id: {job_id}")
                    result_ref = f"translation_results:{job_id}"
                    cursor.execute(
                        SAVE_RESULT_SQL,
                        {
                            "job_id": job_id,
                            "document_id": str(bundle["document_id"]),
                            "status": "succeeded",
                            "translation_bundle": _json_param(bundle),
                            "result_ref": result_ref,
                            "error": _json_param(None),
                            "metadata": _json_param({"source": "segment_reassembly"}),
                        },
                    )
                    cursor.execute(
                        MARK_JOB_SUCCEEDED_SQL,
                        {"job_id": job_id, "result_ref": result_ref},
                    )
                    if cursor.fetchone() is None:
                        raise KeyError({"job_id": job_id})
                    terminal = "succeeded"
                    readiness["translation_bundle"] = bundle
                else:
                    terminal = None
                connection.commit()
                if terminal is not None:
                    readiness.update(
                        {"job_id": job_id, "job_terminal_status": terminal}
                    )
                return readiness
            except Exception:
                connection.rollback()
                raise

    def list(self, *, tenant_id: str | None = None) -> list[TranslationJob]:
        # Prefer SQL filter on translation_jobs.tenant_id (dedicated column).
        if tenant_id is None:
            rows = _execute_all(self.connection, LIST_TRANSLATION_JOBS_SQL, {})
        else:
            rows = _execute_all(
                self.connection,
                LIST_TRANSLATION_JOBS_BY_TENANT_SQL,
                {"tenant_id": tenant_id},
            )
        return [_job_from_row(row) for row in rows]

    def clear(self) -> None:
        raise NotImplementedError("PostgresJobRepository.clear is intentionally absent")


class PostgresSubmitWorkQueue:
    """Durable submit adapter that queues work without executing it in-process.

    Honors caller ``idempotency_key`` the same way as
    :class:`PostgresTransactionalOutboxSubmitQueue`: a transient key becomes a
    tenant-scoped ``trjob_idem_{sha256}`` job id; raw keys are stripped before
    persistence. Safe retries with an identical request return the existing job;
    incompatible reuse raises :class:`IdempotencyConflictError` (API 409).
    """

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def submit(
        self,
        work_item: TranslationWorkItem,
        *,
        repository: Any,
        executor: Any,
        error_mapper: Any,
    ) -> TranslationJob:
        del repository, executor, error_mapper
        # Fail closed before any job/queue side effect.
        work_item.validate(require_governance_snapshot=True)
        work_item = _durable_submission_identity(work_item)
        work_item.validate(require_governance_snapshot=True)
        metadata = dict(work_item.metadata)
        metadata.setdefault("job_id", work_item.resolved_job_id)
        metadata.setdefault("tenant_id", work_item.tenant_id)
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    INSERT_TRANSLATION_JOB_IDEMPOTENT_SQL,
                    {
                        "job_id": work_item.resolved_job_id,
                        "document_id": work_item.document_id,
                        "target_language": work_item.target_language,
                        "provider_id": work_item.provider_id,
                        "tenant_id": work_item.tenant_id,
                        "metadata": _json_param(metadata),
                    },
                )
                row = cursor.fetchone()
                if row is None:
                    job = self._load_duplicate(cursor, work_item)
                    connection.commit()
                    return job
                cursor.execute(
                    ENQUEUE_WORK_ITEM_SQL,
                    {
                        "work_id": work_item.resolved_work_id,
                        "job_id": work_item.resolved_job_id,
                        "priority": _work_priority(metadata),
                        "payload": _json_param(work_item.to_message()),
                    },
                )
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return _job_from_row(row)

    @staticmethod
    def _load_duplicate(
        cursor: DbCursor,
        work_item: TranslationWorkItem,
    ) -> TranslationJob:
        from edc_translation.outbox_contracts import message_idempotency_key

        cursor.execute(GET_TRANSLATION_JOB_SQL, {"job_id": work_item.resolved_job_id})
        existing_row = cursor.fetchone()
        cursor.execute(
            GET_WORK_ITEM_BY_WORK_ID_SQL,
            {"work_id": work_item.resolved_work_id},
        )
        work_row = cursor.fetchone()
        if existing_row is None or work_row is None:
            raise RuntimeError(
                "existing job submission is missing its durable work queue item"
            )
        job = _job_from_row(existing_row)
        existing_payload = _payload_from_row(work_row)
        expected_payload = work_item.to_message()
        if (
            job.document_id != work_item.document_id
            or job.target_language != work_item.target_language
            or job.provider_id != work_item.provider_id
            or job.metadata.get("tenant_id") != work_item.tenant_id
            or existing_payload.get("tenant_id") != work_item.tenant_id
            or existing_payload.get("document_id") != work_item.document_id
            or existing_payload.get("target_language") != work_item.target_language
            or existing_payload.get("provider_id") != work_item.provider_id
            or message_idempotency_key(existing_payload)
            != message_idempotency_key(expected_payload)
        ):
            raise IdempotencyConflictError()
        return job


class PostgresTransactionalOutboxSubmitQueue:
    """Atomically persist a job and its Kafka submission event.

    Kafka publication is deliberately outside the request transaction.  A
    supervised outbox publisher can only observe the event after commit, so a
    broker acknowledgement can never precede durable job creation.
    """

    def __init__(
        self,
        connection_source: Any | None = None,
        *,
        connection_factory: Callable[[], DbConnection] | None = None,
    ) -> None:
        # Prefer ConnectionSource. A bare callable remains supported as the
        # historical connection_factory positional form used by unit tests.
        from edc_translation.postgres_runtime import CallableConnectionSource

        if connection_factory is not None and connection_source is not None:
            raise TypeError("pass only one of connection_source or connection_factory")
        candidate = (
            connection_source if connection_source is not None else connection_factory
        )
        if candidate is None:
            raise TypeError("connection_source or connection_factory is required")
        # ConnectionSource, bare factory, or direct DbConnection are all accepted.
        # Annotate as Any so mypy does not pin the attribute to only one form.
        resolved: Any
        factory: Callable[[], DbConnection] | None
        if callable(candidate) and not hasattr(candidate, "cursor"):
            connection_cm = getattr(candidate, "connection", None)
            if not callable(connection_cm):
                resolved = CallableConnectionSource(candidate)
                factory = candidate  # type: ignore[assignment]
                self.connection = resolved
                self.connection_factory = factory
                return
        resolved = candidate
        self.connection = resolved
        self.connection_factory = None

    def submit(
        self,
        work_item: TranslationWorkItem,
        *,
        repository: Any,
        executor: Any,
        error_mapper: Any,
    ) -> TranslationJob:
        del repository, executor, error_mapper
        # Fail closed before any job/outbox side effect.
        work_item.validate(require_governance_snapshot=True)
        from edc_translation.outbox_contracts import (
            build_document_segment_fanout,
            build_outbox_event,
        )

        work_item = _durable_submission_identity(work_item)
        work_item.validate(require_governance_snapshot=True)
        metadata = dict(work_item.metadata)
        metadata.setdefault("job_id", work_item.resolved_job_id)
        metadata.setdefault("tenant_id", work_item.tenant_id)
        # Strict bool: string "false" is truthy and would incorrectly enable
        # segment fanout (bool("false") is True).
        from edc_translation.governance import _coerce_strict_bool

        segmented = _coerce_strict_bool(
            metadata.get("segment_fanout", False), field="segment_fanout"
        )
        segment_events = (
            build_document_segment_fanout(
                work_item,
                spans_per_segment=int(metadata.get("spans_per_segment", 1)),
            )
            if segmented
            else []
        )
        event = build_outbox_event(
            job_id=work_item.resolved_job_id,
            tenant_id=work_item.tenant_id,
            event_type="translation.job.submitted",
            key=work_item.resolved_work_id,
            payload=work_item.to_message(),
        )
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    INSERT_TRANSLATION_JOB_IDEMPOTENT_SQL,
                    {
                        "job_id": work_item.resolved_job_id,
                        "document_id": work_item.document_id,
                        "target_language": work_item.target_language,
                        "provider_id": work_item.provider_id,
                        "tenant_id": work_item.tenant_id,
                        "metadata": _json_param(metadata),
                    },
                )
                row = cursor.fetchone()
                if row is None:
                    if segmented:
                        job = self._load_segmented_duplicate(cursor, work_item)
                        PostgresOutbox(connection).enqueue_segment_fanout(
                            job_id=work_item.resolved_job_id,
                            tenant_id=work_item.tenant_id,
                            events=segment_events,
                        )
                        return job
                    job = self._load_duplicate(cursor, work_item, event)
                    connection.commit()
                    return job
                if segmented:
                    PostgresOutbox(connection).enqueue_segment_fanout(
                        job_id=work_item.resolved_job_id,
                        tenant_id=work_item.tenant_id,
                        events=segment_events,
                    )
                    return _job_from_row(row)
                cursor.execute(
                    ENQUEUE_OUTBOX_EVENT_SQL,
                    {
                        "aggregate_type": event["aggregate_type"],
                        "aggregate_id": event["aggregate_id"],
                        "event_type": event["event_type"],
                        "payload": _json_param(event["payload"]),
                    },
                )
            except Exception:
                connection.rollback()
                raise
            else:
                connection.commit()
                return _job_from_row(row)

    @staticmethod
    def _load_segmented_duplicate(
        cursor: DbCursor,
        work_item: TranslationWorkItem,
    ) -> TranslationJob:
        cursor.execute(GET_TRANSLATION_JOB_SQL, {"job_id": work_item.resolved_job_id})
        row = cursor.fetchone()
        if row is None:
            raise RuntimeError(
                "existing segmented submission is missing its durable job"
            )
        job = _job_from_row(row)
        from edc_translation.governance import _coerce_strict_bool

        if not _coerce_strict_bool(
            job.metadata.get("segment_fanout", False), field="segment_fanout"
        ):
            raise IdempotencyConflictError()
        if (
            job.document_id != work_item.document_id
            or job.target_language != work_item.target_language
            or job.provider_id != work_item.provider_id
            or job.metadata.get("tenant_id") != work_item.tenant_id
            or int(job.metadata.get("spans_per_segment", 1))
            != int(work_item.metadata.get("spans_per_segment", 1))
        ):
            raise IdempotencyConflictError()
        return job

    @staticmethod
    def _load_duplicate(
        cursor: DbCursor,
        work_item: TranslationWorkItem,
        event: dict[str, Any],
    ) -> TranslationJob:
        cursor.execute(GET_TRANSLATION_JOB_SQL, {"job_id": work_item.resolved_job_id})
        existing_row = cursor.fetchone()
        cursor.execute(
            GET_JOB_SUBMISSION_OUTBOX_SQL,
            {"job_id": work_item.resolved_job_id, "tenant_id": work_item.tenant_id},
        )
        outbox_row = cursor.fetchone()
        if existing_row is None or outbox_row is None:
            raise RuntimeError(
                "existing job submission is missing its durable outbox event"
            )
        job = _job_from_row(existing_row)
        existing_event = _outbox_event_from_row(outbox_row)
        expected_message = event["payload"]
        from edc_translation.governance import _coerce_strict_bool

        if _coerce_strict_bool(
            job.metadata.get("segment_fanout", False), field="segment_fanout"
        ) != _coerce_strict_bool(
            work_item.metadata.get("segment_fanout", False), field="segment_fanout"
        ):
            raise IdempotencyConflictError()
        if (
            job.document_id != work_item.document_id
            or job.target_language != work_item.target_language
            or job.provider_id != work_item.provider_id
            or job.metadata.get("tenant_id") != work_item.tenant_id
            or existing_event["payload"].get("tenant_id") != work_item.tenant_id
            or existing_event["payload"].get("payload", {}).get("tenant_id")
            != work_item.tenant_id
            or existing_event["payload"].get("idempotency_key")
            != expected_message.get("idempotency_key")
        ):
            raise IdempotencyConflictError()
        return job


def _durable_submission_identity(work_item: TranslationWorkItem) -> TranslationWorkItem:
    """Give durable submissions an explicit tenant-scoped identity."""
    from dataclasses import replace

    if work_item.job_id:
        return replace(work_item, idempotency_key=None)
    supplied_key = work_item.idempotency_key
    if supplied_key is None:
        job_id = f"trjob_{uuid4().hex}"
    else:
        digest = hashlib.sha256(
            f"{work_item.tenant_id}\0{supplied_key}".encode("utf-8")
        ).hexdigest()
        job_id = f"trjob_idem_{digest}"
    return replace(
        work_item,
        idempotency_key=None,
        job_id=job_id,
        work_id=f"{job_id}:document",
    )


class PostgresResultStore:
    """Driver-neutral result store adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def save(self, record: ResultRecord) -> ResultRecord:
        params = {
            "job_id": record.job_id,
            "document_id": record.document_id,
            "status": record.status,
            "translation_bundle": _json_param(record.translation_bundle),
            "result_ref": record.result_ref,
            "error": _json_param(record.error),
            "metadata": _json_param(record.metadata),
        }
        return _result_from_row(_execute_one(self.connection, SAVE_RESULT_SQL, params))

    def get(self, job_id: str) -> ResultRecord:
        return _result_from_row(
            _execute_one(self.connection, GET_RESULT_SQL, {"job_id": job_id})
        )

    def list(self) -> list[ResultRecord]:
        rows = _execute_all(self.connection, LIST_RESULTS_SQL, {})
        return [_result_from_row(row) for row in rows]


class PostgresEvidenceStore:
    """Driver-neutral evidence bundle adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def save(self, job_id: str, evidence_bundle: dict[str, Any]) -> dict[str, Any]:
        from edc_translation.stores import EvidenceConflictError

        row = _execute_optional(
            self.connection,
            SAVE_EVIDENCE_BUNDLE_SQL,
            {
                "job_id": job_id,
                "evidence_bundle": _json_param(evidence_bundle),
            },
        )
        if row is None:
            raise EvidenceConflictError(
                f"evidence for job {job_id} already exists with a different digest"
            )
        return _evidence_bundle_from_row(row)

    def get(self, job_id: str) -> dict[str, Any]:
        row = _execute_one(
            self.connection,
            GET_EVIDENCE_BUNDLE_SQL,
            {"job_id": job_id},
        )
        return _evidence_bundle_from_row(row)


class PostgresAuditStore:
    """Driver-neutral audit event adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def record(self, event: AuditEvent) -> AuditEvent:
        _execute_none(
            self.connection,
            SAVE_AUDIT_EVENT_SQL,
            _audit_event_params(event),
        )
        return event

    def list_events(
        self,
        *,
        tenant_id: str | None = None,
        event_type: str | None = None,
    ) -> list[AuditEvent]:
        rows = _execute_all(
            self.connection,
            LIST_AUDIT_EVENTS_SQL,
            {"tenant_id": tenant_id, "event_type": event_type},
        )
        return [_audit_event_from_row(row) for row in rows]


class PostgresTokenStore:
    """Driver-neutral API token metadata adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def save(self, record: ApiTokenRecord) -> ApiTokenRecord:
        if (
            record.token_version != 1
            or record.lookup_digest is None
            or re.fullmatch(r"[0-9a-f]{64}", record.lookup_digest) is None
        ):
            raise AuthError("new API tokens must use indexed v1 format")
        if not record.token_hash.startswith("pbkdf2_sha256$210000$"):
            raise AuthError("new API tokens must retain slow-hash verification")
        if record.revision != 0:
            raise AuthError("new API token revision must start at zero")
        _execute_none(self.connection, SAVE_TOKEN_SQL, _token_params(record))
        return record

    def authenticate(self, token: str, *, now: int | None = None) -> Principal:
        """Authenticate one indexed v1 token and durably audit the decision."""

        lookup_digest = api_token_v1_lookup_digest(token)
        if lookup_digest is None:
            raise AuthError("unsupported API token version; rotation required")
        current = int(time()) if now is None else now
        denial: AuthError | None = None
        principal: Principal | None = None
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    AUTHENTICATE_TOKEN_SQL,
                    {"lookup_digest": lookup_digest},
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuthError("API token was not found")
                record = _token_from_row(row)
                if record.token_version != 1 or not hmac.compare_digest(
                    record.lookup_digest or "", lookup_digest
                ):
                    raise RuntimeError("indexed API token lookup returned invalid metadata")

                principal = _principal_from_token_record(record)
                denial_reason: str | None = None
                if not verify_api_token(token, record.token_hash):
                    denial_reason = "hash_verification_failed"
                    denial = AuthError("API token was not found")
                elif record.revoked_at is not None:
                    denial_reason = "revoked"
                    denial = AuthError("API token is expired or revoked")
                elif record.expires_at is not None and record.expires_at <= current:
                    denial_reason = "expired"
                    denial = AuthError("API token is expired or revoked")

                if denial is not None:
                    cursor.execute(
                        SAVE_AUDIT_EVENT_SQL,
                        _audit_event_params(
                            audit_event(
                                event_type="api_token.denied",
                                outcome=AuditOutcome.DENIED,
                                principal=principal,
                                resource=record.token_id,
                                details={"reason": denial_reason},
                                now=current,
                            )
                        ),
                    )
                else:
                    cursor.execute(
                        MARK_TOKEN_USED_SQL,
                        {
                            "token_id": record.token_id,
                            "last_used_at": current,
                            "revision": record.revision,
                        },
                    )
                    if cursor.fetchone() is None:
                        raise RuntimeError("API token revision changed while row was locked")
                    cursor.execute(
                        SAVE_AUDIT_EVENT_SQL,
                        _audit_event_params(
                            audit_event(
                                event_type="api_token.used",
                                outcome=AuditOutcome.SUCCESS,
                                principal=principal,
                                resource=record.token_id,
                                now=current,
                            )
                        ),
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        if denial is not None:
            raise denial
        if principal is None:
            raise RuntimeError("API token authentication completed without a principal")
        return principal

    def revoke(
        self,
        token_id: str,
        *,
        tenant_id: str,
        principal: Principal,
        now: int | None = None,
    ) -> ApiTokenRecord:
        """Tenant-bound row-locked revocation with an atomic durable audit."""

        if principal.tenant_id != tenant_id:
            raise AuthError("API token revocation tenant does not match principal")
        current = int(time()) if now is None else now
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    LOCK_TOKEN_FOR_REVOCATION_SQL,
                    {"token_id": token_id, "tenant_id": tenant_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise AuthError(f"API token not found for revocation: {token_id}")
                record = _token_from_row(row)
                cursor.execute(
                    REVOKE_TOKEN_SQL,
                    {
                        "token_id": token_id,
                        "tenant_id": tenant_id,
                        "revoked_at": current,
                        "revision": record.revision,
                    },
                )
                revoked_row = cursor.fetchone()
                if revoked_row is None:
                    raise RuntimeError("API token revision changed while row was locked")
                revoked = _token_from_row(revoked_row)
                cursor.execute(
                    SAVE_AUDIT_EVENT_SQL,
                    _audit_event_params(
                        audit_event(
                            event_type="api_token.revoked",
                            outcome=AuditOutcome.SUCCESS,
                            principal=principal,
                            resource=record.token_id,
                            now=current,
                        )
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return revoked

    def list(self, *, tenant_id: str | None = None) -> list[ApiTokenRecord]:
        rows = _execute_all(self.connection, LIST_TOKENS_SQL, {"tenant_id": tenant_id})
        return [_token_from_row(row) for row in rows]

    def get(self, token_id: str) -> ApiTokenRecord:
        return _token_from_row(
            _execute_one(self.connection, GET_TOKEN_SQL, {"token_id": token_id})
        )


class PostgresModelRegistryStore:
    """Driver-neutral model registry adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def save(self, status: ModelBundleStatus) -> ModelBundleStatus:
        if (
            status.approved
            or status.lifecycle_state != ModelLifecycleState.CANDIDATE.value
        ):
            raise ModelLifecycleError(
                "technical validation may persist candidate state only"
            )
        if not status.tenant_id.strip() or not status.model_id.strip():
            raise ModelLifecycleError("tenant_id and model_id must be non-empty")
        try:
            return _model_status_from_row(
                _execute_one(
                    self.connection,
                    SAVE_MODEL_STATUS_SQL,
                    _model_status_params(status),
                )
            )
        except KeyError as exc:
            raise ModelLifecycleConflict(
                "validated metadata cannot overwrite a transitioned model"
            ) from exc

    def list(self, *, tenant_id: str | None = None) -> list[ModelBundleStatus]:
        rows = _execute_all(
            self.connection,
            LIST_MODEL_STATUSES_SQL,
            {"tenant_id": tenant_id},
        )
        return [_model_status_from_row(row) for row in rows]

    def get(
        self,
        model_id: str,
        *,
        tenant_id: str = "standalone",
    ) -> ModelBundleStatus:
        return _model_status_from_row(
            _execute_one(
                self.connection,
                GET_MODEL_STATUS_SQL,
                {"tenant_id": tenant_id, "model_id": model_id},
            )
        )

    def transition(
        self,
        *,
        tenant_id: str,
        model_id: str,
        action: str,
        actor: str,
        expected_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus:
        with connection_scope(self.connection) as connection:
            _validate_model_transition_attribution(actor, reference, reason)
            cursor = connection.cursor()
            params = {"tenant_id": tenant_id, "model_id": model_id}
            try:
                cursor.execute(
                    MODEL_LIFECYCLE_TENANT_LOCK_SQL, {"tenant_id": tenant_id}
                )
                cursor.execute(GET_MODEL_STATUS_FOR_UPDATE_SQL, params)
                current_row = cursor.fetchone()
                if current_row is None:
                    raise ModelLifecycleConflict(
                        "model lifecycle transition target was not found"
                    )
                current = _model_status_from_row(current_row)
                if current.lifecycle_version != expected_version:
                    raise ModelLifecycleConflict(
                        "model lifecycle version changed; refresh before retrying"
                    )
                to_state = model_lifecycle_target(
                    action,
                    current_state=current.lifecycle_state,
                    valid=current.valid,
                )
                transition_params = {
                    **params,
                    "expected_version": expected_version,
                    "from_state": current.lifecycle_state,
                    "to_state": to_state,
                    "approved": to_state
                    in {
                        ModelLifecycleState.APPROVED.value,
                        ModelLifecycleState.ACTIVE.value,
                    },
                    "requires_valid": action
                    in {
                        ModelLifecycleAction.APPROVE.value,
                        ModelLifecycleAction.ACTIVATE.value,
                        ModelLifecycleAction.REACTIVATE.value,
                    },
                }
                cursor.execute(TRANSITION_MODEL_LIFECYCLE_SQL, transition_params)
                updated_row = cursor.fetchone()
                if updated_row is None:
                    raise ModelLifecycleConflict(
                        "model lifecycle changed or tenant already has an active model"
                    )
                updated = _model_status_from_row(updated_row)
                cursor.execute(
                    INSERT_MODEL_TRANSITION_SQL,
                    _model_transition_params(
                        tenant_id=tenant_id,
                        model_id=model_id,
                        action=action,
                        from_state=current.lifecycle_state,
                        to_state=updated.lifecycle_state,
                        actor=actor,
                        reference=reference,
                        reason=reason,
                        lifecycle_version=updated.lifecycle_version,
                    ),
                )
                if cursor.fetchone() is None:
                    raise RuntimeError("model lifecycle audit insert returned no row")
                if updated.lifecycle_state in {
                    ModelLifecycleState.ACTIVE.value,
                    ModelLifecycleState.REVOKED.value,
                }:
                    cursor.execute(
                        SYNC_MODEL_LIFECYCLE_CURRENT_STATE_SQL,
                        {
                            "tenant_id": tenant_id,
                            "model_id": model_id,
                            "state": (
                                "activation_pending"
                                if updated.lifecycle_state
                                == ModelLifecycleState.ACTIVE.value
                                else "revoked"
                            ),
                            "metadata": _json_param(
                                {
                                    "lifecycle_action": action,
                                    "lifecycle_version": updated.lifecycle_version,
                                }
                            ),
                        },
                    )
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return updated

    def rollback(
        self,
        *,
        tenant_id: str,
        active_model_id: str,
        rollback_model_id: str,
        actor: str,
        expected_active_version: int,
        expected_rollback_version: int,
        reference: str,
        reason: str,
    ) -> ModelBundleStatus:
        with connection_scope(self.connection) as connection:
            _validate_model_transition_attribution(actor, reference, reason)
            if active_model_id == rollback_model_id:
                raise ModelLifecycleError("rollback models must be different")
            cursor = connection.cursor()
            params = {
                "tenant_id": tenant_id,
                "active_model_id": active_model_id,
                "rollback_model_id": rollback_model_id,
                "expected_active_version": expected_active_version,
                "expected_rollback_version": expected_rollback_version,
            }
            try:
                cursor.execute(
                    MODEL_LIFECYCLE_TENANT_LOCK_SQL, {"tenant_id": tenant_id}
                )
                cursor.execute(
                    GET_MODEL_STATUS_FOR_UPDATE_SQL,
                    {"tenant_id": tenant_id, "model_id": active_model_id},
                )
                active_row = cursor.fetchone()
                cursor.execute(
                    GET_MODEL_STATUS_FOR_UPDATE_SQL,
                    {"tenant_id": tenant_id, "model_id": rollback_model_id},
                )
                rollback_row = cursor.fetchone()
                if active_row is None or rollback_row is None:
                    raise ModelLifecycleConflict(
                        "rollback model lifecycle target was not found"
                    )
                active = _model_status_from_row(active_row)
                rollback = _model_status_from_row(rollback_row)
                if (
                    active.lifecycle_version != expected_active_version
                    or rollback.lifecycle_version != expected_rollback_version
                ):
                    raise ModelLifecycleConflict(
                        "model lifecycle version changed; refresh before retrying"
                    )
                if not active.is_active_and_approved:
                    raise ModelLifecycleConflict(
                        "rollback source is not the active model"
                    )
                if (
                    not rollback.valid
                    or not rollback.approved
                    or rollback.lifecycle_state != ModelLifecycleState.APPROVED.value
                ):
                    raise ModelLifecycleConflict(
                        "rollback target must be valid and explicitly approved"
                    )

                cursor.execute(ROLLBACK_DEACTIVATE_MODEL_SQL, params)
                deactivated_row = cursor.fetchone()
                if deactivated_row is None:
                    raise ModelLifecycleConflict(
                        "active model changed before rollback could be applied"
                    )
                deactivated = _model_status_from_row(deactivated_row)
                cursor.execute(ROLLBACK_ACTIVATE_MODEL_SQL, params)
                activated_row = cursor.fetchone()
                if activated_row is None:
                    raise ModelLifecycleConflict(
                        "rollback target changed before rollback could be applied"
                    )
                activated = _model_status_from_row(activated_row)

                for status, from_state, to_state in (
                    (
                        deactivated,
                        ModelLifecycleState.ACTIVE.value,
                        ModelLifecycleState.APPROVED.value,
                    ),
                    (
                        activated,
                        ModelLifecycleState.APPROVED.value,
                        ModelLifecycleState.ACTIVE.value,
                    ),
                ):
                    cursor.execute(
                        INSERT_MODEL_TRANSITION_SQL,
                        _model_transition_params(
                            tenant_id=tenant_id,
                            model_id=status.model_id,
                            action=ModelLifecycleAction.ROLLBACK.value,
                            from_state=from_state,
                            to_state=to_state,
                            actor=actor,
                            reference=reference,
                            reason=reason,
                            lifecycle_version=status.lifecycle_version,
                        ),
                    )
                    if cursor.fetchone() is None:
                        raise RuntimeError(
                            "model lifecycle audit insert returned no row"
                        )

                for status, state in (
                    (deactivated, "rollback_deactivated"),
                    (activated, "activation_pending"),
                ):
                    cursor.execute(
                        SYNC_MODEL_LIFECYCLE_CURRENT_STATE_SQL,
                        {
                            "tenant_id": tenant_id,
                            "model_id": status.model_id,
                            "state": state,
                            "metadata": _json_param(
                                {
                                    "lifecycle_action": ModelLifecycleAction.ROLLBACK.value,
                                    "lifecycle_version": status.lifecycle_version,
                                }
                            ),
                        },
                    )
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return activated

    def list_transitions(
        self,
        *,
        tenant_id: str,
        model_id: str | None = None,
    ) -> builtins.list[ModelLifecycleTransition]:
        rows = _execute_all(
            self.connection,
            LIST_MODEL_TRANSITIONS_SQL,
            {"tenant_id": tenant_id, "model_id": model_id},
        )
        return [_model_transition_from_row(row) for row in rows]

    def upsert_current_state(
        self,
        *,
        tenant_id: str,
        model_id: str,
        state: str,
        worker_id: str | None = None,
        model_profile: str | None = None,
        loaded_at: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                # Serialize worker state projections with approve/revoke/rollback.
                # Without the shared tenant lock, a prewarm that observed an active
                # model could block behind revoke's current-state update and then
                # overwrite the committed revoked projection with stale state.
                cursor.execute(
                    MODEL_LIFECYCLE_TENANT_LOCK_SQL, {"tenant_id": tenant_id}
                )
                cursor.execute(
                    UPSERT_CURRENT_MODEL_STATE_SQL,
                    {
                        "tenant_id": tenant_id,
                        "model_id": model_id,
                        "state": state,
                        "worker_id": worker_id,
                        "model_profile": model_profile,
                        "loaded_at": loaded_at,
                        "metadata": _json_param(metadata or {}),
                    },
                )
                row = cursor.fetchone()
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return row is not None


def _require_executable_submitted_job_identity(
    *,
    event_type: str,
    aggregate_id: str,
    payload: dict[str, Any],
) -> None:
    """Validate full canonical identity before durable submitted-job side effects.

    Uses existing envelope/work-item validators rather than partial field copies.
    Invalid governed envelopes produce zero durable side effects.
    """

    if event_type != "translation.job.submitted":
        return
    from edc_translation.outbox_contracts import _validate_message

    message = dict(payload)
    # Executable outbox rows must always carry the canonical durable envelope.
    # Accepting a bare governed work item would persist a poison row that the
    # publisher/consumer can only reject after the database side effect.
    _validate_message(message)
    if str(message.get("event_type")) != event_type:
        raise ValueError(
            "outbox event_type does not match submitted-job message event_type"
        )
    if str(message.get("job_id")) != str(aggregate_id):
        raise ValueError(
            "outbox aggregate_id does not match submitted-job message job_id"
        )
    work_item = TranslationWorkItem.from_message(
        dict(message["payload"]),
        require_governance_snapshot=True,
    )
    if work_item.resolved_job_id != str(aggregate_id):
        raise ValueError(
            "submitted-job work item job_id does not match outbox aggregate_id"
        )
    if work_item.resolved_work_id != str(message.get("key")):
        raise ValueError("submitted-job work item work_id does not match message key")
    if work_item.tenant_id != str(message.get("tenant_id")):
        raise ValueError(
            "submitted-job work item tenant_id does not match message tenant_id"
        )


class PostgresOutbox:
    """Driver-neutral transactional outbox adapter for Kafka publishing."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def enqueue(
        self,
        *,
        aggregate_type: str,
        aggregate_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if event_type == "translation.segment.requested":
            raise ValueError(
                "segment fanout must use enqueue_segment_fanout to establish "
                "the durable expected_segment_ids contract"
            )
        # Fail closed before any DB write for executable submitted-job events.
        _require_executable_submitted_job_identity(
            event_type=event_type,
            aggregate_id=aggregate_id,
            payload=payload,
        )
        row = _execute_one(
            self.connection,
            ENQUEUE_OUTBOX_EVENT_SQL,
            {
                "aggregate_type": aggregate_type,
                "aggregate_id": aggregate_id,
                "event_type": event_type,
                "payload": _json_param(payload),
            },
        )
        return _outbox_event_from_row(row)

    def enqueue_segment_fanout(
        self,
        *,
        job_id: str,
        tenant_id: str,
        events: list[dict[str, Any]],
    ) -> list[str]:
        """Establish a trusted segment contract and its outbox rows atomically."""
        with connection_scope(self.connection) as connection:
            from edc_translation.kafka_backend import TranslationSegmentMessage
            from edc_translation.outbox_contracts import (
                _validate_message,
                message_idempotency_key,
            )

            if not events:
                raise ValueError("segment fanout events must not be empty")
            segment_ids: list[str] = []
            normalized_events: list[dict[str, Any]] = []
            for event in events:
                message = dict(event.get("payload") or {})
                # Validate any caller-supplied idempotency key before deriving the
                # final fanout contract and recomputing its canonical key.
                _validate_message(message)
                payload = dict(message.get("payload") or {})
                segment_id = str(payload.get("segment_id") or "")
                if (
                    event.get("aggregate_type") != "translation_job"
                    or message.get("event_type") != "translation.segment.requested"
                    or event.get("aggregate_id") != job_id
                    or event.get("event_type") != "translation.segment.requested"
                    or message.get("job_id") != job_id
                    or message.get("tenant_id") != tenant_id
                    or payload.get("job_id") != job_id
                    or payload.get("tenant_id") != tenant_id
                    or message.get("key") != segment_id
                    or not segment_id
                ):
                    raise ValueError("segment fanout event identity is invalid")
                # Full segment envelope + root governance before any durable write.
                segment = TranslationSegmentMessage.from_payload(payload)
                if segment.segment_id != segment_id or segment.work_id != str(
                    payload.get("work_id")
                ):
                    raise ValueError("segment fanout event identity is invalid")
                segment_ids.append(segment_id)
                normalized_events.append(
                    {
                        **event,
                        "payload": {
                            **message,
                            "payload": payload,
                        },
                    }
                )
            if len(segment_ids) != len(set(segment_ids)):
                raise ValueError("segment fanout IDs must be unique")

            for event in normalized_events:
                message = dict(event["payload"])
                payload = dict(message["payload"])
                metadata = dict(payload.get("metadata") or {})
                caller_expected = metadata.get("expected_segment_ids")
                if caller_expected is not None and caller_expected != segment_ids:
                    raise ValueError(
                        "segment fanout expected_segment_ids conflicts with derived order"
                    )
                metadata["expected_segment_ids"] = list(segment_ids)
                payload["metadata"] = metadata
                message["payload"] = payload
                message["idempotency_key"] = message_idempotency_key(message)
                _validate_message(message)
                event["payload"] = message

            cursor = connection.cursor()
            try:
                cursor.execute(
                    GET_TRANSLATION_JOB_FOR_TENANT_SQL.rstrip(";") + " FOR UPDATE;",
                    {"job_id": job_id, "tenant_id": tenant_id},
                )
                row = cursor.fetchone()
                if row is None:
                    raise KeyError({"job_id": job_id, "tenant_id": tenant_id})
                job = _job_from_row(row)
                for event in normalized_events:
                    message = dict(event["payload"])
                    payload = dict(message["payload"])
                    headers = dict(message.get("headers") or {})
                    if (
                        payload.get("document_id") != job.document_id
                        or headers.get("document_id") != job.document_id
                        or payload.get("target_language") != job.target_language
                        or payload.get("provider_id") != job.provider_id
                        or headers.get("provider_id") != job.provider_id
                    ):
                        raise ValueError(
                            "segment fanout event does not match durable job execution contract"
                        )
                established = job.metadata.get("expected_segment_ids")
                if established is not None and established != segment_ids:
                    raise ValueError(
                        "expected_segment_ids conflicts with durable job contract"
                    )
                cursor.execute(GET_JOB_SEGMENT_OUTBOX_SQL, {"job_id": job_id})
                existing_rows = cursor.fetchall()
                if existing_rows:
                    existing_messages = [
                        _outbox_event_from_row(row)["payload"] for row in existing_rows
                    ]
                    requested_messages = [
                        dict(event["payload"]) for event in normalized_events
                    ]
                    if existing_messages != requested_messages:
                        raise IdempotencyConflictError()
                    connection.commit()
                    return segment_ids
                if job.status in {"succeeded", "failed"}:
                    raise ValueError(
                        "cannot establish fanout contract for terminal job"
                    )
                if established is not None:
                    raise RuntimeError(
                        "durable segment contract is missing its canonical outbox rows"
                    )
                if established is None:
                    cursor.execute(
                        "UPDATE translation_jobs SET metadata = jsonb_set(metadata, "
                        "'{expected_segment_ids}', %(expected)s::jsonb, true) "
                        "WHERE job_id = %(job_id)s AND tenant_id = %(tenant_id)s;",
                        {
                            "job_id": job_id,
                            "tenant_id": tenant_id,
                            "expected": _json_param(segment_ids),
                        },
                    )
                for event in normalized_events:
                    cursor.execute(
                        ENQUEUE_OUTBOX_EVENT_SQL,
                        {
                            "aggregate_type": event["aggregate_type"],
                            "aggregate_id": event["aggregate_id"],
                            "event_type": event["event_type"],
                            "payload": _json_param(event["payload"]),
                        },
                    )
                connection.commit()
                return segment_ids
            except Exception:
                connection.rollback()
                raise

    def claim(
        self,
        *,
        owner_id: str,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        if not owner_id.strip():
            raise ValueError("outbox owner_id must be non-empty")
        claim_token = uuid4().hex
        rows = _execute_all(
            self.connection,
            CLAIM_OUTBOX_EVENTS_SQL,
            {
                "limit": int(limit),
                "owner_id": owner_id,
                "claim_token": claim_token,
            },
        )
        return [_outbox_event_from_row(row) for row in rows]

    def mark_published(
        self,
        outbox_id: int,
        *,
        owner_id: str,
        claim_token: str,
        publish_attempts: int,
    ) -> None:
        _execute_one(
            self.connection,
            MARK_OUTBOX_PUBLISHED_SQL,
            {
                "outbox_id": int(outbox_id),
                "owner_id": owner_id,
                "claim_token": claim_token,
                "publish_attempts": int(publish_attempts),
            },
        )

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
        _execute_one(
            self.connection,
            MARK_OUTBOX_FAILED_SQL,
            {
                "outbox_id": int(outbox_id),
                "owner_id": owner_id,
                "claim_token": claim_token,
                "publish_attempts": int(publish_attempts),
                "error": _json_param(error),
                "retry": bool(retry),
            },
        )


class PostgresReassemblyStore:
    """Idempotent persistent segment-result and reassembly adapter."""

    def __init__(self, connection: DbConnection) -> None:
        self.connection = connection

    def put_segment_result(
        self,
        *,
        job_id: str,
        segment_id: str,
        idempotency_key: str,
        message: dict[str, Any],
    ) -> None:
        try:
            _execute_one(
                self.connection,
                UPSERT_SEGMENT_RESULT_SQL,
                {
                    "job_id": job_id,
                    "segment_id": segment_id,
                    "idempotency_key": idempotency_key,
                    "message": _json_param(message),
                },
            )
        except KeyError as exc:
            raise ValueError(
                f"conflicting duplicate result for segment_id: {segment_id}"
            ) from exc

    def list_segment_results(self, *, job_id: str) -> list[dict[str, Any]]:
        rows = _execute_all(
            self.connection,
            LIST_SEGMENT_RESULTS_SQL,
            {"job_id": job_id},
        )
        return [
            dict(
                _decode_json_field(
                    _row_to_dict_with_keys(
                        row,
                        (
                            "job_id",
                            "segment_id",
                            "idempotency_key",
                            "message",
                            "created_at",
                        ),
                    ).get("message"),
                    {},
                )
            )
            for row in rows
        ]

    def put_reassembly(
        self,
        *,
        job_id: str,
        idempotency_key: str,
        payload: dict[str, Any],
    ) -> None:
        try:
            _execute_one(
                self.connection,
                UPSERT_REASSEMBLY_SQL,
                {
                    "job_id": job_id,
                    "idempotency_key": idempotency_key,
                    "payload": _json_param(payload),
                },
            )
        except KeyError as exc:
            raise ValueError(f"conflicting reassembly for job_id: {job_id}") from exc


class PostgresWorkQueue:
    """Postgres queue adapter with DB-clock lease fencing for worker consumption.

    The adapter is intentionally driver-neutral. A production deployment can
    pass a psycopg-style connection without this package depending on a driver
    during local tests. Lease tokens/generations are process-local control state
    and never enter TranslationWorkItem payloads.
    """

    def __init__(
        self,
        connection: DbConnection,
        *,
        settings: PostgresQueueSettings,
    ) -> None:
        self.connection = connection
        self.settings = settings

    def poll(self):
        from edc_translation.worker import LeaseReceipt, QueueClaim
        import secrets

        lease_token = secrets.token_hex(16)
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    CLAIM_WORK_SQL,
                    self.settings.claim_params(lease_token=lease_token),
                )
                row = cursor.fetchone()
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            if row is None:
                return None
            payload = _payload_from_row(row)
            item = TranslationWorkItem.from_message(
                payload,
                require_governance_snapshot=True,
            )
            if isinstance(row, dict):
                generation = int(row["lease_generation"])
                expires = row["lease_expires_at"]
                token = str(row["lease_token"])
                work_id = str(row["work_id"])
                worker_id = str(row.get("locked_by") or self.settings.worker_id)
            else:
                # positional: work_id, job_id, payload, attempts, lease_token,
                # lease_generation, lease_expires_at, locked_by
                work_id = str(row[0])
                token = str(row[4])
                generation = int(row[5])
                expires = row[6]
                worker_id = str(row[7] or self.settings.worker_id)
            return QueueClaim(
                item=item,
                receipt=LeaseReceipt(
                    work_id=work_id,
                    worker_id=worker_id,
                    lease_token=token,
                    lease_generation=generation,
                    lease_expires_at=expires,
                ),
            )

    def renew(self, claim):
        from edc_translation.worker import LeaseReceipt, QueueClaim, StaleLeaseError

        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    RENEW_WORK_LEASE_SQL,
                    self.settings.fence_params(
                        work_id=claim.receipt.work_id,
                        lease_token=claim.receipt.lease_token,
                        lease_generation=claim.receipt.lease_generation,
                    ),
                )
                row = cursor.fetchone()
            except Exception:
                connection.rollback()
                raise
            if row is None:
                connection.rollback()
                raise StaleLeaseError(
                    f"renew rejected for work_id={claim.receipt.work_id}"
                )
            connection.commit()
            if isinstance(row, dict):
                expires = row["lease_expires_at"]
            else:
                expires = row[3]
            return QueueClaim(
                item=claim.item,
                receipt=LeaseReceipt(
                    work_id=claim.receipt.work_id,
                    worker_id=claim.receipt.worker_id,
                    lease_token=claim.receipt.lease_token,
                    lease_generation=claim.receipt.lease_generation,
                    lease_expires_at=expires,
                ),
            )

    def ack(self, claim, result: TranslationWorkerResult) -> None:
        from edc_translation.worker import StaleLeaseError

        item = claim.item
        with connection_scope(self.connection) as connection:
            if result.translation_bundle is None:
                raise ValueError(
                    "successful worker result must include translation_bundle"
                )
            result_ref = f"translation_results:{item.resolved_job_id}"
            cursor = connection.cursor()
            try:
                # Fence queue first (queue → results → jobs) to match nack/reaper
                # lock order and avoid AB-BA deadlock with concurrent reclaim paths.
                cursor.execute(
                    MARK_WORK_SUCCEEDED_SQL,
                    self.settings.fence_params(
                        work_id=claim.receipt.work_id,
                        lease_token=claim.receipt.lease_token,
                        lease_generation=claim.receipt.lease_generation,
                    ),
                )
                row = cursor.fetchone()
                if row is None:
                    raise StaleLeaseError(
                        f"ack rejected for work_id={claim.receipt.work_id}"
                    )
                # Job CAS after work fence. If force_fail already terminalized
                # the job, keep that status — do not write succeeded results or
                # success custody (queue row may still be work-succeeded).
                cursor.execute(
                    MARK_JOB_SUCCEEDED_SQL,
                    {"job_id": item.resolved_job_id, "result_ref": result_ref},
                )
                job_row = cursor.fetchone()
                if job_row is not None:
                    cursor.execute(
                        SAVE_RESULT_SQL,
                        {
                            "job_id": item.resolved_job_id,
                            "document_id": item.document_id,
                            "status": "succeeded",
                            "translation_bundle": _json_param(
                                result.translation_bundle
                            ),
                            "result_ref": result_ref,
                            "error": _json_param(None),
                            "metadata": _json_param(result.metadata),
                        },
                    )
                    _finalize_worker_job_custody(
                        cursor=cursor,
                        item=item,
                        status="succeeded",
                        translation_bundle=result.translation_bundle,
                        result_ref=result_ref,
                        metadata=dict(result.metadata or item.metadata or {}),
                        error=None,
                        actor=f"worker:{self.settings.worker_id}",
                    )
            except Exception:
                connection.rollback()
                raise
            connection.commit()

    def nack(self, claim, result: TranslationWorkerResult) -> None:
        from edc_translation.worker import StaleLeaseError

        item = claim.item
        with connection_scope(self.connection) as connection:
            error_json = json.dumps(result.error or {}, ensure_ascii=False)
            cursor = connection.cursor()
            try:
                cursor.execute(
                    MARK_WORK_FAILED_SQL,
                    self.settings.fail_params(
                        work_id=claim.receipt.work_id,
                        error_json=error_json,
                        lease_token=claim.receipt.lease_token,
                        lease_generation=claim.receipt.lease_generation,
                    ),
                )
                row = cursor.fetchone()
                if row is None:
                    raise StaleLeaseError(
                        f"nack rejected for work_id={claim.receipt.work_id}"
                    )
                status = (
                    row.get("status")
                    if isinstance(row, dict)
                    else row[0]
                    if row
                    else None
                )
                if status == "failed":
                    cursor.execute(
                        INSERT_DEAD_LETTER_SQL,
                        {
                            "work_id": claim.receipt.work_id,
                            "error": error_json,
                            "worker_id": self.settings.worker_id,
                        },
                    )
                    cursor.execute(
                        MARK_JOB_FAILED_SQL,
                        {"job_id": item.resolved_job_id, "error": error_json},
                    )
                    _finalize_worker_job_custody(
                        cursor=cursor,
                        item=item,
                        status="failed",
                        translation_bundle=None,
                        result_ref=None,
                        metadata=dict(result.metadata or item.metadata or {}),
                        error=result.error,
                        actor=f"worker:{self.settings.worker_id}",
                    )
            except Exception:
                connection.rollback()
                raise
            connection.commit()

    def reap_expired_max_attempts(self) -> list[str]:
        """Terminal-fail expired running rows that already exhausted attempts."""

        from edc_translation.errors import (
            LEASE_EXPIRED_MAX_ATTEMPTS,
            structured_error,
        )

        error_json = json.dumps(
            structured_error(
                code=LEASE_EXPIRED_MAX_ATTEMPTS,
                message="running work lease expired after max attempts",
                retryable=False,
                suggested_action=(
                    "Inspect DLQ and job error; requeue via operator correction "
                    "only after the root cause is resolved"
                ),
                details={"reason": "lease_expired_max_attempts"},
            ),
            ensure_ascii=False,
        )
        with connection_scope(self.connection) as connection:
            cursor = connection.cursor()
            try:
                cursor.execute(
                    REAP_EXPIRED_MAX_ATTEMPT_WORK_SQL,
                    {
                        "max_attempts": self.settings.max_attempts,
                        "batch_limit": self.settings.reap_batch_limit,
                        "error": error_json,
                    },
                )
                rows = list(cursor.fetchall() or [])
                reaped: list[str] = []
                for row in rows:
                    if isinstance(row, dict):
                        work_id = str(row["work_id"])
                        job_id = str(row["job_id"])
                    else:
                        work_id = str(row[0])
                        job_id = str(row[1])
                    item = TranslationWorkItem.from_message(
                        _payload_from_row(row),
                        require_governance_snapshot=True,
                    )
                    if item.resolved_job_id != job_id:
                        raise ValueError(
                            "reaped work payload job_id does not match queue row"
                        )
                    cursor.execute(
                        INSERT_DEAD_LETTER_SQL,
                        {
                            "work_id": work_id,
                            "error": error_json,
                            "worker_id": self.settings.worker_id,
                        },
                    )
                    cursor.execute(
                        MARK_JOB_FAILED_SQL,
                        {"job_id": job_id, "error": error_json},
                    )
                    _finalize_worker_job_custody(
                        cursor=cursor,
                        item=item,
                        status="failed",
                        translation_bundle=None,
                        result_ref=None,
                        metadata=dict(item.metadata or {}),
                        error=json.loads(error_json),
                        actor=f"reaper:{self.settings.worker_id}",
                    )
                    reaped.append(work_id)
            except Exception:
                connection.rollback()
                raise
            connection.commit()
            return reaped


def _finalize_worker_job_custody(
    *,
    cursor: Any,
    item: Any,
    status: str,
    translation_bundle: dict[str, Any] | None,
    result_ref: str | None,
    metadata: dict[str, Any],
    error: dict[str, Any] | None,
    actor: str,
) -> None:
    """Record custody and evidence inside the fenced terminal transaction.

    Lazy-imports the service finalize helper to avoid import cycles at module load.
    Any evidence failure aborts the transaction, preserving the invariant that a
    committed terminal Postgres job always has its durable evidence row.
    """
    from edc_translation.jobs import TranslationJob, utc_now_iso
    from edc_translation.service import finalize_job_custody_and_evidence

    now = utc_now_iso()
    job_meta = dict(metadata)
    if "tenant_id" not in job_meta and getattr(item, "tenant_id", None):
        job_meta["tenant_id"] = item.tenant_id
    job = TranslationJob(
        job_id=item.resolved_job_id,
        status=status,
        document_id=item.document_id,
        target_language=item.target_language,
        provider_id=item.provider_id,
        created_at=now,
        updated_at=now,
        completed_at=now,
        translation_bundle=translation_bundle,
        error=error,
        metadata=job_meta,
        result_ref=result_ref,
    )
    finalize_job_custody_and_evidence(
        job,
        actor=actor,
        evidence_store=_TransactionEvidenceStore(cursor),
    )


class _TransactionEvidenceStore:
    """Evidence adapter that participates in an existing Postgres transaction."""

    def __init__(self, cursor: Any) -> None:
        self.cursor = cursor

    def save(self, job_id: str, evidence_bundle: dict[str, Any]) -> dict[str, Any]:
        from edc_translation.stores import EvidenceConflictError

        self.cursor.execute(
            SAVE_EVIDENCE_BUNDLE_SQL,
            {
                "job_id": job_id,
                "evidence_bundle": _json_param(evidence_bundle),
            },
        )
        row = self.cursor.fetchone()
        if row is None:
            raise EvidenceConflictError(
                f"evidence for job {job_id} already exists with a different digest"
            )
        return _evidence_bundle_from_row(row)


def _payload_from_row(row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        payload = row["payload"]
    else:
        payload = row[2]
    if isinstance(payload, str):
        return dict(json.loads(payload))
    return dict(payload)


def _execute_none(
    connection: DbConnection | Any,
    sql: str,
    params: dict[str, Any],
) -> None:
    with connection_scope(connection) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
        except Exception:
            conn.rollback()
            raise
        conn.commit()


def _execute_one(
    connection: DbConnection | Any,
    sql: str,
    params: dict[str, Any],
) -> Any:
    with connection_scope(connection) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            row = cursor.fetchone()
        except Exception:
            conn.rollback()
            raise
        conn.commit()
        if row is None:
            raise KeyError(params)
        return row


def _execute_optional(
    connection: DbConnection | Any,
    sql: str,
    params: dict[str, Any],
) -> Any | None:
    with connection_scope(connection) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            row = cursor.fetchone()
        except Exception:
            conn.rollback()
            raise
        conn.commit()
        return row


def _execute_all(
    connection: DbConnection | Any,
    sql: str,
    params: dict[str, Any],
) -> list[Any]:
    with connection_scope(connection) as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        except Exception:
            conn.rollback()
            raise
        conn.commit()
        return list(rows)


def _execute_one_job(
    connection: DbConnection,
    sql: str,
    params: dict[str, Any],
) -> TranslationJob:
    return _job_from_row(_execute_one(connection, sql, params))


def _work_priority(metadata: dict[str, Any] | None) -> int:
    """Map job metadata priority onto the durable queue 1–100 scale."""

    from edc_translation.job_ops import priority_from_metadata

    return priority_from_metadata(metadata)


def _json_param(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _terminal_result_digest(
    *,
    status: str,
    translation_bundle: dict[str, Any] | None,
    error: dict[str, Any] | None,
) -> str:
    canonical = _json_param(
        {
            "status": status,
            "translation_bundle": translation_bundle,
            "error": error,
        }
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _row_to_dict(row: Any) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    return _row_to_dict_with_keys(
        row,
        (
            "job_id",
            "status",
            "document_id",
            "target_language",
            "provider_id",
            "created_at",
            "updated_at",
            "completed_at",
            "metadata",
            "error",
            "result_ref",
        ),
    )


def _row_to_dict_with_keys(row: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    if isinstance(row, dict):
        return dict(row)
    return {key: row[index] for index, key in enumerate(keys[: len(row)])}


def _job_from_row(row: Any) -> TranslationJob:
    payload = _row_to_dict_with_keys(
        row,
        (
            "job_id",
            "status",
            "document_id",
            "target_language",
            "provider_id",
            "created_at",
            "updated_at",
            "completed_at",
            "metadata",
            "error",
            "result_ref",
        ),
    )
    metadata = _decode_json_field(payload.get("metadata"), {})
    error = _decode_json_field(payload.get("error"), None)
    return TranslationJob(
        job_id=str(payload["job_id"]),
        status=str(payload["status"]),
        document_id=str(payload["document_id"]),
        target_language=str(payload["target_language"]),
        provider_id=str(payload["provider_id"]),
        created_at=str(payload.get("created_at") or utc_now_iso()),
        updated_at=str(payload.get("updated_at") or utc_now_iso()),
        completed_at=(
            None
            if payload.get("completed_at") is None
            else str(payload.get("completed_at"))
        ),
        error=error,
        metadata=dict(metadata),
        result_ref=(
            None
            if payload.get("result_ref") is None
            else str(payload.get("result_ref"))
        ),
    )


def _result_from_row(row: Any) -> ResultRecord:
    payload = _row_to_dict_with_keys(
        row,
        (
            "job_id",
            "document_id",
            "status",
            "result_ref",
            "translation_bundle",
            "error",
            "metadata",
            "created_at",
            "updated_at",
        ),
    )
    return ResultRecord(
        job_id=str(payload["job_id"]),
        document_id=str(payload["document_id"]),
        status=str(payload["status"]),
        result_ref=payload.get("result_ref"),
        translation_bundle=_decode_json_field(payload.get("translation_bundle"), None),
        error=_decode_json_field(payload.get("error"), None),
        metadata=dict(_decode_json_field(payload.get("metadata"), {})),
        created_at=str(payload.get("created_at") or utc_now_iso()),
        updated_at=str(payload.get("updated_at") or utc_now_iso()),
    )


def _evidence_bundle_from_row(row: Any) -> dict[str, Any]:
    payload = _row_to_dict_with_keys(
        row,
        (
            "job_id",
            "evidence_bundle",
            "created_at",
        ),
    )
    return dict(_decode_json_field(payload.get("evidence_bundle"), {}))


def _audit_event_from_row(row: Any) -> AuditEvent:
    payload = _row_to_dict_with_keys(
        row,
        (
            "event_type",
            "outcome",
            "tenant_id",
            "subject",
            "resource",
            "details",
            "timestamp",
        ),
    )
    return AuditEvent(
        event_type=str(payload["event_type"]),
        outcome=AuditOutcome(str(payload["outcome"])),
        tenant_id=str(payload["tenant_id"]),
        subject=str(payload["subject"]),
        resource=str(payload["resource"]),
        timestamp=int(payload["timestamp"]),
        details=dict(_decode_json_field(payload.get("details"), {})),
    )


def _token_from_row(row: Any) -> ApiTokenRecord:
    payload = _row_to_dict_with_keys(
        row,
        (
            "token_id",
            "token_hash",
            "tenant_id",
            "scopes",
            "created_by",
            "created_at",
            "expires_at",
            "revoked_at",
            "last_used_at",
            "token_version",
            "lookup_digest",
            "revision",
        ),
    )
    return ApiTokenRecord(
        token_id=str(payload["token_id"]),
        token_hash=str(payload["token_hash"]),
        tenant_id=str(payload["tenant_id"]),
        scopes=frozenset(
            str(scope) for scope in _decode_json_field(payload["scopes"], [])
        ),
        created_by=str(payload["created_by"]),
        created_at=int(payload["created_at"]),
        expires_at=_optional_int(payload.get("expires_at")),
        revoked_at=_optional_int(payload.get("revoked_at")),
        last_used_at=_optional_int(payload.get("last_used_at")),
        token_version=int(payload.get("token_version", 0)),
        lookup_digest=(
            None
            if payload.get("lookup_digest") is None
            else str(payload["lookup_digest"])
        ),
        revision=int(payload.get("revision", 0)),
    )


def _principal_from_token_record(record: ApiTokenRecord) -> Principal:
    return Principal(
        subject=record.created_by,
        tenant_id=record.tenant_id,
        scopes=record.scopes,
        auth_type="api_token",
        token_id=record.token_id,
    )


def _model_status_from_row(row: Any) -> ModelBundleStatus:
    payload = _row_to_dict_with_keys(
        row,
        (
            "tenant_id",
            "model_id",
            "path",
            "valid",
            "approved",
            "errors",
            "provenance",
            "engine_family",
            "license",
            "vram_profile",
            "cache_location",
            "quality_evidence_ref",
            "lifecycle_state",
            "lifecycle_version",
            "updated_at",
        ),
    )
    payload["errors"] = _decode_json_field(payload.get("errors"), [])
    payload["provenance"] = _decode_json_field(payload.get("provenance"), None)
    return ModelBundleStatus.from_dict(payload)


def _model_transition_from_row(row: Any) -> ModelLifecycleTransition:
    payload = _row_to_dict_with_keys(
        row,
        (
            "tenant_id",
            "model_id",
            "action",
            "from_state",
            "to_state",
            "actor",
            "reference",
            "reason",
            "lifecycle_version",
            "created_at",
        ),
    )
    return ModelLifecycleTransition(
        tenant_id=str(payload["tenant_id"]),
        model_id=str(payload["model_id"]),
        action=str(payload["action"]),
        from_state=str(payload["from_state"]),
        to_state=str(payload["to_state"]),
        actor=str(payload["actor"]),
        timestamp=str(payload["created_at"]),
        reference=str(payload["reference"]),
        reason=str(payload["reason"]),
        lifecycle_version=int(payload["lifecycle_version"]),
    )


def _outbox_event_from_row(row: Any) -> dict[str, Any]:
    payload = _row_to_dict_with_keys(
        row,
        (
            "outbox_id",
            "aggregate_type",
            "aggregate_id",
            "event_type",
            "payload",
            "status",
            "publish_attempts",
            "claimed_at",
            "claimed_by",
            "claim_token",
            "created_at",
            "published_at",
            "last_error",
        ),
    )
    payload["payload"] = _decode_json_field(payload.get("payload"), {})
    payload["last_error"] = _decode_json_field(payload.get("last_error"), None)
    return payload


def _decode_json_field(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, str):
        return json.loads(value)
    return value


def _token_params(record: ApiTokenRecord) -> dict[str, Any]:
    return {
        "token_id": record.token_id,
        "token_hash": record.token_hash,
        "tenant_id": record.tenant_id,
        "scopes": _json_param(sorted(record.scopes)),
        "created_by": record.created_by,
        "created_at": record.created_at,
        "expires_at": record.expires_at,
        "revoked_at": record.revoked_at,
        "last_used_at": record.last_used_at,
        "token_version": record.token_version,
        "lookup_digest": record.lookup_digest,
        "revision": record.revision,
    }


def _audit_event_params(event: AuditEvent) -> dict[str, Any]:
    return {
        "event_type": event.event_type,
        "outcome": event.outcome.value,
        "tenant_id": event.tenant_id,
        "subject": event.subject,
        "resource": event.resource,
        "timestamp": event.timestamp,
        "details": _json_param(event.details),
    }


def _model_status_params(status: ModelBundleStatus) -> dict[str, Any]:
    return {
        "tenant_id": status.tenant_id,
        "model_id": status.model_id,
        "path": status.path,
        "valid": status.valid,
        "errors": _json_param(status.errors),
        "provenance": _json_param(status.provenance),
        "engine_family": status.engine_family,
        "license": status.license,
        "vram_profile": status.vram_profile,
        "cache_location": status.cache_location,
        "quality_evidence_ref": status.quality_evidence_ref,
    }


def _model_transition_params(
    *,
    tenant_id: str,
    model_id: str,
    action: str,
    from_state: str,
    to_state: str,
    actor: str,
    reference: str,
    reason: str,
    lifecycle_version: int,
) -> dict[str, Any]:
    return {
        "tenant_id": tenant_id,
        "model_id": model_id,
        "action": action,
        "from_state": from_state,
        "to_state": to_state,
        "actor": actor,
        "reference": reference,
        "reason": reason,
        "lifecycle_version": lifecycle_version,
    }


def _validate_model_transition_attribution(
    actor: str,
    reference: str,
    reason: str,
) -> None:
    for name, value in (
        ("actor", actor),
        ("reference", reference),
        ("reason", reason),
    ):
        if not value.strip():
            raise ModelLifecycleError(f"model lifecycle {name} must be non-empty")


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


# --- Live Postgres driver wiring (psycopg) and factories ---
# The adapter classes above are driver-neutral. The code below supplies real
# connections, the documented DSN default, idempotent schema application, and
# one-line factories for service wiring and integration tests.

try:
    import psycopg  # type: ignore[import-not-found]
    from psycopg.rows import dict_row  # type: ignore[import-not-found]

    HAS_PSYCOPG = True
except ImportError:  # pragma: no cover - exercised only when extra not installed
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]
    HAS_PSYCOPG = False

POSTGRES_DSN_ENV_VAR: str = "EDC_TRANSLATION_POSTGRES_DSN"
POSTGRES_CONNECT_TIMEOUT_ENV_VAR = "EDC_TRANSLATION_POSTGRES_CONNECT_TIMEOUT_SECONDS"
POSTGRES_STATEMENT_TIMEOUT_ENV_VAR = "EDC_TRANSLATION_POSTGRES_STATEMENT_TIMEOUT_MS"
POSTGRES_LOCK_TIMEOUT_ENV_VAR = "EDC_TRANSLATION_POSTGRES_LOCK_TIMEOUT_MS"
POSTGRES_IDLE_TRANSACTION_TIMEOUT_ENV_VAR = (
    "EDC_TRANSLATION_POSTGRES_IDLE_TRANSACTION_TIMEOUT_MS"
)


def get_postgres_dsn() -> str:
    """DSN from env. Fails closed if unset so production never falls back to default credentials.

    Tests and local/compose runs supply the DSN explicitly (env var or an explicit
    ``dsn`` argument to ``connect``/the ``make_postgres_*`` factories).
    """
    dsn = os.environ.get(POSTGRES_DSN_ENV_VAR)
    if not dsn:
        raise RuntimeError(
            f"{POSTGRES_DSN_ENV_VAR} must be set to use the Postgres backend"
        )
    return dsn


def connect(
    dsn: str | None = None,
    *,
    autocommit: bool = False,
    connect_timeout_seconds: int | None = None,
    statement_timeout_ms: int | None = None,
    lock_timeout_ms: int | None = None,
    idle_transaction_timeout_ms: int | None = None,
    **kwargs: Any,
) -> Any:
    """Return psycopg connection wired for the DbCursor/DbConnection protocols + dict rows.

    Adapters perform their own commit/rollback; we keep autocommit off by default.
    """
    if not HAS_PSYCOPG:
        raise RuntimeError(
            "psycopg[binary]>=3.2 required for Postgres backend. "
            f"pip install '.[postgres]' and ensure {POSTGRES_DSN_ENV_VAR} or the default test DB is reachable."
        )
    target_dsn = dsn or get_postgres_dsn()
    connect_timeout = _bounded_timeout(
        connect_timeout_seconds,
        env_var=POSTGRES_CONNECT_TIMEOUT_ENV_VAR,
        default=10,
        minimum=1,
        maximum=120,
    )
    statement_timeout = _bounded_timeout(
        statement_timeout_ms,
        env_var=POSTGRES_STATEMENT_TIMEOUT_ENV_VAR,
        default=30_000,
        minimum=100,
        maximum=600_000,
    )
    lock_timeout = _bounded_timeout(
        lock_timeout_ms,
        env_var=POSTGRES_LOCK_TIMEOUT_ENV_VAR,
        default=10_000,
        minimum=100,
        maximum=120_000,
    )
    idle_transaction_timeout = _bounded_timeout(
        idle_transaction_timeout_ms,
        env_var=POSTGRES_IDLE_TRANSACTION_TIMEOUT_ENV_VAR,
        default=60_000,
        minimum=1_000,
        maximum=600_000,
    )
    if "connect_timeout" in kwargs:
        raise TypeError("use connect_timeout_seconds instead of connect_timeout")
    caller_options = str(kwargs.pop("options", "")).strip()
    bounded_options = " ".join(
        (
            f"-c statement_timeout={statement_timeout}",
            f"-c lock_timeout={lock_timeout}",
            f"-c idle_in_transaction_session_timeout={idle_transaction_timeout}",
        )
    )
    kwargs["connect_timeout"] = connect_timeout
    kwargs["application_name"] = kwargs.get("application_name", "edc_translation")
    kwargs["options"] = f"{caller_options} {bounded_options}".strip()
    conn = psycopg.connect(target_dsn, row_factory=dict_row, **kwargs)
    conn.autocommit = bool(autocommit)
    return conn


def _bounded_timeout(
    value: int | None,
    *,
    env_var: str,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    raw: int | str = value if value is not None else os.environ.get(env_var, default)
    try:
        parsed = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{env_var} must be an integer") from exc
    if not minimum <= parsed <= maximum:
        raise ValueError(f"{env_var} must be between {minimum} and {maximum}")
    return parsed


def ensure_schema(connection: DbConnection) -> None:
    """Validate and apply the ordered forward schema lifecycle."""
    PostgresMigrationRunner(connection).apply()


# Factories bind adapters to the process Postgres runtime without I/O.
# start() on the process runtime opens the pool and applies migrations once.
# Explicit DbConnection construction on adapter classes remains for driver-neutral tests.


def _runtime_connection_source(dsn: str | None = None) -> Any:
    from edc_translation.postgres_runtime import PROCESS_POSTGRES_RUNTIME

    return PROCESS_POSTGRES_RUNTIME.connection_source(dsn=dsn)


def make_postgres_job_repository(dsn: str | None = None) -> PostgresJobRepository:
    return PostgresJobRepository(_runtime_connection_source(dsn))


def make_postgres_submit_work_queue(dsn: str | None = None) -> PostgresSubmitWorkQueue:
    return PostgresSubmitWorkQueue(_runtime_connection_source(dsn))


def make_postgres_transactional_outbox_submit_queue(
    dsn: str | None = None,
) -> PostgresTransactionalOutboxSubmitQueue:
    return PostgresTransactionalOutboxSubmitQueue(_runtime_connection_source(dsn))


def make_postgres_work_queue(
    dsn: str | None = None,
    *,
    worker_id: str = "default-worker",
    max_attempts: int = 3,
    retry_delay_seconds: int = 30,
    visibility_timeout_seconds: int = 900,
    lease_ttl_seconds: int | None = None,
    reap_batch_limit: int = 32,
) -> PostgresWorkQueue:
    settings = PostgresQueueSettings(
        worker_id=worker_id,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        visibility_timeout_seconds=visibility_timeout_seconds,
        lease_ttl_seconds=lease_ttl_seconds,
        reap_batch_limit=reap_batch_limit,
    )
    return PostgresWorkQueue(_runtime_connection_source(dsn), settings=settings)


def make_postgres_result_store(dsn: str | None = None) -> PostgresResultStore:
    return PostgresResultStore(_runtime_connection_source(dsn))


def make_postgres_audit_store(dsn: str | None = None) -> PostgresAuditStore:
    return PostgresAuditStore(_runtime_connection_source(dsn))


def make_postgres_token_store(dsn: str | None = None) -> PostgresTokenStore:
    return PostgresTokenStore(_runtime_connection_source(dsn))


def make_postgres_evidence_store(dsn: str | None = None) -> PostgresEvidenceStore:
    return PostgresEvidenceStore(_runtime_connection_source(dsn))


def make_postgres_model_registry_store(
    dsn: str | None = None,
) -> PostgresModelRegistryStore:
    return PostgresModelRegistryStore(_runtime_connection_source(dsn))


def make_postgres_outbox(dsn: str | None = None) -> PostgresOutbox:
    return PostgresOutbox(_runtime_connection_source(dsn))


def make_postgres_reassembly_store(
    dsn: str | None = None,
) -> PostgresReassemblyStore:
    return PostgresReassemblyStore(_runtime_connection_source(dsn))


def make_postgres_tenant_policy_repository(
    dsn: str | None = None,
) -> PostgresTenantPolicyRepository:
    return PostgresTenantPolicyRepository(_runtime_connection_source(dsn))


def make_postgres_glossary_repository(
    dsn: str | None = None,
) -> PostgresGlossaryRepository:
    return PostgresGlossaryRepository(_runtime_connection_source(dsn))


def make_postgres_instruction_set_repository(
    dsn: str | None = None,
) -> PostgresInstructionSetRepository:
    return PostgresInstructionSetRepository(_runtime_connection_source(dsn))


def make_postgres_review_repository(
    dsn: str | None = None,
) -> PostgresReviewRepository:
    return PostgresReviewRepository(_runtime_connection_source(dsn))


# Adapters lease one connection per public operation from the process runtime
# pool. Production Helm still fronts CNPG with PgBouncer; the process pool is
# the in-process bound on concurrent sessions and checkout lifetime.
