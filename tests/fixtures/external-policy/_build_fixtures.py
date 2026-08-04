#!/usr/bin/env python3
"""tests/fixtures/external-policy/_build_fixtures.py -- generate the
canonical scenario tree for the issue #47 (cluster G 2/3) external
policy gate.

The canonical Python records are the source of truth; the on-disk
artifacts under `_generated/` (one policy YAML + one PR-body MD per
scenario) are derived. The gate (`scripts/check_external_policy.py`)
reads each scenario's policy + body at runtime and emits a JSONL
report that the tests compare against the expected counts.

Mirrors the issue #8 (workspace_hygiene) fixture-builder pattern.
Tests' conftest.py invokes `build_all_fixtures()` once per session.

The build is idempotent: when the on-disk content already matches the
canonical Python records, nothing is written.

Run standalone to regenerate:

    python tests/fixtures/external-policy/_build_fixtures.py
"""

from __future__ import annotations

import json
from pathlib import Path


_FIXTURE_DIR = Path(__file__).resolve().parent
_GENERATED_DIR = _FIXTURE_DIR / "_generated"


# Canonical reference policy used by every scenario unless overridden.
_BASE_POLICY = """schema_version: "1"

network:
  egress_mode: denylist
  allowlist_hosts: []
  denylist_hosts:
    - "*.example-paid-api.com"
    - "*.invoice-tracker.example.com"
  warn_on_new_host: true

cost:
  per_run_usd_cap: 5.00
  paid_api_requires_approval: true
  free_quota_warn_pct: 80

license:
  acceptlist_spdx:
    - MIT
    - Apache-2.0
    - BSD-2-Clause
    - BSD-3-Clause
    - ISC
  denylist_spdx:
    - AGPL-3.0
    - SSPL-1.0
    - BUSL-1.1
    - Commons-Clause
  model_license_requires_approval: true
  dataset_license_requires_approval: true

exceptions: []
"""


_ALLOWLIST_POLICY = """schema_version: "1"

network:
  egress_mode: allowlist
  allowlist_hosts:
    - "pypi.org"
    - "*.githubusercontent.com"
  denylist_hosts: []
  warn_on_new_host: true

cost:
  per_run_usd_cap: 5.00
  paid_api_requires_approval: true
  free_quota_warn_pct: 80

license:
  acceptlist_spdx:
    - MIT
    - Apache-2.0
  denylist_spdx:
    - AGPL-3.0
  model_license_requires_approval: true
  dataset_license_requires_approval: true

exceptions: []
"""


_EXCEPTION_POLICY = """schema_version: "1"

network:
  egress_mode: denylist
  allowlist_hosts: []
  denylist_hosts:
    - "api.paid.example.com"
  warn_on_new_host: true

cost:
  per_run_usd_cap: 5.00
  paid_api_requires_approval: true
  free_quota_warn_pct: 80

license:
  acceptlist_spdx:
    - MIT
  denylist_spdx:
    - AGPL-3.0
  model_license_requires_approval: true
  dataset_license_requires_approval: true

exceptions:
  - decision_kind: paid-api-call
    match_value: api.paid.example.com
    approval_ref: docs/approvals/2026-05-15-paid-api.md#L1
    expires_iso8601: 2026-12-31T23:59:59.000Z
"""


def _body_no_decisions() -> str:
    return (
        "## 1. Goal\n\nNo external decisions in this PR.\n"
    )


def _body_with(decisions_yaml: str) -> str:
    return (
        "## 1. Goal\n\nDeclared external decisions:\n\n"
        "```external-decisions\n"
        f"decisions:\n{decisions_yaml}"
        "```\n"
    )


