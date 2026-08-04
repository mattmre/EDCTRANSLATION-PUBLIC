from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from edc_translation.auth import MCP_TOOL_SCOPES, Principal, hash_api_token
from edc_translation.mcp import call_tool, list_tools
from edc_translation.mcp_http import app


EXPECTED_MCP_TOOLS = {
    "translation_list_engines",
    "translation_submit_bundle",
    "translation_get_job_status",
    "translation_get_bundle",
    "translation_submit_text",
    "translation_score_pair",
    "translation_validate_model_bundle",
    "translation_get_evidence_bundle",
    "translation_validate_custody",
    "translation_live_smoke",
    "translation_rank_local_models",
    "translation_discover_env",
    "translation_bhs_evidence_status",
}

PRODUCTION_EVIDENCE_ENV = (
    "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
    "TRANSLATION_CT2_MODEL_DIR",
    "KUBECONFIG",
    "TRANSLATION_TSA_URL",
    "PLUGIN_SANDBOX_RUNTIME_PROOF",
)


def _principal(*scopes: str, tenant_id: str = "tenant-a") -> Principal:
    return Principal(
        subject="phase08-local-evidence",
        tenant_id=tenant_id,
        scopes=frozenset(scopes),
        auth_type="api_token",
    )


def test_phase08_mcp_inventory_is_scope_mapped_and_copy_safe() -> None:
    inventory = list_tools()
    tools = inventory["tools"]
    names = [tool["name"] for tool in tools]

    assert set(names) == EXPECTED_MCP_TOOLS
    assert set(names) == set(MCP_TOOL_SCOPES)
    assert len(names) == len(set(names))

    for tool in tools:
        assert tool["required_scope"] == MCP_TOOL_SCOPES[tool["name"]]
        assert tool["description"]
        assert tool["input_schema"]["type"] == "object"

    tools[0]["name"] = "mutated"
    tools[0]["input_schema"]["properties"]["SECRET_VALUE"] = {"type": "string"}

    fresh_inventory = list_tools()
    fresh_names = {tool["name"] for tool in fresh_inventory["tools"]}
    fresh_properties = fresh_inventory["tools"][0]["input_schema"]["properties"]
    assert "mutated" not in fresh_names
    assert "SECRET_VALUE" not in fresh_properties


