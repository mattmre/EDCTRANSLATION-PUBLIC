from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from edc_translation.contracts import canonical_json_sha256, validate_payload
from edc_translation.governance import (
    GlossaryRepository,
    InstructionSet,
    InstructionSetRepository,
    TenantPolicy,
    TenantPolicyRepository,
    default_instruction_set,
    resolve_governance_snapshot,
)
from edc_translation.jobs import InMemoryTranslationJobRepository, TranslationWorkItem
from edc_translation.review import ReviewRepository
from edc_translation.routing import RoutingError
from edc_translation.service import (
    get_translation_job_bundle,
    get_translation_job_status,
    get_certification_projection,
    list_translation_jobs,
    list_engine_providers,
    record_review_decision,
    submit_document_bundle_job,
    translate_document_bundle,
)
from edc_translation.worker import TranslationWorker

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "edc_contracts"


def _document_bundle() -> dict:
    return json.loads(
        (FIXTURES / "document-bundle-v1.valid.json").read_text(encoding="utf-8")
    )


def test_list_engine_providers_contains_initial_providers():
    providers = list_engine_providers()
    ids = {provider["id"] for provider in providers}
    passthrough = next(
        provider for provider in providers if provider["id"] == "passthrough"
    )

    assert {"passthrough", "stub", "deterministic_ci"}.issubset(ids)
    assert passthrough["family"] == "passthrough"
    assert passthrough["latency_class"] == "realtime"
    assert "local" in passthrough["deployment_envs"]
    assert passthrough["runtime"] == "edc_translation"
    assert passthrough["runtime_version"]


def test_list_engine_providers_can_include_auto_routing_diagnostics(monkeypatch):
    monkeypatch.delenv("EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR", raising=False)
    providers = list_engine_providers(
        include_routing_diagnostics=True,
        source_language="en",
        target_language="fr",
    )
    opus = next(
        provider for provider in providers if provider["id"] == "local_ct2_opus"
    )
    passthrough = next(
        provider for provider in providers if provider["id"] == "passthrough"
    )

    assert opus["auto_routing"]["eligible"] is False
    assert "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR" in opus["auto_routing"]["reason"]
    assert passthrough["auto_routing"]["reason"] == "not an auto-routing candidate"


def test_translate_document_bundle_validates_output():
    document = _document_bundle()
    translated = translate_document_bundle(
        document,
        target_language="fr",
        provider_id="deterministic_ci",
    )

    validate_payload(translated, "translation-bundle-v1")
    assert translated["document_id"] == document["document_id"]
    assert translated["source_bundle_sha256"] == canonical_json_sha256(document)
    assert translated["target_language"] == "fr"
    assert translated["engine_provider"]["id"] == "deterministic_ci"
    assert translated["translated_spans"][0]["translated_text"].endswith("[en->fr]")


def test_passthrough_provider_preserves_text():
    translated = translate_document_bundle(
        _document_bundle(),
        target_language="en",
        provider_id="passthrough",
    )
    first_span = translated["translated_spans"][0]
    assert first_span["translated_text"] == first_span["source_text"]
    assert translated["certified"] is False


def test_auto_provider_routes_same_language_to_passthrough():
    translated = translate_document_bundle(
        _document_bundle(),
        target_language="en",
        provider_id="auto",
    )

    assert translated["engine_provider"]["id"] == "passthrough"
    assert translated["translated_spans"][0]["translated_text"] == "Hello world."


def test_translate_document_bundle_uses_span_adapter_shape():
    document = _document_bundle()
    document["spans"][0]["language"] = "fr"

    translated = translate_document_bundle(
        document,
        target_language="de",
        provider_id="deterministic_ci",
    )

    first_span = translated["translated_spans"][0]
    assert first_span["span_id"] == document["spans"][0]["span_id"]
    assert first_span["page_number"] == document["spans"][0]["page_number"]
    assert first_span["source_bbox"] == document["spans"][0]["bbox"]
    assert first_span["source_bboxes"] == document["spans"][0]["bboxes"]
    assert first_span["source_language"] == "fr"
    assert first_span["translated_text"].endswith("[fr->de]")
    assert translated["model_provenance"]["license"] == "Apache-2.0"


