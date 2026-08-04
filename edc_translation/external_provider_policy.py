"""Local policy checks for optional external-provider smoke evidence.

The helpers in this module do not call providers, read secret values, or claim
production/live BHS credit. They only describe whether a configured provider is
allowed to run a tiny opt-in smoke check under the current local policy inputs.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

LIVE_SMOKE_ENV = "EDC_TRANSLATION_LIVE_SMOKE"
LOCAL_BASE_URL_ENV = "EDC_TRANSLATION_LOCAL_LLM_BASE_URL"
LOCAL_MODEL_IDS_ENV = "EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS"
LOCAL_API_KEY_ENV = "EDC_TRANSLATION_LOCAL_LLM_API_KEY"
OPENROUTER_API_KEY_ENV = "OPENROUTER_API_KEY"
OPENROUTER_MODEL_IDS_ENV = "EDC_TRANSLATION_OPENROUTER_MODEL_IDS"
GOOGLE_API_KEY_ENVS = ("GOOGLE_API_KEY", "GEMINI_API_KEY")
GOOGLE_MODEL_ID_ENV = "EDC_TRANSLATION_GOOGLE_MODEL_ID"

DEFAULT_MAX_SMOKE_TOKENS = 64
DEFAULT_MAX_SMOKE_REQUESTS = 1

PROVIDER_CREDENTIAL_ENVS = {
    "local_openai_compat": (LOCAL_BASE_URL_ENV, LOCAL_MODEL_IDS_ENV),
    "openrouter_llm": (OPENROUTER_API_KEY_ENV,),
    "google_gemini": GOOGLE_API_KEY_ENVS,
}

PROVIDER_MODEL_ENVS = {
    "local_openai_compat": (LOCAL_MODEL_IDS_ENV,),
    "openrouter_llm": (OPENROUTER_MODEL_IDS_ENV,),
    "google_gemini": (GOOGLE_MODEL_ID_ENV,),
}

PROVIDER_NETWORK_DESTINATIONS = {
    "local_openai_compat": "local_openai_compatible_runtime",
    "openrouter_llm": "openrouter.ai",
    "google_gemini": "generativelanguage.googleapis.com",
}

PRODUCTION_BHS_100_BLOCKERS = (
    "external provider credentials must be stored in an approved secret manager",
    "residency evidence must be approved for the selected provider and region",
    "BAA or legal equivalent must be approved before PHI-adjacent production use",
    "zero-retention or no-training evidence must be approved by legal/security",
    "tenant policy must explicitly allow the selected provider and cloud engine",
    "test corpus must be reviewed as no-PHI before any smoke request is sent",
    "cost limits and network egress controls must be approved and enforced",
    "a reviewed live-smoke artifact is required before product E2E credit",
    "typed production evidence and manual review are required before BHS 100",
)


@dataclass(frozen=True)
class PolicyGate:
    id: str
    passed: bool
    reason: str
    evidence: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def external_provider_smoke_policy(
    provider_id: str,
    *,
    env: Mapping[str, str] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return local policy readiness for one optional provider smoke check.

    Expected ``policy`` keys are intentionally simple booleans and lists so
    tests and operators can pass dictionaries without loading any credentials:
    ``residency_approved``, ``baa_or_equivalent_approved``,
    ``zero_retention_approved``, ``tenant_policy_allows_external_provider``,
    ``allowed_providers``, ``no_phi_test_corpus``, ``test_corpus_id``,
    ``cost_controls_approved``, ``network_egress_approved``,
    ``allowed_network_destinations``, ``max_smoke_tokens``, and
    ``max_smoke_requests``.
    """

    effective_env = os.environ if env is None else env
    effective_policy = policy or {}
    gates = [
        _credential_gate(provider_id, effective_env),
        _explicit_opt_in_gate(effective_env),
        _legal_residency_gate(effective_policy),
        _tenant_policy_gate(provider_id, effective_policy),
        _no_phi_corpus_gate(effective_policy),
        _cost_network_gate(provider_id, effective_policy),
    ]
    blocking_gate_ids = [gate.id for gate in gates if not gate.passed]
    return {
        "provider_id": provider_id,
        "status": "ready" if not blocking_gate_ids else "blocked",
        "ready_to_attempt_smoke": not blocking_gate_ids,
        "gates": [gate.to_dict() for gate in gates],
        "blocking_gate_ids": blocking_gate_ids,
        "bhs_100_claimable": False,
        "bhs_100_blockers": list(PRODUCTION_BHS_100_BLOCKERS),
        "production_claim": (
            "not_claimed: this is local policy evidence only, not production/live proof"
        ),
    }


