# Negative fixture: row missing acceptance_evidence (issue #38).
#
# A row with no `acceptance_evidence:` bullet must be rejected by the
# compiler's schema self-check (the field is required by
# phase-criteria.schema.json). Used by
# test_compile_missing_evidence_fails.

## Phase NEGATIVE-MISSING-EVIDENCE

<!-- phase-id: PHASE-NEG -->

### R-NEG-A-1 No evidence row

- source_doc: tests/fixtures/phase-criteria/missing-evidence.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- status: satisfied
- blocker_type: none
- downstream: none
- unit: pr
- unit_source: rulebook v3.5 Section 4
