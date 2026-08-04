## Brutal Honesty

EVIDENCE: scripts/smoke.sh ran locally; output below
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0
BHS_SELF_DRAFT: 99
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4.5
BHS_TIER_B: 99
BHS_TIER_B_AGENT: session B, fresh reviewer agent
BHS_TIER_B_SEVERITY: cosmetic
BHS_HEADLINE: pr_ready 99/100 local_pr_ready
BHS_CONTROLLING_CATEGORY: pr_ready
BHS_LOWEST_RELEVANT_SCORE: pr_ready:99
PROGRAM_LANE_STATUS: not_in_a_program
BHS_OFFICIAL: 99
BHS_DELTA: bhs-ledger.jsonl:1
BHS_AGGREGATE_BREAKDOWN: bhs-aggregate-breakdown.json:weakest=single_pr:cap=99
WEAKEST_PHASE: single_pr
BHS_PASS_STATUS: local_pr_ready
CARRY_FORWARD: none
OUT_OF_SCOPE_JUSTIFICATION: none — no carried debt
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 5
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: empty

Fixture intent: hit cap with imperfect self-draft and provide neither of
the phrases R7 looks for. R7 must fire.
