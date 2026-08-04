---
schema_version: "1.0"
lane_id: "lane-translation-swarm-validation"
lane_goal_ref: "out/lane-goal.yaml"
plan_sha: "0000000000000000000000000000000000000000000000000000000000000000"
charter_sha: "0000000000000000000000000000000000000000000000000000000000000000"
written_at_iso8601: "2026-05-13T16:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
lane_classification: "sidecar_validation"
parent_lane_id: "lane-orchestrator-v34"
sidecar_purpose: "tbd"
phases:
  - id: "phase-1"
    intent: "Run translation swarm."
    acceptance:
      - "tests/test_swarm.py exits 0"
    punchlist:
      - id: "P1-001"
        text: "Wire swarm."
        status: "open"
non_goals:
  - "Re-implement the engine."
false_stop_conditions:
  - "Sidecar PR scores 100."
sticky_caveats: []
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open next sidecar PR."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Drift fixture -- sidecar_purpose 3 chars (< 30 minLength)

The `sidecar_purpose: "tbd"` MUST be rejected by the schema's
`minLength: 30` constraint -- a sidecar that cannot articulate its
purpose in one sentence has no charter.
