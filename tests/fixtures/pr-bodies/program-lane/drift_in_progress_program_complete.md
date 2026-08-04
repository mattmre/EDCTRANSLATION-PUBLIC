## Brutal Honesty
##
## Drift fixture for issue #18 R25: BHS_CONTROLLING_CATEGORY=program_complete
## paired with PROGRAM_LANE_STATUS=in_progress. The PR's pr_ready state is
## being laundered as program-wide completion. R25 must FAIL.

EVIDENCE: scripts/smoke.sh ran locally; output below
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0
BHS_SELF_DRAFT: 100
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4.5
BHS_TIER_B: 100
BHS_TIER_B_AGENT: session B, fresh reviewer agent
BHS_TIER_B_SEVERITY: none
BHS_HEADLINE: program_complete 100/100 passed
BHS_CONTROLLING_CATEGORY: program_complete
BHS_LOWEST_RELEVANT_SCORE: program_complete:100
PROGRAM_LANE_STATUS: in_progress
BHS_OFFICIAL: 100
BHS_DELTA: bhs-ledger.jsonl:1
BHS_AGGREGATE_BREAKDOWN: bhs-aggregate-breakdown.json:weakest=single_pr:cap=100
WEAKEST_PHASE: single_pr
BHS_PASS_STATUS: passed
CARRY_FORWARD: CD-300 (kind=scope_deferral, category=none)
OUT_OF_SCOPE_JUSTIFICATION: none — carried debt is non-core
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 1
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: empty
