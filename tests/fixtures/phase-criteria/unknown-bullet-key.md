# Negative fixture: bullet uses an unknown key (issue #38).
#
# The compiler closed-set on bullet keys so a typo cannot silently drop
# a field. Used by test_compile_unknown_bullet_key_fails.

## Phase NEGATIVE-UNKNOWN-KEY

<!-- phase-id: PHASE-NEG -->

### R-NEG-D-1 Unknown bullet key

- source_doc: tests/fixtures/phase-criteria/unknown-bullet-key.md
- acceptance_evidence: bullet below uses a typo (statu instead of status)
- statu: satisfied
- blocker_type: none
- downstream: none
- unit: pr
- unit_source: rulebook v3.5 Section 4
