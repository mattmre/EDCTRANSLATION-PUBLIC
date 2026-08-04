"""Offline PHASE-38 External Secrets evidence helpers.

These helpers inspect checked-in Helm source files only. They do not execute
Helm, kubectl, External Secrets controllers, cloud secret managers, or render
scanners, and they do not claim production/live BHS closure.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Mapping


PHASE = "PHASE-38"
HELM_CHART_DIR = "helm/edc-translation"
BHS_SECRET_MANAGER_ENV = "TRANSLATION_SECRET_MANAGER_EVIDENCE"
BHS_SECRET_MANAGER_CONTROLS = (
    "external_secret_source_configured",
    "no_plaintext_secret_values",
    "rotation_policy_reviewed",
)

REQUIRED_SOURCE_FILES = {
    "externalsecret_template": (
        "helm/edc-translation/templates/externalsecret.yaml"
    ),
    "prod_required_template": (
        "helm/edc-translation/templates/prod-required.yaml"
    ),
    "api_deployment_template": "helm/edc-translation/templates/deployment.yaml",
    "worker_deployment_template": (
        "helm/edc-translation/templates/worker-deployment.yaml"
    ),
    "mcp_deployment_template": (
        "helm/edc-translation/templates/mcp-deployment.yaml"
    ),
    "base_values": "helm/edc-translation/values.yaml",
    "production_values": "helm/edc-translation/values-production.yaml",
    "staging_values": "helm/edc-translation/values-staging.yaml",
    "kind_local_values": "helm/edc-translation/values-kind-local.yaml",
    "kind_overnight_values": "helm/edc-translation/values-kind-overnight.yaml",
}

SECRET_MANAGER_VALUE_PROFILES: dict[str, tuple[str, ...]] = {
    "default": ("values.yaml",),
    "production": ("values.yaml", "values-production.yaml"),
    "staging": ("values.yaml", "values-staging.yaml"),
    "kind_local": ("values.yaml", "values-kind-local.yaml"),
    "kind_overnight": ("values.yaml", "values-kind-overnight.yaml"),
}

REMOTE_REF_PATHS = {
    "jwtSecret": {
        "secret_key_path": "auth.jwtSecretKey",
        "remote_key_path": "secretManager.remoteRefs.jwtSecret.key",
        "remote_property_path": "secretManager.remoteRefs.jwtSecret.property",
    },
}

STATIC_REMOTE_REF_PATH = {
    "secret_key_path": "auth.staticApiTokenHashKey",
    "remote_key_path": "secretManager.remoteRefs.staticApiTokenHash.key",
    "remote_property_path": "secretManager.remoteRefs.staticApiTokenHash.property",
}

EXTERNALSECRET_TEMPLATE_EXPECTATIONS = {
    "enabled_guard": "{{- if .Values.secretManager.enabled }}",
    "api_version": "apiVersion: external-secrets.io/v1",
    "kind": "kind: ExternalSecret",
    "secret_manager_label": "app.kubernetes.io/component: secret-manager",
    "refresh_interval_from_values": (
        "refreshInterval: {{ .Values.secretManager.refreshInterval | quote }}"
    ),
    "secret_store_ref": "secretStoreRef:",
    "secret_store_kind_from_values": (
        "kind: {{ .Values.secretManager.secretStoreRef.kind | quote }}"
    ),
    "secret_store_name_required": (
        'required "secretManager.secretStoreRef.name is required when '
        'secretManager.enabled=true" .Values.secretManager.secretStoreRef.name'
    ),
    "target_name_required": (
        'required "auth.existingSecret or secretManager.targetSecretName '
        'is required when secretManager.enabled=true"'
    ),
    "creation_policy_from_values": (
        "creationPolicy: {{ .Values.secretManager.creationPolicy | quote }}"
    ),
    "jwt_secret_key_mapping": "secretKey: {{ .Values.auth.jwtSecretKey | quote }}",
    "remote_ref_key_mapping": (
        "key: {{ .Values.secretManager.remoteRefs.jwtSecret.key | quote }}"
    ),
    "remote_ref_property_mapping": (
        "property: {{ .Values.secretManager.remoteRefs.jwtSecret.property | quote }}"
    ),
}

PRODUCTION_GUARD_EXPECTATIONS = {
    "requires_auth_existing_secret": (
        'fail "production profile requires auth.existingSecret for the selected '
        'external identity mode"'
    ),
}

REQUIRED_ACCEPTED_EVIDENCE_SECTIONS = (
    "externalsecret",
    "secret_store",
    "rotation",
    "render_scan",
    "controller_runtime",
)

TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS = {
    "externalsecret": {
        "required_fields": (
            "accepted",
            "evidence_ref",
            "api_version",
            "kind",
            "namespace",
            "name",
            "target_secret_name",
            "secret_store_ref_kind",
            "secret_store_ref_name",
            "refresh_interval",
            "remote_refs",
            "kubectl_get_externalsecret_sha256",
        ),
        "minimum_expectations": (
            "ExternalSecret exists in the approved production namespace.",
            "The target Secret name matches the deployment auth secret name.",
            "Remote refs cover only material consumed by the selected runtime.",
        ),
    },
    "secret_store": {
        "required_fields": (
            "accepted",
            "evidence_ref",
            "kind",
            "name",
            "provider",
            "namespace_or_scope",
            "access_policy_ref",
            "status_condition",
            "kubectl_get_store_sha256",
        ),
        "minimum_expectations": (
            "SecretStore or ClusterSecretStore exists and is Ready.",
            "Provider and access policy are reviewed outside this repository.",
            "The store is the one referenced by the ExternalSecret.",
        ),
    },
    "rotation": {
        "required_fields": (
            "accepted",
            "evidence_ref",
            "refresh_interval",
            "rotation_policy_ref",
            "rotation_policy_reviewed",
            "last_refresh_time",
            "old_version_ref",
            "new_version_ref",
            "rotation_test_passed",
        ),
        "minimum_expectations": (
            "Refresh interval is recorded from the rendered ExternalSecret.",
            "Secret manager rotation policy is reviewed by an approved reviewer.",
            "A rotation test proves the target Secret observed a newer version.",
        ),
    },
    "render_scan": {
        "required_fields": (
            "accepted",
            "evidence_ref",
            "helm_template_command",
            "values_files",
            "rendered_manifest_sha256",
            "scanner",
            "scanner_status",
            "scanned_rendered_manifests",
            "plaintext_secret_values_found",
            "findings",
        ),
        "minimum_expectations": (
            "Rendered production manifests are scanned, not just source files.",
            "The scan is tied to values.yaml plus values-production.yaml.",
            "No plaintext secret values are present in rendered manifests.",
        ),
    },
    "controller_runtime": {
        "required_fields": (
            "accepted",
            "evidence_ref",
            "external_secrets_operator_version",
            "controller_namespace",
            "external_secrets_controller_ready",
            "externalsecret_synced",
            "target_secret_created",
            "controller_status_sha256",
            "target_secret_metadata_sha256",
        ),
        "minimum_expectations": (
            "External Secrets controller is running and Ready.",
            "ExternalSecret reports a synced/ready condition.",
            "Target Secret metadata exists without recording secret values.",
        ),
    },
}

BHS_100_BLOCKERS = (
    "Local source inspection does not include reviewed ExternalSecret controller "
    "status from a running cluster.",
    "Local source inspection does not include reviewed SecretStore or "
    "ClusterSecretStore status from a running cluster.",
    "Local source inspection does not prove cloud secret manager rotation "
    "actually occurred.",
    "Local source inspection does not include a reviewed rendered-manifest "
    "plaintext secret scan artifact.",
    "Local source inspection does not include reviewed command transcript "
    "digests, aggregate/ledger refs, PR/check refs, freshness binding, or "
    "self-review rejection for a runtime acceptance packet.",
    "The artifact validator only checks JSON shape; it does not authenticate "
    "runtime artifacts or reviewer independence.",
    "Local-only PHASE-38 evidence cannot raise production/live BHS to 100.",
)


def secret_manager_evidence_contract() -> dict[str, Any]:
    """Return the PHASE-38 local External Secrets evidence contract."""

    return {
        "phase": PHASE,
        "scope": "local_external_secrets_source_contract",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "forbidden_runtime_commands": ["helm", "kubectl", "esoctl"],
        "required_source_files": dict(REQUIRED_SOURCE_FILES),
        "bhs_requirement_binding": {
            "env": BHS_SECRET_MANAGER_ENV,
            "controls": list(BHS_SECRET_MANAGER_CONTROLS),
        },
        "accepted_evidence_sections": list(REQUIRED_ACCEPTED_EVIDENCE_SECTIONS),
        "typed_production_evidence_requirements": (
            phase38_typed_production_evidence_requirements()
        ),
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "runtime_acceptance_packet_lane": {
            "artifact_type": (
                "phase38_secret_manager_runtime_acceptance_packet"
            ),
            "template_artifact_type": (
                "phase38_secret_manager_runtime_acceptance_packet_template"
            ),
            "template_path": (
                "docs/evidence-templates/"
                "secret-manager-runtime-acceptance-packet.template.json"
            ),
            "local_shape_only": True,
            "production_or_live_evidence_claimed": False,
        },
    }


def phase38_typed_production_evidence_requirements() -> dict[str, Any]:
    """Return typed runtime evidence requirements for PHASE-38 closure."""

    return {
        section: {
            "required_fields": list(requirement["required_fields"]),
            "minimum_expectations": list(requirement["minimum_expectations"]),
            "source": "approved_external_runtime_artifact",
            "provided_by_local_helper": False,
        }
        for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items()
    }


def inspect_secret_manager_sources(*, root: str | Path = ".") -> dict[str, Any]:
    """Inspect checked-in Helm source text without invoking runtime tools."""

    root_path = Path(root)
    paths = {
        name: root_path / relative_path
        for name, relative_path in REQUIRED_SOURCE_FILES.items()
    }
    texts = {name: _read_text(path) for name, path in paths.items()}
    file_existence = {name: path.is_file() for name, path in paths.items()}

    inspections = {
        "externalsecret_template": _inspect_externalsecret_template(
            texts["externalsecret_template"]
        ),
        "values_profiles": _inspect_value_profiles(root_path),
        "deployment_secret_refs": _inspect_deployment_secret_refs(texts),
        "production_guards": _token_results(
            texts["prod_required_template"],
            PRODUCTION_GUARD_EXPECTATIONS,
        ),
        "no_plaintext_source_scan": _inspect_no_plaintext_source_scan(texts),
    }
    source_blockers = _source_blockers(file_existence, inspections)

    return {
        "phase": PHASE,
        "scope": "local_source_inspection",
        "production_or_live_evidence_claimed": False,
        "shells_out": False,
        "paths": {name: str(path) for name, path in paths.items()},
        "file_existence": file_existence,
        **inspections,
        "typed_production_evidence_requirements": (
            phase38_typed_production_evidence_requirements()
        ),
        "source_blockers": source_blockers,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
        "claimable_bhs_100": False,
    }


def validate_secret_manager_evidence_artifact(
    artifact: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate the local shape of an external PHASE-38 evidence artifact.

    This checks field presence and basic consistency only. It does not verify
    that referenced runtime artifacts are authentic or sufficient for BHS 100.
    """

    missing: list[str] = []
    rejected: list[str] = []

    required_top_level = (
        "artifact_type",
        "schema_version",
        "phase",
        "environment",
        "repository_revision",
        "captured_at",
        "reviewer_id",
        "review_ref",
        "manual_reviewed",
        "sections",
    )
    for field in required_top_level:
        if _is_blank(artifact.get(field)):
            missing.append(field)

    if artifact.get("artifact_type") != "secret_manager_boundary_evidence":
        rejected.append("artifact_type must be secret_manager_boundary_evidence")
    if artifact.get("phase") != PHASE:
        rejected.append(f"phase must be {PHASE}")
    if artifact.get("environment") != "production":
        rejected.append("environment must be production for PHASE-38 closure")
    if artifact.get("manual_reviewed") is not True:
        rejected.append("manual_reviewed must be true")

    sections = artifact.get("sections")
    if not isinstance(sections, Mapping):
        rejected.append("sections must be an object keyed by evidence section")
        sections = {}

    accepted_sections = _accepted_sections(sections)
    missing_accepted = sorted(
        set(REQUIRED_ACCEPTED_EVIDENCE_SECTIONS) - set(accepted_sections)
    )
    if missing_accepted:
        rejected.append(
            "artifact missing accepted evidence sections: "
            + ", ".join(missing_accepted)
        )

    for section, requirement in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS.items():
        section_payload = sections.get(section)
        if not isinstance(section_payload, Mapping):
            missing.append(f"sections.{section}")
            continue
        for field in requirement["required_fields"]:
            if section == "render_scan" and field == "findings":
                if not isinstance(section_payload.get(field), list):
                    missing.append(f"sections.{section}.{field}")
                continue
            if _is_blank(section_payload.get(field)):
                missing.append(f"sections.{section}.{field}")
        _validate_section_semantics(section, section_payload, rejected)

    controller_runtime_present = isinstance(
        sections.get("controller_runtime"),
        Mapping,
    )

    return {
        "phase": PHASE,
        "scope": "typed_artifact_shape_validation",
        "helper_claims_production_or_live_evidence": False,
        "artifact_declares_production_evidence": artifact.get("environment")
        == "production",
        "shape_valid": not missing and not rejected,
        "captures_required_accepted_evidence": not missing_accepted,
        "accepted_evidence_sections": accepted_sections,
        "controller_runtime_evidence_present": controller_runtime_present,
        "missing": missing,
        "rejected": rejected,
        "validated_sections": [
            section
            for section in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS
            if isinstance(sections.get(section), Mapping)
        ],
        "claimable_bhs_100": False,
        "remaining_blockers_for_bhs_100": list(BHS_100_BLOCKERS),
    }


