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
      - "scripts/validate_pr_brutal_honesty.py emits R1-R9 reports"
    punchlist:
      - id: "P1-001"
        text: "Wire R10 evidence-tier check."
        status: "open"
      - id: "P1-002"
        text: "Add unit-test-with-prod-import fixture."
        status: "in_progress"
  - id: "phase-2"
    intent: "Translation engine: streaming chunk pipeline."
    acceptance:
      - "tests/test_translate_chunk_streaming.py exits 0"
    punchlist:
      - id: "P2-001"
        text: "Implement translate_chunk_streaming entry point."
        status: "open"
non_goals:
  - "Implement orchestrator program (lives in OCR_LOCAL per architecture §5.4)."
  - "Require live-production evidence for local PR-readiness."
false_stop_conditions:
  - "BHS_OFFICIAL hits 100 on a single PR -- that is a PR boundary, not lane completion."
  - "Compaction window approaching -- emit a boot packet, do NOT stop the lane."
sticky_caveats:
  - id: "SC-001"
    text: "Tier B pool exhaustion is an operator-attention pause, not an L9 lie."
score_targets:
  bhs_official_per_pr_min: 100
  bhs_official_lane_floor: 100
next_automatic_action_after_pr_ready: "Open the next pr_index in lane-plan.yaml."
stop_conditions_ref: "out/lane-goal.yaml#stop_conditions"
---

# Lane charter -- lane-translation-engine-v2

This is the positive-case fixture for R62 schema + load-bearing-facts + self-sha
checks. The `charter_sha` value above is a placeholder; test helpers compute the
real sha at runtime via `_compute_charter_sha()` and rewrite this file in the
tmp_path before validation. The point is to keep the fixture free of
hand-maintained sha values that go stale every time the body text changes.
