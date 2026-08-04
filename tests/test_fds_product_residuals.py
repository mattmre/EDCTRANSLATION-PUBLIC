"""FDS W2 product residual checks — drive shipped service/auth/admin paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from edc_translation.auth import Principal
from edc_translation.auth_middleware import resolve_allow_nc_licensed
from edc_translation.scale_bed import generate_document_bundle
from edc_translation.service import (
    record_review_decision,
    submit_text_job,
    translate_document_bundle,
)


def test_be001_client_certified_does_not_stamp_bundle() -> None:
    bundle = generate_document_bundle(document_id="fds-be001", text="cert probe")
    out = translate_document_bundle(
        bundle,
        target_language="es",
        provider_id="deterministic_ci",
        certified=True,
    )
    assert out.get("certified") is False


def test_be005_rejects_unapproved_instruction_set() -> None:
    bundle = generate_document_bundle(document_id="fds-be005", text="instr probe")
    with pytest.raises(ValueError, match="not approved"):
        translate_document_bundle(
            bundle,
            target_language="es",
            provider_id="deterministic_ci",
            tenant_id="tenant-default",
            instruction_set_id="instruction_set_that_does_not_exist_xyz",
        )


def test_be004_principal_overrides_client_reviewer_label() -> None:
    job = submit_text_job(
        "Review bind probe",
        source_language="en",
        target_language="es",
        provider_id="deterministic_ci",
        tenant_id="t1",
        submitted_by="alice@example.com",
    )
    assert isinstance(job, dict)
    assert job["status"] == "succeeded"
    job_id = str(job["job_id"])
    review = record_review_decision(
        job_id,
        decision="changes_requested",
        reviewer="client-forged-name",
        principal_subject="bob@example.com",
        notes="fds-p1",
    )
    assert review["reviewer"] == "bob@example.com"


def test_be006_nc_override_requires_policy_write_scope() -> None:
    principal = Principal(
        subject="u1",
        tenant_id="tenant-default",
        scopes=frozenset({"translation:submit"}),
    )
    with pytest.raises(Exception):
        resolve_allow_nc_licensed(principal, True)


def test_fe002_admin_api_fetch_guards_response_ok() -> None:
    admin = Path("edc_translation/static/admin.html").read_text(encoding="utf-8")
    assert "const apiFetch" in admin
    assert "if (!response.ok)" in admin
