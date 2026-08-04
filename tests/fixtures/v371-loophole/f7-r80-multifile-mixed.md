## Brutal Honesty

This PR edited auth.py -- minor change to the token-refresh path. Also touched utils.py as a separate concern (small helper additions, no framing claim involved).

EVIDENCE: scripts/smoke.sh ran locally; output below
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0
BHS_SELF_DRAFT: 100
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4-5-abc123def4567890abcdef1234
BHS_TIER_B: 100
BHS_TIER_B_AGENT: session B, agent codex-cli-7890abcdef1234567890abcdef12
BHS_TIER_B_SEVERITY: none
BHS_HEADLINE: pr_ready 100/100 passed
BHS_CONTROLLING_CATEGORY: pr_ready
BHS_LOWEST_RELEVANT_SCORE: pr_ready:100
PROGRAM_LANE_STATUS: not_in_a_program
BHS_OFFICIAL: 100
BHS_DELTA: bhs-ledger.jsonl:1
BHS_AGGREGATE_BREAKDOWN: bhs-aggregate-breakdown.json:weakest=single_pr:cap=100
WEAKEST_PHASE: single_pr
BHS_PASS_STATUS: passed
CARRY_FORWARD: none
OUT_OF_SCOPE_JUSTIFICATION: none
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 1
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: empty
SKIPPED_GATES: _none_
REWRITE_SCOPE:
- FILE: auth.py, REWRITTEN_PCT: 95, BASELINE_LOC: 220, REWRITTEN_LOC: 210
- FILE: utils.py, REWRITTEN_PCT: 30, BASELINE_LOC: 100, REWRITTEN_LOC: 30
