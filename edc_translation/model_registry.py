"""Local model bundle validation and registry status."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from threading import Lock
from typing import Any

from edc_translation.provenance import (
    ProvenanceError,
    load_model_provenance_from_dir,
)


class ModelLifecycleState(str, Enum):
    """Operator-controlled lifecycle states for a validated model candidate."""

    CANDIDATE = "candidate"
    APPROVED = "approved"
    ACTIVE = "active"
    REVOKED = "revoked"


class ModelLifecycleAction(str, Enum):
    """Closed set of principal-authorized model lifecycle actions."""

    APPROVE = "approve"
    ACTIVATE = "activate"
    REVOKE = "revoke"
    REACTIVATE = "reactivate"
    ROLLBACK = "rollback"


class ModelLifecycleError(ValueError):
    """Base error for invalid or conflicting model lifecycle requests."""


class ModelLifecycleConflict(ModelLifecycleError):
    """A transition lost an optimistic race or is illegal for current state."""


def coerce_strict_lifecycle_version(value: Any) -> int:
    """Accept only real non-bool integers for optimistic lifecycle versions.

    ``int(True)`` is 1 in Python; bool must not satisfy expected_version checks
    (C20 residual after from_dict strict int).
    """

    if value is None:
        return 0
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("lifecycle_version must be an integer")
    return int(value)


_LEGAL_MODEL_TRANSITIONS: dict[ModelLifecycleAction, tuple[frozenset[str], str]] = {
    ModelLifecycleAction.APPROVE: (
        frozenset({ModelLifecycleState.CANDIDATE.value}),
        ModelLifecycleState.APPROVED.value,
    ),
    ModelLifecycleAction.ACTIVATE: (
        frozenset({ModelLifecycleState.APPROVED.value}),
        ModelLifecycleState.ACTIVE.value,
    ),
    ModelLifecycleAction.REVOKE: (
        frozenset(
            {
                ModelLifecycleState.APPROVED.value,
                ModelLifecycleState.ACTIVE.value,
            }
        ),
        ModelLifecycleState.REVOKED.value,
    ),
    ModelLifecycleAction.REACTIVATE: (
        frozenset({ModelLifecycleState.REVOKED.value}),
        ModelLifecycleState.APPROVED.value,
    ),
}


def model_lifecycle_target(
    action: str,
    *,
    current_state: str,
    valid: bool,
) -> str:
    """Return the legal target or fail closed for an illegal transition."""

    try:
        parsed_action = ModelLifecycleAction(action)
    except ValueError as exc:
        raise ModelLifecycleError(
            f"unsupported model lifecycle action: {action}"
        ) from exc
    if parsed_action is ModelLifecycleAction.ROLLBACK:
        raise ModelLifecycleError(
            "rollback requires the dedicated atomic rollback action"
        )
    allowed_states, target_state = _LEGAL_MODEL_TRANSITIONS[parsed_action]
    if current_state not in allowed_states:
        raise ModelLifecycleConflict(
            f"cannot {parsed_action.value} model in {current_state} state"
        )
    if (
        parsed_action
        in {
            ModelLifecycleAction.APPROVE,
            ModelLifecycleAction.ACTIVATE,
            ModelLifecycleAction.REACTIVATE,
        }
        and not valid
    ):
        raise ModelLifecycleConflict(
            f"cannot {parsed_action.value} a model whose validation is not valid"
        )
    return target_state


@dataclass
class ModelBundleStatus:
    model_id: str
    path: str
    valid: bool
    approved: bool
    errors: list[str]
    tenant_id: str = "standalone"
    lifecycle_state: str = ModelLifecycleState.CANDIDATE.value
    lifecycle_version: int = 0
    provenance: dict[str, Any] | None = None
    engine_family: str | None = None
    license: str | None = None
    vram_profile: str | None = None
    cache_location: str | None = None
    quality_evidence_ref: str | None = None
    updated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ModelBundleStatus":
        from edc_translation.governance import _coerce_strict_bool

        # Stringly "false" must not become True via bool() (C17–C19 residual).
        raw_version = coerce_strict_lifecycle_version(
            payload.get("lifecycle_version", 0)
        )
        raw_errors = payload.get("errors") or []
        # list("false") would expand to character tokens; require real lists.
        if isinstance(raw_errors, (str, bytes)) or not isinstance(
            raw_errors, (list, tuple)
        ):
            raise ValueError("errors must be a list")

        return cls(
            model_id=str(payload["model_id"]),
            path=str(payload["path"]),
            valid=_coerce_strict_bool(payload["valid"], field="valid"),
            approved=_coerce_strict_bool(payload["approved"], field="approved"),
            errors=list(raw_errors),
            tenant_id=str(payload.get("tenant_id") or "standalone"),
            lifecycle_state=str(
                payload.get("lifecycle_state") or ModelLifecycleState.CANDIDATE.value
            ),
            lifecycle_version=int(raw_version),
            provenance=(
                dict(payload["provenance"])
                if isinstance(payload.get("provenance"), dict)
                else None
            ),
            engine_family=_optional_str(payload.get("engine_family")),
            license=_optional_str(payload.get("license")),
            vram_profile=_optional_str(payload.get("vram_profile")),
            cache_location=_optional_str(payload.get("cache_location")),
            quality_evidence_ref=_optional_str(payload.get("quality_evidence_ref")),
            updated_at=str(
                payload.get("updated_at") or datetime.now(timezone.utc).isoformat()
            ),
        )

    @property
    def is_active_and_approved(self) -> bool:
        """True only after explicit approval and activation transitions."""

        return (
            self.valid
            and self.approved
            and self.lifecycle_state == ModelLifecycleState.ACTIVE.value
        )


@dataclass(frozen=True)
class ModelLifecycleTransition:
    """Append-only attribution record for one lifecycle state transition."""

    tenant_id: str
    model_id: str
    action: str
    from_state: str
    to_state: str
    actor: str
    timestamp: str
    reference: str
    reason: str
    lifecycle_version: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModelRegistrySwapEvidence:
    """Structured local evidence for model approval/swap readiness."""

    schema_version: str
    candidate_model_id: str
    candidate_valid: bool
    candidate_approved: bool
    active_model_id: str | None
    active_matches_candidate: bool
    rollback_model_id: str | None
    rollback_available: bool
    worker_refresh_expected: bool
    worker_prewarm_expected: bool
    provenance_fields: dict[str, str | None]
    validation_errors: list[str]
    local_evidence: list[str]
    production_100_blockers: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ModelRegistry:
    def __init__(self) -> None:
        self._statuses: dict[str, ModelBundleStatus] = {}
        self._lock = Lock()

    def validate_bundle(
        self,
        model_dir: str | Path,
        *,
        model_id: str | None = None,
        enforce_supply_chain: bool = True,
        engine_family: str | None = None,
        vram_profile: str | None = None,
        cache_location: str | None = None,
        quality_evidence_ref: str | None = None,
        tenant_id: str = "standalone",
        validation_roots: list[Path] | None = None,
    ) -> ModelBundleStatus:
        path = Path(model_dir)
        resolved_model_id = model_id or path.name or "model"
        errors: list[str] = []
        provenance: dict[str, Any] | None = None
        if path.is_symlink():
            errors.append("model directory must not be a symlink")
        elif not path.is_dir():
            errors.append(f"model directory does not exist: {path}")
        else:
            for filename in ("source.spm", "target.spm", "provenance.json"):
                candidate = path / filename
                if candidate.is_symlink():
                    errors.append(f"model artifact must not be a symlink: {filename}")
                    continue
                if filename == "provenance.json":
                    continue
                if not candidate.is_file():
                    errors.append(f"missing required file: {filename}")
                    continue
                if validation_roots:
                    try:
                        resolved_artifact = candidate.resolve()
                    except OSError as exc:
                        errors.append(f"invalid model artifact {filename}: {exc}")
                        continue
                    if not any(
                        resolved_artifact == root
                        or resolved_artifact.is_relative_to(root)
                        for root in validation_roots
                    ):
                        errors.append(
                            f"model artifact resolves outside allowlist: {filename}"
                        )
            # Only load provenance when no symlink/allowlist fence already failed
            # for the provenance file (or sibling required files still pending).
            if not any("symlink" in err or "outside allowlist" in err for err in errors):
                try:
                    provenance = load_model_provenance_from_dir(
                        path,
                        enforce_supply_chain=enforce_supply_chain,
                        allow_unloaded_weights=False,
                    )
                except (FileNotFoundError, ProvenanceError) as exc:
                    errors.append(str(exc))

        status = ModelBundleStatus(
            model_id=resolved_model_id,
            path=str(path),
            valid=not errors,
            # Technical/provenance validation creates a candidate only. Approval
            # is a separate, attributable lifecycle transition.
            approved=False,
            errors=errors,
            tenant_id=tenant_id,
            lifecycle_state=ModelLifecycleState.CANDIDATE.value,
            lifecycle_version=0,
            provenance=provenance,
            engine_family=engine_family,
            license=(
                str(provenance["license"])
                if isinstance(provenance, dict)
                and provenance.get("license") is not None
                else None
            ),
            vram_profile=vram_profile,
            cache_location=cache_location,
            quality_evidence_ref=quality_evidence_ref,
        )
        with self._lock:
            self._statuses[resolved_model_id] = status
        return status

    def list(self) -> list[ModelBundleStatus]:
        with self._lock:
            return list(self._statuses.values())

    def model_swap_evidence(
        self,
        candidate_model_id: str,
        *,
        active_model_id: str | None = None,
        rollback_model_id: str | None = None,
        worker_refresh_expected: bool = True,
        worker_prewarm_expected: bool = True,
    ) -> ModelRegistrySwapEvidence:
        with self._lock:
            candidate = self._statuses[candidate_model_id]
            rollback = (
                self._statuses.get(rollback_model_id) if rollback_model_id else None
            )
        return model_registry_swap_evidence(
            candidate,
            active_model_id=active_model_id,
            rollback_status=rollback,
            rollback_model_id=rollback_model_id,
            worker_refresh_expected=worker_refresh_expected,
            worker_prewarm_expected=worker_prewarm_expected,
        )


def model_registry_swap_evidence(
    candidate: ModelBundleStatus,
    *,
    active_model_id: str | None = None,
    rollback_status: ModelBundleStatus | None = None,
    rollback_model_id: str | None = None,
    worker_refresh_expected: bool = True,
    worker_prewarm_expected: bool = True,
) -> ModelRegistrySwapEvidence:
    """Summarize local registry/swap evidence without claiming production proof."""

    expected_rollback_id = rollback_model_id or (
        rollback_status.model_id if rollback_status is not None else None
    )
    provenance_fields = _provenance_fields(candidate.provenance)
    local_evidence = [
        "candidate bundle validation status is recorded",
        "technical validation does not imply operator approval",
        "operator approval and activation require separate attributed transitions",
        "active/current state expectation can be compared to candidate model_id",
        "rollback expectation can be represented by a previous approved model_id",
        "worker refresh/prewarm expectations are explicit registry metadata",
    ]
    production_100_blockers = [
        "approved production model provenance artifact is not attached",
        "live production swap execution evidence is not attached",
        "live production rollback execution evidence is not attached",
        "worker fleet refresh/prewarm observation from production is not attached",
        "license/security review sign-off for the production model is not attached",
    ]
    return ModelRegistrySwapEvidence(
        schema_version="phase21-model-registry-swap-evidence-v1",
        candidate_model_id=candidate.model_id,
        candidate_valid=candidate.valid,
        candidate_approved=candidate.approved,
        active_model_id=active_model_id,
        active_matches_candidate=(
            active_model_id == candidate.model_id and candidate.is_active_and_approved
        ),
        rollback_model_id=expected_rollback_id,
        rollback_available=bool(
            rollback_status
            and rollback_status.valid
            and rollback_status.approved
            and rollback_status.lifecycle_state
            in {ModelLifecycleState.APPROVED.value, ModelLifecycleState.ACTIVE.value}
        ),
        worker_refresh_expected=worker_refresh_expected,
        worker_prewarm_expected=worker_prewarm_expected,
        provenance_fields=provenance_fields,
        validation_errors=list(candidate.errors),
        local_evidence=local_evidence,
        production_100_blockers=production_100_blockers,
    )


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def _provenance_fields(provenance: dict[str, Any] | None) -> dict[str, str | None]:
    fields = (
        "weights_sha256",
        "license",
        "runtime_version",
        "slsa_provenance_uri",
        "intoto_attestation_sha256",
        "sbom_sha256",
    )
    if not isinstance(provenance, dict):
        return {field: None for field in fields}
    return {field: _optional_str(provenance.get(field)) for field in fields}