def phase38_secret_manager_evidence_summary(
    *,
    root: str | Path = ".",
) -> dict[str, Any]:
    """Combine the PHASE-38 contract and local source inspection."""

    inspection = inspect_secret_manager_sources(root=root)
    return {
        "phase": PHASE,
        "status": "partial" if not inspection["source_blockers"] else "blocked",
        "production_or_live_evidence_claimed": False,
        "contract": secret_manager_evidence_contract(),
        "source_inspection": inspection,
        "claimable_bhs_100": False,
        "strict_blockers": list(BHS_100_BLOCKERS),
    }


def describe_phase38_bhs_100_blockers() -> list[str]:
    """Return blockers that remain after local source inspection."""

    return list(BHS_100_BLOCKERS)


def _inspect_externalsecret_template(text: str) -> dict[str, bool]:
    results = _token_results(text, EXTERNALSECRET_TEMPLATE_EXPECTATIONS)
    results["maps_mode_specific_remote_refs"] = (
        text.count("remoteRef:") == len(REMOTE_REF_PATHS) + 1
        and ".Values.secretManager.remoteRefs.staticApiTokenHash" in text
    )
    results["does_not_render_kubernetes_secret"] = "kind: Secret" not in text
    results["does_not_use_string_data"] = "stringData:" not in text
    return results


