from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from edc_translation.api import app
from edc_translation.auth import hash_api_token

ROOT = Path(__file__).resolve().parent.parent
ADMIN_HTML = ROOT / "edc_translation" / "static" / "admin.html"


class AdminSurfaceParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.forms: dict[str, dict[str, set[str]]] = {}
        self.label_titles: list[str] = []
        self._current_form: str | None = None
        self._current_section_id: str | None = None
        self.section_text: dict[str, list[str]] = {}

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "form":
            self._current_form = values.get("id")
            if self._current_form:
                self.forms[self._current_form] = {
                    "controls": set(),
                    "actions": set(),
                    "buttons": set(),
                }
        if tag == "section":
            self._current_section_id = values.get("id")
            if self._current_section_id:
                self.section_text.setdefault(self._current_section_id, [])
        if tag == "label" and values.get("title"):
            self.label_titles.append(values["title"])
        if not self._current_form:
            return
        form = self.forms[self._current_form]
        if tag in {"input", "select", "textarea"} and values.get("name"):
            form["controls"].add(values["name"])
        if tag == "button":
            if values.get("data-action"):
                form["actions"].add(values["data-action"])
            text_type = values.get("type", "submit")
            form["buttons"].add(text_type)

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._current_form = None
        if tag == "section":
            self._current_section_id = None

    def handle_data(self, data: str) -> None:
        if self._current_section_id:
            text = data.strip()
            if text:
                self.section_text[self._current_section_id].append(text)


def _admin_html() -> str:
    return ADMIN_HTML.read_text(encoding="utf-8")


def _parse_admin() -> AdminSurfaceParser:
    parser = AdminSurfaceParser()
    parser.feed(_admin_html())
    return parser


def _admin_api_paths() -> set[str]:
    html = _admin_html()
    paths: set[str] = set()
    for raw_path in re.findall(r'["`](/api/v1/translation[^"`]*)["`]', html):
        path = raw_path.split("?", 1)[0]
        if "${suffix}" in path:
            paths.add("/api/v1/translation/jobs/{job_id}/bundle")
            paths.add("/api/v1/translation/jobs/{job_id}/evidence")
            continue
        normalized = path
        normalized = normalized.replace("${activeBatchJobId}", "{job_id}")
        normalized = normalized.replace("${jobId}", "{job_id}")
        normalized = normalized.replace("${tenantId}", "{tenant_id}")
        normalized = normalized.replace("${data.tenant_id}", "{tenant_id}")
        paths.add(normalized)
    return paths


def _api_route_paths() -> set[str]:
    return {route.path for route in app.routes if isinstance(route, APIRoute)}


def test_phase09_admin_surface_exposes_local_operator_workflows() -> None:
    parser = _parse_admin()

    required_forms = {
        "batchFiles": {
            "source_path",
            "output_dir",
            "source_language",
            "target_language",
            "provider_id",
            "input_encoding",
            "output_encoding",
            "file_extensions",
            "recursive",
            "write_translation_bundles",
            "continue_on_error",
            "log_path",
        },
        "submitText": {
            "text",
            "source_language",
            "target_language",
            "provider_id",
            "instruction_set_id",
            "glossary_ids",
        },
        "jobLookup": {"job_id"},
        "scorePair": {
            "source_text",
            "translated_text",
            "source_language",
            "target_language",
        },
        "glossary": {
            "glossary_id",
            "source_language",
            "target_language",
            "entries",
        },
        "tenantPolicy": {"tenant_id", "policy"},
        "modelValidate": {"model_dir", "model_id"},
        "liveSmoke": {
            "provider_id",
            "source_language",
            "target_language",
            "max_tokens",
            "text",
        },
        "evidenceTools": {"root"},
        "custodyValidate": {"payload"},
        "reviewJob": {"job_id", "decision", "display_name", "notes"},
    }

    assert required_forms.keys() <= parser.forms.keys()
    for form_id, controls in required_forms.items():
        assert controls <= parser.forms[form_id]["controls"], form_id

    assert {"bundle", "evidence"} <= parser.forms["jobLookup"]["actions"]
    assert {"bhs", "rank", "env"} <= parser.forms["evidenceTools"]["actions"]
    assert {"full-log", "save-log", "download-log"} <= parser.forms["batchFiles"][
        "actions"
    ]
    assert "list" in parser.forms["reviewJob"]["actions"]
    assert any("never secret values" in title for title in parser.label_titles)


