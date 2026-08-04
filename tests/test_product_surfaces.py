from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.cli import main as cli_main
from edc_translation.client import TranslationClient
from edc_translation.contracts import validate_payload
from edc_translation.jobs import FileTranslationJobRepository
from edc_translation.mcp import call_tool, list_tools
from edc_translation.service import (
    get_translation_job_bundle,
    raw_text_to_document_bundle,
    score_pair,
    set_glossary_approval,
    submit_text_job,
    upsert_glossary,
    validate_custody_payload,
    validate_model_bundle,
)


def test_raw_text_to_document_bundle_preserves_contract():
    bundle = raw_text_to_document_bundle(
        "Hello world.",
        source_language="en",
        source_name="note.txt",
    )

    validate_payload(bundle, "document-bundle-v1")
    assert bundle["document_id"].startswith("raw-text-")
    assert bundle["spans"][0]["text"] == "Hello world."
    assert bundle["ocr_engine_metadata"]["engine_id"] == "raw_text_normalizer"


def test_submit_text_job_emits_translation_bundle():
    job = submit_text_job(
        "Hello world.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
    )

    assert job["status"] == "succeeded"
    assert job["translation_bundle_available"] is True
    assert job["metadata"]["input_contract"] == "document-bundle-v1"


def test_submit_text_job_auto_detects_source_language():
    job = submit_text_job(
        "Bonjour le monde.",
        source_language="auto",
        target_language="en",
        provider_id="deterministic_ci",
    )
    bundle = get_translation_job_bundle(job["job_id"])

    assert job["status"] == "succeeded"
    assert bundle["translated_spans"][0]["source_language"] == "fr"


def test_file_job_repository_persists_completed_bundle(tmp_path: Path):
    repository = FileTranslationJobRepository(tmp_path / "jobs")
    job = submit_text_job(
        "Hello world.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
    )
    reloaded = FileTranslationJobRepository(tmp_path / "jobs")

    status = reloaded.get(job["job_id"]).status_payload()
    bundle = get_translation_job_bundle(job["job_id"], repository=reloaded)

    assert status["status"] == "succeeded"
    assert bundle["schema_version"] == "translation-bundle-v1"


def test_glossary_hits_are_written_to_translation_bundle():
    upsert_glossary(
        {
            "glossary_id": "legal-fr",
            "name": "Legal FR",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"contract": "contrat"},
            "approved": True,
        }
    )
    set_glossary_approval(
        "legal-fr",
        approved=True,
        actor="test-policy-admin",
    )

    job = submit_text_job(
        "The contract is signed.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
        glossary_ids=["legal-fr"],
    )

    # Use the module-level import so submit/get share one JobRepository even if
    # other tests reload edc_translation.service and rebuild DEFAULT_* factories.
    bundle = get_translation_job_bundle(job["job_id"])
    assert bundle["glossary_hits"] == ["legal-fr:contract"]
    assert bundle["translated_spans"][0]["glossary_hits"] == ["legal-fr:contract"]


def test_score_pair_and_custody_validation():
    quality = score_pair(
        "Hello world.",
        "Hello world. [en->fr]",
        source_language="en",
        target_language="fr",
    )

    assert 0 <= quality["score"] <= 1
    assert quality["provider_id"] == "deterministic_local_qe"

    job = submit_text_job(
        "Hello world.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    bundle = get_translation_job_bundle(job["job_id"])
    custody = validate_custody_payload(bundle)
    assert custody["valid"] is True
    assert custody["missing"] == []


def test_validate_model_bundle_reports_missing_artifacts(tmp_path: Path):
    result = validate_model_bundle(tmp_path, enforce_supply_chain=True)

    assert result["valid"] is False
    assert result["approved"] is False
    assert any("source.spm" in error for error in result["errors"])
    assert any("provenance" in error for error in result["errors"])


def test_api_product_surfaces(tmp_path: Path):
    client = TestClient(app)

    policy = client.get("/api/v1/translation/tenant-policy/standalone")
    assert policy.status_code == 200
    assert policy.json()["tenant_policy"]["retention_policy"] == "process_local_only"

    glossary = client.post(
        "/api/v1/translation/glossaries",
        json={
            "glossary_id": "api-glossary",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"hello": "bonjour"},
            "approved": True,
        },
    )
    assert glossary.status_code == 200
    assert glossary.json()["glossary"]["approved"] is False
    approval = client.post(
        "/api/v1/translation/glossaries/api-glossary/approve"
    )
    assert approval.status_code == 200
    assert approval.json()["glossary"]["approved"] is True

    text_job = client.post(
        "/api/v1/translation/jobs/text",
        json={
            "text": "hello",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "glossary_ids": ["api-glossary"],
        },
    )
    assert text_job.status_code == 202
    job_id = text_job.json()["job"]["job_id"]

    bundle = client.get(f"/api/v1/translation/jobs/{job_id}/bundle")
    assert bundle.status_code == 200
    assert bundle.json()["translation_bundle"]["glossary_hits"] == [
        "api-glossary:hello"
    ]

    score = client.post(
        "/api/v1/translation/score-pair",
        json={"source_text": "hello", "translated_text": "bonjour"},
    )
    assert score.status_code == 200
    assert 0 <= score.json()["quality"]["score"] <= 1

    evidence = client.get(f"/api/v1/translation/jobs/{job_id}/evidence")
    assert evidence.status_code == 200
    assert evidence.json()["evidence_bundle"]["job_id"] == job_id

    # Self-certification is rejected when submitter == principal (AEP BE001/BE003).
    # Product surface smoke uses needs_review; independent cert is covered in service tests.
    review = client.post(
        f"/api/v1/translation/jobs/{job_id}/reviews",
        json={"decision": "needs_review", "reviewer": "qa"},
    )
    assert review.status_code == 200
    self_cert = client.post(
        f"/api/v1/translation/jobs/{job_id}/reviews",
        json={"decision": "certified", "reviewer": "qa"},
    )
    assert self_cert.status_code == 409

    validate_model = client.post(
        "/api/v1/translation/models/validate",
        json={"model_dir": str(tmp_path), "enforce_supply_chain": True},
    )
    assert validate_model.status_code == 200
    assert validate_model.json()["model_status"]["valid"] is False


