## Brutal Honesty

EVIDENCE: scripts/smoke.sh ran locally with one runtime warning still classified as unknown-must-resolve
EVIDENCE_TIER: unit-test-with-prod-import
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0
HARNESS_MUTATES: no
HARNESS_OUTPUT_DIR: out/tier-b-rerun/
HARNESS_ROLLBACK_ARTIFACT: n/a
RESOURCE_LEDGER: none
OBSERVED_LEDGER: none
RESOURCE_LEFT_BEHIND: no
WARNINGS_LOG: v3.5/tests/fixtures/warnings/unknown-must-resolve-bad.validation-warnings.jsonl
WARNINGS_TOTAL: 1
BHS_SELF_DRAFT: 100
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4.5
BHS_TIER_B: 100
BHS_TIER_B_AGENT: session B, agent codex-cli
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
INDEPENDENCE_CLAIM: fresh-different-platform
INDEPENDENCE_DEGRADATION_FACTORS: none
INDEPENDENCE_EVIDENCE: warnings ledger contains an unknown-must-resolve row; auto-inject should require warning-surface-unaudited factor
