---
schema_version: "1.0"
parent_lane_id: "lane-orchestrator-v34"
sidecar_lane_id: "lane-translation-swarm-validation"
written_at_iso8601: "2026-05-13T20:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
sidecar_outcome_summary: |
  Captured 7 BHS-rulebook gaps as GitHub issues; surfaced carried-debt
  rows; no parent-scope changes here.
sidecar_charter_close_sha: "ZZZZ000000000000000000000000000000000000000000000000000000000000"
parent_charter_sha_at_fork: "1111111111111111111111111111111111111111111111111111111111111111"
issues_for_parent_to_address:
  - "BHS issue #42"
exact_resumption_action: |
  Re-enter parent at phase-3 pr_index=4 (orchestrator merge_authority
  block). Apply resolutions before proceeding.
sidecar_outcome_changes_parent_scope: false
---

# Parent resumption packet -- drift fixture (sha mismatch)

This fixture has a non-hex `sidecar_charter_close_sha` ("ZZZZ..."). The
schema's `pattern: ^[0-9a-f]{64}$` MUST reject it. R68 surfaces this
as F11 (artifact-corruption) class.
