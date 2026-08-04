## 1. Goal

Declared external decisions:

```external-decisions
decisions:
  - decision_kind: dependency-license-accept
    match_value: requests
    spdx_id: MIT
  - decision_kind: paid-api-call
    match_value: api.openai.example.com
    estimated_cost_usd: 1.0
    approval_ref: docs/approvals/2026-05-15-openai.md#L1
  - decision_kind: network-egress-new-host
    match_value: cdn.example.org
```