def test_phase08_mcp_required_workflows_emit_local_evidence(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_LLM_BASE_URL", "http://127.0.0.1:1234")
    monkeypatch.setenv("EDC_TRANSLATION_LOCAL_LLM_MODEL_IDS", "phase08-local-model")
    monkeypatch.delenv("EDC_TRANSLATION_LIVE_SMOKE", raising=False)
    for env_name in PRODUCTION_EVIDENCE_ENV:
        monkeypatch.delenv(env_name, raising=False)

    principal = _principal(*MCP_TOOL_SCOPES.values())
    engines = call_tool(
        "translation_list_engines",
        {
            "include_routing_diagnostics": True,
            "source_language": "en",
            "target_language": "fr",
        },
        principal=principal,
    )
    assert engines["routing_diagnostics"]["provider_id"] == "auto"
    assert any(engine["id"] == "deterministic_ci" for engine in engines["engines"])

    submitted = call_tool(
        "translation_submit_text",
        {
            "text": "Phase eight evidence.",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-a",
        },
        principal=principal,
    )
    job_id = submitted["job"]["job_id"]
    assert submitted["job"]["status"] == "succeeded"
    assert submitted["job"]["metadata"]["tenant_id"] == "tenant-a"

    status = call_tool(
        "translation_get_job_status", {"job_id": job_id}, principal=principal
    )
    bundle = call_tool(
        "translation_get_bundle", {"job_id": job_id}, principal=principal
    )
    evidence = call_tool(
        "translation_get_evidence_bundle",
        {"job_id": job_id},
        principal=principal,
    )
    custody = call_tool(
        "translation_validate_custody",
        {"translation_bundle": bundle["translation_bundle"]},
        principal=principal,
    )
    score = call_tool(
        "translation_score_pair",
        {"source_text": "hello", "translated_text": "bonjour"},
        principal=principal,
    )

    assert status["job"]["translation_bundle_available"] is True
    assert bundle["translation_bundle"]["schema_version"] == "translation-bundle-v1"
    assert evidence["evidence_bundle"]["job_id"] == job_id
    assert custody["custody"]["valid"] is True
    assert 0 <= score["quality"]["score"] <= 1

    model_dir = tmp_path / "empty-model"
    model_dir.mkdir()
    model_status = call_tool(
        "translation_validate_model_bundle",
        {"model_dir": str(model_dir), "enforce_supply_chain": True},
        principal=principal,
    )
    smoke = call_tool(
        "translation_live_smoke",
        {"provider_id": "local_openai_compat"},
        principal=principal,
    )
    bhs = call_tool("translation_bhs_evidence_status", {}, principal=principal)

    assert model_status["is_error"] is True
    assert model_status["model_status"]["valid"] is False
    assert smoke["smoke"]["configured"] is True
    assert smoke["smoke"]["attempted"] is False
    assert bhs["bhs"]["production_live"]["status"] == "blocked"


def test_phase08_mcp_auth_and_env_discovery_are_secret_safe(
    tmp_path: Path,
    monkeypatch,
) -> None:
    secret = "phase08-do-not-leak"
    env_root = tmp_path / "env-root"
    env_root.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(env_root))
    (env_root / ".env").write_text(
        f"OPENROUTER_API_KEY={secret}\nEDC_TRANSLATION_LIVE_SMOKE=1\n",
        encoding="utf-8",
    )

    audit_principal = _principal("audit:read")
    discovered = call_tool(
        "translation_discover_env",
        {"root": str(env_root)},
        principal=audit_principal,
    )
    rendered_discovery = json.dumps(discovered)
    assert set(discovered["env_files"][0]["variables"]) == {
        "EDC_TRANSLATION_LIVE_SMOKE",
        "OPENROUTER_API_KEY",
    }
    assert secret not in rendered_discovery

    read_only = _principal("translation:read")
    denied_by_scope = call_tool(
        "translation_submit_text",
        {
            "text": secret,
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
        principal=read_only,
    )
    assert denied_by_scope["is_error"] is True
    assert denied_by_scope["error"]["code"] == "mcp_authorization_failed"
    assert "translation:submit" in denied_by_scope["error"]["message"]
    assert secret not in json.dumps(denied_by_scope)

    submitter = _principal("translation:submit")
    denied_by_tenant = call_tool(
        "translation_submit_text",
        {
            "text": secret,
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "tenant-b",
        },
        principal=submitter,
    )
    assert denied_by_tenant["is_error"] is True
    assert denied_by_tenant["error"]["code"] == "mcp_authorization_failed"
    assert secret not in json.dumps(denied_by_tenant)


def test_phase08_mcp_http_wrapper_inventory_and_secret_safe_call(
    monkeypatch,
    tmp_path: Path,
) -> None:
    token = "phase08-http-token"
    secret = "phase08-http-secret"
    env_root = tmp_path / "http-env-root"
    env_root.mkdir()
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(env_root))
    (env_root / ".env.local").write_text(
        f"GEMINI_API_KEY={secret}\nEDC_TRANSLATION_GOOGLE_MODEL_ID=gemini\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", "json")
    monkeypatch.setenv("EDC_JWT_SECRET", "phase08-jwt-secret")
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "tenant-a")
    monkeypatch.setenv(
        "EDC_STATIC_API_TOKEN_SCOPES",
        ",".join(sorted(set(MCP_TOOL_SCOPES.values()))),
    )

    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}
    readiness_response = client.get("/readyz")
    assert readiness_response.status_code == 200
    readiness_payload = readiness_response.json()
    assert readiness_payload["status"] == "ready"
    assert readiness_payload["checks"]["auth"] == "ready"
    assert "dependencies" not in readiness_payload
    assert "production_readiness_contract" not in readiness_payload

    listed = client.get("/mcp/tools", headers=headers)
    assert listed.status_code == 200
    assert {
        tool["name"]: tool["required_scope"] for tool in listed.json()["tools"]
    } == MCP_TOOL_SCOPES

    response = client.post(
        "/mcp/call",
        headers=headers,
        json={
            "name": "translation_discover_env",
            "arguments": {"root": str(env_root)},
        },
    )
    rendered_response = json.dumps(response.json())

    assert response.status_code == 200
    assert set(response.json()["env_files"][0]["variables"]) == {
        "EDC_TRANSLATION_GOOGLE_MODEL_ID",
        "GEMINI_API_KEY",
    }
    assert secret not in rendered_response
    assert token not in rendered_response
