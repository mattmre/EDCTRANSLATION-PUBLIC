---
schema_version: "1.0"
lane_id: "lane-orchestrator-v34"
lane_goal_ref: "out/lane-goal.yaml"
plan_sha: "0000000000000000000000000000000000000000000000000000000000000000"
charter_sha: "0000000000000000000000000000000000000000000000000000000000000000"
written_at_iso8601: "2026-05-13T08:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
lane_classification: "parent"
parent_lane_id: "lane-something-else"
phases:
  - id: "phase-1"
    intent: "Run orchestrator."
    acceptance:
      - "tests/test_orchestrator.py exits 0"
    punchlist:
      - id: "P1-001"
        text: "Wire orchestrator."
        status: "open"
non_goals:
  - "Re-implement engine."
false_stop_conditions:
  - "Parent PR scores 100."
sticky_caveats: []
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open next PR."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Drift fixture -- parent classification with parent_lane_id field

The `lane_classification: parent` branch MUST REJECT `parent_lane_id`
or `sidecar_purpose` (a parent has no parent of its own; declaring one
is L4 sidecar-as-parent confusion).
