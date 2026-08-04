## Brutal Honesty

EVIDENCE: scripts/smoke.sh ran locally; external corpus gate skipped (REFERENCE_CORPUS_URL unset); local generated corpus fallback ran in its place and is disclosed below
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0; one named gate fell back to a local substitute (see SKIPPED_GATES)
BHS_SELF_DRAFT: 95
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4-5-abc123def456789012345
BHS_TIER_B: 95
BHS_TIER_B_AGENT: session B, agent codex-cli-def4567890123456789ab
BHS_TIER_B_SEVERITY: important
BHS_HEADLINE: pr_ready 95/100 local_pr_ready
BHS_CONTROLLING_CATEGORY: pr_ready
BHS_LOWEST_RELEVANT_SCORE: pr_ready:95
PROGRAM_LANE_STATUS: not_in_a_program
BHS_OFFICIAL: 70
BHS_DELTA: bhs-ledger.jsonl:1
BHS_AGGREGATE_BREAKDOWN: bhs-aggregate-breakdown.json:weakest=single_pr:cap=70
WEAKEST_PHASE: single_pr
BHS_PASS_STATUS: local_pr_ready
CARRY_FORWARD: none
OUT_OF_SCOPE_JUSTIFICATION: none
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 1
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: empty
SKIPPED_GATES:
  - GATE: external_corpus_probe, REASON: env var unset (REFERENCE_CORPUS_URL), FALLBACK: local generated corpus with structural PDF variety, OWNER: session A implementer, TARGET_CYCLE: 2026-05-27
