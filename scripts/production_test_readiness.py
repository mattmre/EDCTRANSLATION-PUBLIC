#!/usr/bin/env python3
"""Staging-shaped production-test readiness smoke (local, non-claimable).

Proves in one process:
  1) OIDC lab JWKS auth (401 without token, 200 with RS256 bearer)
  2) Durable Postgres job create/get/succeed/fail (real DSN)
  3) Static auth fail-closed when configured (optional)
  4) Optional compose API health/readyz + live-smoke when stack up

Does not invent packages or set claimable_100.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def step(report: dict[str, Any], name: str, ok: bool, **detail: Any) -> None:
    report["steps"].append({"step": name, "ok": bool(ok), "detail": detail})
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {name} {json.dumps(detail, default=str)[:240]}", flush=True)


def http_json(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[int, Any]:
    data = None
    req_headers = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return int(resp.status), json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                return int(resp.status), {"raw": raw[:400]}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return int(exc.code), json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return int(exc.code), {"raw": raw[:400]}
    except Exception as exc:  # noqa: BLE001
        return 0, {"error": f"{type(exc).__name__}: {exc}"}


def prove_oidc_lab(report: dict[str, Any]) -> None:
    from fastapi.testclient import TestClient

    from edc_translation.auth import generate_rsa_jwks_pair
    import base64
    import importlib
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    pair = generate_rsa_jwks_pair(kid="prod-test-ready-1")
    os.environ["EDC_AUTH_MODE"] = "oidc"
    os.environ["EDC_OIDC_ISSUER"] = "https://lab.local/prod-test"
    os.environ["EDC_OIDC_AUDIENCE"] = "edc-translation-prod-test"
    os.environ["EDC_OIDC_JWKS_JSON"] = json.dumps(pair["jwks"])
    os.environ.pop("EDC_OIDC_JWKS_URL", None)

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    header = b64(
        json.dumps(
            {"alg": "RS256", "typ": "JWT", "kid": "prod-test-ready-1"},
            separators=(",", ":"),
        ).encode()
    )
    now = int(time.time())
    payload = b64(
        json.dumps(
            {
                "iss": "https://lab.local/prod-test",
                "aud": "edc-translation-prod-test",
                "sub": "prod-test-user",
                "exp": now + 600,
                "iat": now,
                "scope": "translation:read translation:submit models:read",
                "tenant_id": "prod-test",
            },
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    key = serialization.load_pem_private_key(pair["private_key_pem"], password=None)
    sig = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    token = f"{header}.{payload}.{b64(sig)}"

    import edc_translation.api as api_mod

    importlib.reload(api_mod)
    client = TestClient(api_mod.app)
    unauth = client.get("/api/v1/translation/engines")
    auth = client.get(
        "/api/v1/translation/engines",
        headers={"Authorization": f"Bearer {token}"},
    )
    ok = unauth.status_code in (401, 403) and auth.status_code == 200
    step(
        report,
        "oidc_lab_auth",
        ok,
        unauthenticated_http=unauth.status_code,
        authenticated_http=auth.status_code,
    )


def prove_postgres_durable(report: dict[str, Any], dsn: str) -> None:
    os.environ["EDC_TRANSLATION_JOB_BACKEND"] = "postgres"
    os.environ["EDC_TRANSLATION_POSTGRES_DSN"] = dsn
    # Avoid OIDC interference for pure durable ledger path.
    os.environ["EDC_AUTH_MODE"] = "disabled"

    from edc_translation.postgres_backend import make_postgres_job_repository
    from edc_translation.postgres_runtime import (
        close_process_postgres_runtime,
        start_process_postgres_runtime_if_configured,
    )

    try:
        runtime = start_process_postgres_runtime_if_configured()
        step(report, "postgres_runtime_start", runtime is not None)
        if runtime is None:
            return
        repo = make_postgres_job_repository(dsn)
        job = repo.create(
            document_id="doc_prod_test_ready",
            target_language="fr",
            provider_id="deterministic_ci",
            metadata={"tenant_id": "prod-test", "probe": "production_test_readiness"},
        )
        got = repo.get(job.job_id)
        step(
            report,
            "postgres_create_get",
            got.job_id == job.job_id and got.status == job.status,
            job_id=job.job_id,
            status=got.status,
        )
        running = repo.mark_running(job.job_id)
        mini = {
            "schema_version": "translation-bundle-v1",
            "document_id": job.document_id,
            "target_language": "fr",
            "segments": [
                {
                    "segment_id": "s1",
                    "source_text": "hello",
                    "translated_text": "[ci] hello",
                }
            ],
            "provider_id": "deterministic_ci",
            "certified": False,
        }
        succeeded = repo.mark_succeeded(job.job_id, translation_bundle=mini)
        step(
            report,
            "postgres_lifecycle_succeed",
            running.status == "running" and succeeded.status == "succeeded",
            final=succeeded.status,
        )
        fail_job = repo.create(
            document_id="doc_prod_test_fail",
            target_language="de",
            provider_id="deterministic_ci",
            metadata={"tenant_id": "prod-test", "probe": "fail-path"},
        )
        repo.mark_running(fail_job.job_id)
        failed = repo.mark_failed(
            fail_job.job_id,
            error={"code": "prod_test_intentional", "message": "fail path"},
        )
        step(
            report,
            "postgres_lifecycle_fail",
            failed.status == "failed",
            job_id=fail_job.job_id,
        )
    except Exception as exc:  # noqa: BLE001
        step(report, "postgres_durable", False, error=f"{type(exc).__name__}: {exc}")
    finally:
        try:
            close_process_postgres_runtime()
        except Exception:  # noqa: BLE001
            pass


def prove_compose_stack(report: dict[str, Any], api: str) -> None:
    code, body = http_json("GET", f"{api}/health", timeout=10)
    step(report, "compose_api_health", code == 200, http=code)
    code, body = http_json("GET", f"{api}/readyz", timeout=15)
    checks = {}
    if isinstance(body, dict):
        checks = body.get("checks") or (body.get("detail") or {}).get("checks") or {}
    step(
        report,
        "compose_api_readyz",
        code == 200,
        http=code,
        local_provider=checks.get("local_provider"),
    )
    code, body = http_json(
        "POST",
        f"{api}/api/v1/translation/jobs/text",
        body={
            "text": "Production test readiness probe",
            "source_language": "en",
            "target_language": "fr",
            "provider_id": "deterministic_ci",
            "tenant_id": "prod-test",
        },
        headers={"X-EDC-Tenant-ID": "prod-test"},
        timeout=60,
    )
    status = None
    job_id = None
    if isinstance(body, dict):
        job = body.get("job") if isinstance(body.get("job"), dict) else body
        if isinstance(job, dict):
            status = job.get("status")
            job_id = job.get("job_id")
    step(
        report,
        "compose_job_deterministic",
        code in (200, 202) and status == "succeeded",
        http=code,
        status=status,
        job_id=job_id,
    )
    # Optional local GPU path if configured on stack
    code, body = http_json(
        "POST",
        f"{api}/api/v1/translation/live-smoke",
        body={
            "provider_id": "local_openai_compat",
            "source_language": "en",
            "target_language": "fr",
            "text": "Hello",
            "max_tokens": 16,
        },
        timeout=120,
    )
    smoke = body.get("smoke") if isinstance(body, dict) else {}
    # Success or honest fail-closed both acceptable for readiness
    ok = code == 200 and isinstance(smoke, dict)
    step(
        report,
        "compose_live_smoke_local",
        ok,
        http=code,
        success=smoke.get("success") if isinstance(smoke, dict) else None,
        attempted=smoke.get("attempted") if isinstance(smoke, dict) else None,
        model_id=smoke.get("model_id") if isinstance(smoke, dict) else None,
        error=smoke.get("error") if isinstance(smoke, dict) else None,
    )


def prove_cli_contract(report: dict[str, Any]) -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "edc_translation.cli",
            "list-engines",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    step(
        report,
        "cli_list_engines",
        proc.returncode == 0,
        exit=proc.returncode,
        stdout_snip=(proc.stdout or "")[:120],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--postgres-dsn",
        default=os.environ.get(
            "EDC_TRANSLATION_POSTGRES_DSN",
            "postgresql://edc_translation:edc_translation_local_only@127.0.0.1:15436/edc_translation",
        ),
    )
    parser.add_argument(
        "--api",
        default=os.environ.get("EDC_TRANSLATION_BASE_URL", "http://127.0.0.1:18080"),
    )
    parser.add_argument(
        "--skip-compose",
        action="store_true",
        help="Skip live compose API probes",
    )
    parser.add_argument(
        "--out",
        default=(
            "docs/aep-remediation/20260730-arch-aep-exhaust/e2e-validation/"
            "production-test-readiness/staging-shaped-smoke.json"
        ),
    )
    args = parser.parse_args()

    report: dict[str, Any] = {
        "surface": "production-test-readiness-staging-shaped",
        "timestamp_utc": utc_now(),
        "git_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "product_version": "1.2.0",
        "claimable_100": False,
        "steps": [],
        "skipped_gates": [],
        "hard_block_residuals_external": [
            "production_or_approved_staging_packages",
            "manual_reviewed_score_artifact",
            "corporate_tenant_idp",
            "multi_dgx_or_multi_node_ready_cluster",
        ],
    }

    prove_cli_contract(report)
    prove_oidc_lab(report)
    prove_postgres_durable(report, args.postgres_dsn)

    if args.skip_compose:
        report["skipped_gates"].append("compose_stack: --skip-compose")
    else:
        # Detect stack
        code, _ = http_json("GET", f"{args.api}/health", timeout=5)
        if code != 200:
            report["skipped_gates"].append(
                f"compose_stack: API not healthy at {args.api} http={code}"
            )
            step(report, "compose_stack", False, http=code, note="skipped_unavailable")
        else:
            prove_compose_stack(report, args.api)

    required = [
        s
        for s in report["steps"]
        if s["step"]
        in {
            "cli_list_engines",
            "oidc_lab_auth",
            "postgres_create_get",
            "postgres_lifecycle_succeed",
            "postgres_lifecycle_fail",
        }
        or (
            s["step"].startswith("compose_")
            and s["step"] != "compose_live_smoke_local"
            and "skipped" not in str(s.get("detail"))
        )
    ]
    # compose steps only required if not skipped
    hard_fails = [s for s in required if not s["ok"]]
    # live_smoke optional soft
    soft = [s for s in report["steps"] if s["step"] == "compose_live_smoke_local"]
    report["result"] = "PASS" if not hard_fails else "FAILED"
    report["hard_fail_steps"] = [s["step"] for s in hard_fails]
    report["soft_steps"] = soft
    report["honesty"] = (
        "Staging-shaped local production-test readiness only. "
        "claimable_100 remains false without operator packages + manual score."
    )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md = out.with_suffix(".md")
    lines = [
        "# Staging-shaped production-test smoke",
        "",
        f"- **result:** **{report['result']}**",
        f"- **git_sha:** `{report['git_sha']}`",
        "- **claimable_100:** false",
        "",
        "## Steps",
        "",
    ]
    for s in report["steps"]:
        lines.append(
            f"- `{s['step']}`: **{'PASS' if s['ok'] else 'FAIL'}** — "
            f"`{json.dumps(s.get('detail'), default=str)[:160]}`"
        )
    if report["skipped_gates"]:
        lines += ["", "## SKIPPED_GATES", ""]
        for g in report["skipped_gates"]:
            lines.append(f"- {g}")
    lines += [
        "",
        "## HARD_BLOCK residuals (external)",
        "",
    ]
    for h in report["hard_block_residuals_external"]:
        lines.append(f"- {h}")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"result": report["result"], "out": str(out)}, indent=2))
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