def test_cli_product_surfaces(tmp_path: Path, capsys):
    source = tmp_path / "source.txt"
    target = tmp_path / "target.txt"
    source.write_text("hello", encoding="utf-8")
    target.write_text("bonjour", encoding="utf-8")

    assert cli_main(["score-pair", "--source", str(source), "--target", str(target)]) == 0
    score_payload = json.loads(capsys.readouterr().out)
    assert "score" in score_payload["quality"]

    assert (
        cli_main(
            [
                "submit-text",
                "hello",
                "--target",
                "fr",
                "--engine",
                "deterministic_ci",
            ]
        )
        == 0
    )
    job_id = json.loads(capsys.readouterr().out)["job"]["job_id"]

    assert cli_main(["evidence-bundle", job_id]) == 0
    assert json.loads(capsys.readouterr().out)["evidence_bundle"]["job_id"] == job_id

    assert cli_main(["review-job", job_id, "--decision", "certified", "--reviewer", "qa"]) == 0
    assert json.loads(capsys.readouterr().out)["review"]["decision"] == "certified"

    assert cli_main(["verify-model-bundle", str(tmp_path)]) == 1
    assert json.loads(capsys.readouterr().out)["model_status"]["valid"] is False


def test_mcp_product_tools_cover_backlog():
    names = {tool["name"] for tool in list_tools()["tools"]}
    assert {
        "translation_submit_text",
        "translation_score_pair",
        "translation_validate_model_bundle",
        "translation_get_evidence_bundle",
        "translation_validate_custody",
    }.issubset(names)

    text_result = call_tool(
        "translation_submit_text",
        {
            "text": "hello",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
        },
    )
    assert text_result["job"]["status"] == "succeeded"

    evidence = call_tool(
        "translation_get_evidence_bundle",
        {"job_id": text_result["job"]["job_id"]},
    )
    assert evidence["evidence_bundle"]["job_id"] == text_result["job"]["job_id"]

    custody = call_tool(
        "translation_validate_custody",
        {"translation_bundle": text_result["translation_bundle"]},
    )
    assert custody["custody"]["valid"] is True

    score = call_tool(
        "translation_score_pair",
        {"source_text": "hello", "translated_text": "bonjour"},
    )
    assert "score" in score["quality"]


