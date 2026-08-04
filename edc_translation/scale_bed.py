"""Scale corpus + soak harness for shipped worker/queue paths (ET-D1/D2/D3).

Generates DocumentBundle units and processes them through TranslationWorker
on LocalWorkQueue / LocalSynchronous paths — real process(), not a reimplementation.
"""

from __future__ import annotations

import hashlib
import json
import statistics
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from edc_translation.governance import (
    InstructionSetRepository,
    TenantPolicyRepository,
    GlossaryRepository,
    resolve_governance_snapshot,
)
from edc_translation.jobs import TranslationWorkItem
from edc_translation.worker import LocalWorkQueue, TranslationWorker

_FIXTURE_PATH = (
    Path(__file__).resolve().parent.parent
    / "tests"
    / "fixtures"
    / "edc_contracts"
    / "document-bundle-v1.valid.json"
)


@dataclass
class ScaleMetrics:
    unit_count: int
    succeeded: int
    failed: int
    double_success_events: int
    throughput_units_per_sec: float
    latency_p50_ms: float
    latency_p95_ms: float
    failure_rate: float
    resume_ok: int
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def generate_document_bundle(
    *,
    document_id: str,
    text: str,
    corrupt: bool = False,
    empty: bool = False,
) -> dict[str, Any]:
    """Build a contract-valid DocumentBundle by cloning the shipped fixture."""

    if corrupt:
        return {"document_id": document_id, "pages": [], "spans": []}

    body = " " if empty else text
    template = json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    template["document_id"] = document_id
    template["source_file_name"] = f"{document_id}.txt"
    template["source_file_sha256"] = digest
    template["source_ocr_sha256"] = digest
    template["custody_chain_head"] = f"custody-head-{document_id}"
    # Keep fixture page/span shape; rewrite span texts for uniqueness
    if template.get("spans"):
        template["spans"][0]["text"] = body
        template["spans"][0]["span_id"] = f"{document_id}-s0"
        if len(template["spans"]) > 1:
            template["spans"][1]["text"] = f"{body} (cont)"
            template["spans"][1]["span_id"] = f"{document_id}-s1"
    if template.get("pages"):
        template["pages"][0]["text"] = body
        template["pages"][0]["span_ids"] = [
            s["span_id"] for s in template.get("spans") or []
        ]
    if isinstance(template.get("artifact_manifest"), dict):
        arts = template["artifact_manifest"].get("artifacts") or []
        if arts:
            arts[0]["sha256"] = digest
            arts[0]["artifact_id"] = f"{document_id}-src"
    return template


def generate_corpus(
    count: int,
    *,
    include_corrupt: int = 0,
    include_empty: int = 0,
    prefix: str = "scale",
) -> list[dict[str, Any]]:
    """Generate count DocumentBundles plus optional bad controls."""

    if count < 1:
        raise ValueError("count must be >= 1")
    units: list[dict[str, Any]] = []
    for i in range(count):
        units.append(
            generate_document_bundle(
                document_id=f"{prefix}-{i:06d}",
                text=f"Scale bed unit {i}: enterprise translation quality path.",
            )
        )
    for i in range(include_empty):
        units.append(
            generate_document_bundle(
                document_id=f"{prefix}-empty-{i:04d}",
                text="",
                empty=True,
            )
        )
    for i in range(include_corrupt):
        units.append(
            generate_document_bundle(
                document_id=f"{prefix}-corrupt-{i:04d}",
                text="x",
                corrupt=True,
            )
        )
    return units