def _inspect_value_profiles(root_path: Path) -> dict[str, Any]:
    profiles: dict[str, Any] = {}

    for profile_name, value_files in SECRET_MANAGER_VALUE_PROFILES.items():
        merged: dict[str, str] = {}
        file_details = []
        for value_file in value_files:
            path = root_path / HELM_CHART_DIR / value_file
            text = _read_text(path)
            merged.update(_yaml_scalar_values(text))
            file_details.append(
                {
                    "path": str(path),
                    "exists": path.is_file(),
                    "secret_manager_section_declared": "secretManager:" in text,
                }
            )

        remote_refs = _remote_refs_from_values(merged)
        auth_mode = merged.get("auth.mode", "")
        required_ref_names = (
            ("jwtSecret",)
            if auth_mode == "standalone_jwt"
            else ("staticApiTokenHash",)
            if auth_mode == "static"
            else tuple(remote_refs)
        )
        target_secret_name = merged.get("secretManager.targetSecretName", "")
        auth_existing_secret = merged.get("auth.existingSecret", "")
        secret_store_kind = merged.get("secretManager.secretStoreRef.kind", "")
        secret_store_name = merged.get("secretManager.secretStoreRef.name", "")

        profiles[profile_name] = {
            "files": file_details,
            "files_exist": all(item["exists"] for item in file_details),
            "secret_manager_section_declared": any(
                item["secret_manager_section_declared"] for item in file_details
            ),
            "effective_values": {
                "environment": merged.get("platform.environment", ""),
                "production": merged.get("platform.production", ""),
                "auth_mode": merged.get("auth.mode", ""),
                "auth_existing_secret": auth_existing_secret,
                "secret_manager_enabled": merged.get("secretManager.enabled", ""),
                "provider": merged.get("secretManager.provider", ""),
                "refresh_interval": merged.get(
                    "secretManager.refreshInterval",
                    "",
                ),
                "secret_store_ref_kind": secret_store_kind,
                "secret_store_ref_name": secret_store_name,
                "target_secret_name": target_secret_name,
                "creation_policy": merged.get("secretManager.creationPolicy", ""),
            },
            "secret_manager_enabled": _truthy(
                merged.get("secretManager.enabled", "")
            ),
            "provider_external_secrets": (
                merged.get("secretManager.provider", "") == "external-secrets"
            ),
            "refresh_interval_declared": bool(
                merged.get("secretManager.refreshInterval", "").strip()
            ),
            "creation_policy_declared": bool(
                merged.get("secretManager.creationPolicy", "").strip()
            ),
            "secret_store_ref_declared": bool(
                secret_store_kind.strip() and secret_store_name.strip()
            ),
            "uses_cluster_secret_store": secret_store_kind == "ClusterSecretStore",
            "target_secret_name_resolves": bool(
                target_secret_name.strip() or auth_existing_secret.strip()
            ),
            "target_matches_auth_existing_secret": bool(
                target_secret_name.strip()
                and auth_existing_secret.strip()
                and target_secret_name == auth_existing_secret
            ),
            "remote_refs": remote_refs,
            "required_remote_refs": list(required_ref_names),
            "remote_refs_configured": all(
                remote_refs[name]["secret_key"]
                and remote_refs[name]["remote_key"]
                and remote_refs[name]["remote_property"]
                for name in required_ref_names
            ) and bool(required_ref_names),
        }

    return profiles


