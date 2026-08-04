"""Local non-mock live-smoke evidence contract helpers.

These helpers validate the shape of reviewed local GPU/runtime smoke artifacts.
They intentionally do not run models, read evidence files, or raise BHS scores.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


ARTIFACT_TYPE = "edc_translation_live_smoke"
LOCAL_PROVIDER_ID = "local_openai_compat"
LOCAL_RUNTIME_KIND = "local_openai_compatible_gpu"
MOCK_LOCAL_MODEL_IDS = frozenset({"edc-local-smoke"})
NON_PRODUCTION_ENVIRONMENTS = frozenset(
    {"local_non_mock", "local_gpu_runtime", "approved_staging"}
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "status",
    "environment",
    "reviewed_by",
    "timestamp",
    "smoke",
    "runtime",
)
REQUIRED_SMOKE_FIELDS = (
    "provider_id",
    "success",
    "model_id",
    "latency_ms",
    "quality_score",
)
REQUIRED_RUNTIME_FIELDS = (
    "runtime_kind",
    "approved_runtime",
    "mock_runtime",
    "model_provenance_ref",
    "gpu_readiness",
)
REQUIRED_GPU_READINESS_FIELDS = (
    "probe",
    "available",
    "gpu_count",
    "gpus",
)


@dataclass(frozen=True)
class LiveSmokeEvidenceResult:
    """Structured validation result for a local non-mock smoke artifact."""

    valid: bool
    evidence_scope: str
    provider_id: str
    model_id: str
    quality_score: float | None
    reviewer: str
    blockers: list[str]
    bhs_100_blockers: list[str]
    production_or_live_bhs_claimed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def local_live_smoke_artifact_contract() -> dict[str, Any]:
    """Describe the accepted local GPU/runtime live-smoke evidence contract."""

    return {
        "scope": "local_non_mock_live_smoke_evidence_contract",
        "production_or_live_bhs_claimed": False,
        "artifact_type": ARTIFACT_TYPE,
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "smoke": list(REQUIRED_SMOKE_FIELDS),
            "runtime": list(REQUIRED_RUNTIME_FIELDS),
            "runtime.gpu_readiness": list(REQUIRED_GPU_READINESS_FIELDS),
        },
        "accepted_environment_values": sorted(NON_PRODUCTION_ENVIRONMENTS),
        "mock_runtime_rejection": {
            "runtime.mock_runtime": False,
            "mock_model_ids_rejected": sorted(MOCK_LOCAL_MODEL_IDS),
            "reason": "Docker/mock LLM fixtures are product wiring evidence only.",
        },
        "gpu_runtime_binding": {
            "smoke.provider_id": LOCAL_PROVIDER_ID,
            "runtime.runtime_kind": LOCAL_RUNTIME_KIND,
            "runtime.approved_runtime": True,
            "runtime.gpu_readiness.available": True,
            "runtime.gpu_readiness.gpu_count": ">= 1",
        },
        "model_provenance_binding": {
            "runtime.model_provenance_ref": "required",
            "binding_rule": "the smoke model_id must appear in model_provenance_ref",
        },
        "quality_score": {
            "smoke.quality_score": "numeric 0.0 through 1.0",
            "smoke.latency_ms": "integer >= 0",
        },
        "reviewer_requirement": {
            "reviewed_by": "non-empty",
            "timestamp": "non-empty",
        },
        "remaining_blockers_for_bhs_100": remaining_bhs_100_blockers(),
    }


def remaining_bhs_100_blockers() -> list[str]:
    """Return blockers that local live-smoke evidence cannot close alone."""

    return [
        "No production/live BHS score increase is claimed by this local artifact.",
        "A reviewed non-mock local GPU/runtime smoke artifact must be captured from the approved local runtime.",
        "Production BHS still requires typed production evidence for cluster, security, custody, model, quality, and rollout controls.",
        "Production model provenance evidence must be approved independently of this local smoke shape.",
        "A manual reviewed score artifact tied to the current repository state is still required before any BHS 100 claim.",
    ]


def validate_local_live_smoke_artifact(payload: Any) -> dict[str, Any]:
    """Validate a dict payload for local non-mock GPU/runtime smoke evidence."""

    blockers = _local_live_smoke_blockers(payload)
    smoke = payload.get("smoke", {}) if isinstance(payload, dict) else {}
    reviewer = str(payload.get("reviewed_by", "")).strip() if isinstance(payload, dict) else ""
    provider_id = str(smoke.get("provider_id", "")).strip() if isinstance(smoke, dict) else ""
    model_id = str(smoke.get("model_id", "")).strip() if isinstance(smoke, dict) else ""
    quality_score = _quality_score(smoke) if isinstance(smoke, dict) else None
    return LiveSmokeEvidenceResult(
        valid=not blockers,
        evidence_scope="local_non_mock_live_smoke",
        provider_id=provider_id,
        model_id=model_id,
        quality_score=quality_score,
        reviewer=reviewer,
        blockers=blockers,
        bhs_100_blockers=remaining_bhs_100_blockers(),
        production_or_live_bhs_claimed=False,
    ).to_dict()


def _local_live_smoke_blockers(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["artifact must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(_missing_field_blockers(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact"))
    if payload.get("artifact_type") != ARTIFACT_TYPE:
        blockers.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("status") != "passed":
        blockers.append("artifact status must be passed")
    if payload.get("environment") not in NON_PRODUCTION_ENVIRONMENTS:
        blockers.append(
            "environment must be local_non_mock, local_gpu_runtime, or approved_staging; production is not accepted"
        )
    if not str(payload.get("reviewed_by", "")).strip():
        blockers.append("reviewed_by is required")
    if not str(payload.get("timestamp", "")).strip():
        blockers.append("timestamp is required")

    smoke = payload.get("smoke")
    runtime = payload.get("runtime")
    if not isinstance(smoke, dict):
        blockers.append("smoke must be a JSON object")
    else:
        blockers.extend(_smoke_blockers(smoke))
    if not isinstance(runtime, dict):
        blockers.append("runtime must be a JSON object")
    else:
        blockers.extend(_runtime_blockers(runtime))
    if isinstance(smoke, dict) and isinstance(runtime, dict):
        blockers.extend(_binding_blockers(smoke, runtime))

    return blockers


def _smoke_blockers(smoke: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(smoke, REQUIRED_SMOKE_FIELDS, "smoke")
    if smoke.get("provider_id") != LOCAL_PROVIDER_ID:
        blockers.append(f"smoke.provider_id must be {LOCAL_PROVIDER_ID}")
    if smoke.get("success") is not True:
        blockers.append("smoke.success must be true")

    model_id = str(smoke.get("model_id", "")).strip()
    if not model_id:
        blockers.append("smoke.model_id is required")
    if model_id.casefold() in MOCK_LOCAL_MODEL_IDS:
        blockers.append("mock local smoke model is not approved local GPU/runtime evidence")

    latency = smoke.get("latency_ms")
    if not isinstance(latency, int) or latency < 0:
        blockers.append("smoke.latency_ms must be an integer >= 0")

    quality_score = _quality_score(smoke)
    if quality_score is None or not 0.0 <= quality_score <= 1.0:
        blockers.append("smoke.quality_score must be numeric 0.0 through 1.0")
    return blockers


def _runtime_blockers(runtime: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(runtime, REQUIRED_RUNTIME_FIELDS, "runtime")
    if runtime.get("runtime_kind") != LOCAL_RUNTIME_KIND:
        blockers.append(f"runtime.runtime_kind must be {LOCAL_RUNTIME_KIND}")
    if runtime.get("approved_runtime") is not True:
        blockers.append("runtime.approved_runtime must be true")
    if runtime.get("mock_runtime") is not False:
        blockers.append("runtime.mock_runtime must be false")
    if not str(runtime.get("model_provenance_ref", "")).strip():
        blockers.append("runtime.model_provenance_ref is required")

    gpu = runtime.get("gpu_readiness")
    if not isinstance(gpu, dict):
        blockers.append("runtime.gpu_readiness must be a JSON object")
    else:
        blockers.extend(_gpu_readiness_blockers(gpu))
    return blockers


def _gpu_readiness_blockers(gpu: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        gpu,
        REQUIRED_GPU_READINESS_FIELDS,
        "runtime.gpu_readiness",
    )
    if gpu.get("probe") != "nvidia-smi":
        blockers.append("runtime.gpu_readiness.probe must be nvidia-smi")
    if gpu.get("available") is not True:
        blockers.append("runtime.gpu_readiness.available must be true")
    if not isinstance(gpu.get("gpu_count"), int) or gpu.get("gpu_count", 0) < 1:
        blockers.append("runtime.gpu_readiness.gpu_count must be an integer >= 1")
    gpus = gpu.get("gpus")
    if not isinstance(gpus, list) or not gpus:
        blockers.append("runtime.gpu_readiness.gpus must be a non-empty list")
    return blockers


def _binding_blockers(smoke: dict[str, Any], runtime: dict[str, Any]) -> list[str]:
    model_id = str(smoke.get("model_id", "")).strip()
    provenance_ref = str(runtime.get("model_provenance_ref", "")).strip()
    if model_id and provenance_ref and model_id not in provenance_ref:
        return ["runtime.model_provenance_ref must bind to smoke.model_id"]
    return []


def _missing_field_blockers(
    payload: dict[str, Any],
    fields: tuple[str, ...],
    prefix: str,
) -> list[str]:
    return [f"{prefix}.{field} is required" for field in fields if field not in payload]


def _quality_score(smoke: dict[str, Any]) -> float | None:
    value = smoke.get("quality_score")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)