def test_submit_document_bundle_job_persists_status_and_bundle():
    repository = InMemoryTranslationJobRepository()
    document = _document_bundle()

    job = submit_document_bundle_job(
        document,
        target_language="fr",
        provider_id="deterministic_ci",
        repository=repository,
    )

    assert job["status"] == "succeeded"
    assert job["document_id"] == document["document_id"]
    assert job["translation_bundle_available"] is True
    assert job["metadata"]["persistence"] == "process_local_in_memory"

    status = get_translation_job_status(job["job_id"], repository=repository)
    bundle = get_translation_job_bundle(job["job_id"], repository=repository)

    assert status["status"] == "succeeded"
    assert bundle["schema_version"] == "translation-bundle-v1"
    assert bundle["engine_provider"]["id"] == "deterministic_ci"

    jobs = list_translation_jobs(repository=repository)
    assert [listed["job_id"] for listed in jobs] == [job["job_id"]]
    assert jobs[0]["translation_bundle_available"] is True
    assert jobs[0]["metadata"] == job["metadata"]


def test_submit_document_bundle_job_records_auto_route_failure(monkeypatch):
    for env in (
        "EDC_TRANSLATION_LOCAL_CT2_OPUS_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_NLLB_MODEL_DIR",
        "EDC_TRANSLATION_LOCAL_CT2_MADLAD_MODEL_DIR",
    ):
        monkeypatch.delenv(env, raising=False)
    repository = InMemoryTranslationJobRepository()

    job = submit_document_bundle_job(
        _document_bundle(),
        target_language="fr",
        provider_id="auto",
        repository=repository,
    )

    assert job["status"] == "failed"
    assert job["translation_bundle_available"] is False
    assert job["error"]["code"] == "auto_route_unavailable"


def test_translate_document_bundle_rejects_empty_approved_instruction_sets():
    policy_repository = TenantPolicyRepository()
    policy_repository.set(
        TenantPolicy(tenant_id="standalone", approved_instruction_set_ids=[])
    )

    with pytest.raises(ValueError, match="no approved instruction sets"):
        translate_document_bundle(
            _document_bundle(),
            target_language="fr",
            provider_id="deterministic_ci",
            tenant_id="standalone",
            policy_repository=policy_repository,
        )


def _succeeded_job_with_submitter(repository, *, submitter: str):
    bundle = translate_document_bundle(
        _document_bundle(),
        target_language="fr",
        provider_id="deterministic_ci",
    )
    job = repository.create(
        document_id=bundle["document_id"],
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={"submitted_by": submitter},
    )
    repository.mark_succeeded(job.job_id, translation_bundle=bundle)
    return job


def test_record_review_decision_rejects_self_certification():
    repository = InMemoryTranslationJobRepository()
    review_repository = ReviewRepository()
    job = _succeeded_job_with_submitter(repository, submitter="alice")

    with pytest.raises(ValueError, match="independent of the job submitter"):
        record_review_decision(
            job.job_id,
            decision="certified",
            reviewer="Alice (display)",
            principal_subject="Alice",
            repository=repository,
            review_repository=review_repository,
        )

    # Schema-valid bundle is still readable through the validating getter and
    # was never stamped certified by the rejected self-certification.
    bundle = get_translation_job_bundle(job.job_id, repository=repository)
    assert bundle["certified"] is False


