from __future__ import annotations

from edc_translation.external_provider_policy import (
    LIVE_SMOKE_ENV,
    OPENROUTER_API_KEY_ENV,
    OPENROUTER_MODEL_IDS_ENV,
    describe_external_provider_bhs_100_blockers,
    external_provider_smoke_policy,
    external_provider_smoke_policy_matrix,
)


def _approved_policy() -> dict[str, object]:
    return {
        "residency_approved": True,
        "baa_or_equivalent_approved": True,
        "zero_retention_approved": True,
        "tenant_policy_allows_external_provider": True,
        "allowed_providers": ["openrouter_llm", "google_gemini"],
        "no_phi_test_corpus": True,
        "test_corpus_id": "phase26-no-phi-smoke-v1",
        "cost_controls_approved": True,
        "network_egress_approved": True,
        "allowed_network_destinations": [
            "openrouter.ai",
            "generativelanguage.googleapis.com",
        ],
        "max_smoke_tokens": 64,
        "max_smoke_requests": 1,
    }


def test_phase26_external_provider_policy_blocks_without_credentials_or_approvals():
    result = external_provider_smoke_policy("openrouter_llm", env={}, policy={})

    assert result["status"] == "blocked"
    assert result["ready_to_attempt_smoke"] is False
    assert result["bhs_100_claimable"] is False
    assert "credentials" in result["blocking_gate_ids"]
    assert "explicit_opt_in" in result["blocking_gate_ids"]
    assert "legal_residency_zero_retention" in result["blocking_gate_ids"]
    assert "tenant_policy" in result["blocking_gate_ids"]
    assert "no_phi_test_corpus" in result["blocking_gate_ids"]
    assert "cost_network_controls" in result["blocking_gate_ids"]
    assert "not production/live proof" in result["production_claim"]


def test_phase26_external_provider_policy_ready_when_all_smoke_gates_are_present():
    env = {
        LIVE_SMOKE_ENV: "1",
        OPENROUTER_API_KEY_ENV: "test-key-not-real",
        OPENROUTER_MODEL_IDS_ENV: "provider/free-model:free",
    }

    result = external_provider_smoke_policy(
        "openrouter_llm",
        env=env,
        policy=_approved_policy(),
    )

    assert result["status"] == "ready"
    assert result["ready_to_attempt_smoke"] is True
    assert result["blocking_gate_ids"] == []
    assert all(gate["passed"] for gate in result["gates"])
    assert result["bhs_100_claimable"] is False
    assert result["bhs_100_blockers"]


def test_phase26_external_provider_policy_requires_provider_specific_tenant_allow():
    env = {
        LIVE_SMOKE_ENV: "1",
        OPENROUTER_API_KEY_ENV: "test-key-not-real",
    }
    policy = _approved_policy()
    policy["allowed_providers"] = ["google_gemini"]

    result = external_provider_smoke_policy(
        "openrouter_llm",
        env=env,
        policy=policy,
    )

    assert result["status"] == "blocked"
    assert "tenant_policy" in result["blocking_gate_ids"]


def test_phase26_external_provider_policy_rejects_unsafe_cost_network_controls():
    env = {
        LIVE_SMOKE_ENV: "1",
        OPENROUTER_API_KEY_ENV: "test-key-not-real",
    }
    policy = _approved_policy()
    policy["max_smoke_tokens"] = 128
    policy["allowed_network_destinations"] = []

    result = external_provider_smoke_policy(
        "openrouter_llm",
        env=env,
        policy=policy,
    )
    cost_gate = next(
        gate for gate in result["gates"] if gate["id"] == "cost_network_controls"
    )

    assert result["status"] == "blocked"
    assert "cost_network_controls" in result["blocking_gate_ids"]
    assert cost_gate["evidence"]["token_cap_ok"] is False
    assert cost_gate["evidence"]["destination_allowed"] is False


def test_phase26_external_provider_policy_matrix_stays_nonclaimable():
    env = {
        LIVE_SMOKE_ENV: "1",
        OPENROUTER_API_KEY_ENV: "test-key-not-real",
    }

    matrix = external_provider_smoke_policy_matrix(
        ["openrouter_llm", "google_gemini"],
        env=env,
        policy=_approved_policy(),
    )

    assert matrix["status"] == "blocked"
    assert matrix["bhs_100_claimable"] is False
    assert len(matrix["providers"]) == 2
    assert matrix["providers"][0]["status"] == "ready"
    assert matrix["providers"][1]["status"] == "blocked"


def test_phase26_external_provider_bhs_100_blockers_are_explicit():
    blockers = describe_external_provider_bhs_100_blockers()

    assert any("zero-retention" in blocker for blocker in blockers)
    assert any("manual review" in blocker for blocker in blockers)
    assert any("typed production evidence" in blocker for blocker in blockers)