def test_python_client_supports_required_workflows(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_LLM_BASE_URL", raising=False)
    for name in (
        "TRANSLATION_CLOUD_RESIDENCY_EVIDENCE",
        "TRANSLATION_CT2_MODEL_DIR",
        "KUBECONFIG",
        "TRANSLATION_TSA_URL",
        "PLUGIN_SANDBOX_RUNTIME_PROOF",
    ):
        monkeypatch.delenv(name, raising=False)
    client = TranslationClient()
    job = client.submit_text(
        "Hello world.",
        source_language="en",
        target_language="fr",
        provider_id="deterministic_ci",
    )
    bundle = client.get_bundle(job["job_id"])

    assert client.get_job_status(job["job_id"])["status"] == "succeeded"
    assert bundle["schema_version"] == "translation-bundle-v1"
    assert client.validate_custody(bundle)["valid"] is True
    assert "score" in client.score_pair("hello", "bonjour")
    assert client.get_evidence_bundle(job["job_id"])["job_id"] == job["job_id"]
    assert client.validate_model_bundle(tmp_path)["valid"] is False
    assert any(engine["id"] == "deterministic_ci" for engine in client.list_engines())
    languages = client.list_languages()
    assert languages["language_count"] >= 300
    assert languages["provider_capabilities"]["nllb_200"]["language_count"] == 200
    assert client.rank_local_models() == []
    assert client.live_smoke("local_openai_compat")["success"] is False
    assert client.bhs_evidence_status()["production_live"]["status"] == "blocked"

    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=secret\n", encoding="utf-8")
    # MCP env-A: discovery is fail-closed unless allowlist is explicitly configured.
    monkeypatch.setenv("EDC_TRANSLATION_ENV_DISCOVERY_ROOTS", str(tmp_path))
    discovered = client.discover_env(root=tmp_path)
    assert discovered[0]["variables"] == ["OPENROUTER_API_KEY"]
    assert "secret" not in json.dumps(discovered)


def test_api_custody_validate_invalid_body_is_4xx_not_500():
    """Schema-invalid custody payloads must not become uncaught 500s."""

    client = TestClient(app, raise_server_exceptions=False)
    empty = client.post("/api/v1/translation/custody/validate", json={})
    assert empty.status_code == 400, empty.text
    assert "schema validation" in empty.json()["detail"].lower()

    overpost = client.post(
        "/api/v1/translation/custody/validate",
        json={"schema_version": "translation-bundle-v1", "evil": True},
    )
    assert overpost.status_code == 400, overpost.text


def test_api_missing_glossary_or_instruction_is_4xx_not_500():
    """Unknown glossary_ids / instruction_set_id must not KeyError→HTTP 500.

    Cycle-10 DEEP-2: resolve_governance_snapshot and live translate path raised
    bare KeyError from repository.get for missing rows, including approved
    instruction ids that have no store row.
    """

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))
    client = TestClient(app, raise_server_exceptions=False)

    missing_glossary = client.post(
        "/api/v1/translation/jobs",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "glossary_ids": ["missing-glossary-c10"],
        },
    )
    assert missing_glossary.status_code == 400, missing_glossary.text
    assert "glossary" in missing_glossary.json()["detail"].lower()
    assert "not found" in missing_glossary.json()["detail"].lower()

    bundles_missing = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "glossary_ids": ["missing-glossary-c10"],
        },
    )
    assert bundles_missing.status_code == 400, bundles_missing.text

    # Approved-but-missing instruction set row (policy can list ghost ids).
    policy = client.put(
        "/api/v1/translation/tenant-policy/standalone",
        json={
            "approved_instruction_set_ids": [
                "baseline-legal-neutral",
                "ghost-instruction-c10",
            ]
        },
    )
    assert policy.status_code == 200, policy.text
    ghost_is = client.post(
        "/api/v1/translation/jobs",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "instruction_set_id": "ghost-instruction-c10",
        },
    )
    assert ghost_is.status_code == 400, ghost_is.text
    detail = ghost_is.json()["detail"].lower()
    assert "instruction_set_id" in detail
    assert "not found" in detail


def test_mcp_contract_validation_returns_is_error_envelope():
    """MCP stdio call_tool must not raise ValueError on bad contract payloads."""

    submit = call_tool(
        "translation_submit_bundle",
        {
            "document_bundle": {"schema_version": "document-bundle-v1", "evil": 1},
            "target_language": "fr",
        },
    )
    assert submit["is_error"] is True
    assert submit["error"]["code"] == "contract_validation_failed"
    assert "schema validation" in submit["error"]["message"].lower()

    custody = call_tool(
        "translation_validate_custody",
        {"translation_bundle": {"foo": 1}},
    )
    assert custody["is_error"] is True
    assert custody["error"]["code"] == "contract_validation_failed"


def test_mcp_missing_required_args_returns_is_error_not_keyerror():
    """Missing MCP tool args must be is_error envelopes, not KeyError traceback.

    Cycle-10 DEEP: c09 caught ValueError only on submit/custody; args['x']
    KeyError still escaped call_tool and main().
    """

    missing_bundle = call_tool(
        "translation_submit_bundle",
        {"target_language": "fr"},
    )
    assert missing_bundle["is_error"] is True
    assert missing_bundle["error"]["code"] == "contract_validation_failed"
    assert "document_bundle" in missing_bundle["error"]["message"]

    missing_target = call_tool(
        "translation_submit_bundle",
        {"document_bundle": {"schema_version": "document-bundle-v1"}},
    )
    assert missing_target["is_error"] is True
    assert "target_language" in missing_target["error"]["message"]

    missing_custody = call_tool("translation_validate_custody", {})
    assert missing_custody["is_error"] is True
    assert "translation_bundle" in missing_custody["error"]["message"]

    # Cycle-11: get_status/get_bundle except KeyError used args['job_id'] in the
    # message so missing job_id re-raised from call_tool (incomplete c10 close).
    for tool in (
        "translation_get_job_status",
        "translation_get_bundle",
        "translation_get_evidence_bundle",
    ):
        missing_job = call_tool(tool, {})
        assert missing_job["is_error"] is True, tool
        assert missing_job["error"]["code"] == "contract_validation_failed", tool
        assert "job_id" in missing_job["error"]["message"], tool


