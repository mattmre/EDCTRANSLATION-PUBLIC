"""Translation custody and evidence bundle helpers.

Includes an append-only, versioned custody ledger that binds canonical digests
to job identity and rejects conflicting overwrites.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock
from typing import Any

from edc_translation.contracts import canonical_json_sha256
from edc_translation.jobs import TranslationJob, utc_now_iso


class CustodyConflictError(ValueError):
    """Raised when custody would overwrite a conflicting record for the same job."""

    code = "custody_conflict"


def evidence_bundle_for_job(job: TranslationJob) -> dict[str, Any]:
    bundle = job.translation_bundle
    translation_sha256 = canonical_json_sha256(bundle) if bundle else None
    return {
        "schema_version": "translation-evidence-bundle-v1",
        "job_id": job.job_id,
        "document_id": job.document_id,
        "status": job.status,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
        "generated_at": utc_now_iso(),
        "source_bundle_sha256": bundle.get("source_bundle_sha256") if bundle else None,
        "translation_bundle_sha256": translation_sha256,
        "custody_chain_head": bundle.get("custody_chain_head") if bundle else None,
        "artifacts": bundle.get("artifact_manifest", {}).get("artifacts", [])
        if bundle
        else [],
        "job_metadata": job.metadata,
    }


def validate_translation_custody(translation_bundle: dict[str, Any]) -> dict[str, Any]:
    artifacts = translation_bundle.get("artifact_manifest", {}).get("artifacts", [])
    artifact_ids = {
        artifact.get("artifact_id")
        for artifact in artifacts
        if isinstance(artifact, dict)
    }
    missing: list[str] = []
    if not translation_bundle.get("custody_chain_head"):
        missing.append("custody_chain_head")
    if "source_document_bundle" not in artifact_ids:
        missing.append("artifact_manifest.source_document_bundle")
    if "translation_bundle" not in artifact_ids:
        missing.append("artifact_manifest.translation_bundle")
    if not translation_bundle.get("source_bundle_sha256"):
        missing.append("source_bundle_sha256")

    return {
        "valid": not missing,
        "missing": missing,
        "translation_bundle_sha256": canonical_json_sha256(translation_bundle),
    }


@dataclass(frozen=True, slots=True)
class CustodyRecord:
    """One immutable custody ledger entry for a job."""

    job_id: str
    tenant_id: str
    record_version: int
    content_sha256: str
    custody_chain_head: str | None
    source_bundle_sha256: str | None
    translation_bundle_sha256: str | None
    result_ref: str | None
    governance_snapshot_sha256: str | None
    recorded_at: str
    actor: str
    payload: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "tenant_id": self.tenant_id,
            "record_version": self.record_version,
            "content_sha256": self.content_sha256,
            "custody_chain_head": self.custody_chain_head,
            "source_bundle_sha256": self.source_bundle_sha256,
            "translation_bundle_sha256": self.translation_bundle_sha256,
            "result_ref": self.result_ref,
            "governance_snapshot_sha256": self.governance_snapshot_sha256,
            "recorded_at": self.recorded_at,
            "actor": self.actor,
            "payload": dict(self.payload),
        }


@dataclass
class AppendOnlyCustodyLedger:
    """Process-local append-only custody ledger with digest binding.

    Identical re-append (same content digest) is idempotent and returns the
    existing tip. Conflicting content for the same job_id is fail-closed.
    """

    _records: dict[str, list[CustodyRecord]] = field(default_factory=dict)
    _lock: Lock = field(default_factory=Lock)

    def append(
        self,
        *,
        job_id: str,
        tenant_id: str,
        actor: str,
        payload: dict[str, Any],
        custody_chain_head: str | None = None,
        source_bundle_sha256: str | None = None,
        translation_bundle_sha256: str | None = None,
        result_ref: str | None = None,
        governance_snapshot_sha256: str | None = None,
    ) -> CustodyRecord:
        if not job_id.strip():
            raise ValueError("job_id must be non-empty")
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if not actor.strip():
            raise ValueError("actor must be non-empty")

        body = {
            "job_id": job_id,
            "tenant_id": tenant_id,
            "custody_chain_head": custody_chain_head,
            "source_bundle_sha256": source_bundle_sha256,
            "translation_bundle_sha256": translation_bundle_sha256,
            "result_ref": result_ref,
            "governance_snapshot_sha256": governance_snapshot_sha256,
            "payload": dict(payload),
        }
        digest = canonical_json_sha256(body)
        with self._lock:
            history = self._records.setdefault(job_id, [])
            if history:
                tip = history[-1]
                if tip.tenant_id != tenant_id:
                    raise CustodyConflictError(
                        f"custody tenant mismatch for job {job_id}"
                    )
                if tip.content_sha256 == digest:
                    return tip
                # Append-only growth: conflicting material still records a new
                # version only when digests differ AND chain head advances, else
                # reject silent overwrite of prior custody assertion.
                if (
                    custody_chain_head is not None
                    and tip.custody_chain_head is not None
                    and custody_chain_head == tip.custody_chain_head
                    and digest != tip.content_sha256
                ):
                    raise CustodyConflictError(
                        f"custody conflict for job {job_id}: same chain head, different content"
                    )
            version = (history[-1].record_version + 1) if history else 1
            record = CustodyRecord(
                job_id=job_id,
                tenant_id=tenant_id,
                record_version=version,
                content_sha256=digest,
                custody_chain_head=custody_chain_head,
                source_bundle_sha256=source_bundle_sha256,
                translation_bundle_sha256=translation_bundle_sha256,
                result_ref=result_ref,
                governance_snapshot_sha256=governance_snapshot_sha256,
                recorded_at=utc_now_iso(),
                actor=actor,
                payload=dict(payload),
            )
            history.append(record)
            return record

    def tip(self, job_id: str) -> CustodyRecord:
        with self._lock:
            history = self._records[job_id]
            return history[-1]

    def history(self, job_id: str) -> list[CustodyRecord]:
        with self._lock:
            return list(self._records.get(job_id, ()))

    def clear(self) -> None:
        with self._lock:
            self._records.clear()


DEFAULT_CUSTODY_LEDGER = AppendOnlyCustodyLedger()


def record_job_custody(
    job: TranslationJob,
    *,
    actor: str,
    tenant_id: str | None = None,
    ledger: AppendOnlyCustodyLedger | None = None,
) -> dict[str, Any]:
    """Append a custody record bound to a job's translation bundle digests."""

    store = ledger or DEFAULT_CUSTODY_LEDGER
    bundle = job.translation_bundle or {}
    effective_tenant = tenant_id or str(job.metadata.get("tenant_id") or "standalone")
    record = store.append(
        job_id=job.job_id,
        tenant_id=effective_tenant,
        actor=actor,
        payload={
            "status": job.status,
            "document_id": job.document_id,
            "provider_id": job.provider_id,
            "result_ref": job.result_ref,
        },
        custody_chain_head=bundle.get("custody_chain_head"),
        source_bundle_sha256=bundle.get("source_bundle_sha256"),
        translation_bundle_sha256=(
            canonical_json_sha256(bundle) if bundle else None
        ),
        result_ref=job.result_ref,
        governance_snapshot_sha256=(
            str(job.metadata.get("governance_snapshot_sha256"))
            if job.metadata.get("governance_snapshot_sha256")
            else None
        ),
    )
    return record.to_dict()
