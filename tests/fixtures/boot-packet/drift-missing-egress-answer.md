---
schema_version: "1.0"
seq: 1
lane_id: "lane-translation-engine-v2"
charter_sha: "0000000000000000000000000000000000000000000000000000000000000000"
written_at_iso8601: "2026-05-13T08:00:00.000Z"
written_by_agent_session_id: "01HQ9X7P5K3J2NQHJZ4Y6Y6N3W"
prior_session_id: null
compaction_egress_answers:
  full_objective: |
    Ship phases 1-5 of the translation-engine plan with full BHS=100 invariant.
  remaining_phase_and_program_criteria: |
    - phase-1: P1-001 status=open
  current_pr_checkpoint: |
    pr_id=82 step=tier_a_iter:1 (lane just opened).
  must_continue_automatically: |
    Open the next pr_index in lane-plan.yaml.
  blocked_only_by_true_evidence: |
    none -- no blockers; resume work immediately.
score_trajectory_summary: |
  100 (PR #82, no prior history).
latest_evidence_artifact_paths:
  - "out/return-digest.md"
exact_next_action: |
  Open PR for phase-1 pr_index=1.
---

# Boot packet -- planted-drift: missing must_not_be_treated_as_completion

The `compaction_egress_answers.must_not_be_treated_as_completion` key is
omitted entirely. This is the SINGLE MOST load-bearing field in the entire
boot packet (the explicit anti-instruction the receiving agent reads BEFORE
its first reply). R63 schema-validation FAILS first because the key is in the
schema's `required` array; R64's per-key minLength gate is defense in depth
for downstream consumers running an older schema.