def test_mcp_strict_int_rejects_bool_float_string_type_confusion():
    """Bool/float must not coerce via int() (True→1, 1.5→1); is_error only."""

    for bad in (True, False, 1.5, "64", "abc", 3.0, []):
        live = call_tool("translation_live_smoke", {"max_tokens": bad})
        assert live.get("is_error") is True, bad
        assert live["error"]["code"] == "contract_validation_failed"
        rank = call_tool(
            "translation_rank_local_models",
            {"max_tokens": bad, "max_models": 2},
        )
        assert rank.get("is_error") is True, bad
    ok = call_tool("translation_live_smoke", {"max_tokens": 64})
    assert ok.get("is_error") is not True


def test_mcp_int_range_rejects_zero_negative_and_over_cap():
    """C20 residual: schema min/max for max_tokens/max_models must be enforced."""

    for bad in (0, -1, 257, 10**9):
        live = call_tool("translation_live_smoke", {"max_tokens": bad})
        assert live.get("is_error") is True, bad
    for bad_models in (0, -1, 33, 10**6):
        rank = call_tool(
            "translation_rank_local_models",
            {"max_tokens": 16, "max_models": bad_models},
        )
        assert rank.get("is_error") is True, bad_models
    ok_rank = call_tool(
        "translation_rank_local_models",
        {"max_tokens": 16, "max_models": 4},
    )
    assert ok_rank.get("is_error") is not True


def test_mcp_int_arg_coercion_returns_is_error_not_valueerror():
    """Non-numeric max_tokens/max_models must be is_error, not uncaught ValueError."""

    live = call_tool("translation_live_smoke", {"max_tokens": "abc"})
    assert live["is_error"] is True
    assert live["error"]["code"] == "contract_validation_failed"

    rank = call_tool("translation_rank_local_models", {"max_models": "nope"})
    assert rank["is_error"] is True
    assert rank["error"]["code"] == "contract_validation_failed"


def test_mcp_int_infinity_returns_is_error_not_overflowerror(capsys):
    """int(+/-Infinity) must be is_error, not uncaught OverflowError.

    Cycle-13: c11/c12 mapped TypeError/ValueError for int() on bad max_tokens /
    max_models. Python ``json.loads`` accepts non-standard Infinity/-Infinity by
    default, so ``--arguments-json '{"max_tokens": Infinity}'`` delivered float
    inf and ``int(inf)`` raised OverflowError outside the client-error belt
    (stdio main + in-process call_tool). NaN already raised ValueError and was
    mapped; Infinity did not.
    """

    from edc_translation.mcp import main as mcp_main

    for bad in (float("inf"), float("-inf")):
        live = call_tool("translation_live_smoke", {"max_tokens": bad})
        assert live["is_error"] is True, bad
        assert live["error"]["code"] == "contract_validation_failed", bad

        rank = call_tool("translation_rank_local_models", {"max_models": bad})
        assert rank["is_error"] is True, bad
        assert rank["error"]["code"] == "contract_validation_failed", bad

    # NaN remains ValueError-mapped (pre-existing hold).
    nan_live = call_tool("translation_live_smoke", {"max_tokens": float("nan")})
    assert nan_live["is_error"] is True
    assert nan_live["error"]["code"] == "contract_validation_failed"

    # CLI main() must emit is_error JSON, not traceback (Python json.loads
    # accepts Infinity by default).
    code = mcp_main(
        [
            "--call-tool",
            "translation_live_smoke",
            "--arguments-json",
            '{"max_tokens": Infinity}',
        ]
    )
    assert code == 0  # call_tool envelope path after OverflowError map
    payload = json.loads(capsys.readouterr().out)
    assert payload["is_error"] is True
    assert payload["error"]["code"] == "contract_validation_failed"


def test_mcp_non_object_arguments_returns_is_error_not_attributeerror(capsys):
    """Non-object tool arguments must be is_error, not AttributeError traceback.

    Cycle-12: c10/c11 mapped KeyError/TypeError/ValueError after assuming args
    is a dict. JSON array/string/number/bool arguments made args.get raise
    AttributeError outside that belt (stdio main + in-process call_tool).
    HTTP tools/call already requires object arguments.
    """

    from edc_translation.mcp import main as mcp_main

    for bad in (["x"], "string", 1, True):
        result = call_tool("translation_list_engines", bad)  # type: ignore[arg-type]
        assert result["is_error"] is True, bad
        assert result["error"]["code"] == "contract_validation_failed", bad
        assert "json object" in result["error"]["message"].lower(), bad

    # Empty list previously coerced via ``arguments or {}``; reject strictly.
    empty_list = call_tool("translation_list_engines", [])  # type: ignore[arg-type]
    assert empty_list["is_error"] is True
    assert empty_list["error"]["code"] == "contract_validation_failed"

    # CLI main() must emit is_error JSON, not traceback.
    code = mcp_main(
        [
            "--call-tool",
            "translation_list_engines",
            "--arguments-json",
            '["not-an-object"]',
        ]
    )
    assert code == 0  # call_tool envelope path (not last-line belt)
    payload = json.loads(capsys.readouterr().out)
    assert payload["is_error"] is True
    assert payload["error"]["code"] == "contract_validation_failed"
    assert "json object" in payload["error"]["message"].lower()


