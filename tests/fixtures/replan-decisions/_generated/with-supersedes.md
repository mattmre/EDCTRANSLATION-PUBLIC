---
schema_version: "1.0"
lane_id: "lane-replan-decision-fixture"
written_at_iso8601: "2026-05-14T20:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
replan_trigger: "trajectory_gate_tripped"
trajectory_pattern_observed: "oscillating"
consecutive_window_count: 3
prior_plan_summary: "Land 5 PRs implementing R52 through R56 (test coverage map + insecure flag scanner). Iteration 7 with no convergence."
revised_plan_summary: "Drop R55 and R56 to a follow-up issue. Finish R52 through R54 with corpus-only fixtures. Cap iteration budget at 3."
revised_plan_acceptance_criteria:
  - "R52 ships with 3 fixtures and one drift-validator gate green."
  - "R53 ships with negative-fixture coverage at >= 2 cases."
  - "R54 ships with at least one in-process execution_level entry."
estimated_iterations_to_recover: 3
supersedes_replan_decision: "out/replan-decision-1.md"
---

Replan decision packet body.