def write_corpus(units: Sequence[Mapping[str, Any]], directory: str | Path) -> Path:
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    index: list[str] = []
    for unit in units:
        doc_id = str(unit.get("document_id") or "unknown")
        path = out / f"{doc_id}.json"
        path.write_text(json.dumps(unit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        index.append(doc_id)
    (out / "index.json").write_text(
        json.dumps({"count": len(index), "document_ids": index}, indent=2) + "\n",
        encoding="utf-8",
    )
    return out


def run_soak(
    units: Sequence[Mapping[str, Any]],
    *,
    target_language: str = "es",
    provider_id: str = "deterministic_ci",
    worker: TranslationWorker | None = None,
    chaos_kill_every: int | None = None,
) -> ScaleMetrics:
    """Process units through shipped TranslationWorker.process on LocalWorkQueue.

    chaos_kill_every: every Nth *first* claim is killed mid-job (nack without
    terminal success, item re-pushed). The subsequent reclaim claim must succeed
    exactly once (resume_ok++). A second terminal success for the same job_id
    increments double_success_events.
    """

    from edc_translation.worker import TranslationWorkerResult

    worker = worker or TranslationWorker()
    governance = resolve_governance_snapshot(
        tenant_id="scale-bed",
        source_language="en",
        target_language=target_language,
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    gov_dict = governance.to_dict()
    instruction_set_id = str(governance.instruction_set["instruction_set_id"])
    work_items: list[TranslationWorkItem] = []
    for unit in units:
        doc_id = str(unit.get("document_id") or "unknown")
        # Skip corrupt units at enqueue (negative control = generator output only)
        if "source_file_sha256" not in unit:
            continue
        job_id = f"trjob_scale_{doc_id}"
        work_items.append(
            TranslationWorkItem.from_document_bundle(
                dict(unit),
                job_id=job_id,
                target_language=target_language,
                provider_id=provider_id,
                tenant_id="scale-bed",
                source_language="en",
                instruction_set_id=instruction_set_id,
                governance_snapshot=gov_dict,
                metadata={"scale_bed": True, "document_id": doc_id, "priority": 50},
            )
        )

    queue = LocalWorkQueue(work_items)
    latencies_ms: list[float] = []
    succeeded = 0
    failed = 0
    double_success = 0
    seen_success_job_ids: set[str] = set()
    resume_ok = 0
    chaos_pending_reclaim: set[str] = set()
    chaos_kills = 0
    first_claims = 0
    t0 = time.perf_counter()

    while True:
        claimed = queue.poll()
        if claimed is None:
            break
        item = claimed.item
        job_id = item.resolved_job_id
        is_reclaim = job_id in chaos_pending_reclaim
        first_claims += 1

        # Mid-job kill before any terminal success for this job_id.
        if (
            chaos_kill_every
            and not is_reclaim
            and job_id not in seen_success_job_ids
            and first_claims % chaos_kill_every == 0
        ):
            start = time.perf_counter()
            # Worker may have started work; kill before ack (no terminal success).
            try:
                _ = worker.process(item)
            except Exception:  # noqa: BLE001 — kill path still reclaims
                pass
            latencies_ms.append((time.perf_counter() - start) * 1000.0)
            kill_result = TranslationWorkerResult.failed(
                item,
                {
                    "code": "chaos_mid_job_kill",
                    "message": "simulated worker death before terminal ack",
                    "retryable": True,
                },
            )
            queue.nack(claimed, kill_result)
            # Re-enqueue for reclaim (LocalWorkQueue.nack does not auto-requeue).
            reclaim_item = TranslationWorkItem.from_document_bundle(
                dict(item.document_bundle),
                job_id=job_id,
                target_language=target_language,
                provider_id=provider_id,
                tenant_id="scale-bed",
                source_language="en",
                instruction_set_id=instruction_set_id,
                governance_snapshot=gov_dict,
                metadata={
                    **dict(item.metadata),
                    "reclaim_after_chaos_kill": True,
                    "priority": int(item.metadata.get("priority") or 50),
                },
            )
            queue.push(reclaim_item)
            chaos_pending_reclaim.add(job_id)
            chaos_kills += 1
            continue

        start = time.perf_counter()
        try:
            result = worker.process(item)
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            latencies_ms.append(elapsed_ms)
            status = str(getattr(result, "status", "") or "")
            if status == "succeeded":
                if job_id in seen_success_job_ids:
                    # Second terminal success for same job_id is double-success.
                    double_success += 1
                else:
                    seen_success_job_ids.add(job_id)
                    succeeded += 1
                    if is_reclaim:
                        resume_ok += 1
                        chaos_pending_reclaim.discard(job_id)
            else:
                failed += 1
            queue.ack(claimed, result)
        except Exception as exc:  # noqa: BLE001 — count failure, continue bed
            failed += 1
            latencies_ms.append((time.perf_counter() - start) * 1000.0)
            try:
                queue.nack(
                    claimed,
                    TranslationWorkerResult.failed(
                        item,
                        {"code": "scale_bed_error", "message": str(exc)},
                    ),
                )
            except Exception:  # noqa: BLE001
                pass

    wall = max(1e-9, time.perf_counter() - t0)
    total = succeeded + failed
    p50 = float(statistics.median(latencies_ms)) if latencies_ms else 0.0
    p95 = float(_percentile(latencies_ms, 95)) if latencies_ms else 0.0
    notes = [
        f"provider_id={provider_id}",
        f"chaos_kill_every={chaos_kill_every}",
        f"chaos_kills={chaos_kills}",
        f"resume_ok={resume_ok}",
    ]
    return ScaleMetrics(
        unit_count=len(work_items),
        succeeded=succeeded,
        failed=failed,
        double_success_events=double_success,
        throughput_units_per_sec=float(total / wall) if total else 0.0,
        latency_p50_ms=p50,
        latency_p95_ms=p95,
        failure_rate=float(failed / total) if total else 0.0,
        resume_ok=resume_ok,
        notes=notes,
    )


def run_priority_under_load_slice(
    *,
    count: int = 20,
    provider_id: str = "deterministic_ci",
) -> dict[str, Any]:
    """ET-D3: higher priority claimed first on LocalWorkQueue under load."""

    units = generate_corpus(count, prefix="prio")
    items: list[TranslationWorkItem] = []
    governance = resolve_governance_snapshot(
        tenant_id="scale-bed",
        source_language="en",
        target_language="es",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    for i, unit in enumerate(units):
        priority = 10 if i % 2 == 0 else 90
        doc_id = str(unit.get("document_id") or f"prio-{i}")
        item = TranslationWorkItem.from_document_bundle(
            unit,
            job_id=f"trjob_prio_{doc_id}",
            target_language="es",
            provider_id=provider_id,
            tenant_id="scale-bed",
            source_language="en",
            instruction_set_id=str(governance.instruction_set["instruction_set_id"]),
            governance_snapshot=governance.to_dict(),
            metadata={"priority": priority},
        )
        items.append(item)
    queue = LocalWorkQueue(items)
    first = queue.poll()
    if first is None:
        raise RuntimeError("priority under-load slice: queue empty after enqueue")
    first_prio = int(first.item.metadata.get("priority") or 50)
    # Corpus alternates priority 10/90; first claim must be the high band.
    return {
        "first_claim_priority": first_prio,
        "high_priority_first": first_prio >= 90,
        "count": count,
    }


def run_hang_correction_feature_load(
    *,
    count: int = 40,
    hang_window_seconds: float = 30.0,
    provider_id: str = "deterministic_ci",
) -> dict[str, Any]:
    """ET-D3: hang assessment + correction metadata + reclaim under load.

    Uses shipped job_ops.assess_hang / build_correction_metadata and the soak
    chaos reclaim path — not a reimplementation of hang detection.
    """

    from datetime import UTC, datetime, timedelta

    from edc_translation.job_ops import (
        assess_hang,
        build_correction_metadata,
        hang_error,
    )

    units = generate_corpus(count, prefix="feat")
    # Fresh progress — not hanging
    now = datetime.now(UTC)
    fresh = assess_hang(
        last_progress_at=now - timedelta(seconds=1),
        window_seconds=hang_window_seconds,
        now=now,
    )
    # Stale progress — hanging
    stale = assess_hang(
        last_progress_at=now - timedelta(seconds=hang_window_seconds + 5),
        window_seconds=hang_window_seconds,
        now=now,
    )
    hang_payload = hang_error(
        job_id="trjob_feat_hang",
        work_id="trjob_feat_hang:document",
        age_seconds=float(stale.age_seconds),
        window_seconds=hang_window_seconds,
    )

    # Correction metadata on a real work item (retry_with_override)
    gov = resolve_governance_snapshot(
        tenant_id="scale-bed",
        source_language="en",
        target_language="es",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    sample = next(u for u in units if "source_file_sha256" in u)
    meta = {"priority": 80, "scale_bed": True}
    corrected = build_correction_metadata(
        prior_metadata=meta,
        action="retry",
        reason="et-d3 feature load correction probe",
        actor="scale-bed",
    )
    item = TranslationWorkItem.from_document_bundle(
        sample,
        job_id=f"trjob_feat_{sample['document_id']}",
        target_language="es",
        provider_id=provider_id,
        tenant_id="scale-bed",
        source_language="en",
        instruction_set_id=str(gov.instruction_set["instruction_set_id"]),
        governance_snapshot=gov.to_dict(),
        metadata=corrected,
    )
    result = TranslationWorker().process(item)

    # Chaos reclaim under load (shipped soak path)
    soak = run_soak(units, provider_id=provider_id, chaos_kill_every=8)

    return {
        "artifact_type": "edc_translation_feature_load_matrix",
        "count": count,
        "hang_fresh_not_hanging": fresh.hanging is False,
        "hang_stale_is_hanging": stale.hanging is True,
        "hang_error_code": hang_payload.get("code") or hang_payload.get("error", {}).get("code"),
        "correction_applied": "last_correction" in corrected,
        "correction_process_status": str(getattr(result, "status", "")),
        "soak_under_chaos": soak.to_dict(),
        "pass": bool(
            fresh.hanging is False
            and stale.hanging is True
            and soak.double_success_events == 0
            and soak.resume_ok > 0
            and soak.failed == 0
            and str(getattr(result, "status", "")) == "succeeded"
        ),
    }


def _percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    k = (len(ordered) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(ordered) - 1)
    if f == c:
        return float(ordered[f])
    return float(ordered[f] + (ordered[c] - ordered[f]) * (k - f))