def test_mcp_allow_nc_string_false_does_not_truthily_enable_override():
    """MCP allow_nc_licensed string 'false' must not enable NC (bool('false') is True).

    Cycle-10 DEEP: API uses Pydantic bool; durable policy uses _coerce_strict_bool;
    MCP still did bool(args.get(...)) which fail-opens request NC override under
    policy:write / auth-disabled full scopes.
    """

    from edc_translation.auth import disabled_auth_principal
    from edc_translation.mcp import _mcp_bool_arg, _resolve_mcp_allow_nc

    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        _mcp_bool_arg({"allow_nc_licensed": "false"}, "allow_nc_licensed", False)

    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        _mcp_bool_arg({"allow_nc_licensed": "true"}, "allow_nc_licensed", False)

    assert _mcp_bool_arg({}, "allow_nc_licensed", False) is False
    assert _mcp_bool_arg({"allow_nc_licensed": False}, "allow_nc_licensed", False) is False
    assert _mcp_bool_arg({"allow_nc_licensed": True}, "allow_nc_licensed", False) is True

    principal = disabled_auth_principal()
    # call_tool path: string false → client error, not NC override True
    engines = call_tool(
        "translation_list_engines",
        {
            "include_routing_diagnostics": True,
            "source_language": "en",
            "target_language": "fr",
            "allow_nc_licensed": "false",
        },
    )
    assert engines.get("is_error") is True
    assert "boolean" in engines["error"]["message"].lower()

    # Real bool True still resolves for disabled-auth principal (has policy:write).
    assert _resolve_mcp_allow_nc(principal, True) is True
    assert _resolve_mcp_allow_nc(principal, False) is False


def test_work_item_and_service_reject_string_allow_nc_false():
    """Queue/service path: string 'false' must not enable NC (c11 DEEP-2).

    API/MCP edges already coerce; TranslationWorkItem.from_message and
    translate_document_bundle used bool(...) which treats 'false' as True.
    """

    from edc_translation.jobs import TranslationWorkItem
    from edc_translation.routing import RoutingError
    from edc_translation.service import translate_document_bundle

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))

    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        TranslationWorkItem.from_message(
            {
                "job_id": "j-c11",
                "work_id": "j-c11:document",
                "document_id": document_bundle["document_id"],
                "source_language": "en",
                "target_language": "fr",
                "provider_id": "local_ct2_nllb",
                "tenant_id": "standalone",
                "document_bundle": document_bundle,
                "allow_nc_licensed": "false",
                "certified": False,
                "glossary_ids": [],
                "metadata": {},
            }
        )

    # Real False still blocks NC-licensed engines.
    with pytest.raises(RoutingError, match="NC license blocked"):
        translate_document_bundle(
            document_bundle,
            target_language="fr",
            provider_id="local_ct2_nllb",
            allow_nc_licensed=False,
        )

    # String false must fail closed at the service boundary (not enable NC).
    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        translate_document_bundle(
            document_bundle,
            target_language="fr",
            provider_id="local_ct2_nllb",
            allow_nc_licensed="false",  # type: ignore[arg-type]
        )


def test_work_item_construction_and_fanout_reject_string_allow_nc_false():
    """c12 DEEP-2: from_document_bundle / fanout must not bool()-re-encode 'false'→True.

    c11 closed from_message + service OR-gate, but WorkItem construction and
    segment fanout still used bare bool() so string disable intent became True
    in segment metadata (data-plane would then enable NC).
    """

    from edc_translation.governance import (
        GlossaryRepository,
        InstructionSetRepository,
        TenantPolicyRepository,
        default_instruction_set,
        resolve_governance_snapshot,
    )
    from edc_translation.jobs import TranslationWorkItem, _local_idempotency_fingerprint
    from edc_translation.outbox_contracts import build_document_segment_fanout

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))
    # Fanout needs ≥1 span (fixture has spans already).
    assert document_bundle.get("spans")

    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        TranslationWorkItem.from_document_bundle(
            document_bundle,
            job_id="j-c12-nc",
            target_language="fr",
            provider_id="local_ct2_nllb",
            allow_nc_licensed="false",  # type: ignore[arg-type]
        )

    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        TranslationWorkItem(
            document_bundle=document_bundle,
            target_language="fr",
            provider_id="local_ct2_nllb",
            allow_nc_licensed="false",  # type: ignore[arg-type]
            job_id="j-c12-direct",
            work_id="j-c12-direct:document",
        )

    pol = TenantPolicyRepository()
    gl = GlossaryRepository()
    ir = InstructionSetRepository()
    ir.upsert(default_instruction_set(), actor="test")
    snap = resolve_governance_snapshot(
        tenant_id="standalone",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=pol,
        glossary_repository=gl,
        instruction_repository=ir,
    )
    # Pre-c12 residual class: if construction skipped coerce, fanout bool() would
    # write True. With __post_init__ coerce, construction fails first.
    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        build_document_segment_fanout(
            TranslationWorkItem(
                document_bundle=document_bundle,
                target_language="fr",
                provider_id="local_ct2_nllb",
                allow_nc_licensed="false",  # type: ignore[arg-type]
                glossary_ids=[],
                instruction_set_id=snap.instruction_set["instruction_set_id"],
                governance_snapshot=snap.to_dict(),
                job_id="j-c12-fanout",
                work_id="j-c12-fanout:document",
            )
        )

    # Real bools still fingerprint distinctly (no stringly collision with True).
    item_false = TranslationWorkItem.from_document_bundle(
        document_bundle,
        job_id="j-fp-f",
        target_language="fr",
        allow_nc_licensed=False,
    )
    item_true = TranslationWorkItem.from_document_bundle(
        document_bundle,
        job_id="j-fp-t",
        target_language="fr",
        allow_nc_licensed=True,
    )
    assert _local_idempotency_fingerprint(item_false) != _local_idempotency_fingerprint(
        item_true
    )