def external_provider_smoke_policy_matrix(
    provider_ids: list[str],
    *,
    env: Mapping[str, str] | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate multiple providers with the same local env and policy inputs."""

    results = [
        external_provider_smoke_policy(provider_id, env=env, policy=policy)
        for provider_id in provider_ids
    ]
    return {
        "status": "ready" if all(item["ready_to_attempt_smoke"] for item in results) else "blocked",
        "providers": results,
        "bhs_100_claimable": False,
        "production_claim": (
            "not_claimed: provider policy checks do not replace typed production evidence"
        ),
    }


def describe_external_provider_bhs_100_blockers() -> list[str]:
    """Return blockers that remain even when a local smoke policy is ready."""

    return list(PRODUCTION_BHS_100_BLOCKERS)


def _credential_gate(provider_id: str, env: Mapping[str, str]) -> PolicyGate:
    if provider_id not in PROVIDER_CREDENTIAL_ENVS:
        return PolicyGate(
            id="credentials",
            passed=False,
            reason=f"unknown provider: {provider_id}",
            evidence={"provider_known": False},
        )

    credential_envs = PROVIDER_CREDENTIAL_ENVS[provider_id]
    if provider_id == "google_gemini":
        credential_present = any(_is_set(env, name) for name in credential_envs)
        missing = [] if credential_present else [" or ".join(credential_envs)]
    else:
        missing = [name for name in credential_envs if not _is_set(env, name)]
        credential_present = not missing

    model_envs = PROVIDER_MODEL_ENVS.get(provider_id, ())
    model_configured = any(_is_set(env, name) for name in model_envs)
    passed = credential_present and (model_configured or provider_id != "local_openai_compat")
    reason = "provider configuration is present" if passed else (
        "missing provider configuration: " + ", ".join(missing or model_envs)
    )
    return PolicyGate(
        id="credentials",
        passed=passed,
        reason=reason,
        evidence={
            "credential_env_names": list(credential_envs),
            "credential_present": credential_present,
            "model_env_names": list(model_envs),
            "model_configured": model_configured,
            "secret_values_inspected": False,
        },
    )


def _explicit_opt_in_gate(env: Mapping[str, str]) -> PolicyGate:
    passed = env.get(LIVE_SMOKE_ENV) == "1"
    return PolicyGate(
        id="explicit_opt_in",
        passed=passed,
        reason=(
            f"{LIVE_SMOKE_ENV}=1 is set"
            if passed
            else f"{LIVE_SMOKE_ENV}=1 is required before any live smoke"
        ),
        evidence={"env": LIVE_SMOKE_ENV, "enabled": passed},
    )


def _legal_residency_gate(policy: dict[str, Any]) -> PolicyGate:
    required = {
        "residency_approved": _truthy(policy.get("residency_approved")),
        "baa_or_equivalent_approved": _truthy(
            policy.get("baa_or_equivalent_approved")
        ),
        "zero_retention_approved": _truthy(policy.get("zero_retention_approved")),
    }
    missing = [name for name, passed in required.items() if not passed]
    return PolicyGate(
        id="legal_residency_zero_retention",
        passed=not missing,
        reason=(
            "residency, BAA/legal equivalent, and zero-retention approvals are present"
            if not missing
            else "missing approvals: " + ", ".join(missing)
        ),
        evidence=required,
    )


def _tenant_policy_gate(provider_id: str, policy: dict[str, Any]) -> PolicyGate:
    tenant_allows_external = _truthy(
        policy.get("tenant_policy_allows_external_provider")
    )
    allowed_providers = _string_set(policy.get("allowed_providers"))
    provider_allowed = not allowed_providers or provider_id in allowed_providers
    passed = tenant_allows_external and provider_allowed
    return PolicyGate(
        id="tenant_policy",
        passed=passed,
        reason=(
            "tenant policy allows this external provider"
            if passed
            else "tenant policy does not explicitly allow this external provider"
        ),
        evidence={
            "tenant_policy_allows_external_provider": tenant_allows_external,
            "allowed_providers": sorted(allowed_providers),
            "provider_allowed": provider_allowed,
        },
    )


def _no_phi_corpus_gate(policy: dict[str, Any]) -> PolicyGate:
    no_phi = _truthy(policy.get("no_phi_test_corpus"))
    corpus_id = str(policy.get("test_corpus_id", "")).strip()
    passed = no_phi and bool(corpus_id)
    return PolicyGate(
        id="no_phi_test_corpus",
        passed=passed,
        reason=(
            "reviewed no-PHI test corpus is configured"
            if passed
            else "reviewed no-PHI test corpus and corpus id are required"
        ),
        evidence={"no_phi_test_corpus": no_phi, "test_corpus_id_present": bool(corpus_id)},
    )


def _cost_network_gate(provider_id: str, policy: dict[str, Any]) -> PolicyGate:
    max_tokens = _int_or_default(
        policy.get("max_smoke_tokens"),
        DEFAULT_MAX_SMOKE_TOKENS + 1,
    )
    max_requests = _int_or_default(
        policy.get("max_smoke_requests"),
        DEFAULT_MAX_SMOKE_REQUESTS + 1,
    )
    destination = PROVIDER_NETWORK_DESTINATIONS.get(provider_id, provider_id)
    allowed_destinations = _string_set(policy.get("allowed_network_destinations"))
    destination_allowed = destination in allowed_destinations
    checks = {
        "cost_controls_approved": _truthy(policy.get("cost_controls_approved")),
        "network_egress_approved": _truthy(policy.get("network_egress_approved")),
        "token_cap_ok": 0 < max_tokens <= DEFAULT_MAX_SMOKE_TOKENS,
        "request_cap_ok": 0 < max_requests <= DEFAULT_MAX_SMOKE_REQUESTS,
        "destination_allowed": destination_allowed,
    }
    missing = [name for name, passed in checks.items() if not passed]
    return PolicyGate(
        id="cost_network_controls",
        passed=not missing,
        reason=(
            "cost cap, request cap, and network allowlist controls are present"
            if not missing
            else "missing or unsafe cost/network controls: " + ", ".join(missing)
        ),
        evidence={
            **checks,
            "max_smoke_tokens": max_tokens,
            "max_smoke_requests": max_requests,
            "network_destination": destination,
            "allowed_network_destinations": sorted(allowed_destinations),
        },
    )


def _is_set(env: Mapping[str, str], name: str) -> bool:
    return bool(str(env.get(name, "")).strip())


def _truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on", "approved"}
    return bool(value)


def _string_set(value: Any) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {item.strip() for item in value.split(",") if item.strip()}
    if isinstance(value, (list, tuple, set)):
        return {str(item).strip() for item in value if str(item).strip()}
    return set()


def _int_or_default(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
