## Brutal Honesty

EVIDENCE: scripts/smoke.sh ran locally; output below
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0 (floor tier; ceiling deferred — see CD-001)
BHS_SELF_DRAFT: 70
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4.5
BHS_TIER_B: 70
BHS_TIER_B_AGENT: session B, fresh reviewer agent
BHS_TIER_B_SEVERITY: critical
BHS_HEADLINE: pr_ready 70/100 partial — smoke ceiling deferred
BHS_CONTROLLING_CATEGORY: pr_ready
BHS_LOWEST_RELEVANT_SCORE: pr_ready:70
PROGRAM_LANE_STATUS: not_in_a_program
BHS_OFFICIAL: 70
BHS_DELTA: bhs-ledger.jsonl:1
BHS_AGGREGATE_BREAKDOWN: bhs-aggregate-breakdown.json:weakest=single_pr:cap=70
WEAKEST_PHASE: single_pr
BHS_PASS_STATUS: partial
CARRY_FORWARD: CD-001(category=smoke_coverage)
OUT_OF_SCOPE_JUSTIFICATION: none — carried debt is core, BHS_OFFICIAL capped at 70
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 1
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: empty