def _remote_refs_from_values(values: Mapping[str, str]) -> dict[str, dict[str, str]]:
    refs: dict[str, dict[str, str]] = {}
    for name, paths in REMOTE_REF_PATHS.items():
        refs[name] = {
            "secret_key": values.get(paths["secret_key_path"], ""),
            "remote_key": values.get(paths["remote_key_path"], ""),
            "remote_property": values.get(paths["remote_property_path"], ""),
        }
    refs["staticApiTokenHash"] = {
        "secret_key": values.get(STATIC_REMOTE_REF_PATH["secret_key_path"], ""),
        "remote_key": values.get(STATIC_REMOTE_REF_PATH["remote_key_path"], ""),
        "remote_property": values.get(
            STATIC_REMOTE_REF_PATH["remote_property_path"], ""
        ),
    }
    return refs


def _inspect_deployment_secret_refs(texts: Mapping[str, str]) -> dict[str, Any]:
    api_text = texts["api_deployment_template"]
    worker_text = texts["worker_deployment_template"]
    mcp_text = texts["mcp_deployment_template"]

    api = {
        "auth_secret_guarded_by_existing_secret": (
            "{{- if .Values.auth.existingSecret }}" in api_text
        ),
        "jwt_secret_env_uses_secret_key_ref": (
            "EDC_JWT_SECRET" in api_text
            and ".Values.auth.jwtSecretKey" in api_text
            and "secretKeyRef:" in api_text
        ),
        "does_not_inject_unimplemented_ldap_secrets": (
            "EDC_LDAP_BIND_DN" not in api_text
            and "EDC_LDAP_BIND_PASSWORD" not in api_text
        ),
        "secret_refs_use_auth_existing_secret": (
            ".Values.auth.existingSecret" in api_text
        ),
        "auth_secret_refs_present_for_init_and_app": (
            api_text.count("name: EDC_JWT_SECRET") == 2
        ),
        "does_not_set_auth_secret_literal_values": (
            _has_literal_auth_env_value(api_text) is False
        ),
    }

    worker = {
        "postgres_dsn_uses_secret_key_ref": (
            "EDC_TRANSLATION_POSTGRES_DSN" in worker_text
            and ".Values.keda.postgres.connectionFromSecret" in worker_text
            and ".Values.keda.postgres.connectionSecretKey" in worker_text
            and "secretKeyRef:" in worker_text
        ),
        "postgres_secret_ref_guarded_by_keda_postgres": (
            "{{- if .Values.keda.postgres.enabled }}" in worker_text
        ),
        "does_not_set_postgres_dsn_literal_value": (
            "name: EDC_TRANSLATION_POSTGRES_DSN" not in worker_text
            or "valueFrom:" in worker_text
        ),
    }

    mcp = {
        "does_not_set_auth_secret_literal_values": (
            _has_literal_auth_env_value(mcp_text) is False
        ),
        "auth_secret_uses_secret_key_ref": (
            "EDC_JWT_SECRET" in mcp_text
            and ".Values.auth.existingSecret" in mcp_text
            and ".Values.auth.jwtSecretKey" in mcp_text
            and "secretKeyRef:" in mcp_text
        ),
    }

    return {
        "api": api,
        "worker": worker,
        "mcp": mcp,
        "all_workload_secret_refs_are_value_from": (
            api["auth_secret_refs_present_for_init_and_app"]
            and worker["postgres_dsn_uses_secret_key_ref"]
            and api["does_not_set_auth_secret_literal_values"]
            and worker["does_not_set_postgres_dsn_literal_value"]
            and mcp["does_not_set_auth_secret_literal_values"]
            and mcp["auth_secret_uses_secret_key_ref"]
        ),
    }


