"""Headless Chromium interaction coverage for admin.html reliability/RBAC.

Deterministic Playwright interception serves the real static admin document at
https://admin.test/admin. Required browser evidence must not silently skip:
missing Playwright or Chromium is a hard setup failure.

Install when setup fails:
  python -m pip install 'playwright>=1.40,<2'
  python -m playwright install chromium
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parent.parent
ADMIN_HTML = ROOT / "edc_translation" / "static" / "admin.html"
BASE = "https://admin.test"
ADMIN_URL = f"{BASE}/admin"
ADMIN_HTML_TEXT = ADMIN_HTML.read_text(encoding="utf-8")
_INSTALL = (
    "python -m pip install 'playwright>=1.40,<2' && python -m playwright install chromium"
)

FULL_SCOPES = [
    "translation:read",
    "translation:submit",
    "reviews:write",
    "tenant:policy:read",
    "tenant:policy:write",
    "tokens:write",
    "audit:read",
    "evidence:read",
    "models:read",
    "models:write",
]

# selector -> (all scopes, any scopes, needs language catalog).
# all/any mirror live api.py guards plus catalog-dependent UI requirements.
PROTECTED: dict[str, tuple[tuple[str, ...], tuple[str, ...], bool]] = {
    "#batchFiles button[type='submit']": (
        ("models:read", "translation:submit", "translation:read"),
        (),
        True,
    ),
    "#batchFiles button[data-action='refresh']": (("translation:read",), (), False),
    "#batchFiles button[data-action='attach']": (("translation:read",), (), False),
    "#batchFiles button[data-action='full-log']": (("translation:read",), (), False),
    "#batchFiles button[data-action='save-log']": (("translation:read",), (), False),
    "#batchFiles button[data-action='download-log']": (("translation:read",), (), False),
    "#submitText button[type='submit']": (("models:read", "translation:submit"), (), True),
    "#jobLookup button[type='submit']": (("translation:read",), (), False),
    "#jobLookup button[data-action='bundle']": (("translation:read",), (), False),
    "#jobLookup button[data-action='evidence']": (("evidence:read",), (), False),
    "#scorePair button[type='submit']": (("models:read", "translation:read"), (), True),
    "#glossary button[type='submit']": (
        ("models:read",),
        ("translation:submit", "tenant:policy:write"),
        True,
    ),
    "#tenantPolicy button[type='submit']": (("tenant:policy:write",), (), False),
    "#tenantPolicy button[data-action='get']": (("tenant:policy:read",), (), False),
    "#modelValidate button[type='submit']": (("models:write",), (), False),
    "#modelValidate button[data-action='list']": (("models:read",), (), False),
    "#liveSmoke button[type='submit']": (("models:read",), (), True),
    "#evidenceTools button[data-action='bhs']": (("audit:read",), (), False),
    "#evidenceTools button[data-action='rank']": (("models:read",), (), False),
    "#evidenceTools button[data-action='env']": (("audit:read",), (), False),
    "#hardwareProfiles button[data-action='list']": (("models:read",), (), False),
    "#hardwareProfiles button[data-action='recommend']": (("models:read",), (), False),
    "#hardwareProfiles button[data-action='scale-policy']": (("models:read",), (), False),
    "#custodyValidate button[type='submit']": (("evidence:read",), (), False),
    "#reviewJob button[type='submit']": (("reviews:write",), (), False),
    "#reviewJob button[data-action='list']": (("translation:read",), (), False),
}

READY = {
    "rbac": "() => document.querySelector('#rbacStatus')?.dataset.state === 'ready'",
    "rbac_error": "() => document.querySelector('#rbacStatus')?.dataset.state === 'error'",
    "rbac_catalog": (
        "() => document.querySelector('#rbacStatus')?.dataset.state === 'ready' "
        "&& document.querySelector('#languageCatalogStatus')?.dataset.state === 'ready'"
    ),
    "rbac_catalog_error": (
        "() => document.querySelector('#rbacStatus')?.dataset.state === 'ready' "
        "&& document.querySelector('#languageCatalogStatus')?.dataset.state === 'error'"
    ),
}


def _require_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            f"Required browser evidence setup failed: playwright is not installed. Install with: {_INSTALL}"
        ) from exc
    return sync_playwright


def _require_chromium(playwright):
    try:
        return playwright.chromium.launch(headless=True)
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "Required browser evidence setup failed: Playwright Chromium is unavailable. "
            f"Install with: python -m playwright install chromium ({exc})"
        ) from exc


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    sync_playwright = _require_playwright()
    with sync_playwright() as playwright:
        launched = _require_chromium(playwright)
        try:
            yield launched
        finally:
            launched.close()


def _language_payload() -> dict[str, Any]:
    langs = [
        {"code": c, "name": n, "code_family": "common"}
        for c, n in (("auto", "Auto"), ("en", "English"), ("fr", "French"))
    ]
    return {
        "languages": langs,
        "provider_language_matrices": {
            "deterministic_ci": {
                "source_codes": ["auto", "en", "fr"],
                "target_codes": ["en", "fr"],
                "default_source": "auto",
                "default_target": "en",
                "alternate_target": "fr",
            }
        },
        "equivalent_codes": {},
    }


def _session_payload(scopes: list[str]) -> dict[str, Any]:
    return {
        "status": "authenticated",
        "principal": {
            "subject": "admin-browser-test",
            "tenant_id": "standalone",
            "roles": ["tenant_admin"],
            "scopes": scopes,
            "auth_type": "standalone_jwt",
        },
        "csrf_token": "csrf-test-token",
    }


def _json(route, status: int, payload: Any) -> None:
    route.fulfill(status=status, content_type="application/json", body=json.dumps(payload))


def _expected_enabled(
    all_scopes: tuple[str, ...],
    any_scopes: tuple[str, ...],
    needs_catalog: bool,
    scopes: set[str],
    catalog_ready: bool,
) -> bool:
    if all_scopes and not all(s in scopes for s in all_scopes):
        return False
    if any_scopes and not any(s in scopes for s in any_scopes):
        return False
    return not needs_catalog or catalog_ready


def _install_routes(
    page,
    *,
    scopes: list[str],
    languages: dict[str, Any] | int | None = None,
    batch_status_by_job: dict[str, Any] | None = None,
    batch_error_status: int | None = None,
    session: Any = None,
    mutations: list[dict[str, Any]] | None = None,
    request_log: list[dict[str, str]] | None = None,
    unexpected: list[dict[str, str]] | None = None,
) -> dict[str, int]:
    counters = {"batch_status": 0, "batch_logs": 0, "batch_outputs": 0, "languages": 0}
    batch_status_by_job = batch_status_by_job or {}
    status_hits: dict[str, int] = {}

    def track(path: str, method: str, body: str, headers) -> None:
        if mutations is not None:
            mutations.append(
                {
                    "path": path,
                    "method": method,
                    "body": body,
                    "csrf": headers.get("x-edc-csrf-token"),
                }
            )

    def handler(route) -> None:
        req = route.request
        path = urlparse(req.url).path
        method = req.method.upper()
        if request_log is not None:
            request_log.append({"method": method, "path": path})

        if path in {"/admin", "/admin/"}:
            route.fulfill(
                status=200, content_type="text/html; charset=utf-8", body=ADMIN_HTML_TEXT
            )
            return
        if not path.startswith("/api/v1/translation"):
            route.fulfill(status=204, body="")
            return

        if path == "/api/v1/translation/session" and method == "GET":
            if session == "network":
                route.abort("failed")
                return
            if isinstance(session, int):
                _json(route, session, {"detail": f"session {session}"})
                return
            if isinstance(session, dict):
                _json(route, 200, session)
                return
            _json(route, 200, _session_payload(scopes))
            return
        if path == "/api/v1/translation/session" and method == "DELETE":
            _json(route, 200, {"status": "session_cleared"})
            return
        if path == "/api/v1/translation/languages" and method == "GET":
            counters["languages"] += 1
            if languages is None:
                _json(route, 200, _language_payload())
            elif isinstance(languages, int):
                _json(route, languages, {"detail": f"languages {languages}"})
            else:
                _json(route, 200, languages)
            return

        if path.startswith("/api/v1/translation/files/batch/"):
            parts = path.split("/")
            job_id = parts[6] if len(parts) > 6 else ""
            suffix = parts[7] if len(parts) > 7 else ""
            if method == "GET" and suffix in {"", "logs", "outputs"}:
                key = {"": "batch_status", "logs": "batch_logs", "outputs": "batch_outputs"}[
                    suffix
                ]
                counters[key] += 1
                if batch_error_status is not None:
                    _json(route, batch_error_status, {"detail": f"{key} {batch_error_status}"})
                    return
                if suffix == "":
                    raw = batch_status_by_job.get(
                        job_id,
                        {"job": {"job_id": job_id, "terminal": False, "status": "running"}},
                    )
                    if isinstance(raw, list):
                        idx = min(status_hits.get(job_id, 0), len(raw) - 1)
                        status_hits[job_id] = status_hits.get(job_id, 0) + 1
                        payload = raw[idx]
                    else:
                        payload = raw
                    _json(route, 200, payload)
                elif suffix == "logs":
                    _json(route, 200, {"logs": []})
                else:
                    _json(route, 200, {"files": []})
                return
            if method == "POST" and parts[-1] == "save":
                _json(route, 200, {"saved": True})
                return

        if path.startswith("/api/v1/translation/tenant-policy/") and method == "GET":
            tenant_id = path.rsplit("/", 1)[-1]
            _json(
                route,
                200,
                {
                    "tenant_policy": {
                        "tenant_id": tenant_id,
                        "version": 9,
                        "updated_at": "2026-01-01T00:00:00Z",
                        "default_provider_id": "deterministic_ci",
                        "allow_nc_licensed": False,
                        "allowed_provider_families": ["local"],
                        "blocked_provider_families": ["llm_cloud"],
                        "approved_instruction_set_ids": ["baseline-legal-neutral"],
                        "glossary_ids": ["legal-fr"],
                        "cloud_residency_evidence_required": False,
                        "retention_policy": "standard",
                    }
                },
            )
            return
        if path.startswith("/api/v1/translation/tenant-policy/") and method == "PUT":
            body = req.post_data or ""
            track(path, method, body, req.headers)
            _json(route, 200, {"updated": True, "body": json.loads(body)})
            return
        if path in {
            "/api/v1/translation/glossaries",
            "/api/v1/translation/custody/validate",
        } and method == "POST":
            track(path, method, req.post_data or "", req.headers)
            _json(route, 200, {"ok": True} if "custody" in path else {"glossary": {"ok": True}})
            return

        if unexpected is not None:
            unexpected.append({"method": method, "path": path})
        route.fulfill(status=404, content_type="text/plain", body=f"unexpected {method} {path}")

    page.route("**/*", handler)
    return counters


@contextmanager
def admin_page(
    browser,
    *,
    scopes: list[str],
    ready: str = "rbac",
    languages: dict[str, Any] | int | None = None,
    batch_status_by_job: dict[str, Any] | None = None,
    batch_error_status: int | None = None,
    session: Any = None,
    mutations: list[dict[str, Any]] | None = None,
    request_log: list[dict[str, str]] | None = None,
    unexpected: list[dict[str, str]] | None = None,
) -> Iterator[tuple[Any, dict[str, int]]]:
    context = browser.new_context(base_url=BASE)
    page = context.new_page()
    counters = _install_routes(
        page,
        scopes=scopes,
        languages=languages,
        batch_status_by_job=batch_status_by_job,
        batch_error_status=batch_error_status,
        session=session,
        mutations=mutations,
        request_log=request_log,
        unexpected=unexpected,
    )
    try:
        page.goto(ADMIN_URL, wait_until="networkidle")
        page.wait_for_function(READY[ready])
        yield page, counters
    finally:
        context.close()


def _result_json(page) -> dict[str, Any]:
    return json.loads(page.locator("#result").inner_text())


def _disabled(page, selector: str) -> bool:
    return page.eval_on_selector(
        selector,
        "(el) => Boolean(el.disabled) && el.getAttribute('aria-disabled') === 'true'",
    )


def _assert_protected(page, scopes: list[str], catalog_ready: bool, *, meta: bool = False) -> None:
    if meta:
        count = page.locator("[data-requires-scopes], [data-requires-any-scopes]").count()
        assert count == len(PROTECTED), f"protected count {count} != table {len(PROTECTED)}"
    scope_set = set(scopes)
    for selector, (all_scopes, any_scopes, needs_catalog) in PROTECTED.items():
        el = page.locator(selector)
        assert el.count() == 1, selector
        if meta:
            assert el.get_attribute("data-requires-scopes") == (
                " ".join(all_scopes) if all_scopes else None
            ), selector
            assert el.get_attribute("data-requires-any-scopes") == (
                " ".join(any_scopes) if any_scopes else None
            ), selector
            assert (
                el.evaluate("el => el.hasAttribute('data-requires-language-catalog')")
                is needs_catalog
            ), selector
        expected = _expected_enabled(
            all_scopes, any_scopes, needs_catalog, scope_set, catalog_ready
        )
        actual = not _disabled(page, selector)
        assert actual is expected, f"{selector}: enabled={actual} expected={expected}"


def _install_poll_driver(page) -> None:
    page.evaluate(
        """() => {
          window.__edcPoll = {schedules: 0, pending: []};
          let nextId = 900000;
          const original = window.setTimeout.bind(window);
          const originalClear = window.clearTimeout.bind(window);
          window.setTimeout = (fn, ms, ...rest) => {
            if (ms === 1000) {
              const id = ++nextId;
              window.__edcPoll.schedules += 1;
              window.__edcPoll.pending.push({id, fn: () => fn(...rest)});
              return id;
            }
            return original(fn, ms, ...rest);
          };
          window.clearTimeout = (id) => {
            const idx = window.__edcPoll.pending.findIndex((t) => t.id === id);
            if (idx >= 0) { window.__edcPoll.pending.splice(idx, 1); return; }
            return originalClear(id);
          };
        }"""
    )


def _flush_one_poll(page) -> None:
    page.evaluate(
        """async () => {
          const t = window.__edcPoll.pending.shift();
          if (!t) throw new Error('no poll timer pending');
          await t.fn();
        }"""
    )


def test_admin_browser_language_catalog_and_scope_gating(browser) -> None:
    scopes = ["audit:read", "models:read", "translation:submit", "translation:read"]
    with admin_page(browser, scopes=scopes, ready="rbac_catalog") as (page, _):
        _assert_protected(page, scopes, catalog_ready=True, meta=True)
        assert _disabled(page, "#tenantPolicy button[type='submit']") is True

    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        languages={"languages": [], "provider_language_matrices": {}, "equivalent_codes": {}},
        ready="rbac_catalog_error",
    ) as (page, _):
        assert _disabled(page, "#batchFiles button[type='submit']") is True
        assert "disabled" in page.locator("#languageCatalogStatus").inner_text().lower()

    with admin_page(
        browser, scopes=FULL_SCOPES, languages=403, ready="rbac_catalog_error"
    ) as (page, _):
        assert _disabled(page, "#submitText button[type='submit']") is True
        assert page.locator("#rbacStatus").get_attribute("data-state") == "ready"


def test_admin_browser_skips_language_catalog_without_models_read(browser) -> None:
    request_log: list[dict[str, str]] = []
    scopes = ["translation:read", "translation:submit", "audit:read", "evidence:read"]
    with admin_page(
        browser, scopes=scopes, ready="rbac_catalog_error", request_log=request_log
    ) as (page, counters):
        assert counters["languages"] == 0
        assert not any(i["path"] == "/api/v1/translation/languages" for i in request_log)
        status = page.locator("#languageCatalogStatus").inner_text().lower()
        assert "models:read" in status
        assert "not requested" in status or "lacks" in status
        _assert_protected(page, scopes, catalog_ready=False)


def test_admin_browser_invalid_json_sends_no_mutation(browser) -> None:
    mutations: list[dict[str, Any]] = []
    with admin_page(
        browser, scopes=FULL_SCOPES, ready="rbac_catalog", mutations=mutations
    ) as (page, _):
        cases = [
            ("#glossary textarea[name='entries']", "#glossary button[type='submit']", "invalid_json"),
            ("#tenantPolicy textarea[name='policy']", "#tenantPolicy button[type='submit']", "Tenant policy update"),
            ("#custodyValidate textarea[name='payload']", "#custodyValidate button[type='submit']", "custodyValidate.payload"),
        ]
        bad = ("{not-json", "[1,2", "{bad")
        for (field, button, needle), value in zip(cases, bad, strict=True):
            page.fill(field, value)
            page.click(button)
            page.wait_for_function(
                f"() => (document.querySelector('#result')?.textContent || '').includes({json.dumps(needle)})"
            )
        assert mutations == []
        assert _result_json(page)["error"]["code"] == "invalid_json"


def test_admin_browser_tenant_policy_get_and_put(browser) -> None:
    mutations: list[dict[str, Any]] = []
    with admin_page(browser, scopes=FULL_SCOPES, ready="rbac", mutations=mutations) as (
        page,
        _,
    ):
        page.click("#tenantPolicy button[data-action='get']")
        page.wait_for_function(
            """() => {
              const v = document.querySelector('#tenantPolicy textarea[name="policy"]')?.value || '';
              return v.includes('deterministic_ci') && !v.includes('updated_at');
            }"""
        )
        parsed = json.loads(page.input_value("#tenantPolicy textarea[name='policy']"))
        assert "tenant_id" not in parsed and "version" not in parsed and "updated_at" not in parsed
        assert parsed["default_provider_id"] == "deterministic_ci"
        intended = {
            "default_provider_id": "deterministic_ci",
            "allow_nc_licensed": True,
            "allowed_provider_families": ["local"],
            "blocked_provider_families": [],
            "approved_instruction_set_ids": ["baseline-legal-neutral"],
            "glossary_ids": ["legal-fr"],
            "cloud_residency_evidence_required": False,
            "retention_policy": "standard",
        }
        page.fill("#tenantPolicy textarea[name='policy']", json.dumps(intended))
        page.click("#tenantPolicy button[type='submit']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('"updated": true') || t.includes('"updated":true');
            }"""
        )
        puts = [m for m in mutations if m["method"] == "PUT"]
        assert len(puts) == 1
        assert puts[0]["csrf"] == "csrf-test-token"
        assert json.loads(puts[0]["body"]) == intended