def test_record_review_decision_rejects_certify_without_submitted_by():
    """Fail closed: cannot prove independence when submitted_by is missing."""
    repository = InMemoryTranslationJobRepository()
    review_repository = ReviewRepository()
    bundle = translate_document_bundle(
        _document_bundle(),
        target_language="fr",
        provider_id="deterministic_ci",
    )
    job = repository.create(
        document_id=bundle["document_id"],
        target_language="fr",
        provider_id="deterministic_ci",
        metadata={},
    )
    repository.mark_succeeded(job.job_id, translation_bundle=bundle)

    with pytest.raises(ValueError, match="submitted_by"):
        record_review_decision(
            job.job_id,
            decision="certified",
            reviewer="bob",
            principal_subject="bob",
            repository=repository,
            review_repository=review_repository,
        )

    stored = get_translation_job_bundle(job.job_id, repository=repository)
    assert stored["certified"] is False


def test_record_review_decision_binds_certifier_identity():
    repository = InMemoryTranslationJobRepository()
    review_repository = ReviewRepository()
    job = _succeeded_job_with_submitter(repository, submitter="alice")

    record_review_decision(
        job.job_id,
        decision="certified",
        reviewer="Bob (display)",
        principal_subject="bob",
        repository=repository,
        review_repository=review_repository,
    )

    bundle = get_translation_job_bundle(job.job_id, repository=repository)
    projection = get_certification_projection(
        job.job_id,
        repository=repository,
        review_repository=review_repository,
    )
    assert bundle["certified"] is False
    assert "review_decisions" not in bundle
    assert projection["certified"] is True
    assert review_repository.list(job_id=job.job_id)[-1].reviewer == "bob"


def test_record_review_decision_without_principal_is_backward_compatible():
    repository = InMemoryTranslationJobRepository()
    review_repository = ReviewRepository()
    job = _succeeded_job_with_submitter(repository, submitter="alice")

    record_review_decision(
        job.job_id,
        decision="certified",
        reviewer="alice",
        repository=repository,
        review_repository=review_repository,
    )

    bundle = get_translation_job_bundle(job.job_id, repository=repository)
    projection = get_certification_projection(
        job.job_id,
        repository=repository,
        review_repository=review_repository,
    )
    assert bundle["certified"] is False
    assert "review_decisions" not in bundle
    assert projection["certified"] is True


def test_explicit_nc_engine_blocked_before_translate(monkeypatch):
    """Service must not call translate when explicit NC is policy-blocked."""

    translate_mock = MagicMock(
        side_effect=AssertionError("translate_spans must not run")
    )
    monkeypatch.setattr(
        "edc_translation.engines.local_ct2_nllb.LocalCT2NLLBEngine.translate_spans",
        translate_mock,
    )
    with pytest.raises(RoutingError, match="NC license blocked"):
        translate_document_bundle(
            _document_bundle(),
            target_language="fr",
            provider_id="local_ct2_nllb",
            allow_nc_licensed=False,
        )
    translate_mock.assert_not_called()


def test_explicit_nc_engine_allowed_when_request_override_true(monkeypatch):
    """allow_nc_licensed request override authorizes NC without model download."""

    from edc_translation.engines.base import EngineTranslation, TranslationEngine
    from edc_translation.models import EngineCapability

    class _AllowedNllb(TranslationEngine):
        capability = EngineCapability(
            id="local_ct2_nllb",
            is_local=True,
            is_cloud=False,
            supports_pairs="any",
            quality_class="standard",
            latency_class="standard",
            license="CC-BY-NC-4.0",
            provider_retention_class="local_only",
            deployment_envs=["local"],
        )
        provider_family = "ct2_nmt"

        def translate_text(self, text, *, source_language, target_language):
            del source_language, target_language
            return EngineTranslation(translated_text=f"nc:{text}", confidence=0.9)

    monkeypatch.setattr(
        "edc_translation.service.get_engine",
        lambda provider_id: _AllowedNllb
        if provider_id == "local_ct2_nllb"
        else (_ for _ in ()).throw(KeyError(provider_id)),
    )

    bundle = translate_document_bundle(
        _document_bundle(),
        target_language="fr",
        provider_id="local_ct2_nllb",
        allow_nc_licensed=True,
    )
    assert bundle["engine_provider"]["id"] == "local_ct2_nllb"
    assert bundle["translated_spans"][0]["translated_text"].startswith("nc:")


