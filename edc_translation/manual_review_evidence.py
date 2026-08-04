"""PHASE-30 manual reviewed score evidence helpers.

The helpers in this module validate the shape of a manual reviewed BHS score
artifact without reading external systems or raising the repository score by
side effect. They fail closed: absent, stale, self-reviewed, or production-
blocked artifacts always leave official BHS at 0.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

ARTIFACT_TYPE = "edc_translation_manual_review_score"
SCHEMA_VERSION = "phase30-manual-review-evidence-v1"
REQUIRED_BHK_VERSION = "3.7.1"
FULL_SCORE = 100

ACCEPTED_STATUSES = frozenset({"approved", "passed"})
BHS_100_REVIEW_SEPARATIONS = frozenset({"different-model", "different-platform"})
INDEPENDENCE_BLOCKED_REVIEW_SEPARATIONS = frozenset(
    {"same-agent", "same-platform-fresh-agent"}
)

REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "schema_version",
    "status",
    "review_subject",
    "brutal_honesty_kit",
    "aggregate",
    "reviewer",
    "production_live",
    "evidence_refs",
)
REQUIRED_REVIEW_SUBJECT_FIELDS = ("commit_sha", "commit_range")
REQUIRED_BHK_FIELDS = ("version",)
REQUIRED_AGGREGATE_FIELDS = (
    "official_score",
    "local_score",
    "product_e2e_score",
    "production_live_score",
    "claimable_100",
)
REQUIRED_REVIEWER_FIELDS = (
    "id",
    "independent",
    "separation",
    "reviewed_at",
    "disproof_attempted",
    "disproof_summary",
)
REQUIRED_PRODUCTION_LIVE_FIELDS = ("score", "artifact_refs", "blocked_artifacts")
REQUIRED_EVIDENCE_REF_FIELDS = (
    "aggregate_breakdown",
    "bhs_ledger",
    "bhs_run_manifest",
)


@dataclass(frozen=True)
class ManualReviewEvidenceResult:
    """Structured result for PHASE-30 manual review evidence validation."""

    valid: bool
    official_bhs_score: int
    claimable_100: bool
    artifact_type: str
    schema_version: str
    bhk_version: str
    reviewed_commit_sha: str
    reviewed_commit_range: str
    reviewer: str
    reviewer_separation: str
    aggregate_score: int | None
    production_live_score: int | None
    production_live_artifact_refs: list[str]
    blocked_production_live_artifacts: list[str]
    blockers: list[str]
    bhs_100_blockers: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def phase30_manual_review_evidence_contract() -> dict[str, Any]:
    """Describe the manual reviewed score artifact required for PHASE-30."""

    return {
        "schema_version": SCHEMA_VERSION,
        "artifact_type": ARTIFACT_TYPE,
        "required_bhk_version": REQUIRED_BHK_VERSION,
        "scope": "manual_reviewed_score_artifact_contract",
        "production_or_live_evidence_claimed_by_helper": False,
        "official_bhs_without_valid_artifact": 0,
        "required_fields": {
            "top_level": list(REQUIRED_TOP_LEVEL_FIELDS),
            "review_subject": list(REQUIRED_REVIEW_SUBJECT_FIELDS),
            "brutal_honesty_kit": list(REQUIRED_BHK_FIELDS),
            "aggregate": list(REQUIRED_AGGREGATE_FIELDS),
            "reviewer": list(REQUIRED_REVIEWER_FIELDS),
            "production_live": list(REQUIRED_PRODUCTION_LIVE_FIELDS),
            "evidence_refs": list(REQUIRED_EVIDENCE_REF_FIELDS),
        },
        "commit_binding": {
            "review_subject.commit_sha": "must equal the current HEAD SHA",
            "review_subject.commit_range": "must equal the reviewed diff range",
            "commit_sha_format": "40-character hexadecimal SHA",
        },
        "aggregate_score_binding": {
            "aggregate.official_score": FULL_SCORE,
            "aggregate.local_score": FULL_SCORE,
            "aggregate.product_e2e_score": FULL_SCORE,
            "aggregate.production_live_score": FULL_SCORE,
            "aggregate.claimable_100": True,
        },
        "reviewer_independence": {
            "reviewer.independent": True,
            "accepted_bhs_100_separations": sorted(BHS_100_REVIEW_SEPARATIONS),
            "blocked_separations": sorted(INDEPENDENCE_BLOCKED_REVIEW_SEPARATIONS),
            "reviewer_id_rule": "reviewer.id must differ from implementer_id",
        },
        "production_live_artifact_gate": {
            "production_live.score": FULL_SCORE,
            "production_live.artifact_refs": "non-empty list",
            "production_live.blocked_artifacts": "must be empty",
        },
        "evidence_refs": {
            "aggregate_breakdown": "required path/ref to aggregate breakdown",
            "bhs_ledger": "required path/ref to score ledger",
            "bhs_run_manifest": "required path/ref to strict bhs-run manifest",
        },
        "remaining_blockers_for_bhs_100": phase30_bhs_100_blockers(),
    }


def validate_manual_review_score_artifact(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str = REQUIRED_BHK_VERSION,
) -> dict[str, Any]:
    """Validate a PHASE-30 manual reviewed score artifact.

    ``official_bhs_score`` is 100 only when every blocker is absent. Otherwise
    it is 0, even if the payload contains partial local evidence.
    """

    blockers = _manual_review_blockers(
        payload,
        current_commit_sha=current_commit_sha,
        current_commit_range=current_commit_range,
        implementer_id=implementer_id,
        expected_bhk_version=expected_bhk_version,
    )
    subject = _dict_value(payload, "review_subject")
    kit = _dict_value(payload, "brutal_honesty_kit")
    aggregate = _dict_value(payload, "aggregate")
    reviewer = _dict_value(payload, "reviewer")
    production_live = _dict_value(payload, "production_live")
    production_refs = _string_list(production_live.get("artifact_refs"))
    blocked_artifacts = _string_list(production_live.get("blocked_artifacts"))
    aggregate_score = _int_value(aggregate.get("official_score"))
    production_score = _int_value(production_live.get("score"))
    valid = not blockers

    return ManualReviewEvidenceResult(
        valid=valid,
        official_bhs_score=FULL_SCORE if valid else 0,
        claimable_100=valid,
        artifact_type=str(payload.get("artifact_type", "")) if isinstance(payload, dict) else "",
        schema_version=str(payload.get("schema_version", "")) if isinstance(payload, dict) else "",
        bhk_version=str(kit.get("version", "")),
        reviewed_commit_sha=str(subject.get("commit_sha", "")),
        reviewed_commit_range=str(subject.get("commit_range", "")),
        reviewer=str(reviewer.get("id", "")),
        reviewer_separation=str(reviewer.get("separation", "")),
        aggregate_score=aggregate_score,
        production_live_score=production_score,
        production_live_artifact_refs=production_refs,
        blocked_production_live_artifacts=blocked_artifacts,
        blockers=blockers,
        bhs_100_blockers=[] if valid else phase30_bhs_100_blockers(),
    ).to_dict()


def phase30_bhs_100_blockers() -> list[str]:
    """Return blockers that keep PHASE-30 below claimable BHS 100."""

    return [
        "manual reviewed score artifact must validate for the current HEAD SHA",
        "manual reviewed score artifact must validate for the reviewed commit range",
        "manual reviewed score artifact must declare Brutal Honesty Kit 3.7.1",
        "aggregate official, local, product_e2e, and production_live scores must all be 100",
        "aggregate claimable_100 must be true",
        "reviewer must be independent from the implementer",
        "reviewer separation must be different-model or different-platform",
        "reviewer must record an adversarial disproof attempt",
        "production_live score must be 100",
        "production_live artifact refs must be present",
        "production_live blocked_artifacts must be empty",
        "aggregate breakdown, BHS ledger, and bhs-run manifest refs must be present",
    ]


def _manual_review_blockers(
    payload: Any,
    *,
    current_commit_sha: str,
    current_commit_range: str,
    implementer_id: str,
    expected_bhk_version: str,
) -> list[str]:
    if not isinstance(payload, dict):
        return ["manual review artifact must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(_missing_field_blockers(payload, REQUIRED_TOP_LEVEL_FIELDS, "artifact"))
    if payload.get("artifact_type") != ARTIFACT_TYPE:
        blockers.append(f"artifact_type must be {ARTIFACT_TYPE}")
    if payload.get("schema_version") != SCHEMA_VERSION:
        blockers.append(f"schema_version must be {SCHEMA_VERSION}")
    if payload.get("status") not in ACCEPTED_STATUSES:
        blockers.append("status must be approved or passed")

    subject = _dict_value(payload, "review_subject")
    kit = _dict_value(payload, "brutal_honesty_kit")
    aggregate = _dict_value(payload, "aggregate")
    reviewer = _dict_value(payload, "reviewer")
    production_live = _dict_value(payload, "production_live")
    evidence_refs = _dict_value(payload, "evidence_refs")

    blockers.extend(_object_field_blockers(payload, "review_subject"))
    blockers.extend(_object_field_blockers(payload, "brutal_honesty_kit"))
    blockers.extend(_object_field_blockers(payload, "aggregate"))
    blockers.extend(_object_field_blockers(payload, "reviewer"))
    blockers.extend(_object_field_blockers(payload, "production_live"))
    blockers.extend(_object_field_blockers(payload, "evidence_refs"))

    blockers.extend(_missing_field_blockers(subject, REQUIRED_REVIEW_SUBJECT_FIELDS, "review_subject"))
    blockers.extend(_commit_binding_blockers(subject, current_commit_sha, current_commit_range))
    blockers.extend(_missing_field_blockers(kit, REQUIRED_BHK_FIELDS, "brutal_honesty_kit"))
    if kit.get("version") != expected_bhk_version:
        blockers.append(f"brutal_honesty_kit.version must be {expected_bhk_version}")

    blockers.extend(_missing_field_blockers(aggregate, REQUIRED_AGGREGATE_FIELDS, "aggregate"))
    blockers.extend(_aggregate_score_blockers(aggregate))
    blockers.extend(_missing_field_blockers(reviewer, REQUIRED_REVIEWER_FIELDS, "reviewer"))
    blockers.extend(_reviewer_blockers(reviewer, implementer_id))
    blockers.extend(
        _missing_field_blockers(
            production_live,
            REQUIRED_PRODUCTION_LIVE_FIELDS,
            "production_live",
        )
    )
    blockers.extend(_production_live_blockers(production_live))
    blockers.extend(_missing_field_blockers(evidence_refs, REQUIRED_EVIDENCE_REF_FIELDS, "evidence_refs"))
    blockers.extend(_evidence_ref_blockers(evidence_refs))
    return blockers


def _commit_binding_blockers(
    subject: dict[str, Any],
    current_commit_sha: str,
    current_commit_range: str,
) -> list[str]:
    blockers: list[str] = []
    artifact_sha = str(subject.get("commit_sha", "")).strip()
    artifact_range = str(subject.get("commit_range", "")).strip()
    if not _is_full_sha(artifact_sha):
        blockers.append("review_subject.commit_sha must be a 40-character hex SHA")
    if artifact_sha and artifact_sha != current_commit_sha:
        blockers.append("review_subject.commit_sha does not match current HEAD")
    if artifact_range != current_commit_range:
        blockers.append("review_subject.commit_range does not match reviewed range")
    if ".." not in artifact_range:
        blockers.append("review_subject.commit_range must contain '..'")
    return blockers


def _aggregate_score_blockers(aggregate: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    for field in (
        "official_score",
        "local_score",
        "product_e2e_score",
        "production_live_score",
    ):
        if _int_value(aggregate.get(field)) != FULL_SCORE:
            blockers.append(f"aggregate.{field} must be 100")
    if aggregate.get("claimable_100") is not True:
        blockers.append("aggregate.claimable_100 must be true")
    return blockers


def _reviewer_blockers(reviewer: dict[str, Any], implementer_id: str) -> list[str]:
    blockers: list[str] = []
    reviewer_id = str(reviewer.get("id", "")).strip()
    separation = str(reviewer.get("separation", "")).strip()
    disproof_summary = str(reviewer.get("disproof_summary", "")).strip()
    if not reviewer_id:
        blockers.append("reviewer.id is required")
    if reviewer_id and reviewer_id == implementer_id:
        blockers.append("reviewer.id must differ from implementer_id")
    if reviewer.get("independent") is not True:
        blockers.append("reviewer.independent must be true")
    if separation not in BHS_100_REVIEW_SEPARATIONS:
        blockers.append("reviewer.separation must be different-model or different-platform")
    if separation in INDEPENDENCE_BLOCKED_REVIEW_SEPARATIONS:
        blockers.append(f"reviewer.separation is not sufficient for BHS 100: {separation}")
    if reviewer.get("disproof_attempted") is not True:
        blockers.append("reviewer.disproof_attempted must be true")
    if len(disproof_summary) < 20:
        blockers.append("reviewer.disproof_summary must describe the adversarial checks")
    if not str(reviewer.get("reviewed_at", "")).strip():
        blockers.append("reviewer.reviewed_at is required")
    return blockers


def _production_live_blockers(production_live: dict[str, Any]) -> list[str]:
    blockers: list[str] = []
    artifact_refs = _string_list(production_live.get("artifact_refs"))
    blocked = _string_list(production_live.get("blocked_artifacts"))
    if _int_value(production_live.get("score")) != FULL_SCORE:
        blockers.append("production_live.score must be 100")
    if not artifact_refs:
        blockers.append("production_live.artifact_refs must be non-empty")
    if blocked:
        blockers.append("production_live.blocked_artifacts must be empty")
    return blockers


def _evidence_ref_blockers(evidence_refs: dict[str, Any]) -> list[str]:
    return [
        f"evidence_refs.{field} must be non-empty"
        for field in REQUIRED_EVIDENCE_REF_FIELDS
        if not str(evidence_refs.get(field, "")).strip()
    ]


def _object_field_blockers(payload: dict[str, Any], field: str) -> list[str]:
    if field not in payload or isinstance(payload.get(field), dict):
        return []
    return [f"{field} must be a JSON object"]


def _missing_field_blockers(
    payload: dict[str, Any],
    fields: tuple[str, ...],
    prefix: str,
) -> list[str]:
    return [f"{prefix}.{field} is required" for field in fields if field not in payload]


def _dict_value(payload: Any, field: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    value = payload.get(field)
    return value if isinstance(value, dict) else {}


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _int_value(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    return None


def _is_full_sha(value: str) -> bool:
    if len(value) != 40:
        return False
    try:
        int(value, 16)
    except ValueError:
        return False
    return True