def test_admin_browser_tenant_get_intent_and_put_single_flight(browser) -> None:
    """Delayed GET A must not overwrite B; held PUT is single-flight and restores controls."""
    with admin_page(browser, scopes=FULL_SCOPES, ready="rbac") as (page, _):
        page.evaluate(
            """() => {
              const originalFetch = window.fetch.bind(window);
              let resolveA;
              const lateA = new Promise((resolve) => { resolveA = resolve; });
              let resolvePut;
              const heldPut = new Promise((resolve) => { resolvePut = resolve; });
              const resp = (status, body) => new Response(JSON.stringify(body), {
                status, headers: {'content-type': 'application/json'},
              });
              const policy = (tenant) => ({
                tenant_policy: {
                  tenant_id: tenant,
                  version: 1,
                  updated_at: '2026-01-01T00:00:00Z',
                  default_provider_id: tenant === 'tenant-b' ? 'provider-b' : 'provider-a',
                  allow_nc_licensed: false,
                  allowed_provider_families: ['local'],
                  blocked_provider_families: [],
                  approved_instruction_set_ids: [],
                  glossary_ids: [],
                  cloud_residency_evidence_required: false,
                  retention_policy: 'standard',
                },
              });
              window.__edcTenantRace = {
                resolveA, resolvePut, seenA: 0, consumedA: 0, putSeen: 0,
                abortedWhilePending: false,
              };
              window.fetch = (input, init = {}) => {
                const url = String(input);
                const method = String((init && init.method) || 'GET').toUpperCase();
                if (url.includes('/tenant-policy/tenant-a') && method === 'GET') {
                  window.__edcTenantRace.seenA += 1;
                  const signal = init && init.signal;
                  if (signal) {
                    if (signal.aborted) window.__edcTenantRace.abortedWhilePending = true;
                    else signal.addEventListener('abort', () => {
                      window.__edcTenantRace.abortedWhilePending = true;
                    });
                  }
                  return lateA.then((body) => {
                    window.__edcTenantRace.consumedA += 1;
                    return resp(200, body);
                  });
                }
                if (url.includes('/tenant-policy/') && method === 'PUT') {
                  window.__edcTenantRace.putSeen += 1;
                  return heldPut.then((body) => resp(200, body));
                }
                if (url.includes('/tenant-policy/tenant-b') && method === 'GET') {
                  return Promise.resolve(resp(200, policy('tenant-b')));
                }
                return originalFetch(input, init);
              };
            }"""
        )
        page.fill("#tenantPolicy input[name='tenant_id']", "tenant-a")
        page.click("#tenantPolicy button[data-action='get']")
        page.wait_for_function("() => window.__edcTenantRace.seenA >= 1")
        # Switch tenant + newer GET B; delayed A must not clobber B (abort or ignore).
        page.fill("#tenantPolicy input[name='tenant_id']", "tenant-b")
        page.click("#tenantPolicy button[data-action='get']")
        page.wait_for_function(
            """() => {
              const v = document.querySelector('#tenantPolicy textarea[name="policy"]')?.value || '';
              const t = document.querySelector('#result')?.textContent || '';
              return v.includes('provider-b') && t.includes('tenant-b');
            }"""
        )
        b_policy = page.input_value("#tenantPolicy textarea[name='policy']")
        b_result = page.locator("#result").inner_text()
        page.wait_for_function("() => window.__edcTenantRace.abortedWhilePending === true")
        page.evaluate(
            """() => window.__edcTenantRace.resolveA({
              tenant_policy: {
                tenant_id: 'tenant-a',
                version: 99,
                updated_at: 'STALE_A',
                default_provider_id: 'STALE_PROVIDER_A',
                allow_nc_licensed: true,
                allowed_provider_families: ['stale'],
                blocked_provider_families: [],
                approved_instruction_set_ids: [],
                glossary_ids: [],
                cloud_residency_evidence_required: false,
                retention_policy: 'stale',
              },
            })"""
        )
        page.wait_for_function("() => window.__edcTenantRace.consumedA >= 1")
        assert page.input_value("#tenantPolicy textarea[name='policy']") == b_policy
        assert page.locator("#result").inner_text() == b_result
        assert "STALE_PROVIDER_A" not in page.input_value("#tenantPolicy textarea[name='policy']")
        assert "STALE_A" not in page.locator("#result").inner_text()

        # PUT single-flight: second submit while held does not start another mutation.
        intended = {
            "default_provider_id": "provider-b",
            "allow_nc_licensed": False,
            "allowed_provider_families": ["local"],
            "blocked_provider_families": [],
            "approved_instruction_set_ids": [],
            "glossary_ids": [],
            "cloud_residency_evidence_required": False,
            "retention_policy": "standard",
        }
        page.fill("#tenantPolicy textarea[name='policy']", json.dumps(intended))
        page.click("#tenantPolicy button[type='submit']")
        page.wait_for_function("() => window.__edcTenantRace.putSeen === 1")
        assert page.get_attribute("#tenantPolicy", "aria-busy") == "true"
        assert _disabled(page, "#tenantPolicy button[type='submit']") is True
        assert _disabled(page, "#tenantPolicy button[data-action='get']") is True
        assert page.eval_on_selector(
            "#tenantPolicy input[name='tenant_id']", "el => el.readOnly"
        )
        assert page.eval_on_selector(
            "#tenantPolicy textarea[name='policy']", "el => el.readOnly"
        )
        page.evaluate("() => document.querySelector('#tenantPolicy').requestSubmit()")
        page.evaluate(
            "() => document.querySelector(\"#tenantPolicy button[type='submit']\").click()"
        )
        assert page.evaluate("() => window.__edcTenantRace.putSeen") == 1
        page.evaluate(
            "() => window.__edcTenantRace.resolvePut({updated: true, body: {ok: true}})"
        )
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('"updated": true') || t.includes('"updated":true');
            }"""
        )
        assert page.get_attribute("#tenantPolicy", "aria-busy") == "false"
        assert _disabled(page, "#tenantPolicy button[type='submit']") is False
        assert page.eval_on_selector(
            "#tenantPolicy input[name='tenant_id']", "el => el.readOnly"
        ) is False
        assert page.evaluate("() => window.__edcTenantRace.putSeen") == 1


def test_admin_browser_job_a_cannot_overwrite_job_b_including_late_error(browser) -> None:
    """Late A failure must not overwrite B even when transport ignores AbortSignal."""
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac",
        batch_status_by_job={
            "tfjob_b": {"job": {"job_id": "tfjob_b", "terminal": False, "status": "running-b"}}
        },
    ) as (page, counters):
        # `consumed` increments only when JS settles the deliberately late promise.
        page.evaluate(
            """() => {
              const originalFetch = window.fetch.bind(window);
              let resolveA;
              const lateA = new Promise((resolve) => { resolveA = resolve; });
              const resp = (status, body) => new Response(JSON.stringify(body), {
                status, headers: {'content-type': 'application/json'},
              });
              window.__edcLateA = {
                resolve: resolveA, seen: 0, consumed: 0, abortedWhilePending: false,
              };
              window.fetch = (input, init = {}) => {
                const url = String(input);
                if (!url.includes('/files/batch/tfjob_a')) return originalFetch(input, init);
                if (url.includes('/logs')) return Promise.resolve(resp(200, {logs: []}));
                if (url.includes('/outputs')) return Promise.resolve(resp(200, {files: []}));
                window.__edcLateA.seen += 1;
                const signal = init && init.signal;
                if (signal) {
                  if (signal.aborted) window.__edcLateA.abortedWhilePending = true;
                  else signal.addEventListener('abort', () => {
                    window.__edcLateA.abortedWhilePending = true;
                  });
                }
                return lateA.then((r) => {
                  window.__edcLateA.consumed += 1;
                  return resp(r.status, r.body);
                });
              };
            }"""
        )
        page.fill("#batchJobIdInput", "tfjob_a")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function("() => window.__edcLateA && window.__edcLateA.seen >= 1")
        page.fill("#batchJobIdInput", "tfjob_b")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('tfjob_b') && t.includes('running-b');
            }"""
        )
        page.wait_for_function("() => window.__edcLateA.abortedWhilePending === true")
        page.evaluate(
            """() => window.__edcLateA.resolve({
              status: 500, body: {detail: 'late failure for tfjob_a'},
            })"""
        )
        page.wait_for_function("() => window.__edcLateA.consumed >= 1")
        result = _result_json(page)
        assert result.get("job", {}).get("job_id") == "tfjob_b"
        dumped = json.dumps(result)
        assert "http_error" not in dumped and "tfjob_a" not in dumped
        assert page.evaluate("() => window.__edcLateA.consumed") >= 1
        assert counters["batch_status"] >= 1


