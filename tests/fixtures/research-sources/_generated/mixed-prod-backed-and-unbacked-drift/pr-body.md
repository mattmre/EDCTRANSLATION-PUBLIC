## 1. Goal

Declared research sources:

```research-sources
sources:
  - source_id: src-vendor-3
    source_tier: vendor-doc
    source_url: https://docs.example-vendor.com/v3/api
    accessed_iso8601: 2026-05-15T12:00:00.000Z
    citation_summary: Vendor API v3 documentation
  - source_id: src-blog-3
    source_tier: blog-post
    source_url: https://example.dev/blog/v3-tips
    accessed_iso8601: 2026-05-15T12:00:00.000Z
    citation_summary: Blog post about API v3 deployment tricks
claims:
  - claim_id: claim-prod-8
    evidence_tier: operator-approved-release
    claim_summary: V3 happy path matches vendor doc
    backed_by:
      - src-vendor-3
  - claim_id: claim-prod-9
    evidence_tier: production-like-sanitized
    claim_summary: V3 deployment trick from blog post
    backed_by:
      - src-blog-3
```
