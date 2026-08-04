"""Local evidence contract for review and certification workflows.

This module validates the shape of durable review/certification artifacts. It
does not verify cryptographic signatures, inspect production audit stores, or
claim production/live BHS credit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping
from edc_translation.bhs_packet_common import as_mapping as _mapping

SCHEMA_VERSION = "phase28-review-certification-evidence-v1"

TOP_LEVEL_REQUIRED_FIELDS = (
    "schema_version",
    "artifact_id",
    "subject",
    "durability",
    "reviewer",
    "decision",
    "signature",
    "audit_binding",
    "certification",
    "production_or_live_evidence_claimed",
)

SUBJECT_REQUIRED_FIELDS = (
    "kind",
    "ref",
    "head_sha",
    "evidence_refs",
    "command_refs",
)

DURABILITY_REQUIRED_FIELDS = (
    "storage_backend_ref",
    "artifact_sha256",
    "immutability_ref",
    "retention_policy_ref",
)

REVIEWER_REQUIRED_FIELDS = (
    "identity",
    "identity_provider_ref",
    "role",
    "independence",
)

INDEPENDENCE_REQUIRED_FIELDS = (
    "implementer_identities",
    "separation_basis",
    "no_self_review",
    "no_shared_session",
)

SIGNATURE_REQUIRED_FIELDS = (
    "algorithm",
    "signature",
    "signed_at",
    "payload_sha256",
)

AUDIT_BINDING_REQUIRED_FIELDS = (
    "audit_event_ref",
    "audit_log_ref",
    "audit_event_type",
    "audit_event_sha256",
)

CERTIFICATION_REQUIRED_FIELDS = (
    "scope",
    "bhs_lane",
    "score_before",
    "score_after",
    "remaining_blockers",
)

ALLOWED_DECISIONS = (
    "certified",
    "rejected",
    "changes_requested",
    "needs_followup",
    "revoked",
)

APPROVED_SIGNATURE_ALGORITHMS = (
    "ed25519",
    "gpg",
    "sigstore-bundle",
    "x509-identity-bound",
    "repository-hash-chain",
)

APPROVED_SEPARATION_BASES = (
    "fresh-agent",
    "tier-b-fresh-agent",
    "operator-and-tier-b",
    "production-idp-group",
    "separate-human-reviewer",
)

BHS_100_BLOCKERS = (
    "production/live runtime evidence is still required outside this local contract",
    "signature cryptographic verification is not performed by this dependency-free helper",
    "durability must be backed by an approved immutable store, retention policy, and restore proof",
    "audit binding must be verified against an approved production audit log",
    "reviewer identity must be resolved through approved production identity controls",
    "reviewer independence requires Tier-B or policy-approved separation evidence",
    "manual score review artifact must be tied to HEAD, commands, evidence, blockers, and ledger row",
)


@dataclass(frozen=True)
class ReviewEvidenceValidation:
    schema_version: str
    status: str
    accepted: bool
    decision: str | None
    reviewer_identity: str | None
    certification_scope: str | None
    blockers: list[str]
    warnings: list[str]
    bhs_100_claimable: bool
    bhs_100_blockers: list[str]
    production_or_live_evidence_claimed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase28_review_evidence_requirements() -> dict[str, Any]:
    """Return the PHASE-28 local review/certification evidence contract."""

    return {
        "schema_version": SCHEMA_VERSION,
        "scope": "local_offline_evidence_contract",
        "production_or_live_evidence_claimed": False,
        "artifact_required_fields": {
            "top_level": list(TOP_LEVEL_REQUIRED_FIELDS),
            "subject": list(SUBJECT_REQUIRED_FIELDS),
            "durability": list(DURABILITY_REQUIRED_FIELDS),
            "reviewer": list(REVIEWER_REQUIRED_FIELDS),
            "reviewer_independence": list(INDEPENDENCE_REQUIRED_FIELDS),
            "signature": list(SIGNATURE_REQUIRED_FIELDS),
            "audit_binding": list(AUDIT_BINDING_REQUIRED_FIELDS),
            "certification": list(CERTIFICATION_REQUIRED_FIELDS),
        },
        "allowed_decisions": list(ALLOWED_DECISIONS),
        "approved_signature_algorithms": list(APPROVED_SIGNATURE_ALGORITHMS),
        "approved_reviewer_separation_bases": list(APPROVED_SEPARATION_BASES),
        "audit_binding_expectations": {
            "event_type": "review.certification.decided",
            "required_hash": "audit_event_sha256",
            "must_bind": [
                "artifact_id",
                "subject.ref",
                "subject.head_sha",
                "reviewer.identity",
                "decision",
                "signature.payload_sha256",
            ],
        },
        "certification_expectations": {
            "score_after_cap": 99,
            "reason": (
                "Local review evidence may support score promotion work, but "
                "BHS 100 requires production/live evidence and manual review."
            ),
        },
        "remaining_blockers_for_bhs_100": describe_review_bhs_100_blockers(),
    }


def describe_review_bhs_100_blockers() -> list[str]:
    """Return blockers that remain even when local review evidence is shaped."""

    return list(BHS_100_BLOCKERS)


def validate_review_certification_artifact(
    payload: Mapping[str, Any],
) -> ReviewEvidenceValidation:
    """Validate local shape for a signed review/certification artifact.

    The validator is deliberately fail-closed on missing independence, audit, and
    durability fields. It does not parse private keys, call identity providers,
    or read audit stores.
    """

    blockers: list[str] = []
    warnings = [
        "local contract only: cryptographic signature verification is not performed",
        "local contract only: production/live evidence is not claimed",
    ]

    for field in TOP_LEVEL_REQUIRED_FIELDS:
        if field not in payload:
            blockers.append(f"missing top-level field: {field}")

    if payload.get("schema_version") != SCHEMA_VERSION:
        blockers.append(f"schema_version must be {SCHEMA_VERSION}")

    subject = _mapping(payload.get("subject"))
    durability = _mapping(payload.get("durability"))
    reviewer = _mapping(payload.get("reviewer"))
    independence = _mapping(reviewer.get("independence"))
    signature = _mapping(payload.get("signature"))
    audit_binding = _mapping(payload.get("audit_binding"))
    certification = _mapping(payload.get("certification"))

    _require_fields(subject, SUBJECT_REQUIRED_FIELDS, "subject", blockers)
    _require_fields(durability, DURABILITY_REQUIRED_FIELDS, "durability", blockers)
    _require_fields(reviewer, REVIEWER_REQUIRED_FIELDS, "reviewer", blockers)
    _require_fields(
        independence,
        INDEPENDENCE_REQUIRED_FIELDS,
        "reviewer.independence",
        blockers,
    )
    _require_fields(signature, SIGNATURE_REQUIRED_FIELDS, "signature", blockers)
    _require_fields(
        audit_binding,
        AUDIT_BINDING_REQUIRED_FIELDS,
        "audit_binding",
        blockers,
    )
    _require_fields(
        certification,
        CERTIFICATION_REQUIRED_FIELDS,
        "certification",
        blockers,
    )

    _validate_subject(subject, blockers)
    _validate_durability(durability, blockers)
    _validate_signature(signature, blockers)
    _validate_reviewer_independence(reviewer, independence, blockers)
    _validate_audit_binding(audit_binding, blockers)
    _validate_certification(payload, certification, blockers)

    production_or_live_claimed = _truthy(
        payload.get("production_or_live_evidence_claimed")
    )
    if production_or_live_claimed:
        blockers.append(
            "production_or_live_evidence_claimed must be false for PHASE-28 local evidence"
        )
    if _truthy(payload.get("bhs_100_claimed")) or _truthy(
        payload.get("bhs_100_claimable")
    ):
        blockers.append("BHS 100 cannot be claimed by this local review helper")

    accepted = not blockers
    return ReviewEvidenceValidation(
        schema_version=SCHEMA_VERSION,
        status="accepted_local_shape" if accepted else "blocked",
        accepted=accepted,
        decision=_string(payload.get("decision")) or None,
        reviewer_identity=_string(reviewer.get("identity")) or None,
        certification_scope=_string(certification.get("scope")) or None,
        blockers=blockers,
        warnings=warnings,
        bhs_100_claimable=False,
        bhs_100_blockers=describe_review_bhs_100_blockers(),
        production_or_live_evidence_claimed=production_or_live_claimed,
    )


def _validate_subject(subject: Mapping[str, Any], blockers: list[str]) -> None:
    if not _string(subject.get("kind")):
        blockers.append("subject.kind is required")
    if not _string(subject.get("ref")):
        blockers.append("subject.ref is required")
    if not _is_git_or_sha256(_string(subject.get("head_sha"))):
        blockers.append("subject.head_sha must be a git SHA or SHA-256")
    if not _string_list(subject.get("evidence_refs")):
        blockers.append("subject.evidence_refs must include at least one evidence ref")
    if not _string_list(subject.get("command_refs")):
        blockers.append("subject.command_refs must include at least one command ref")


def _validate_durability(
    durability: Mapping[str, Any],
    blockers: list[str],
) -> None:
    for field in (
        "storage_backend_ref",
        "immutability_ref",
        "retention_policy_ref",
    ):
        if not _string(durability.get(field)):
            blockers.append(f"durability.{field} is required")
    if not _is_sha256(_string(durability.get("artifact_sha256"))):
        blockers.append("durability.artifact_sha256 must be a SHA-256 hex digest")


def _validate_signature(signature: Mapping[str, Any], blockers: list[str]) -> None:
    algorithm = _string(signature.get("algorithm"))
    if algorithm not in APPROVED_SIGNATURE_ALGORITHMS:
        blockers.append("signature.algorithm is not approved for review evidence")
    signature_value = _string(signature.get("signature"))
    if not signature_value or signature_value.lower() in {
        "unsigned",
        "pending",
        "self-attested",
    }:
        blockers.append("signature.signature must be present and non-placeholder")
    if not _string(signature.get("signed_at")):
        blockers.append("signature.signed_at is required")
    if not _is_sha256(_string(signature.get("payload_sha256"))):
        blockers.append("signature.payload_sha256 must be a SHA-256 hex digest")


def _validate_reviewer_independence(
    reviewer: Mapping[str, Any],
    independence: Mapping[str, Any],
    blockers: list[str],
) -> None:
    reviewer_identity = _string(reviewer.get("identity"))
    implementers = _string_list(independence.get("implementer_identities"))
    if not reviewer_identity:
        blockers.append("reviewer.identity is required")
    if not _string(reviewer.get("identity_provider_ref")):
        blockers.append("reviewer.identity_provider_ref is required")
    if not _string(reviewer.get("role")):
        blockers.append("reviewer.role is required")
    if not implementers:
        blockers.append(
            "reviewer.independence.implementer_identities must list implementers"
        )
    if reviewer_identity and reviewer_identity.casefold() in {
        item.casefold() for item in implementers
    }:
        blockers.append("reviewer.identity must be distinct from implementers")
    if not _truthy(independence.get("no_self_review")):
        blockers.append("reviewer.independence.no_self_review must be true")
    if not _truthy(independence.get("no_shared_session")):
        blockers.append("reviewer.independence.no_shared_session must be true")
    separation_basis = _string(independence.get("separation_basis"))
    if separation_basis not in APPROVED_SEPARATION_BASES:
        blockers.append("reviewer.independence.separation_basis is not approved")


def _validate_audit_binding(
    audit_binding: Mapping[str, Any],
    blockers: list[str],
) -> None:
    if not _string(audit_binding.get("audit_event_ref")):
        blockers.append("audit_binding.audit_event_ref is required")
    if not _string(audit_binding.get("audit_log_ref")):
        blockers.append("audit_binding.audit_log_ref is required")
    if audit_binding.get("audit_event_type") != "review.certification.decided":
        blockers.append(
            "audit_binding.audit_event_type must be review.certification.decided"
        )
    if not _is_sha256(_string(audit_binding.get("audit_event_sha256"))):
        blockers.append("audit_binding.audit_event_sha256 must be a SHA-256 hex digest")


def _validate_certification(
    payload: Mapping[str, Any],
    certification: Mapping[str, Any],
    blockers: list[str],
) -> None:
    decision = _string(payload.get("decision"))
    if decision not in ALLOWED_DECISIONS:
        blockers.append("decision is not an allowed certification decision")
    if not _string(certification.get("scope")):
        blockers.append("certification.scope is required")
    if not _string(certification.get("bhs_lane")):
        blockers.append("certification.bhs_lane is required")
    score_before = _number(certification.get("score_before"))
    score_after = _number(certification.get("score_after"))
    if score_before is None or not 0 <= score_before <= 100:
        blockers.append("certification.score_before must be between 0 and 100")
    if score_after is None or not 0 <= score_after <= 99:
        blockers.append(
            "certification.score_after must be between 0 and 99 for local evidence"
        )
    if not _string_list(certification.get("remaining_blockers")):
        blockers.append(
            "certification.remaining_blockers must list residual blockers"
        )


def _require_fields(
    payload: Mapping[str, Any],
    required: tuple[str, ...],
    prefix: str,
    blockers: list[str],
) -> None:
    for field in required:
        if field not in payload:
            blockers.append(f"missing {prefix} field: {field}")




def _string(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item.strip() for item in value if isinstance(item, str) and item.strip()]


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _is_sha256(value: str) -> bool:
    return len(value) == 64 and all(char in "0123456789abcdefABCDEF" for char in value)


def _is_git_or_sha256(value: str) -> bool:
    if len(value) == 40 and all(char in "0123456789abcdefABCDEF" for char in value):
        return True
    return _is_sha256(value)