def _inspect_no_plaintext_source_scan(texts: Mapping[str, str]) -> dict[str, bool]:
    combined = "\n".join(texts.values())
    return {
        "no_kubernetes_secret_kind_in_chart_source": "kind: Secret" not in combined,
        "no_string_data_blocks_in_chart_source": "stringData:" not in combined,
        "no_literal_auth_env_values": not _has_literal_auth_env_value(combined),
        "no_literal_postgres_dsn_env_value": not re.search(
            r"name:\s+EDC_TRANSLATION_POSTGRES_DSN\s*\n\s*value:",
            combined,
        ),
        "no_inline_auth_secret_value_fields": not re.search(
            r"(?im)^\s*(jwtSecretValue|ldapBindPasswordValue):\s*\S+",
            combined,
        ),
    }


def _source_blockers(
    file_existence: Mapping[str, bool],
    inspections: Mapping[str, Any],
) -> list[str]:
    blockers = [
        f"missing required source file: {REQUIRED_SOURCE_FILES[name]}"
        for name, exists in file_existence.items()
        if not exists
    ]
    blockers.extend(
        _false_paths(
            "externalsecret_template",
            inspections["externalsecret_template"],
            required_keys=tuple(inspections["externalsecret_template"]),
        )
    )

    profiles = inspections["values_profiles"]
    default = profiles["default"]
    production = profiles["production"]
    default_requirements = (
        "files_exist",
        "secret_manager_section_declared",
        "provider_external_secrets",
        "refresh_interval_declared",
        "creation_policy_declared",
        "secret_store_ref_declared",
        "uses_cluster_secret_store",
        "remote_refs_configured",
    )
    for key in default_requirements:
        if default.get(key) is not True:
            blockers.append(f"values_profiles.default.{key} did not pass")
    if default.get("secret_manager_enabled") is not False:
        blockers.append(
            "values_profiles.default.secret_manager_enabled should be false"
        )

    production_requirements = (
        "files_exist",
        "secret_manager_section_declared",
        "secret_manager_enabled",
        "provider_external_secrets",
        "refresh_interval_declared",
        "creation_policy_declared",
        "secret_store_ref_declared",
        "uses_cluster_secret_store",
        "target_secret_name_resolves",
        "target_matches_auth_existing_secret",
        "remote_refs_configured",
    )
    for key in production_requirements:
        if production.get(key) is not True:
            blockers.append(f"values_profiles.production.{key} did not pass")

    deployment_secret_refs = inspections["deployment_secret_refs"]
    blockers.extend(
        _false_paths(
            "deployment_secret_refs.api",
            deployment_secret_refs["api"],
            required_keys=tuple(deployment_secret_refs["api"]),
        )
    )
    blockers.extend(
        _false_paths(
            "deployment_secret_refs.worker",
            deployment_secret_refs["worker"],
            required_keys=tuple(deployment_secret_refs["worker"]),
        )
    )
    if deployment_secret_refs["all_workload_secret_refs_are_value_from"] is not True:
        blockers.append(
            "deployment_secret_refs.all_workload_secret_refs_are_value_from "
            "did not pass"
        )

    blockers.extend(
        _false_paths(
            "production_guards",
            inspections["production_guards"],
            required_keys=tuple(inspections["production_guards"]),
        )
    )
    blockers.extend(
        _false_paths(
            "no_plaintext_source_scan",
            inspections["no_plaintext_source_scan"],
            required_keys=tuple(inspections["no_plaintext_source_scan"]),
        )
    )
    return blockers


