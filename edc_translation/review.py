"""Append-only review decisions and derived certification projections."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from threading import Lock
from typing import Any, Protocol
from uuid import uuid4

from edc_translation.governance import governance_content_sha256
from edc_translation.jobs import utc_now_iso


class ReviewDecisionKind(StrEnum):
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    CERTIFIED = "certified"
    CERTIFICATION_REVOKED = "certification_revoked"


@dataclass(frozen=True)
class ReviewDecision:
    review_id: str
    job_id: str
    decision: str
    reviewer: str
    notes: str = ""
    display_name: str | None = None
    created_at: str = field(default_factory=utc_now_iso)
    tenant_id: str = "standalone"
    sequence: int = 0
    reference: str | None = None
    result_ref: str | None = None
    result_content_sha256: str | None = None
    content_sha256: str = ""

    def __post_init__(self) -> None:
        kind = ReviewDecisionKind(self.decision)
        if (
            not self.tenant_id.strip()
            or not self.job_id.strip()
            or not self.reviewer.strip()
        ):
            raise ValueError("review tenant_id, job_id, and reviewer are required")
        if kind is ReviewDecisionKind.CERTIFIED:
            if not (self.result_ref or "").strip():
                raise ValueError("certified decisions require result_ref")
            digest = (self.result_content_sha256 or "").strip().lower()
            if len(digest) != 64 or any(
                character not in "0123456789abcdef" for character in digest
            ):
                raise ValueError(
                    "certified decisions require a 64-char hex result_content_sha256"
                )
            object.__setattr__(self, "result_content_sha256", digest)
        elif self.result_ref is not None or self.result_content_sha256 is not None:
            # Non-certification decisions may optionally carry binding metadata
            # when useful for audit, but never partially.
            if bool(self.result_ref) ^ bool(self.result_content_sha256):
                raise ValueError(
                    "result_ref and result_content_sha256 must be provided together"
                )
            if self.result_content_sha256 is not None:
                digest = self.result_content_sha256.strip().lower()
                if len(digest) != 64 or any(
                    character not in "0123456789abcdef" for character in digest
                ):
                    raise ValueError("result_content_sha256 must be 64-char hex")
                object.__setattr__(self, "result_content_sha256", digest)
        expected = governance_content_sha256(self.content_payload())
        if self.content_sha256 and self.content_sha256 != expected:
            raise ValueError("review content_sha256 does not match canonical content")
        object.__setattr__(self, "content_sha256", expected)

    def content_payload(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "job_id": self.job_id,
            "decision": self.decision,
            "reviewer": self.reviewer,
            "notes": self.notes,
            "display_name": self.display_name,
            "created_at": self.created_at,
            "reference": self.reference,
            "result_ref": self.result_ref,
            "result_content_sha256": self.result_content_sha256,
        }

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if payload.get("display_name") is None:
            payload.pop("display_name", None)
        if payload.get("reference") is None:
            payload.pop("reference", None)
        if payload.get("result_ref") is None:
            payload.pop("result_ref", None)
        if payload.get("result_content_sha256") is None:
            payload.pop("result_content_sha256", None)
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ReviewDecision":
        allowed = set(cls.__dataclass_fields__)
        return cls(**{key: value for key, value in payload.items() if key in allowed})


class ReviewRepositoryProtocol(Protocol):
    def add(
        self,
        *,
        job_id: str,
        decision: str,
        reviewer: str,
        notes: str = ...,
        display_name: str | None = ...,
        tenant_id: str = ...,
        reference: str | None = ...,
        result_ref: str | None = ...,
        result_content_sha256: str | None = ...,
    ) -> ReviewDecision: ...

    def list(
        self,
        *,
        job_id: str | None = ...,
        tenant_id: str | None = ...,
    ) -> list[ReviewDecision]: ...


class ReviewRepository:
    """Process-local append-only review ledger for local/test use."""

    def __init__(self) -> None:
        self._decisions: list[ReviewDecision] = []
        self._lock = Lock()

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
        kind = ReviewDecisionKind(decision)
        with self._lock:
            sequence = len(self._decisions) + 1
            review_id = f"review_{uuid4().hex}"
            review = ReviewDecision(
                review_id=review_id,
                job_id=job_id,
                decision=kind.value,
                reviewer=reviewer,
                notes=notes,
                display_name=display_name,
                tenant_id=tenant_id,
                sequence=sequence,
                reference=reference or f"review:{tenant_id}/{job_id}/{review_id}",
                result_ref=result_ref,
                result_content_sha256=result_content_sha256,
            )
            self._decisions.append(review)
            return ReviewDecision.from_dict(review.to_dict())

    def list(
        self,
        *,
        job_id: str | None = None,
        tenant_id: str | None = None,
    ) -> list[ReviewDecision]:
        with self._lock:
            reviews = list(self._decisions)
        if job_id is not None:
            reviews = [review for review in reviews if review.job_id == job_id]
        if tenant_id is not None:
            reviews = [review for review in reviews if review.tenant_id == tenant_id]
        return [ReviewDecision.from_dict(review.to_dict()) for review in reviews]


def derive_certification_projection(
    decisions: list[ReviewDecision],
    *,
    job_id: str,
    tenant_id: str,
    current_result_ref: str | None = None,
    current_result_content_sha256: str | None = None,
) -> dict[str, Any]:
    """Derive certification state without changing the canonical result bundle."""

    ordered = sorted(decisions, key=lambda value: (value.sequence, value.review_id))
    ledger_certified = False
    effective: ReviewDecision | None = None
    for review in ordered:
        if review.job_id != job_id or review.tenant_id != tenant_id:
            continue
        kind = ReviewDecisionKind(review.decision)
        if kind is ReviewDecisionKind.CERTIFIED:
            ledger_certified = True
            effective = review
        elif kind is ReviewDecisionKind.CERTIFICATION_REVOKED:
            ledger_certified = False
            effective = review
    bound_ref = (
        effective.result_ref
        if effective is not None
        and ReviewDecisionKind(effective.decision) is ReviewDecisionKind.CERTIFIED
        else None
    )
    bound_digest = (
        effective.result_content_sha256
        if effective is not None
        and ReviewDecisionKind(effective.decision) is ReviewDecisionKind.CERTIFIED
        else None
    )
    binding_valid = bool(
        ledger_certified
        and bound_ref
        and bound_digest
        and current_result_ref == bound_ref
        and current_result_content_sha256 == bound_digest
    )
    return {
        "job_id": job_id,
        "tenant_id": tenant_id,
        "certified": binding_valid,
        "ledger_certified": ledger_certified,
        "result_binding_valid": binding_valid,
        "result_ref": bound_ref,
        "result_content_sha256": bound_digest,
        "current_result_ref": current_result_ref,
        "current_result_content_sha256": current_result_content_sha256,
        "effective_review_id": effective.review_id if effective is not None else None,
        "effective_decision": effective.decision if effective is not None else None,
        "latest_sequence": ordered[-1].sequence if ordered else 0,
        "review_count": len(ordered),
        "decision_sha256": [review.content_sha256 for review in ordered],
    }
