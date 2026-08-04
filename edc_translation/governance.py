"""Tenant-scoped, versioned governance records and execution snapshots.

The in-memory repositories remain useful for local/test execution. Durable
deployments select Postgres implementations through the service-layer
factories; queued workers consume the immutable snapshot embedded by submitters
and never reconstruct governance from process-local defaults.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from threading import Lock
from typing import Any, Protocol


DEFAULT_TENANT_ID = "standalone"
DEFAULT_INSTRUCTION_SET_ID = "baseline-legal-neutral"
GOVERNANCE_SNAPSHOT_SCHEMA = "translation-governance-snapshot-v1"


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _canonical_copy(payload: Any) -> Any:
    return json.loads(json.dumps(payload, ensure_ascii=False, sort_keys=True))


def _coerce_strict_bool(value: Any, *, field: str) -> bool:
    """Accept only real bools (or 0/1 ints). Reject stringly 'false'/'true'."""

    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1) and not isinstance(value, bool):
        return bool(value)
    raise ValueError(f"{field} must be a boolean")


def _coerce_str_list(value: Any, *, field: str) -> list[str]:
    """Accept only list/tuple of strings. Reject bare strings (list(str) chars).

    ``list("llm_cloud")`` would expand to character tokens and silently clear
    family membership checks (e.g. blocked_provider_families no longer contains
    the full family id ``llm_cloud``).
    """

    if isinstance(value, str):
        raise ValueError(f"{field} must be a list of strings")
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"{field} must be a list of strings")
    out: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str):
            raise ValueError(f"{field}[{index}] must be a string")
        out.append(item)
    return out


def _coerce_nonempty_str(value: Any, *, field: str) -> str:
    """Accept only non-empty strings. Reject list/int/null/dict type confusion.

    Residual after C8/C9 bool+list strict typing: default_provider_id and
    retention_policy were still ``_canonical_copy``'d, so JSON list/int/null
    persisted and broke ``tenant_default`` resolution (TypeError/KeyError → API
    500 on sync translate).
    """

    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    stripped = value.strip()
    if not stripped:
        raise ValueError(f"{field} must be a non-empty string")
    return stripped


_TENANT_POLICY_BOOL_FIELDS = frozenset(
    {"allow_nc_licensed", "cloud_residency_evidence_required"}
)
_TENANT_POLICY_STR_LIST_FIELDS = frozenset(
    {
        "allowed_provider_families",
        "blocked_provider_families",
        "approved_instruction_set_ids",
        "glossary_ids",
    }
)
_TENANT_POLICY_NONEMPTY_STR_FIELDS = frozenset(
    {"default_provider_id", "retention_policy"}
)


def apply_tenant_policy_content_updates(
    content: dict[str, Any],
    updates: dict[str, Any],
) -> dict[str, Any]:
    """Merge tenant-policy content updates with strict field typing.

    Shared by in-memory and Postgres repositories so durable and local paths
    cannot diverge on bool/list/string type confusion.
    """

    payload = dict(content)
    for key, value in updates.items():
        if key not in payload or key == "tenant_id":
            continue
        if key in _TENANT_POLICY_BOOL_FIELDS:
            payload[key] = _coerce_strict_bool(value, field=key)
        elif key in _TENANT_POLICY_STR_LIST_FIELDS:
            payload[key] = _coerce_str_list(value, field=key)
        elif key in _TENANT_POLICY_NONEMPTY_STR_FIELDS:
            payload[key] = _coerce_nonempty_str(value, field=key)
        else:
            payload[key] = _canonical_copy(value)
    return payload


def governance_content_sha256(payload: dict[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _verify_or_set_digest(record: Any, payload: dict[str, Any]) -> None:
    expected = governance_content_sha256(payload)
    supplied = str(getattr(record, "content_sha256", "") or "")
    if supplied and supplied != expected:
        raise ValueError("governance content_sha256 does not match canonical content")
    object.__setattr__(record, "content_sha256", expected)


@dataclass(frozen=True)
class TenantPolicy:
    tenant_id: str = DEFAULT_TENANT_ID
    default_provider_id: str = "passthrough"
    allow_nc_licensed: bool = False
    allowed_provider_families: list[str] = field(
        default_factory=lambda: [
            "passthrough",
            "ct2_nmt",
            "llm_local",
            "quality_estimation",
        ]
    )
    blocked_provider_families: list[str] = field(default_factory=lambda: ["llm_cloud"])
    approved_instruction_set_ids: list[str] = field(
        default_factory=lambda: [DEFAULT_INSTRUCTION_SET_ID]
    )
    glossary_ids: list[str] = field(default_factory=list)
    cloud_residency_evidence_required: bool = True
    retention_policy: str = "process_local_only"
    record_version: int = 0
    content_sha256: str = ""
    created_by: str = "local-bootstrap"
    created_at: str = field(default_factory=_utc_now_iso)
    reference: str | None = None

    def __post_init__(self) -> None:
        if not self.tenant_id.strip():
            raise ValueError("tenant policy tenant_id is required")
        # Fail closed on type confusion before digest/persist. Bare strings must
        # not expand via list(str) into character tokens that silently unblock
        # provider families; non-bool "false" must not truthily enable NC.
        object.__setattr__(
            self,
            "allow_nc_licensed",
            _coerce_strict_bool(self.allow_nc_licensed, field="allow_nc_licensed"),
        )
        object.__setattr__(
            self,
            "cloud_residency_evidence_required",
            _coerce_strict_bool(
                self.cloud_residency_evidence_required,
                field="cloud_residency_evidence_required",
            ),
        )
        object.__setattr__(
            self,
            "allowed_provider_families",
            _coerce_str_list(
                self.allowed_provider_families, field="allowed_provider_families"
            ),
        )
        object.__setattr__(
            self,
            "blocked_provider_families",
            _coerce_str_list(
                self.blocked_provider_families, field="blocked_provider_families"
            ),
        )
        object.__setattr__(
            self,
            "approved_instruction_set_ids",
            _coerce_str_list(
                self.approved_instruction_set_ids,
                field="approved_instruction_set_ids",
            ),
        )
        object.__setattr__(
            self,
            "glossary_ids",
            _coerce_str_list(self.glossary_ids, field="glossary_ids"),
        )
        object.__setattr__(
            self,
            "default_provider_id",
            _coerce_nonempty_str(
                self.default_provider_id, field="default_provider_id"
            ),
        )
        object.__setattr__(
            self,
            "retention_policy",
            _coerce_nonempty_str(self.retention_policy, field="retention_policy"),
        )
        _verify_or_set_digest(self, self.content_payload())

    def content_payload(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "default_provider_id": self.default_provider_id,
            "allow_nc_licensed": self.allow_nc_licensed,
            "allowed_provider_families": list(self.allowed_provider_families),
            "blocked_provider_families": list(self.blocked_provider_families),
            "approved_instruction_set_ids": list(self.approved_instruction_set_ids),
            "glossary_ids": list(self.glossary_ids),
            "cloud_residency_evidence_required": self.cloud_residency_evidence_required,
            "retention_policy": self.retention_policy,
        }

    def to_dict(self) -> dict[str, Any]:
        return _canonical_copy(asdict(self))

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TenantPolicy":
        fields = _record_fields(cls, payload)
        # Strict typing before construct (defense in depth with __post_init__).
        # Bools: reject truthy non-bools like "false" that bool() would enable.
        # Lists: reject bare strings that list(str) would expand to characters.
        for key in _TENANT_POLICY_BOOL_FIELDS:
            if key in fields:
                fields[key] = _coerce_strict_bool(fields[key], field=key)
        for key in _TENANT_POLICY_STR_LIST_FIELDS:
            if key in fields:
                fields[key] = _coerce_str_list(fields[key], field=key)
        for key in _TENANT_POLICY_NONEMPTY_STR_FIELDS:
            if key in fields:
                fields[key] = _coerce_nonempty_str(fields[key], field=key)
        return cls(**fields)


@dataclass(frozen=True)
class Glossary:
    glossary_id: str
    name: str
    source_language: str
    target_language: str
    entries: dict[str, str]
    approved: bool = False
    tenant_id: str = DEFAULT_TENANT_ID
    deleted: bool = False
    record_version: int = 0
    content_sha256: str = ""
    created_by: str = "local-bootstrap"
    created_at: str = field(default_factory=_utc_now_iso)
    reference: str | None = None

    def __post_init__(self) -> None:
        required_text = {
            "tenant_id": self.tenant_id,
            "glossary_id": self.glossary_id,
            "name": self.name,
            "source_language": self.source_language,
            "target_language": self.target_language,
        }
        for field_name, value in required_text.items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"glossary {field_name} is required")
            object.__setattr__(self, field_name, value.strip())
        if not isinstance(self.entries, dict) or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in self.entries.items()
        ):
            raise ValueError("glossary entries must map strings to strings")
        object.__setattr__(self, "entries", dict(self.entries))
        # Strict bool: string "false" is truthy in Python and would fail-open
        # approval / deleted checks after set_approval edge closes (c12 residual).
        object.__setattr__(
            self,
            "approved",
            _coerce_strict_bool(self.approved, field="approved"),
        )
        object.__setattr__(
            self,
            "deleted",
            _coerce_strict_bool(self.deleted, field="deleted"),
        )
        _verify_or_set_digest(self, self.content_payload())

    def content_payload(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "glossary_id": self.glossary_id,
            "name": self.name,
            "source_language": self.source_language,
            "target_language": self.target_language,
            "entries": dict(self.entries),
            "approved": self.approved,
            "deleted": self.deleted,
        }

    def to_dict(self) -> dict[str, Any]:
        return _canonical_copy(asdict(self))

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Glossary":
        return cls(**_record_fields(cls, payload))


@dataclass(frozen=True)
class InstructionSet:
    instruction_set_id: str
    version: str
    allowed_engine_families: list[str]
    document_classes: list[str]
    target_language_constraints: list[str]
    template: str
    deterministic_settings: dict[str, Any]
    safety_constraints: list[str]
    approval: dict[str, Any]
    deprecated: bool = False
    tenant_id: str = DEFAULT_TENANT_ID
    record_version: int = 0
    content_sha256: str = ""
    created_by: str = "local-bootstrap"
    created_at: str = field(default_factory=_utc_now_iso)
    reference: str | None = None

    def __post_init__(self) -> None:
        if not self.tenant_id.strip() or not self.instruction_set_id.strip():
            raise ValueError(
                "instruction set tenant_id and instruction_set_id are required"
            )
        # Align with TenantPolicy: reject bare strings that list(str) expands to
        # character tokens (fail-closed membership but corrupt durable records).
        object.__setattr__(
            self,
            "allowed_engine_families",
            _coerce_str_list(
                self.allowed_engine_families, field="allowed_engine_families"
            ),
        )
        object.__setattr__(
            self,
            "document_classes",
            _coerce_str_list(self.document_classes, field="document_classes"),
        )
        object.__setattr__(
            self,
            "target_language_constraints",
            _coerce_str_list(
                self.target_language_constraints, field="target_language_constraints"
            ),
        )
        object.__setattr__(
            self, "deterministic_settings", dict(self.deterministic_settings)
        )
        object.__setattr__(
            self,
            "safety_constraints",
            _coerce_str_list(self.safety_constraints, field="safety_constraints"),
        )
        object.__setattr__(self, "approval", dict(self.approval))
        object.__setattr__(
            self,
            "deprecated",
            _coerce_strict_bool(self.deprecated, field="deprecated"),
        )
        _verify_or_set_digest(self, self.content_payload())

    @property
    def template_sha256(self) -> str:
        return hashlib.sha256(self.template.encode("utf-8")).hexdigest()

    def content_payload(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "instruction_set_id": self.instruction_set_id,
            "version": self.version,
            "allowed_engine_families": list(self.allowed_engine_families),
            "document_classes": list(self.document_classes),
            "target_language_constraints": list(self.target_language_constraints),
            "template": self.template,
            "deterministic_settings": dict(self.deterministic_settings),
            "safety_constraints": list(self.safety_constraints),
            "approval": dict(self.approval),
            "deprecated": self.deprecated,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = _canonical_copy(asdict(self))
        payload["template_sha256"] = self.template_sha256
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "InstructionSet":
        record = cls(**_record_fields(cls, payload))
        supplied_template_digest = payload.get("template_sha256")
        if (
            supplied_template_digest
            and supplied_template_digest != record.template_sha256
        ):
            raise ValueError("instruction template_sha256 does not match template")
        return record


def _record_fields(record_type: type[Any], payload: dict[str, Any]) -> dict[str, Any]:
    allowed = set(record_type.__dataclass_fields__)  # type: ignore[attr-defined]
    return {
        key: _canonical_copy(value) for key, value in payload.items() if key in allowed
    }


def default_instruction_set(*, tenant_id: str = DEFAULT_TENANT_ID) -> InstructionSet:
    return InstructionSet(
        tenant_id=tenant_id,
        instruction_set_id=DEFAULT_INSTRUCTION_SET_ID,
        version="1.0.0",
        allowed_engine_families=["passthrough", "ct2_nmt", "llm_local"],
        document_classes=["general", "legal", "edc"],
        target_language_constraints=["*"],
        template=(
            "Translate faithfully, preserve legal meaning, preserve span "
            "boundaries, and do not add facts."
        ),
        deterministic_settings={"temperature": 0, "seed": 42},
        safety_constraints=[
            "no_unapproved_cloud_routing",
            "preserve_privilege_markers",
            "emit_translation_bundle_v1_only",
        ],
        approval={
            "status": "approved",
            "approved_by": "local-skeleton-policy",
            "approved_at": "2026-05-14T00:00:00Z",
        },
    )


class TenantPolicyRepositoryProtocol(Protocol):
    def get(
        self, tenant_id: str = DEFAULT_TENANT_ID, *, version: int | None = None
    ) -> TenantPolicy: ...
    def set(
        self, policy: TenantPolicy, *, actor: str = ..., reference: str | None = ...
    ) -> TenantPolicy: ...
    def update(
        self,
        tenant_id: str,
        updates: dict[str, Any],
        *,
        actor: str = ...,
        reference: str | None = ...,
    ) -> TenantPolicy: ...
    def history(self, tenant_id: str) -> Sequence[TenantPolicy]: ...


class GlossaryVersionConflictError(ValueError):
    """Raised when an expected glossary version no longer matches the head."""

    code = "glossary_version_conflict"


class GlossaryAlreadyExistsError(ValueError):
    """Raised when create-only glossary insert finds any prior history/tombstone."""

    code = "glossary_already_exists"


class GlossaryRepositoryProtocol(Protocol):
    def create(
        self, glossary: Glossary, *, actor: str = ..., reference: str | None = ...
    ) -> Glossary: ...
    def upsert(
        self, glossary: Glossary, *, actor: str = ..., reference: str | None = ...
    ) -> Glossary: ...
    def get(
        self, glossary_id: str, *, tenant_id: str = ..., version: int | None = ...
    ) -> Glossary: ...
    def list(self, *, tenant_id: str = ...) -> Sequence[Glossary]: ...
    def delete(
        self,
        glossary_id: str,
        *,
        tenant_id: str = ...,
        actor: str = ...,
        reference: str | None = ...,
    ) -> Glossary: ...
    def set_approval(
        self,
        glossary_id: str,
        *,
        approved: bool,
        tenant_id: str = ...,
        actor: str = ...,
        reference: str | None = ...,
        expected_version: int | None = ...,
    ) -> Glossary: ...
    def history(
        self, glossary_id: str, *, tenant_id: str = ...
    ) -> Sequence[Glossary]: ...


class InstructionSetRepositoryProtocol(Protocol):
    def get(
        self,
        instruction_set_id: str,
        *,
        tenant_id: str = ...,
        version: int | None = ...,
    ) -> InstructionSet: ...
    def list(self, *, tenant_id: str = ...) -> Sequence[InstructionSet]: ...
    def upsert(
        self,
        instruction_set: InstructionSet,
        *,
        actor: str = ...,
        reference: str | None = ...,
    ) -> InstructionSet: ...
    def history(
        self, instruction_set_id: str, *, tenant_id: str = ...
    ) -> Sequence[InstructionSet]: ...


class TenantPolicyRepository:
    """Append-only in-memory tenant policy history for local/test use."""

    def __init__(self) -> None:
        self._policies: dict[str, list[TenantPolicy]] = {}
        self._lock = Lock()
        self.set(TenantPolicy(), actor="local-bootstrap", reference="local://bootstrap")

    def get(
        self, tenant_id: str = DEFAULT_TENANT_ID, *, version: int | None = None
    ) -> TenantPolicy:
        with self._lock:
            records = self._policies.get(tenant_id)
            if not records:
                record = _stamp_policy(
                    TenantPolicy(tenant_id=tenant_id),
                    version=1,
                    actor="local-bootstrap",
                    reference="local://bootstrap",
                )
                self._policies[tenant_id] = [record]
                records = self._policies[tenant_id]
            selected = records[-1] if version is None else _version(records, version)
            return TenantPolicy.from_dict(selected.to_dict())

    def set(
        self,
        policy: TenantPolicy,
        *,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> TenantPolicy:
        with self._lock:
            records = self._policies.setdefault(policy.tenant_id, [])
            record = _stamp_policy(
                policy,
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(record)
            return TenantPolicy.from_dict(record.to_dict())

    def update(
        self,
        tenant_id: str,
        updates: dict[str, Any],
        *,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> TenantPolicy:
        # Read/modify/version-append under one critical section so concurrent
        # disjoint field updates cannot lose either write (no nested locks).
        with self._lock:
            records = self._policies.get(tenant_id)
            if not records:
                bootstrapped = _stamp_policy(
                    TenantPolicy(tenant_id=tenant_id),
                    version=1,
                    actor="local-bootstrap",
                    reference="local://bootstrap",
                )
                self._policies[tenant_id] = [bootstrapped]
                records = self._policies[tenant_id]
            current = TenantPolicy.from_dict(records[-1].to_dict())
            payload = apply_tenant_policy_content_updates(
                current.content_payload(), updates
            )
            payload["tenant_id"] = tenant_id
            record = _stamp_policy(
                TenantPolicy(**payload),
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(record)
            return TenantPolicy.from_dict(record.to_dict())

    def history(self, tenant_id: str) -> list[TenantPolicy]:
        with self._lock:
            return [
                TenantPolicy.from_dict(record.to_dict())
                for record in self._policies.get(tenant_id, [])
            ]


class GlossaryRepository:
    """Append-only in-memory glossary history with tombstone deletion."""

    def __init__(self) -> None:
        self._glossaries: dict[tuple[str, str], list[Glossary]] = {}
        self._lock = Lock()

    def create(
        self,
        glossary: Glossary,
        *,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> Glossary:
        """Create-only append; fails closed when any history/tombstone exists."""

        if glossary.deleted:
            raise ValueError("use delete() to append a glossary tombstone")
        with self._lock:
            key = (glossary.tenant_id, glossary.glossary_id)
            if self._glossaries.get(key):
                raise GlossaryAlreadyExistsError(
                    f"glossary {glossary.glossary_id!r} already exists"
                )
            record = _stamp_glossary(
                glossary,
                version=1,
                actor=actor,
                reference=reference,
            )
            self._glossaries[key] = [record]
            return Glossary.from_dict(record.to_dict())

    def upsert(
        self,
        glossary: Glossary,
        *,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> Glossary:
        if glossary.deleted:
            raise ValueError("use delete() to append a glossary tombstone")
        with self._lock:
            key = (glossary.tenant_id, glossary.glossary_id)
            records = self._glossaries.setdefault(key, [])
            record = _stamp_glossary(
                glossary,
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(record)
            return Glossary.from_dict(record.to_dict())

    def get(
        self,
        glossary_id: str,
        *,
        tenant_id: str = DEFAULT_TENANT_ID,
        version: int | None = None,
    ) -> Glossary:
        with self._lock:
            records = self._glossaries[(tenant_id, glossary_id)]
            selected = records[-1] if version is None else _version(records, version)
            if selected.deleted:
                raise KeyError((tenant_id, glossary_id))
            return Glossary.from_dict(selected.to_dict())

    def list(self, *, tenant_id: str = DEFAULT_TENANT_ID) -> list[Glossary]:
        with self._lock:
            latest = [
                records[-1]
                for (stored_tenant_id, _), records in self._glossaries.items()
                if stored_tenant_id == tenant_id and records and not records[-1].deleted
            ]
            return [
                Glossary.from_dict(record.to_dict())
                for record in sorted(latest, key=lambda value: value.glossary_id)
            ]

    def delete(
        self,
        glossary_id: str,
        *,
        tenant_id: str = DEFAULT_TENANT_ID,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> Glossary:
        current = self.get(glossary_id, tenant_id=tenant_id)
        with self._lock:
            records = self._glossaries[(tenant_id, glossary_id)]
            tombstone = _stamp_glossary(
                replace(
                    current,
                    deleted=True,
                    approved=False,
                    content_sha256="",
                ),
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(tombstone)
            return Glossary.from_dict(tombstone.to_dict())

    def set_approval(
        self,
        glossary_id: str,
        *,
        approved: bool,
        tenant_id: str = DEFAULT_TENANT_ID,
        actor: str = "local-operator",
        reference: str | None = None,
        expected_version: int | None = None,
    ) -> Glossary:
        """Atomically append an approval/revocation against the current head.

        Under the repository lock this re-reads the latest version so a concurrent
        content edit cannot be overwritten by a stale approve path. When
        ``expected_version`` is supplied, a CAS mismatch raises
        ``GlossaryVersionConflictError``.
        """

        with self._lock:
            key = (tenant_id, glossary_id)
            records = self._glossaries.get(key)
            if not records:
                raise KeyError(key)
            current = records[-1]
            if current.deleted:
                raise KeyError(key)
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
            content["approved"] = _coerce_strict_bool(approved, field="approved")
            content["deleted"] = False
            record = _stamp_glossary(
                Glossary(**content),
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(record)
            return Glossary.from_dict(record.to_dict())

    def history(
        self, glossary_id: str, *, tenant_id: str = DEFAULT_TENANT_ID
    ) -> Sequence[Glossary]:
        with self._lock:
            return [
                Glossary.from_dict(record.to_dict())
                for record in self._glossaries.get((tenant_id, glossary_id), [])
            ]


class InstructionSetRepository:
    """Append-only in-memory instruction-set history for local/test use."""

    def __init__(self) -> None:
        self._instruction_sets: dict[tuple[str, str], list[InstructionSet]] = {}
        self._lock = Lock()
        self.upsert(
            default_instruction_set(),
            actor="local-bootstrap",
            reference="local://bootstrap",
        )

    def get(
        self,
        instruction_set_id: str,
        *,
        tenant_id: str = DEFAULT_TENANT_ID,
        version: int | None = None,
    ) -> InstructionSet:
        with self._lock:
            key = (tenant_id, instruction_set_id)
            records = self._instruction_sets.get(key)
            if not records and instruction_set_id == DEFAULT_INSTRUCTION_SET_ID:
                record = _stamp_instruction_set(
                    default_instruction_set(tenant_id=tenant_id),
                    version=1,
                    actor="local-bootstrap",
                    reference="local://bootstrap",
                )
                self._instruction_sets[key] = [record]
                records = self._instruction_sets[key]
            if not records:
                raise KeyError(key)
            selected = records[-1] if version is None else _version(records, version)
            return InstructionSet.from_dict(selected.to_dict())

    def list(self, *, tenant_id: str = DEFAULT_TENANT_ID) -> list[InstructionSet]:
        # Ensure the baseline exists for a newly observed local tenant.
        self.get(DEFAULT_INSTRUCTION_SET_ID, tenant_id=tenant_id)
        with self._lock:
            latest = [
                records[-1]
                for (stored_tenant_id, _), records in self._instruction_sets.items()
                if stored_tenant_id == tenant_id and records
            ]
            return [
                InstructionSet.from_dict(record.to_dict())
                for record in sorted(latest, key=lambda value: value.instruction_set_id)
            ]

    def upsert(
        self,
        instruction_set: InstructionSet,
        *,
        actor: str = "local-operator",
        reference: str | None = None,
    ) -> InstructionSet:
        with self._lock:
            key = (instruction_set.tenant_id, instruction_set.instruction_set_id)
            records = self._instruction_sets.setdefault(key, [])
            record = _stamp_instruction_set(
                instruction_set,
                version=len(records) + 1,
                actor=actor,
                reference=reference,
            )
            records.append(record)
            return InstructionSet.from_dict(record.to_dict())

    def history(
        self, instruction_set_id: str, *, tenant_id: str = DEFAULT_TENANT_ID
    ) -> Sequence[InstructionSet]:
        with self._lock:
            return [
                InstructionSet.from_dict(record.to_dict())
                for record in self._instruction_sets.get(
                    (tenant_id, instruction_set_id), []
                )
            ]


def _version(records: list[Any], version: int) -> Any:
    for record in records:
        if record.record_version == version:
            return record
    raise KeyError(version)


def _stamp_policy(
    policy: TenantPolicy, *, version: int, actor: str, reference: str | None
) -> TenantPolicy:
    return TenantPolicy(
        **_canonical_copy(policy.content_payload()),
        record_version=version,
        created_by=actor,
        created_at=_utc_now_iso(),
        reference=reference or f"tenant-policy:{policy.tenant_id}@{version}",
    )


def _stamp_glossary(
    glossary: Glossary, *, version: int, actor: str, reference: str | None
) -> Glossary:
    return Glossary(
        **_canonical_copy(glossary.content_payload()),
        record_version=version,
        created_by=actor,
        created_at=_utc_now_iso(),
        reference=reference
        or f"glossary:{glossary.tenant_id}/{glossary.glossary_id}@{version}",
    )


def _stamp_instruction_set(
    instruction: InstructionSet, *, version: int, actor: str, reference: str | None
) -> InstructionSet:
    return InstructionSet(
        **_canonical_copy(instruction.content_payload()),
        record_version=version,
        created_by=actor,
        created_at=_utc_now_iso(),
        reference=reference
        or (
            f"instruction-set:{instruction.tenant_id}/"
            f"{instruction.instruction_set_id}@{version}"
        ),
    )


@dataclass(frozen=True)
class GovernanceSnapshot:
    tenant_id: str
    policy: dict[str, Any]
    instruction_set: dict[str, Any]
    glossaries: list[dict[str, Any]]
    resolved_at: str
    schema_version: str = GOVERNANCE_SNAPSHOT_SCHEMA
    snapshot_sha256: str = ""

    def __post_init__(self) -> None:
        if self.schema_version != GOVERNANCE_SNAPSHOT_SCHEMA:
            raise ValueError("unsupported governance snapshot schema")
        policy = TenantPolicy.from_dict(self.policy)
        instruction = InstructionSet.from_dict(self.instruction_set)
        glossaries = [Glossary.from_dict(value) for value in self.glossaries]
        if (
            policy.tenant_id != self.tenant_id
            or instruction.tenant_id != self.tenant_id
        ):
            raise ValueError("governance snapshot tenant mismatch")
        if instruction.instruction_set_id not in policy.approved_instruction_set_ids:
            raise ValueError(
                "governance snapshot instruction set is not policy-approved"
            )
        if instruction.deprecated or instruction.approval.get("status") != "approved":
            raise ValueError(
                "governance snapshot instruction set is not active and approved"
            )
        seen: set[str] = set()
        for glossary in glossaries:
            if glossary.tenant_id != self.tenant_id:
                raise ValueError("governance snapshot glossary tenant mismatch")
            if glossary.glossary_id in seen:
                raise ValueError("governance snapshot contains duplicate glossary")
            if glossary.deleted or not glossary.approved:
                raise ValueError("governance snapshot contains unapproved glossary")
            seen.add(glossary.glossary_id)
        object.__setattr__(self, "policy", policy.to_dict())
        object.__setattr__(self, "instruction_set", instruction.to_dict())
        object.__setattr__(
            self,
            "glossaries",
            [glossary.to_dict() for glossary in glossaries],
        )
        expected = governance_content_sha256(self.content_payload())
        if self.snapshot_sha256 and self.snapshot_sha256 != expected:
            raise ValueError(
                "governance snapshot_sha256 does not match canonical content"
            )
        object.__setattr__(self, "snapshot_sha256", expected)

    def content_payload(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "tenant_id": self.tenant_id,
            "policy": _canonical_copy(self.policy),
            "instruction_set": _canonical_copy(self.instruction_set),
            "glossaries": _canonical_copy(self.glossaries),
            "resolved_at": self.resolved_at,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = self.content_payload()
        payload["snapshot_sha256"] = self.snapshot_sha256
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "GovernanceSnapshot":
        return cls(
            schema_version=str(payload.get("schema_version") or ""),
            tenant_id=str(payload.get("tenant_id") or ""),
            policy=dict(payload.get("policy") or {}),
            instruction_set=dict(payload.get("instruction_set") or {}),
            glossaries=[dict(value) for value in payload.get("glossaries") or []],
            resolved_at=str(payload.get("resolved_at") or ""),
            snapshot_sha256=str(payload.get("snapshot_sha256") or ""),
        )


def instruction_allows_target_language(
    instruction: InstructionSet | dict[str, Any],
    target_language: str,
) -> bool:
    """Return whether *target_language* is allowed by instruction constraints.

    ``"*"`` is the only wildcard. Any other constraint is a case-insensitive
    exact match. Empty constraint lists fail closed.
    """

    if isinstance(instruction, InstructionSet):
        constraints = list(instruction.target_language_constraints)
    else:
        constraints = [
            str(value) for value in instruction.get("target_language_constraints") or []
        ]
    if not constraints:
        return False
    normalized_target = str(target_language).casefold()
    for constraint in constraints:
        normalized_constraint = str(constraint).casefold()
        if normalized_constraint == "*" or normalized_constraint == normalized_target:
            return True
    return False


def enforce_target_language_constraints(
    instruction: InstructionSet | dict[str, Any],
    target_language: str,
    *,
    context: str = "instruction set",
) -> None:
    """Raise ValueError when the requested target language is not allowed."""

    if instruction_allows_target_language(instruction, target_language):
        return
    if isinstance(instruction, InstructionSet):
        instruction_id = instruction.instruction_set_id
        constraints = list(instruction.target_language_constraints)
    else:
        instruction_id = str(instruction.get("instruction_set_id") or "")
        constraints = [
            str(value) for value in instruction.get("target_language_constraints") or []
        ]
    label = instruction_id or context
    raise ValueError(
        f"target language {target_language!r} is not allowed by instruction set "
        f"{label!r} constraints {constraints!r}"
    )


def resolve_governance_snapshot(
    *,
    tenant_id: str,
    source_language: str,
    target_language: str,
    glossary_ids: list[str] | None,
    instruction_set_id: str | None,
    policy_repository: TenantPolicyRepositoryProtocol,
    glossary_repository: GlossaryRepositoryProtocol,
    instruction_repository: InstructionSetRepositoryProtocol,
) -> GovernanceSnapshot:
    policy = policy_repository.get(tenant_id)
    selected_instruction_id = instruction_set_id
    if selected_instruction_id is None:
        selected_instruction_id = (
            policy.approved_instruction_set_ids[0]
            if policy.approved_instruction_set_ids
            else None
        )
    if selected_instruction_id is None:
        raise ValueError(f"tenant {tenant_id!r} has no approved instruction sets")
    if selected_instruction_id not in policy.approved_instruction_set_ids:
        raise ValueError(
            f"instruction_set_id {selected_instruction_id!r} is not approved "
            f"for tenant {tenant_id!r}"
        )
    try:
        instruction = instruction_repository.get(
            selected_instruction_id,
            tenant_id=tenant_id,
        )
    except KeyError as exc:
        # Approved-id list can reference a missing row; map to ValueError so
        # API/MCP submit paths return 4xx instead of uncaught KeyError → 500.
        raise ValueError(
            f"instruction_set_id {selected_instruction_id!r} not found "
            f"for tenant {tenant_id!r}"
        ) from exc
    # Fail closed at snapshot resolution so invalid jobs cannot be queued.
    enforce_target_language_constraints(
        instruction,
        target_language,
        context="governance snapshot",
    )
    selected_glossaries: list[Glossary] = []
    for glossary_id in (
        glossary_ids if glossary_ids is not None else policy.glossary_ids
    ):
        try:
            glossary = glossary_repository.get(glossary_id, tenant_id=tenant_id)
        except KeyError as exc:
            raise ValueError(
                f"glossary {glossary_id!r} not found for tenant {tenant_id!r}"
            ) from exc
        if glossary.deleted or not glossary.approved:
            raise ValueError(f"glossary {glossary_id!r} is not approved")
        if (
            glossary.source_language != source_language
            or glossary.target_language != target_language
        ):
            raise ValueError(
                f"glossary {glossary_id!r} language pair does not match request"
            )
        selected_glossaries.append(glossary)
    records: list[Any] = [policy, instruction, *selected_glossaries]
    resolved_at = max(str(record.created_at) for record in records)
    return GovernanceSnapshot(
        tenant_id=tenant_id,
        policy=policy.to_dict(),
        instruction_set=instruction.to_dict(),
        glossaries=[value.to_dict() for value in selected_glossaries],
        resolved_at=resolved_at,
    )


def find_glossary_hits(text: str, glossaries: list[Glossary]) -> list[str]:
    lowered = text.casefold()
    hits: list[str] = []
    for glossary in glossaries:
        if not glossary.approved or glossary.deleted:
            continue
        for term in glossary.entries:
            if term.casefold() in lowered:
                hits.append(f"{glossary.glossary_id}:{term}")
    return hits