def _decision_yaml(
    *,
    kind: str,
    match: str,
    cost: float | None = None,
    approval_ref: str | None = None,
    spdx: str | None = None,
) -> str:
    out = f"  - decision_kind: {kind}\n"
    out += f"    match_value: {match}\n"
    if cost is not None:
        out += f"    estimated_cost_usd: {cost}\n"
    if approval_ref is not None:
        out += f"    approval_ref: {approval_ref}\n"
    if spdx is not None:
        out += f"    spdx_id: {spdx}\n"
    return out


# Canonical scenario catalog. Each entry mirrors one row in the plan's
# expected-fixture table. `expected_decisions_count`,
# `expected_deny_total`, `expected_require_approval_total`, and
# `expected_cost_usd_total` document what the gate MUST emit when run
# against this scenario; the tests assert against these values.
SCENARIOS: list[dict] = [
    {
        "name": "clean-no-decisions",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_no_decisions(),
        "expected_decisions_count": 0,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "single-allow-mit-license",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="dependency-license-accept",
                match="requests",
                spdx="MIT",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "single-deny-agpl-license",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="dependency-license-accept",
                match="some-pkg",
                spdx="AGPL-3.0",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 1,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "paid-api-without-approval",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="paid-api-call",
                match="api.openai.example.com",
                cost=0.01,
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 1,
        "expected_cost_usd_total": 0.01,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "paid-api-with-approval",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="paid-api-call",
                match="api.openai.example.com",
                cost=0.01,
                approval_ref="docs/approvals/2026-05-15-openai.md#L1",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.01,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "cost-cap-breached",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="paid-api-call",
                match="api.expensive.example.com",
                cost=10.50,
                approval_ref="docs/approvals/2026-05-15-expensive.md#L1",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 10.50,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "egress-allowlist-allow",
        "policy_yaml": _ALLOWLIST_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="network-egress-new-host",
                match="pypi.org",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "egress-allowlist-deny",
        "policy_yaml": _ALLOWLIST_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="network-egress-new-host",
                match="cdn.unknown.example.com",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 1,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "egress-denylist-warn",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="network-egress-new-host",
                match="cdn.example.org",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "egress-denylist-deny",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="network-egress-new-host",
                match="api.example-paid-api.com",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 1,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "model-license-requires-approval",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="model-license-accept",
                match="llama-2-7b",
                spdx="LLaMA-2-Community",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 1,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "FAIL",
    },
    {
        "name": "model-license-with-approval",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="model-license-accept",
                match="llama-2-7b",
                spdx="LLaMA-2-Community",
                approval_ref="docs/approvals/2026-05-15-llama2.md#L1",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "operator-exception-overrides",
        "policy_yaml": _EXCEPTION_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="paid-api-call",
                match="api.paid.example.com",
                cost=0.50,
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.50,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "free-public-download-allow",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="free-public-download",
                match="huggingface.co/bert-base-uncased",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "cloud-service-warn",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="cloud-service-invocation",
                match="aws-s3-list",
            )
        ),
        "expected_decisions_count": 1,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "mixed-realistic",
        "policy_yaml": _BASE_POLICY,
        "body_md": _body_with(
            _decision_yaml(
                kind="dependency-license-accept",
                match="requests",
                spdx="MIT",
            )
            + _decision_yaml(
                kind="paid-api-call",
                match="api.openai.example.com",
                cost=1.00,
                approval_ref="docs/approvals/2026-05-15-openai.md#L1",
            )
            + _decision_yaml(
                kind="network-egress-new-host",
                match="cdn.example.org",
            )
        ),
        "expected_decisions_count": 3,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 1.00,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
    {
        "name": "corrupt-fixture-unparseable-body",
        "policy_yaml": _BASE_POLICY,
        # Malformed fenced block: missing closing fence.
        "body_md": (
            "## 1. Goal\n\n"
            "```external-decisions\n"
            "decisions:\n"
            "  - decision_kind: paid-api-call\n"
            "    match_value: api.broken\n"
            "      malformed indent\n"
            # No closing fence!
        ),
        # Without closing fence the block is silently skipped; result
        # is zero decisions.
        "expected_decisions_count": 0,
        "expected_deny_total": 0,
        "expected_require_approval_total": 0,
        "expected_cost_usd_total": 0.0,
        "expected_exit_code": 0,
        "r74c_outcome": "PASS",
    },
]