def test_instruction_set_and_glossary_approval_reject_stringly_bool_list():
    """c12 DEEP-2 hygiene: InstructionSet list(str) + glossary approved string false."""

    from edc_translation.governance import GlossaryRepository
    from edc_translation.service import (
        create_glossary,
        set_glossary_approval,
        upsert_instruction_set,
    )

    with pytest.raises(ValueError, match="allowed_engine_families must be a list"):
        upsert_instruction_set(
            {
                "instruction_set_id": "c12-char",
                "version": "1",
                "allowed_engine_families": "passthrough",
                "document_classes": [],
                "target_language_constraints": ["*"],
                "template": "t",
                "deterministic_settings": {},
                "safety_constraints": [],
                "approval": {"status": "approved"},
            }
        )

    with pytest.raises(ValueError, match="deprecated must be a boolean"):
        upsert_instruction_set(
            {
                "instruction_set_id": "c12-dep",
                "version": "1",
                "allowed_engine_families": ["passthrough"],
                "document_classes": [],
                "target_language_constraints": ["*"],
                "template": "t",
                "deterministic_settings": {},
                "safety_constraints": [],
                "approval": {"status": "approved"},
                "deprecated": "false",
            }
        )

    repo = GlossaryRepository()
    create_glossary(
        {
            "glossary_id": "c12-g",
            "source_language": "en",
            "target_language": "fr",
            "entries": {"a": "b"},
        },
        repository=repo,
    )
    with pytest.raises(ValueError, match="approved must be a boolean"):
        set_glossary_approval(
            "c12-g",
            approved="false",  # type: ignore[arg-type]
            actor="test",
            repository=repo,
        )
    out = set_glossary_approval(
        "c12-g", approved=True, actor="test", repository=repo
    )
    assert out["approved"] is True


