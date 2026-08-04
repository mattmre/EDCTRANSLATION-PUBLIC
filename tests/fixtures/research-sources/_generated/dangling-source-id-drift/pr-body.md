## 1. Goal

Declared research sources:

```research-sources
sources:
  - source_id: src-vendor-2
    source_tier: vendor-doc
    source_url: https://docs.example-vendor.com/v2/api
    accessed_iso8601: 2026-05-15T12:00:00.000Z
    citation_summary: Vendor API v2 documentation
claims:
  - claim_id: claim-prod-7
    evidence_tier: production-like-sanitized
    claim_summary: API v2 returns expected payload per vendor docs
    backed_by:
      - src-vendor-2
      - src-missing-99
```
