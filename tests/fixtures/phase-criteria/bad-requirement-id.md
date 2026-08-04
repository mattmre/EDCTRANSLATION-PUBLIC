# Negative fixture: H3 token does not match the requirement-id regex
# (issue #38). The compiler must abort with a message naming the bad
# token. Used by test_compile_bad_requirement_id_fails.

## Phase NEGATIVE-BAD-ID

<!-- phase-id: PHASE-NEG -->

### req-1 lowercase token violates regex

- source_doc: tests/fixtures/phase-criteria/bad-requirement-id.md
- acceptance_evidence: this fixture intentionally uses an invalid id token
- status: satisfied
- blocker_type: none
- downstream: none
- unit: pr
- unit_source: rulebook v3.5 Section 4