def test_phase09_admin_references_only_real_translation_api_routes() -> None:
    admin_paths = _admin_api_paths()
    route_paths = _api_route_paths()

    expected_operator_paths = {
        "/api/v1/translation/languages",
        "/api/v1/translation/files/batch",
        "/api/v1/translation/files/batch/{job_id}",
        "/api/v1/translation/files/batch/{job_id}/logs",
        "/api/v1/translation/files/batch/{job_id}/logs/text",
        "/api/v1/translation/files/batch/{job_id}/logs/save",
        "/api/v1/translation/files/batch/{job_id}/outputs",
        "/api/v1/translation/jobs/text",
        "/api/v1/translation/jobs/{job_id}",
        "/api/v1/translation/jobs/{job_id}/bundle",
        "/api/v1/translation/jobs/{job_id}/evidence",
        "/api/v1/translation/score-pair",
        "/api/v1/translation/glossaries",
        "/api/v1/translation/tenant-policy/{tenant_id}",
        "/api/v1/translation/models/validate",
        "/api/v1/translation/models",
        "/api/v1/translation/live-smoke",
        "/api/v1/translation/bhs/evidence-status",
        "/api/v1/translation/local-model-ranking",
        "/api/v1/translation/env-discovery",
        "/api/v1/translation/custody/validate",
        "/api/v1/translation/jobs/{job_id}/reviews",
        "/api/v1/translation/reviews",
    }

    assert expected_operator_paths <= admin_paths
    assert admin_paths <= route_paths


def test_phase09_admin_avoids_secret_collection_and_shows_bhs_caveat() -> None:
    html = _admin_html()
    parser = _parse_admin()
    control_names = {
        control
        for form in parser.forms.values()
        for control in form["controls"]
    }
    forbidden_control_pattern = re.compile(
        r"(password|secret|api[_-]?key|access[_-]?token|refresh[_-]?token)",
        re.IGNORECASE,
    )

    assert not [
        control for control in control_names if forbidden_control_pattern.search(control)
    ]
    assert "Authorization" not in html
    assert "Bearer " not in html
    assert "EDC_STATIC_API_TOKEN_HASH" not in html

    caveat = " ".join(parser.section_text["productionCaveats"])
    assert "Production BHS remains blocked" in caveat
    assert "browser session auth" in caveat
    assert "principal.scopes" in caveat
    assert "role-based admin controls" not in caveat
    assert "durable audit browser" in caveat
    assert "live environment" in caveat


def test_phase09_admin_route_requires_audit_scope_in_protected_mode(monkeypatch) -> None:
    token = "phase09-admin-token"
    monkeypatch.setenv("EDC_AUTH_MODE", "standalone_jwt")
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_HASH", hash_api_token(token))
    monkeypatch.setenv("EDC_STATIC_API_TOKEN_TENANT", "standalone")
    monkeypatch.delenv("EDC_TOKEN_AUDIT_STORE_PATH", raising=False)
    monkeypatch.delenv("EDC_JWT_SECRET", raising=False)
    monkeypatch.delenv("EDC_TRANSLATION_AUTH_STORE_BACKEND", raising=False)

    client = TestClient(app)
    anonymous = client.get("/api/v1/translation/admin")
    assert anonymous.status_code == 401

    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "models:read")
    wrong_scope = client.get(
        "/api/v1/translation/admin",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert wrong_scope.status_code == 403

    monkeypatch.setenv("EDC_STATIC_API_TOKEN_SCOPES", "audit:read")
    authorized = client.get(
        "/api/v1/translation/admin",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert authorized.status_code == 200
    assert "Production BHS remains blocked" in authorized.text
