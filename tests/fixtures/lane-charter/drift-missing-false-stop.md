---
schema_version: "1.0"
lane_id: "lane-translation-engine-v2"
lane_goal_ref: "out/lane-goal.yaml"
plan_sha: "0000000000000000000000000000000000000000000000000000000000000000"
charter_sha: "0000000000000000000000000000000000000000000000000000000000000000"
written_at_iso8601: "2026-05-13T08:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
phases:
  - id: "phase-1"
    intent: "Local-mock validator skeleton."
    acceptance:
      - "tests/test_validator_skeleton.py exits 0"
    punchlist: []
non_goals:
  - "Implement orchestrator program (lives in OCR_LOCAL per architecture §5.4)."
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open the next pr_index in lane-plan.yaml."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Lane charter -- planted-drift: missing false_stop_conditions

The `false_stop_conditions:` key is omitted entirely. Schema rejects at R62a
because the key is in `required`; this fixture exercises the missing-required-
field path of R62a (vs. drift-empty-phases.md which exercises the empty-array
path of R62a + R62b).