def test_glossary_model_and_snapshot_reject_string_approved_false():
    """c13 DEEP-2: Glossary.approved string 'false' must not fail-open as approved.

    c12 closed set_approval/_glossary_from_payload only. Glossary.__post_init__
    still stored approved='false'; truthy checks in resolve_governance_snapshot,
    GovernanceSnapshot, and translate then treated the glossary as approved and
    applied terminology hits.
    """

    from edc_translation.governance import (
        Glossary,
        GlossaryRepository,
        GovernanceSnapshot,
        InstructionSetRepository,
        TenantPolicy,
        TenantPolicyRepository,
        default_instruction_set,
        resolve_governance_snapshot,
    )
    from edc_translation.routing import EngineRoutingPolicy, RoutingError, enforce_nc_license_policy
    from edc_translation.service import translate_document_bundle

    with pytest.raises(ValueError, match="approved must be a boolean"):
        Glossary(
            glossary_id="c13-g",
            name="n",
            source_language="en",
            target_language="fr",
            entries={"Hello": "POISON"},
            approved="false",  # type: ignore[arg-type]
        )

    with pytest.raises(ValueError, match="approved must be a boolean"):
        Glossary.from_dict(
            {
                "glossary_id": "c13-g2",
                "name": "n",
                "source_language": "en",
                "target_language": "fr",
                "entries": {"Hello": "POISON"},
                "approved": "false",
                "tenant_id": "standalone",
            }
        )

    # Real False still rejected by snapshot validation.
    g_false = Glossary(
        glossary_id="c13-real-false",
        name="n",
        source_language="en",
        target_language="fr",
        entries={"Hello": "X"},
        approved=False,
    )
    pol = TenantPolicy()
    inst = default_instruction_set()
    with pytest.raises(ValueError, match="unapproved glossary"):
        GovernanceSnapshot.from_dict(
            {
                "schema_version": "translation-governance-snapshot-v1",
                "tenant_id": "standalone",
                "policy": pol.to_dict(),
                "instruction_set": inst.to_dict(),
                "glossaries": [g_false.to_dict()],
                "resolved_at": "2026-07-31T00:00:00Z",
            }
        )

    # EngineRoutingPolicy final NC gate rejects string false (defense-in-depth).
    with pytest.raises(ValueError, match="allow_nc_licensed must be a boolean"):
        EngineRoutingPolicy(allow_nc_licensed="false")  # type: ignore[arg-type]
    with pytest.raises(RoutingError, match="NC license blocked"):
        enforce_nc_license_policy(
            "local_ct2_nllb",
            policy=EngineRoutingPolicy(allow_nc_licensed=False),
        )

    # segment_fanout string false must not truthily enable segmented processing.
    # Whole-document worker returns a non-retryable failed result (no raise) so
    # durable poll can nack/DLQ without stalling the jobs partition (c13-a15).
    from edc_translation.jobs import TranslationWorkItem
    from edc_translation.worker import TranslationWorker

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))
    snap = resolve_governance_snapshot(
        tenant_id="standalone",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=TenantPolicyRepository(),
        glossary_repository=GlossaryRepository(),
        instruction_repository=InstructionSetRepository(),
    )
    sf_result = TranslationWorker().process(
        TranslationWorkItem.from_document_bundle(
            document_bundle,
            job_id="c13-sf",
            target_language="fr",
            provider_id="passthrough",
            instruction_set_id=snap.instruction_set["instruction_set_id"],
            glossary_ids=[],
            governance_snapshot=snap.to_dict(),
            metadata={"segment_fanout": "false"},
        )
    )
    assert sf_result.status == "failed"
    assert sf_result.error is not None
    assert sf_result.error.get("code") == "invalid_segment_fanout_metadata"
    assert "segment_fanout must be a boolean" in str(sf_result.error.get("message", ""))

    # Positive control: real approved glossary still resolves and translates.
    repo = GlossaryRepository()
    g_ok = Glossary(
        glossary_id="c13-ok",
        name="ok",
        source_language="en",
        target_language="fr",
        entries={"Hello": "Bonjour"},
        approved=True,
    )
    repo.create(g_ok, actor="test")
    pol_repo = TenantPolicyRepository()
    gov = resolve_governance_snapshot(
        tenant_id="standalone",
        source_language="en",
        target_language="fr",
        glossary_ids=["c13-ok"],
        instruction_set_id=None,
        policy_repository=pol_repo,
        glossary_repository=repo,
        instruction_repository=InstructionSetRepository(),
    )
    out = translate_document_bundle(
        document_bundle,
        target_language="fr",
        provider_id="passthrough",
        glossary_ids=["c13-ok"],
        instruction_set_id=gov.instruction_set["instruction_set_id"],
        governance_snapshot=gov.to_dict(),
    )
    assert any(
        "c13-ok" in hit
        for hit in (out.get("glossary_hits") or [])
    ) or any(
        "c13-ok" in h
        for span in (out.get("translated_spans") or [])
        for h in (span.get("glossary_hits") or [])
    )


def test_api_omitted_glossary_ids_applies_tenant_policy_defaults():
    """HTTP omit glossary_ids must honor policy.glossary_ids (c11 DEEP-2).

    default_factory=list made omit ≡ [] and skipped resolve_governance_snapshot
    policy defaults.
    """

    from edc_translation.governance import GlossaryAlreadyExistsError
    from edc_translation.service import (
        create_glossary,
        set_glossary_approval,
        update_tenant_policy,
        get_tenant_policy,
    )

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))
    client = TestClient(app, raise_server_exceptions=False)

    # Restore standalone policy after the test: process-local policy is shared
    # with later suite cases (sidecar smoke en→es fails if fr-only glossaries
    # remain as defaults).
    prior_glossary_ids = list(get_tenant_policy("standalone").get("glossary_ids") or [])
    try:
        try:
            create_glossary(
                {
                    "glossary_id": "c11-policy-gloss",
                    "source_language": "en",
                    "target_language": "fr",
                    "entries": {"Hello": "Bonjour", "world": "monde"},
                },
                tenant_id="standalone",
                actor="c11-test",
            )
        except GlossaryAlreadyExistsError:
            # Process-local glossary store may retain an earlier create in this
            # session (reload-safe shared DEFAULT_GLOSSARY_REPOSITORY).
            pass
        set_glossary_approval(
            "c11-policy-gloss",
            approved=True,
            tenant_id="standalone",
            actor="c11-test",
        )
        update_tenant_policy(
            "standalone",
            {"glossary_ids": ["c11-policy-gloss"]},
            actor="c11-test",
        )
        assert "c11-policy-gloss" in get_tenant_policy("standalone")["glossary_ids"]

        omitted = client.post(
            "/api/v1/translation/bundles",
            json={
                "document_bundle": document_bundle,
                "target_language": "fr",
                "provider_id": "deterministic_ci",
            },
        )
        assert omitted.status_code == 200, omitted.text
        hits = omitted.json()["translation_bundle"]["glossary_hits"]
        assert any("c11-policy-gloss" in str(h) for h in hits), hits

        explicit_empty = client.post(
            "/api/v1/translation/bundles",
            json={
                "document_bundle": document_bundle,
                "target_language": "fr",
                "provider_id": "deterministic_ci",
                "glossary_ids": [],
            },
        )
        assert explicit_empty.status_code == 200, explicit_empty.text
        assert explicit_empty.json()["translation_bundle"]["glossary_hits"] == []
    finally:
        update_tenant_policy(
            "standalone",
            {"glossary_ids": prior_glossary_ids},
            actor="c11-test-restore",
        )


