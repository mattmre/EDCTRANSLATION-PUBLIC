"""PHASE-29 local product E2E evidence contract helpers.

These helpers validate the shape of local product E2E evidence bundles. They
do not run tests, read artifacts from disk, or claim production/live BHS proof.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


PRODUCT_E2E_BUNDLE_ARTIFACT_TYPE = "edc_translation_product_e2e_bundle"
PRODUCT_E2E_ARTIFACT_TYPE = "edc_translation_product_e2e"
LIVE_SMOKE_ARTIFACT_TYPE = "edc_translation_live_smoke"

ACCEPTED_LOCAL_ENVIRONMENTS = frozenset(
    {"local_demo", "local_stack", "local_non_mock", "approved_staging_demo"}
)
REQUIRED_SURFACES = frozenset(
    {
        "api",
        "cli",
        "mcp",
        "python_client",
        "custody_evidence",
        "bhs_product_e2e",
    }
)
REQUIRED_TOP_LEVEL_FIELDS = (
    "artifact_type",
    "status",
    "environment",
    "reviewed_by",
    "timestamp",
    "deployed_demo_artifact",
    "live_smoke_artifact",
)
REQUIRED_PRODUCT_ARTIFACT_FIELDS = (
    "artifact_type",
    "status",
    "environment",
    "reviewed_by",
    "timestamp",
    "dataset",
    "surfaces",
    "commands",
    "deployment",
)
REQUIRED_DATASET_FIELDS = (
    "name",
    "license",
    "source",
    "license_approval",
)
REQUIRED_LICENSE_APPROVAL_FIELDS = (
    "approved",
    "dataset_name",
    "license",
    "evidence_ref",
)
REQUIRED_DEPLOYMENT_FIELDS = (
    "mode",
    "stack_ref",
    "base_url",
    "artifact_ref",
)
REQUIRED_LIVE_SMOKE_FIELDS = (
    "artifact_type",
    "status",
    "environment",
    "reviewed_by",
    "timestamp",
    "smoke",
)
REQUIRED_SMOKE_FIELDS = (
    "provider_id",
    "success",
    "model_id",
)
MOCK_MODEL_IDS = frozenset({"edc-local-smoke"})

BHS_100_BLOCKERS = (
    "This local contract does not capture or approve the actual deployed/demo artifact.",
    "This local contract does not capture or approve the actual non-mock live-smoke artifact.",
    "Product E2E 100 requires bhs-run to receive both accepted artifacts together.",
    "Mock fixtures and Docker-only live-smoke substitutions are not product E2E 100 evidence.",
    "Production/live BHS and official BHS 100 still require typed production evidence and manual review.",
)


@dataclass(frozen=True)
class ProductE2EEvidenceResult:
    """Structured validation result for a PHASE-29 local evidence bundle."""

    valid: bool
    evidence_scope: str
    product_e2e_lane_ready: bool
    production_or_live_bhs_claimed: bool
    reviewer: str
    product_reviewer: str
    live_smoke_reviewer: str
    missing_surfaces: list[str]
    dataset_name: str
    dataset_license: str
    live_provider_id: str
    live_model_id: str
    blockers: list[str]
    bhs_100_blockers: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def product_e2e_evidence_contract() -> dict[str, Any]:
    """Describe the local-only PHASE-29 product E2E evidence contract."""

    return {
        "phase": "PHASE-29",
        "scope": "local_product_e2e_evidence_contract",
        "production_or_live_bhs_claimed": False,
        "artifact_type": PRODUCT_E2E_BUNDLE_ARTIFACT_TYPE,
        "accepted_environment_values": sorted(ACCEPTED_LOCAL_ENVIRONMENTS),
        "required_fields": {
            "bundle": list(REQUIRED_TOP_LEVEL_FIELDS),
            "deployed_demo_artifact": list(REQUIRED_PRODUCT_ARTIFACT_FIELDS),
            "deployed_demo_artifact.dataset": list(REQUIRED_DATASET_FIELDS),
            "deployed_demo_artifact.dataset.license_approval": list(
                REQUIRED_LICENSE_APPROVAL_FIELDS
            ),
            "deployed_demo_artifact.deployment": list(REQUIRED_DEPLOYMENT_FIELDS),
            "live_smoke_artifact": list(REQUIRED_LIVE_SMOKE_FIELDS),
            "live_smoke_artifact.smoke": list(REQUIRED_SMOKE_FIELDS),
        },
        "surface_coverage": {
            "required_surfaces": sorted(REQUIRED_SURFACES),
            "all_required": True,
        },
        "dataset_license_binding": {
            "dataset.license": "required",
            "dataset.source": "required",
            "license_approval.approved": True,
            "binding_rule": (
                "license_approval.dataset_name and license_approval.license must "
                "match the dataset name and license"
            ),
        },
        "deployed_demo_artifact_requirements": {
            "artifact_type": PRODUCT_E2E_ARTIFACT_TYPE,
            "status": "passed",
            "commands": "non-empty list",
            "deployment.mode": "local_demo, local_stack, or approved_staging_demo",
            "reviewed_by": "non-empty",
            "timestamp": "non-empty",
        },
        "live_smoke_artifact_requirements": {
            "artifact_type": LIVE_SMOKE_ARTIFACT_TYPE,
            "status": "passed",
            "smoke.success": True,
            "smoke.provider_id": "non-empty",
            "smoke.model_id": "non-empty and not a mock fixture id",
            "runtime.mock_runtime": False,
            "reviewed_by": "non-empty",
            "timestamp": "non-empty",
        },
        "rejection_rules": [
            "live smoke cannot substitute for the deployed/demo product E2E artifact",
            "the deployed/demo product E2E artifact cannot substitute for non-mock live smoke",
            "mock model ids and mock_runtime=true are rejected",
            "production environment labels are rejected by this local-only helper",
            "production_or_live_bhs_claimed=true is rejected",
        ],
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def remaining_product_e2e_bhs_100_blockers() -> list[str]:
    """Return blockers that remain outside this local contract helper."""

    return list(BHS_100_BLOCKERS)


def validate_product_e2e_evidence_bundle(payload: Any) -> dict[str, Any]:
    """Validate a local product E2E evidence bundle dict."""

    blockers = _bundle_blockers(payload)
    product = _dict_value(payload, "deployed_demo_artifact")
    live = _dict_value(payload, "live_smoke_artifact")
    dataset = _dict_value(product, "dataset")
    smoke = _dict_value(live, "smoke")
    missing_surfaces = _missing_surfaces(product)

    return ProductE2EEvidenceResult(
        valid=not blockers,
        evidence_scope="local_product_e2e_bundle",
        product_e2e_lane_ready=not blockers,
        production_or_live_bhs_claimed=False,
        reviewer=_string_value(payload, "reviewed_by"),
        product_reviewer=_string_value(product, "reviewed_by"),
        live_smoke_reviewer=_string_value(live, "reviewed_by"),
        missing_surfaces=missing_surfaces,
        dataset_name=_string_value(dataset, "name"),
        dataset_license=_string_value(dataset, "license"),
        live_provider_id=_string_value(smoke, "provider_id"),
        live_model_id=_string_value(smoke, "model_id"),
        blockers=blockers,
        bhs_100_blockers=remaining_product_e2e_bhs_100_blockers(),
    ).to_dict()


def validate_deployed_demo_product_artifact(payload: Any) -> dict[str, Any]:
    """Validate the deployed/demo half of PHASE-29 product E2E evidence."""

    blockers = _deployed_demo_artifact_blockers(payload)
    dataset = _dict_value(payload, "dataset")
    return {
        "valid": not blockers,
        "evidence_scope": "deployed_demo_product_e2e",
        "production_or_live_bhs_claimed": False,
        "reviewer": _string_value(payload, "reviewed_by"),
        "missing_surfaces": _missing_surfaces(payload),
        "dataset_name": _string_value(dataset, "name"),
        "dataset_license": _string_value(dataset, "license"),
        "blockers": blockers,
    }


def validate_product_live_smoke_artifact(payload: Any) -> dict[str, Any]:
    """Validate the live-smoke half required by PHASE-29 product E2E evidence."""

    blockers = _live_smoke_artifact_blockers(payload)
    smoke = _dict_value(payload, "smoke")
    return {
        "valid": not blockers,
        "evidence_scope": "product_e2e_non_mock_live_smoke",
        "production_or_live_bhs_claimed": False,
        "reviewer": _string_value(payload, "reviewed_by"),
        "provider_id": _string_value(smoke, "provider_id"),
        "model_id": _string_value(smoke, "model_id"),
        "blockers": blockers,
    }


def _bundle_blockers(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["product E2E evidence bundle must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(_missing_field_blockers(payload, REQUIRED_TOP_LEVEL_FIELDS, "bundle"))
    if payload.get("artifact_type") != PRODUCT_E2E_BUNDLE_ARTIFACT_TYPE:
        blockers.append(
            f"bundle.artifact_type must be {PRODUCT_E2E_BUNDLE_ARTIFACT_TYPE}"
        )
    if payload.get("status") != "passed":
        blockers.append("bundle.status must be passed")
    blockers.extend(_local_environment_blockers(payload, "bundle"))
    if _truthy(payload.get("production_or_live_bhs_claimed")):
        blockers.append("bundle.production_or_live_bhs_claimed must not be true")
    if not _string_value(payload, "reviewed_by"):
        blockers.append("bundle.reviewed_by is required")
    if not _string_value(payload, "timestamp"):
        blockers.append("bundle.timestamp is required")

    product = payload.get("deployed_demo_artifact")
    live = payload.get("live_smoke_artifact")
    if not isinstance(product, dict):
        blockers.append(
            "deployed_demo_artifact is required; live smoke cannot substitute for product E2E surfaces"
        )
    else:
        blockers.extend(_deployed_demo_artifact_blockers(product))
    if not isinstance(live, dict):
        blockers.append(
            "live_smoke_artifact is required; deployed/demo E2E cannot substitute for non-mock live smoke"
        )
    else:
        blockers.extend(_live_smoke_artifact_blockers(live))
    return blockers


def _deployed_demo_artifact_blockers(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["deployed_demo_artifact must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(
        _missing_field_blockers(
            payload,
            REQUIRED_PRODUCT_ARTIFACT_FIELDS,
            "deployed_demo_artifact",
        )
    )
    if payload.get("artifact_type") != PRODUCT_E2E_ARTIFACT_TYPE:
        blockers.append(
            f"deployed_demo_artifact.artifact_type must be {PRODUCT_E2E_ARTIFACT_TYPE}"
        )
    if payload.get("status") != "passed":
        blockers.append("deployed_demo_artifact.status must be passed")
    blockers.extend(_local_environment_blockers(payload, "deployed_demo_artifact"))
    if not _string_value(payload, "reviewed_by"):
        blockers.append("deployed_demo_artifact.reviewed_by is required")
    if not _string_value(payload, "timestamp"):
        blockers.append("deployed_demo_artifact.timestamp is required")

    commands = payload.get("commands")
    if not isinstance(commands, list) or not commands:
        blockers.append("deployed_demo_artifact.commands must be a non-empty list")

    missing = _missing_surfaces(payload)
    if missing:
        blockers.append(
            "deployed_demo_artifact.surfaces missing required surfaces: "
            + ", ".join(missing)
        )

    dataset = payload.get("dataset")
    if not isinstance(dataset, dict):
        blockers.append("deployed_demo_artifact.dataset must be a JSON object")
    else:
        blockers.extend(_dataset_blockers(dataset))

    deployment = payload.get("deployment")
    if not isinstance(deployment, dict):
        blockers.append("deployed_demo_artifact.deployment must be a JSON object")
    else:
        blockers.extend(_deployment_blockers(deployment))
    return blockers


def _dataset_blockers(dataset: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        dataset,
        REQUIRED_DATASET_FIELDS,
        "deployed_demo_artifact.dataset",
    )
    if not _string_value(dataset, "name"):
        blockers.append("deployed_demo_artifact.dataset.name is required")
    if not _string_value(dataset, "license"):
        blockers.append("deployed_demo_artifact.dataset.license is required")
    if not _string_value(dataset, "source"):
        blockers.append("deployed_demo_artifact.dataset.source is required")

    approval = dataset.get("license_approval")
    if not isinstance(approval, dict):
        blockers.append(
            "deployed_demo_artifact.dataset.license_approval must be a JSON object"
        )
        return blockers

    blockers.extend(
        _missing_field_blockers(
            approval,
            REQUIRED_LICENSE_APPROVAL_FIELDS,
            "deployed_demo_artifact.dataset.license_approval",
        )
    )
    if approval.get("approved") is not True:
        blockers.append(
            "deployed_demo_artifact.dataset.license_approval.approved must be true"
        )
    if _string_value(approval, "dataset_name") != _string_value(dataset, "name"):
        blockers.append(
            "deployed_demo_artifact.dataset.license_approval.dataset_name must match dataset.name"
        )
    if _string_value(approval, "license") != _string_value(dataset, "license"):
        blockers.append(
            "deployed_demo_artifact.dataset.license_approval.license must match dataset.license"
        )
    if not _string_value(approval, "evidence_ref"):
        blockers.append(
            "deployed_demo_artifact.dataset.license_approval.evidence_ref is required"
        )
    return blockers


def _deployment_blockers(deployment: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        deployment,
        REQUIRED_DEPLOYMENT_FIELDS,
        "deployed_demo_artifact.deployment",
    )
    mode = _string_value(deployment, "mode")
    if mode not in ACCEPTED_LOCAL_ENVIRONMENTS:
        blockers.append(
            "deployed_demo_artifact.deployment.mode must be local_demo, local_stack, local_non_mock, or approved_staging_demo"
        )
    for field in ("stack_ref", "base_url", "artifact_ref"):
        if not _string_value(deployment, field):
            blockers.append(f"deployed_demo_artifact.deployment.{field} is required")
    return blockers


def _live_smoke_artifact_blockers(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return ["live_smoke_artifact must be a JSON object"]

    blockers: list[str] = []
    blockers.extend(
        _missing_field_blockers(
            payload,
            REQUIRED_LIVE_SMOKE_FIELDS,
            "live_smoke_artifact",
        )
    )
    if payload.get("artifact_type") != LIVE_SMOKE_ARTIFACT_TYPE:
        blockers.append(
            f"live_smoke_artifact.artifact_type must be {LIVE_SMOKE_ARTIFACT_TYPE}"
        )
    if payload.get("status") != "passed":
        blockers.append("live_smoke_artifact.status must be passed")
    blockers.extend(_local_environment_blockers(payload, "live_smoke_artifact"))
    if not _string_value(payload, "reviewed_by"):
        blockers.append("live_smoke_artifact.reviewed_by is required")
    if not _string_value(payload, "timestamp"):
        blockers.append("live_smoke_artifact.timestamp is required")

    smoke = payload.get("smoke")
    if not isinstance(smoke, dict):
        blockers.append("live_smoke_artifact.smoke must be a JSON object")
    else:
        blockers.extend(_smoke_blockers(smoke))

    runtime = payload.get("runtime")
    if not isinstance(runtime, dict):
        blockers.append("live_smoke_artifact.runtime is required for non-mock proof")
    elif runtime.get("mock_runtime") is not False:
        blockers.append("live_smoke_artifact.runtime.mock_runtime must be false")
    return blockers


def _smoke_blockers(smoke: dict[str, Any]) -> list[str]:
    blockers = _missing_field_blockers(
        smoke,
        REQUIRED_SMOKE_FIELDS,
        "live_smoke_artifact.smoke",
    )
    if smoke.get("success") is not True:
        blockers.append("live_smoke_artifact.smoke.success must be true")
    if not _string_value(smoke, "provider_id"):
        blockers.append("live_smoke_artifact.smoke.provider_id is required")
    model_id = _string_value(smoke, "model_id")
    if not model_id:
        blockers.append("live_smoke_artifact.smoke.model_id is required")
    if model_id.casefold() in MOCK_MODEL_IDS:
        blockers.append("mock live-smoke model is not product E2E 100 evidence")
    return blockers


def _local_environment_blockers(payload: dict[str, Any], prefix: str) -> list[str]:
    environment = _string_value(payload, "environment")
    if environment not in ACCEPTED_LOCAL_ENVIRONMENTS:
        return [
            f"{prefix}.environment must be local_demo, local_stack, local_non_mock, or approved_staging_demo; production is not accepted"
        ]
    return []


def _missing_surfaces(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return sorted(REQUIRED_SURFACES)
    surfaces = payload.get("surfaces")
    if not isinstance(surfaces, list):
        return sorted(REQUIRED_SURFACES)
    observed = {str(surface).strip() for surface in surfaces if str(surface).strip()}
    return sorted(REQUIRED_SURFACES - observed)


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


def _string_value(payload: Any, field: str) -> str:
    if not isinstance(payload, dict):
        return ""
    return str(payload.get(field, "")).strip()


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)