def test_admin_browser_terminal_polling_stops(browser) -> None:
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac",
        batch_status_by_job={
            "tfjob_done": [
                {"job": {"job_id": "tfjob_done", "terminal": False, "status": "running"}},
                {"job": {"job_id": "tfjob_done", "terminal": True, "status": "succeeded"}},
            ]
        },
    ) as (page, counters):
        _install_poll_driver(page)
        page.fill("#batchJobIdInput", "tfjob_done")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('tfjob_done') && t.includes('running');
            }"""
        )
        assert counters["batch_status"] == 1
        page.wait_for_function("() => (window.__edcPoll?.schedules || 0) === 1")
        assert page.evaluate("() => window.__edcPoll.pending.length") == 1
        # Unrelated operator result must survive scheduled terminal poll.
        page.click("#tenantPolicy button[data-action='get']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('tenant_policy') && t.includes('standalone');
            }"""
        )
        unrelated = page.locator("#result").inner_text()
        _flush_one_poll(page)
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#batchStatus')?.textContent || '';
              return t.includes('tfjob_done') && t.includes('succeeded');
            }"""
        )
        assert page.locator("#result").inner_text() == unrelated
        assert "succeeded" not in page.locator("#result").inner_text()
        assert counters["batch_status"] == 2
        assert page.evaluate("() => window.__edcPoll.schedules") == 1
        assert page.evaluate("() => window.__edcPoll.pending.length") == 0


@pytest.mark.parametrize("status_code", [404, 403, 500])
def test_admin_browser_polling_http_error_stops_after_one_cycle(
    browser, status_code: int
) -> None:
    with admin_page(
        browser, scopes=FULL_SCOPES, ready="rbac", batch_error_status=status_code
    ) as (page, counters):
        _install_poll_driver(page)
        page.fill("#batchJobIdInput", f"tfjob_err_{status_code}")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function(
            f"""() => {{
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('http_error') && t.includes('{status_code}');
            }}"""
        )
        assert counters["batch_status"] == 1
        assert page.evaluate("() => window.__edcPoll.schedules || 0") == 0
        assert page.evaluate("() => (window.__edcPoll.pending || []).length") == 0
        result = _result_json(page)
        assert result["error"]["code"] == "http_error"
        assert result["error"]["status"] == status_code
        assert list(result.keys()) == ["error"]


@pytest.mark.parametrize(
    "scopes",
    [
        ["audit:read", "models:read", "translation:read"],
        [
            "audit:read",
            "models:read",
            "translation:read",
            "translation:submit",
            "tenant:policy:read",
        ],
        [
            "audit:read",
            "models:write",
            "models:read",
            "reviews:write",
            "tenant:policy:write",
            "tenant:policy:read",
            "translation:read",
        ],
        ["models:read", "translation:read", "audit:read"],
        FULL_SCOPES,
    ],
)
def test_admin_browser_scope_matrices(browser, scopes: list[str]) -> None:
    catalog_ready = "models:read" in scopes
    ready = "rbac_catalog" if catalog_ready else "rbac_catalog_error"
    with admin_page(browser, scopes=scopes, ready=ready) as (page, _):
        _assert_protected(page, scopes, catalog_ready=catalog_ready, meta=True)
        assert page.locator("#rbacStatus").get_attribute("data-state") == "ready"
        assert "Session scopes loaded" in page.locator("#rbacStatus").inner_text()


@pytest.mark.parametrize(
    "session",
    [
        {"status": "authenticated", "principal": {"subject": "x", "scopes": "not-a-list"}},
        403,
        500,
        "network",
    ],
    ids=["malformed-200", "http-403", "http-500", "network"],
)
def test_admin_browser_session_fail_closed(browser, session: Any) -> None:
    request_log: list[dict[str, str]] = []
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac_error",
        session=session,
        request_log=request_log,
    ) as (page, counters):
        assert counters["languages"] == 0
        assert not any(i["path"] == "/api/v1/translation/languages" for i in request_log)
        for selector in PROTECTED:
            assert _disabled(page, selector) is True, selector
        assert "fail-closed" in page.locator("#rbacStatus").inner_text().lower()


def test_admin_browser_aux_log_stale_a_cannot_overwrite_b(browser) -> None:
    """Delayed Full Log / Save / Download for A must not mutate B UI or download id."""
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac",
        batch_status_by_job={
            "tfjob_a": {"job": {"job_id": "tfjob_a", "terminal": True, "status": "succeeded-a"}},
            "tfjob_b": {"job": {"job_id": "tfjob_b", "terminal": True, "status": "succeeded-b"}},
        },
    ) as (page, _):
        page.evaluate(
            """() => {
              const originalFetch = window.fetch.bind(window);
              const respJson = (status, body) => new Response(JSON.stringify(body), {
                status, headers: {'content-type': 'application/json'},
              });
              const textWaits = [];
              const saveWaits = [];
              const state = {
                textSeen: 0, textConsumed: 0, saveSeen: 0, saveConsumed: 0, downloads: [],
                resolveNextText(text) {
                  const wait = textWaits.shift();
                  if (!wait) throw new Error('no pending text wait');
                  wait(text);
                },
                resolveNextSave(body) {
                  const wait = saveWaits.shift();
                  if (!wait) throw new Error('no pending save wait');
                  wait(body);
                },
              };
              window.__edcLateAux = state;
              state.lastSaveBody = null;
              const hold = (queue, seenKey, consumedKey, build) => {
                state[seenKey] += 1;
                return new Promise((resolveWait) => {
                  queue.push((value) => {
                    state[consumedKey] += 1;
                    resolveWait(build(value));
                  });
                });
              };
              HTMLAnchorElement.prototype.click = function() {
                state.downloads.push({download: this.download || '', href: this.href || ''});
              };
              window.fetch = (input, init = {}) => {
                const url = String(input);
                const method = String((init && init.method) || 'GET').toUpperCase();
                if (url.includes('/files/batch/tfjob_a/logs/text') && method === 'GET') {
                  return hold(textWaits, 'textSeen', 'textConsumed', (text) =>
                    new Response(text, {status: 200, headers: {'content-type': 'text/plain'}}));
                }
                if (url.includes('/files/batch/tfjob_a/logs/save') && method === 'POST') {
                  try {
                    state.lastSaveBody = JSON.parse(String((init && init.body) || '{}'));
                  } catch (_err) {
                    state.lastSaveBody = null;
                  }
                  return hold(saveWaits, 'saveSeen', 'saveConsumed', (body) => respJson(200, body));
                }
                return originalFetch(input, init);
              };
            }"""
        )

        def attach(job_id: str, status: str) -> None:
            page.fill("#batchJobIdInput", job_id)
            page.click("#batchFiles button[data-action='attach']")
            page.wait_for_function(
                f"""() => {{
                  const t = document.querySelector('#result')?.textContent || '';
                  return t.includes({json.dumps(job_id)}) && t.includes({json.dumps(status)});
                }}"""
            )

        # Full Log A delayed → Attach B → stale A must not rewrite B.
        attach("tfjob_a", "succeeded-a")
        page.click("#batchFiles button[data-action='full-log']")
        page.wait_for_function("() => window.__edcLateAux.textSeen === 1")
        attach("tfjob_b", "succeeded-b")
        b_log = page.locator("#batchLog").inner_text()
        page.evaluate("() => window.__edcLateAux.resolveNextText('STALE_A_FULL_LOG')")
        page.wait_for_function("() => window.__edcLateAux.textConsumed === 1")
        assert "STALE_A_FULL_LOG" not in page.locator("#batchLog").inner_text()
        assert page.locator("#batchLog").inner_text() == b_log
        result = _result_json(page)
        assert result.get("job", {}).get("job_id") == "tfjob_b"
        assert "STALE_A_FULL_LOG" not in json.dumps(result)
        assert "tfjob_a" not in json.dumps(result)

        # Save Log A delayed → Attach B → stale save must not overwrite Result.
        # Blank default Save Path must serialize JSON null (FE-004), not "".
        attach("tfjob_a", "succeeded-a")
        assert page.input_value("#batchFiles input[name='log_path']") == ""
        page.click("#batchFiles button[data-action='save-log']")
        page.wait_for_function("() => window.__edcLateAux.saveSeen === 1")
        save_body = page.evaluate("() => window.__edcLateAux.lastSaveBody")
        assert save_body == {"log_path": None}
        attach("tfjob_b", "succeeded-b")
        page.evaluate(
            "() => window.__edcLateAux.resolveNextSave({saved: true, job_id: 'tfjob_a', path: 'stale-a.log'})"
        )
        page.wait_for_function("() => window.__edcLateAux.saveConsumed === 1")
        result = _result_json(page)
        assert result.get("job", {}).get("job_id") == "tfjob_b"
        dumped = json.dumps(result)
        assert "stale-a.log" not in dumped and "tfjob_a" not in dumped

        # Download A delayed → Attach B → stale completion must not download as B.
        attach("tfjob_a", "succeeded-a")
        page.click("#batchFiles button[data-action='download-log']")
        page.wait_for_function("() => window.__edcLateAux.textSeen === 2")
        attach("tfjob_b", "succeeded-b")
        page.evaluate("() => window.__edcLateAux.resolveNextText('STALE_A_DOWNLOAD_BYTES')")
        page.wait_for_function("() => window.__edcLateAux.textConsumed === 2")
        downloads = page.evaluate("() => window.__edcLateAux.downloads")
        assert downloads == []
        result = _result_json(page)
        assert result.get("job", {}).get("job_id") == "tfjob_b"
        assert "STALE_A_DOWNLOAD_BYTES" not in json.dumps(result)


def test_admin_browser_blank_attach_retires_old_poll(browser) -> None:
    """Blank Attach retires prior generation/timer before the blank-ID error is shown."""
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac",
        batch_status_by_job={
            "tfjob_live": [
                {"job": {"job_id": "tfjob_live", "terminal": False, "status": "running"}},
                {"job": {"job_id": "tfjob_live", "terminal": True, "status": "should-not-apply"}},
            ]
        },
    ) as (page, counters):
        _install_poll_driver(page)
        page.fill("#batchJobIdInput", "tfjob_live")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('tfjob_live') && t.includes('running');
            }"""
        )
        page.wait_for_function("() => (window.__edcPoll?.schedules || 0) === 1")
        assert page.evaluate("() => window.__edcPoll.pending.length") == 1
        pre = counters["batch_status"]
        page.fill("#batchJobIdInput", "   ")
        page.click("#batchFiles button[data-action='attach']")
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('batch_job_id_required');
            }"""
        )
        assert page.evaluate("() => window.__edcPoll.pending.length") == 0
        assert page.evaluate("() => window.__edcPoll.schedules") == 1
        assert counters["batch_status"] == pre
        # Flushing a retired timer must not schedule further work or change Result.
        page.evaluate(
            """() => {
              // No pending poll should remain after blank Attach retires generation.
              if ((window.__edcPoll.pending || []).length) {
                const t = window.__edcPoll.pending.shift();
                t.fn();
              }
            }"""
        )
        assert _result_json(page)["error"]["code"] == "batch_job_id_required"
        assert counters["batch_status"] == pre
        assert page.evaluate("() => window.__edcPoll.schedules") == 1


def test_admin_browser_batch_start_single_flight(browser) -> None:
    """Held Start blocks duplicate POST and Attach/Refresh activation; then recovers."""
    with admin_page(
        browser,
        scopes=FULL_SCOPES,
        ready="rbac_catalog",
        batch_status_by_job={
            "tfjob_started": {
                "job": {"job_id": "tfjob_started", "terminal": True, "status": "queued-ok"}
            }
        },
    ) as (page, _):
        page.evaluate(
            """() => {
              const originalFetch = window.fetch.bind(window);
              let resolveStart;
              const held = new Promise((resolve) => { resolveStart = resolve; });
              window.__edcHeldStart = {resolve: resolveStart, posts: 0};
              window.fetch = (input, init = {}) => {
                const url = String(input);
                const method = String((init && init.method) || 'GET').toUpperCase();
                // Exact batch create path only (not /files/batch/{id}/...).
                if (url.endsWith('/files/batch') && method === 'POST') {
                  window.__edcHeldStart.posts += 1;
                  return held.then((body) => new Response(JSON.stringify(body), {
                    status: 200, headers: {'content-type': 'application/json'},
                  }));
                }
                return originalFetch(input, init);
              };
            }"""
        )
        page.click("#batchFiles button[type='submit']")
        page.wait_for_function("() => window.__edcHeldStart.posts === 1")
        assert page.get_attribute("#batchFiles", "aria-busy") == "true"
        assert _disabled(page, "#batchFiles button[type='submit']") is True
        assert _disabled(page, "#batchFiles button[data-action='attach']") is True
        assert _disabled(page, "#batchFiles button[data-action='refresh']") is True
        # Full Log remains gated only by RBAC/catalog, not Start single-flight.
        assert _disabled(page, "#batchFiles button[data-action='full-log']") is False

        page.evaluate("() => document.querySelector('#batchFiles').requestSubmit()")
        page.fill("#batchJobIdInput", "tfjob_orphan")
        page.evaluate(
            "() => document.querySelector(\"#batchFiles button[data-action='attach']\").click()"
        )
        page.evaluate(
            "() => document.querySelector(\"#batchFiles button[data-action='refresh']\").click()"
        )
        assert page.evaluate("() => window.__edcHeldStart.posts") == 1
        assert "tfjob_orphan" not in (page.locator("#result").inner_text() or "")

        page.evaluate(
            """() => window.__edcHeldStart.resolve({
              job: {job_id: 'tfjob_started', terminal: false, status: 'queued'},
            })"""
        )
        page.wait_for_function(
            """() => {
              const t = document.querySelector('#result')?.textContent || '';
              return t.includes('tfjob_started') && t.includes('queued-ok');
            }"""
        )
        assert page.get_attribute("#batchFiles", "aria-busy") == "false"
        assert _disabled(page, "#batchFiles button[type='submit']") is False
        assert _disabled(page, "#batchFiles button[data-action='attach']") is False
        assert _disabled(page, "#batchFiles button[data-action='refresh']") is False
        assert page.input_value("#batchJobIdInput") == "tfjob_started"
        assert page.evaluate("() => window.__edcHeldStart.posts") == 1


def test_admin_html_portable_public_path_defaults() -> None:
    html = ADMIN_HTML.read_text(encoding="utf-8")
    assert 'name="source_path" value="./examples/text-batch-input"' in html
    assert 'name="output_dir" value="./out/text-batch-output"' in html
    assert 'name="log_path" value=""' in html
    assert 'name="root" value=""' in html
    assert "blank = service chooses job output log" in html
    assert "configured allowlisted roots" in html
    assert "D:\\GITHUB" not in html
    assert "D:/GITHUB" not in html


def test_admin_html_keeps_glossary_approved_false_contract() -> None:
    html = ADMIN_HTML.read_text(encoding="utf-8")
    assert "data.approved = false;" in html
    assert "data.approved = true;" not in html and "approved: true" not in html
    assert "role-based admin controls" not in html
    for needle in (
        "suppressGlobalError",
        "bootstrapSessionScopes",
        "data-requires-scopes",
        "principal.scopes",
        'data-requires-scopes="models:read translation:submit translation:read"',
        'data-requires-scopes="models:read translation:submit"',
        'data-requires-scopes="models:read translation:read"',
        'data-requires-scopes="models:read"',
        'data-requires-any-scopes="translation:submit tenant:policy:write"',
        "principal lacks models:read",
        "beginBatchAuxiliary",
        "batchStartPending",
        "isCurrentBatchAuxiliary",
        "beginTenantIntent",
        "tenantPutPending",
        "updateSharedResult",
        "log_path: logPath",
    ):
        assert needle in html
    assert "rawLogPath ? rawLogPath : null" in html
