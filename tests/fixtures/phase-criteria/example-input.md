# Example phase-criteria doc (issue #38)

This file is the canonical reference input for `scripts/compile_phase_criteria.py`.
It exists so the deterministic-output property of the compiler has a
concrete A/B/C/D/E acceptance test (the verbatim acceptance criterion in
issue #38: "planning docs contain A/B/C/D/E criteria and the orchestrator
creates a punch list"). Keep this file byte-stable: a change here will
invalidate `tests/fixtures/phase-criteria/example-expected.yaml` and the
byte-equality test will fail until the fixture is regenerated.

The grammar is intentionally narrow (see the compiler's module
docstring): H2 = phase scope, H3 starting with `R-...` = one row,
`- key: value` bullets carry the row fields. Anything outside the
grammar (prose, comments, blank lines) is silently skipped.

## Phase EXAMPLE -- the A/B/C/D/E acceptance test

<!-- phase-id: PHASE-EXAMPLE -->

### R-EXAMPLE-A-1 First requirement

- source_doc: docs/example-phase-doc.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: compile produces expected-fixture byte-equal output
- status: satisfied
- blocker_type: none
- downstream: R-EXAMPLE-B-1, R-EXAMPLE-C-1
- unit: pr
- unit_source: rulebook v3.5 Section 4

### R-EXAMPLE-B-1 Second requirement

- source_doc: docs/example-phase-doc.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: every negative fixture exits non-zero with a named field
- status: satisfied
- blocker_type: none
- downstream: R-EXAMPLE-D-1
- unit: scenario
- unit_source: issue #38 acceptance criteria

### R-EXAMPLE-C-1 Third requirement

- source_doc: docs/example-phase-doc.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: re-running compiler 10x yields one md5 (deterministic)
- status: in-progress
- blocker_type: none
- downstream: none
- unit: test
- unit_source: rulebook v3.5 Section 4

### R-EXAMPLE-D-1 Fourth requirement

- source_doc: docs/example-phase-doc.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: schema self-check rejects rows missing acceptance_evidence
- status: not-started
- blocker_type: none
- downstream: R-EXAMPLE-E-1
- unit: scenario
- unit_source: issue #38 acceptance criteria

### R-EXAMPLE-E-1 Fifth requirement

- source_doc: docs/example-phase-doc.md
- evidence_tier_min: unit-test-with-prod-import
- local_vs_production: local
- test_harness_path: v3.5/tests/test_issue_38_compile_phase_criteria.py
- acceptance_evidence: L13 trap fires when PR body claims compile but no diff
- status: blocked
- blocker_type: dependency
- downstream: none
- unit: pr
- unit_source: rulebook v3.5 Section 4
