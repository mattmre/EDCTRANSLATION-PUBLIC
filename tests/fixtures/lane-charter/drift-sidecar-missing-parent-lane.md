---
schema_version: "1.0"
lane_id: "lane-translation-swarm-validation"
lane_goal_ref: "out/lane-goal.yaml"
plan_sha: "0000000000000000000000000000000000000000000000000000000000000000"
charter_sha: "0000000000000000000000000000000000000000000000000000000000000000"
written_at_iso8601: "2026-05-13T16:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
lane_classification: "sidecar_validation"
sidecar_purpose: "Validate translation-swarm pipeline against OCR_LOCAL corpus, capturing every BHS-rulebook gap as a GitHub issue."
phases:
  - id: "phase-1"
    intent: "Run translation swarm against canonical corpus."
    acceptance:
      - "tests/test_swarm_canonical.py exits 0"
    punchlist:
      - id: "P1-001"
        text: "Wire swarm runner to OCR_LOCAL fixture."
        status: "open"
non_goals:
  - "Re-implement the translation engine."
false_stop_conditions:
  - "Sidecar PR scores 100 -- that is a PR boundary, not sidecar completion."
sticky_caveats: []
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open the next sidecar PR."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Drift fixture -- sidecar charter without `parent_lane_id`

The `lane_classification: sidecar_validation` MUST trigger the
`allOf if/then` clause requiring `parent_lane_id` AND `sidecar_purpose`.
This fixture omits `parent_lane_id`; the schema MUST reject it.
