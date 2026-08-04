# Negative fixture: row missing status (issue #38).
#
# A row with no `status:` bullet must be rejected by the compiler's
# schema self-check (`status` is required and closed-set). Used by
# test_compile_missing_status_fails.

## Phase NEGATIVE-MISSING-STATUS

<!-- phase-id: PHASE-NEG -->

### R-NEG-B-1 No status row

- source_doc: tests/fixtures/phase-criteria/missing-status.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: this row deliberately omits status
- blocker_type: none
- downstream: none
- unit: pr
- unit_source: rulebook v3.5 Section 4