def _validate_section_semantics(
    section: str,
    payload: Mapping[str, Any],
    rejected: list[str],
) -> None:
    if payload.get("accepted") is not True:
        rejected.append(f"sections.{section}.accepted must be true")

    if section == "externalsecret":
        if payload.get("kind") != "ExternalSecret":
            rejected.append("sections.externalsecret.kind must be ExternalSecret")
        if not str(payload.get("api_version", "")).startswith(
            "external-secrets.io/"
        ):
            rejected.append(
                "sections.externalsecret.api_version must be external-secrets.io/*"
            )
        remote_refs = payload.get("remote_refs")
        if not isinstance(remote_refs, Mapping):
            rejected.append("sections.externalsecret.remote_refs must be an object")
        else:
            missing_refs = sorted(set(REMOTE_REF_PATHS) - set(remote_refs))
            if missing_refs:
                rejected.append(
                    "sections.externalsecret.remote_refs missing: "
                    + ", ".join(missing_refs)
                )

    if section == "secret_store":
        if payload.get("kind") not in {"SecretStore", "ClusterSecretStore"}:
            rejected.append(
                "sections.secret_store.kind must be SecretStore or ClusterSecretStore"
            )
        if str(payload.get("status_condition", "")).casefold() not in {
            "ready",
            "true",
        }:
            rejected.append("sections.secret_store.status_condition must be Ready")

    if section == "rotation":
        if payload.get("rotation_policy_reviewed") is not True:
            rejected.append(
                "sections.rotation.rotation_policy_reviewed must be true"
            )
        if payload.get("rotation_test_passed") is not True:
            rejected.append("sections.rotation.rotation_test_passed must be true")

    if section == "render_scan":
        if payload.get("scanned_rendered_manifests") is not True:
            rejected.append(
                "sections.render_scan.scanned_rendered_manifests must be true"
            )
        if payload.get("plaintext_secret_values_found") is not False:
            rejected.append(
                "sections.render_scan.plaintext_secret_values_found must be false"
            )
        if payload.get("findings") not in ([], ()):
            rejected.append("sections.render_scan.findings must be empty")
        if str(payload.get("scanner_status", "")).casefold() not in {
            "passed",
            "clean",
        }:
            rejected.append(
                "sections.render_scan.scanner_status must be passed or clean"
            )

    if section == "controller_runtime":
        for field in (
            "external_secrets_controller_ready",
            "externalsecret_synced",
            "target_secret_created",
        ):
            if payload.get(field) is not True:
                rejected.append(f"sections.controller_runtime.{field} must be true")