def test_openapi_glossary_ids_nullable_matches_policy_default_contract():
    """Checked-in OpenAPI must advertise glossary_ids as array|null (c12 a17).

    Cycle-11 made API models ``list[str] | None = None`` so omit applies policy
    defaults, but dual-mirror OpenAPI artifacts still advertised a non-null
    array — ``generate_openapi.py --check`` failed and client generators could
    re-emit omit ≡ [] (OPENAPI-GLOSSARY-IDS-NULLABLE-ARTIFACT-DRIFT).
    """

    from edc_translation.api import app_json

    rendered = json.loads(app_json())
    for name in (
        "TranslateBundleRequest",
        "TranslateTextRequest",
        "TextFileBatchRequest",
    ):
        prop = rendered["components"]["schemas"][name]["properties"]["glossary_ids"]
        # nullable union
        assert "anyOf" in prop, (name, prop)
        types = {branch.get("type") for branch in prop["anyOf"]}
        assert "array" in types and "null" in types, (name, prop)
        assert "policy.glossary_ids" in (prop.get("description") or ""), name

    # Dual-mirror release artifacts stay in lockstep with live schema.
    root = Path(__file__).resolve().parents[1]
    for rel in ("docs/api/openapi.json", "docs/openapi.json"):
        disk = json.loads((root / rel).read_text(encoding="utf-8"))
        live_g = rendered["components"]["schemas"]["TranslateBundleRequest"][
            "properties"
        ]["glossary_ids"]
        disk_g = disk["components"]["schemas"]["TranslateBundleRequest"]["properties"][
            "glossary_ids"
        ]
        assert live_g == disk_g, rel


def test_api_provider_config_runtime_error_is_503_not_500(monkeypatch):
    """Sync translate must not 500 when a known provider lacks runtime config.

    Cycle-12 OpenAPI/validation-gap: POST /bundles with local_ct2_nllb (NC allowed)
    or local_openai_compat without model/base URL raised uncaught RuntimeError →
    HTTP 500, while async /jobs already marked the job failed
    (ERROR-API-PROVIDER-CONFIG-RUNTIME-500).
    """

    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_LLM_BASE_URL", raising=False)

    fixture = Path("tests/fixtures/edc_contracts/document-bundle-v1.valid.json")
    document_bundle = json.loads(fixture.read_text(encoding="utf-8"))
    client = TestClient(app, raise_server_exceptions=False)

    ct2 = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "local_ct2_nllb",
            "allow_nc_licensed": True,
        },
    )
    assert ct2.status_code == 503, ct2.text
    detail = ct2.json()["detail"]
    assert detail["code"] == "translation_provider_not_ready"
    assert "model directory" in detail["message"].lower()
    assert detail.get("retryable") is True

    llm = client.post(
        "/api/v1/translation/bundles",
        json={
            "document_bundle": document_bundle,
            "target_language": "fr",
            "provider_id": "local_openai_compat",
        },
    )
    assert llm.status_code == 503, llm.text
    assert llm.json()["detail"]["code"] == "translation_provider_not_ready"


def test_api_priority_and_live_smoke_reject_bool_float_coercion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pydantic strict ints: true/1.0 must not become priority or max_tokens."""

    monkeypatch.setenv("EDC_AUTH_MODE", "disabled")
    monkeypatch.setenv("EDC_DEPLOYMENT_ENV", "local")
    client = TestClient(app)
    # No job required for validation failure on priority body types.
    for body in ({"priority": True}, {"priority": 1.0}, {"priority": "50"}):
        resp = client.post("/api/v1/translation/jobs/trjob_x/priority", json=body)
        assert resp.status_code == 422, (body, resp.text)
    smoke_ok = client.post(
        "/api/v1/translation/live-smoke",
        json={"provider_id": "passthrough", "max_tokens": 32},
    )
    # passthrough may 200 or policy; must not 422 on strict int 32
    assert smoke_ok.status_code != 422, smoke_ok.text
    for body in ({"max_tokens": True}, {"max_tokens": 1.5}, {"max_tokens": "32"}):
        resp = client.post("/api/v1/translation/live-smoke", json=body)
        assert resp.status_code == 422, (body, resp.text)
