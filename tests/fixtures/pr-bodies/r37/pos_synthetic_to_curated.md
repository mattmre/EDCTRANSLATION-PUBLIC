## Brutal Honesty

EVIDENCE: tests/fixtures/curated-domain/invoices-2026Q1.jsonl rows 1-200 — human-curated invoice corpus reviewed by domain expert; coverage doc at docs/curated/coverage-2026Q1.md; planted-drift fixtures under tests/fixtures/r33-coverage-baseline
EVIDENCE_TIER: curated-domain-fixture
  source: tests/fixtures/curated-domain/invoices-2026Q1.jsonl
  license: internal
  generation_method: human-curated
  approval_status: reviewer-attested
  intended_score_category: integration
ENTRYPOINT_CLASS: contract-in-process
PROMOTION_PATH:
  from: synthetic-corpus
  to:   curated-domain-fixture
  promotion_id: synthetic-corpus_to_curated-domain-fixture
  requirements_met:
    - {requirement: human_curator_attestation, proof_ref: docs/curated/curator-signoff-2026Q1.md:5}
    - {requirement: domain_coverage_doc, proof_ref: docs/curated/coverage-2026Q1.md:1-80}
  residual_blocker: not-yet-public-benchmark
  reviewer_attestation: session B, fresh reviewer agent (Tier B fresh-agent)
PROMOTION_PATH_END
FIXTURE_COVERAGE: positive=199, negative=1, planted_drift=0, fixtures_dir=tests/fixtures/r33-coverage-baseline
ENV_TOGGLES_USED: none
SMOKE: scripts/smoke.sh exited 0
BHS_SELF_DRAFT: 100
BHS_SELF_DRAFT_AGENT: session A, agent claude-sonnet-4.5
BHS_TIER_B: 100
BHS_TIER_B_AGENT: session B, fresh reviewer agent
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
OUT_OF_SCOPE_JUSTIFICATION: none — no carried debt
DEFERRED_SCOPE: none
LOOP_IMPL_ITERATIONS: 1
LOOP_EDITORIAL_ITERATIONS: 0
SCOPE_REDUCE_BODY_ARCHAEOLOGY: no
STICKY_CAVEAT_REPORT: out/sticky-caveats.jsonl:transitions=0:active=0
OPERATOR_OVERRIDE: none