def test_worker_explicit_nc_emits_no_success_result(monkeypatch):
    policies = TenantPolicyRepository()
    instructions = InstructionSetRepository()
    glossaries = GlossaryRepository()
    snapshot = resolve_governance_snapshot(
        tenant_id="standalone",
        source_language="en",
        target_language="fr",
        glossary_ids=[],
        instruction_set_id=None,
        policy_repository=policies,
        glossary_repository=glossaries,
        instruction_repository=instructions,
    )
    item = TranslationWorkItem.from_document_bundle(
        _document_bundle(),
        job_id="trjob_nc_block",
        target_language="fr",
        provider_id="local_ct2_nllb",
        allow_nc_licensed=False,
        tenant_id="standalone",
        instruction_set_id=str(snapshot.instruction_set["instruction_set_id"]),
        governance_snapshot=snapshot.to_dict(),
    )

    translate_mock = MagicMock(side_effect=AssertionError("must not translate"))
    monkeypatch.setattr(
        "edc_translation.engines.local_ct2_nllb.LocalCT2NLLBEngine.translate_spans",
        translate_mock,
    )

    result = TranslationWorker().process(item)
    assert result.status == "failed"
    assert result.translation_bundle is None
    assert result.error is not None
    assert "NC license blocked" in result.error["message"]
    translate_mock.assert_not_called()


def _fr_only_instruction(*, tenant_id: str = "standalone") -> InstructionSet:
    baseline = default_instruction_set(tenant_id=tenant_id)
    return InstructionSet(
        tenant_id=tenant_id,
        instruction_set_id="fr-only-legal",
        version="1.0.0",
        allowed_engine_families=list(baseline.allowed_engine_families),
        document_classes=list(baseline.document_classes),
        target_language_constraints=["fr"],
        template=baseline.template,
        deterministic_settings=dict(baseline.deterministic_settings),
        safety_constraints=list(baseline.safety_constraints),
        approval=dict(baseline.approval),
    )


def test_translate_rejects_target_outside_instruction_constraints():
    policies = TenantPolicyRepository()
    instructions = InstructionSetRepository()
    fr_only = _fr_only_instruction()
    instructions.upsert(fr_only, actor="test")
    policies.update(
        "standalone",
        {"approved_instruction_set_ids": ["fr-only-legal"]},
        actor="test",
    )

    with pytest.raises(ValueError, match="target language 'de' is not allowed"):
        translate_document_bundle(
            _document_bundle(),
            target_language="de",
            provider_id="deterministic_ci",
            instruction_set_id="fr-only-legal",
            policy_repository=policies,
            instruction_repository=instructions,
        )


def test_translate_allows_case_insensitive_and_wildcard_target_constraints():
    policies = TenantPolicyRepository()
    instructions = InstructionSetRepository()
    fr_only = _fr_only_instruction()
    instructions.upsert(fr_only, actor="test")
    policies.update(
        "standalone",
        {"approved_instruction_set_ids": ["fr-only-legal", "baseline-legal-neutral"]},
        actor="test",
    )

    allowed = translate_document_bundle(
        _document_bundle(),
        target_language="FR",
        provider_id="deterministic_ci",
        instruction_set_id="fr-only-legal",
        policy_repository=policies,
        instruction_repository=instructions,
    )
    assert allowed["target_language"] == "FR"

    wildcard = translate_document_bundle(
        _document_bundle(),
        target_language="de",
        provider_id="deterministic_ci",
        instruction_set_id="baseline-legal-neutral",
        policy_repository=policies,
        instruction_repository=instructions,
    )
    assert wildcard["target_language"] == "de"