def _accepted_sections(sections: Mapping[str, Any]) -> list[str]:
    accepted = []
    for section in TYPED_PRODUCTION_EVIDENCE_REQUIREMENTS:
        payload = sections.get(section)
        if (
            isinstance(payload, Mapping)
            and payload.get("accepted") is True
            and not _is_blank(payload.get("evidence_ref"))
        ):
            accepted.append(section)
    return accepted


def _false_paths(
    prefix: str,
    results: Mapping[str, bool],
    *,
    required_keys: tuple[str, ...],
) -> list[str]:
    return [
        f"{prefix}.{key} did not pass source inspection"
        for key in required_keys
        if results.get(key) is not True
    ]


def _has_literal_auth_env_value(text: str) -> bool:
    return bool(
        re.search(
            r"name:\s+EDC_(JWT_SECRET|LDAP_BIND_DN|LDAP_BIND_PASSWORD)"
            r"\s*\n\s*value:",
            text,
        )
    )


def _yaml_scalar_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    stack: list[tuple[int, str]] = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_-]+):(?:\s*(.*))?$", line)
        if match is None:
            continue
        indent = len(match.group(1))
        key = match.group(2)
        raw_value = (match.group(3) or "").strip()

        while stack and stack[-1][0] >= indent:
            stack.pop()

        path = ".".join([item[1] for item in stack] + [key])
        if raw_value == "" or raw_value in {"|", ">"}:
            stack.append((indent, key))
            continue

        values[path] = _clean_yaml_scalar(raw_value)

    return values


def _clean_yaml_scalar(value: str) -> str:
    value = value.partition(" #")[0].strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1]
    return value


def _truthy(value: str | None) -> bool:
    return str(value).casefold() == "true"


def _token_results(text: str, tokens: Mapping[str, str]) -> dict[str, bool]:
    return {name: token in text for name, token in tokens.items()}


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
