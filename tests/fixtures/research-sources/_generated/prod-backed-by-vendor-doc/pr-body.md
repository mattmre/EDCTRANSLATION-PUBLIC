## 1. Goal

Declared research sources:

```research-sources
sources:
  - source_id: src-vendor-1
    source_tier: vendor-doc
    source_url: https://docs.example-vendor.com/v1/api
    accessed_iso8601: 2026-05-15T12:00:00.000Z
    citation_summary: Vendor API contract for the production endpoint
claims:
  - claim_id: claim-prod-1
    evidence_tier: production-like-sanitized
    claim_summary: Production endpoint returns 200 per vendor spec
    backed_by:
      - src-vendor-1
```
