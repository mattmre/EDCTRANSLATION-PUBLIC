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
  - "Re-implement the translation engine (parent's mission)."
  - "Require production-trace evidence for sidecar PR-readiness."
false_stop_conditions:
  - "Sidecar PR scores 100 -- that is a PR boundary, not sidecar completion."
  - "Parent lane resumes -- sidecar continues if scope remains."
sticky_caveats:
  - id: "SC-001"
    text: "Sidecar issue-capture surfaces gaps; parent triages them."
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open the next sidecar PR in lane-plan.yaml."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Lane charter -- lane-translation-swarm-validation (sidecar of lane-orchestrator-v34)

Positive-case fixture for the v3.5/issue-#49 sidecar lane-classification path:
`lane_classification: sidecar_validation` REQUIRES `parent_lane_id:` AND
`sidecar_purpose:` (>= 30 chars), enforced via the `allOf if/then` block in
`lane-charter.schema.json`. The R66a/R66b validator pair cross-checks the PR
body's `PARENT_LANE_REF:` against this charter's `parent_lane_id`.