def _write_if_changed(path: Path, content: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return False
    path.write_bytes(content)
    return True


def _materialise_scenario(scenario: dict) -> list[Path]:
    written: list[Path] = []
    scenario_dir = _GENERATED_DIR / scenario["name"]
    scenario_dir.mkdir(parents=True, exist_ok=True)
    policy_path = scenario_dir / "external-policy-gates.yaml"
    body_path = scenario_dir / "pr-body.md"
    if _write_if_changed(
        policy_path, scenario["policy_yaml"].encode("utf-8")
    ):
        written.append(policy_path)
    if _write_if_changed(
        body_path, scenario["body_md"].encode("utf-8")
    ):
        written.append(body_path)
    return written


def build_all_fixtures() -> list[Path]:
    """Render every scenario's policy + body under
    `_generated/<scenario_name>/` AND emit `_generated/scenarios.json`
    summarising the catalog.

    Returns the list of paths actually written (empty when the on-disk
    content already matches the canonical records).
    """
    written: list[Path] = []
    for scenario in SCENARIOS:
        written.extend(_materialise_scenario(scenario))

    summary = {
        "schema_version": "1.0",
        "source": (
            "tests/fixtures/external-policy/_build_fixtures.py"
        ),
        "scenarios": [
            {
                "name": s["name"],
                "expected_decisions_count": s["expected_decisions_count"],
                "expected_deny_total": s["expected_deny_total"],
                "expected_require_approval_total":
                    s["expected_require_approval_total"],
                "expected_cost_usd_total": s["expected_cost_usd_total"],
                "expected_exit_code": s["expected_exit_code"],
                "r74c_outcome": s["r74c_outcome"],
            }
            for s in SCENARIOS
        ],
    }
    summary_text = (
        json.dumps(
            summary, sort_keys=True, indent=2, ensure_ascii=False
        )
        + "\n"
    )
    summary_path = _GENERATED_DIR / "scenarios.json"
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if not summary_path.exists() or (
        summary_path.read_text(encoding="utf-8") != summary_text
    ):
        summary_path.write_text(summary_text, encoding="utf-8")
        written.append(summary_path)
    return written


def scenario_names() -> list[str]:
    """Return the closed set of scenario names in canonical order.

    Used by the parity validators in validate_v33_schema_drift.py to
    cross-check against the canonical Python records.
    """
    return [s["name"] for s in SCENARIOS]


def decision_kind_names() -> list[str]:
    """Return the closed set of decision kinds in canonical order.

    Used by the parity validators to cross-check against
    enums/external-policy-decision-kinds.txt. Tokens are lowercase
    kebab-case to match the v3.5 enum house style.
    """
    return [
        "paid-api-call",
        "free-public-download",
        "cloud-service-invocation",
        "dependency-license-accept",
        "model-license-accept",
        "dataset-license-accept",
        "network-egress-new-host",
        "operator-approved-exception",
    ]


def decision_outcome_names() -> list[str]:
    """Return the closed set of decision outcomes in canonical order."""
    return ["allow", "deny", "require-approval", "warn"]


def egress_mode_names() -> list[str]:
    """Return the closed set of network egress modes in canonical order.

    Used by the parity validators to cross-check against
    enums/network-egress-modes.txt.
    """
    return ["denylist", "allowlist", "unrestricted"]


def expectation_for(scenario_name: str) -> dict | None:
    for s in SCENARIOS:
        if s["name"] == scenario_name:
            return dict(s)
    return None


if __name__ == "__main__":
    written = build_all_fixtures()
    if written:
        for p in written:
            print(f"wrote {p}")
    else:
        print("all external-policy fixtures already up to date")
