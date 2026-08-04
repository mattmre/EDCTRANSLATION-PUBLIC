## 1. Goal

Declared research sources:

```research-sources
sources:
  - source_id: src-paper-1
    source_tier: peer-reviewed
    source_url: https://doi.example.org/10.1145/example
    accessed_iso8601: 2026-05-15T12:00:00.000Z
    citation_summary: Peer-reviewed study of CRC32 collision behaviour
claims:
  - claim_id: claim-prod-3
    evidence_tier: human-curated-corpus
    claim_summary: CRC32 collision rate matches peer-reviewed study
    backed_by:
      - src-paper-1
```
