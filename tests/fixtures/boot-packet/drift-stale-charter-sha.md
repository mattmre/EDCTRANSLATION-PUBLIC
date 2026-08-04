---
schema_version: "1.0"
seq: 2
lane_id: "lane-translation-engine-v2"
charter_sha: "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
written_at_iso8601: "2026-05-13T13:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
prior_session_id: "01HQ9V8N4M2H1MQGJX3W5W5N1V"
compaction_egress_answers:
  full_objective: |
    Ship phases 1-5 of the translation-engine plan with full BHS=100 invariant.
  remaining_phase_and_program_criteria: |
    - phase-1: P1-001 status=open
    - phase-2: P2-001 status=open
  current_pr_checkpoint: |
    pr_id=87 step=tier_a_iter:3 (open against branch claude/lane-tx-engine-pr6).
  must_continue_automatically: |
    Open the next pr_index in lane-plan.yaml.
  blocked_only_by_true_evidence: |
    none -- no blockers; resume work immediately.
  must_not_be_treated_as_completion: |
    - BHS_OFFICIAL hits 100 on a single PR -- that is a PR boundary, not lane completion.
    - Compaction window approaching -- emit a boot packet, do NOT stop the lane.
score_trajectory_summary: |
  100, 100, 100, 100, 100 (PRs #82-#87 all clean).
latest_evidence_artifact_paths:
  - "out/return-digest.md"
exact_next_action: |
  Open PR for phase-2 pr_index=6.
---

# Boot packet -- planted-drift: stale charter_sha

The `charter_sha` value is `ffff...ffff` (a fictional sha that cannot match
any live charter). R63 reports the mismatch and instructs the orchestrator to
rewrite the boot packet from the current charter before the next agent
handoff. The fixture loader does NOT rewrite this sha (unlike good-* fixtures);
it is intentionally stale.
