---
charter_sha: cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc
lane_id: lane-consistency-fixture
lane_classification: parent
written_at_iso8601: 2026-05-13T09:00:00.000Z
phases:
  - id: phase-1
    name: Foundation
    punchlist:
      - id: P1.1
        text: foundation -- create the artifact directory layout
        status: done
      - id: P1.2
        text: punchlist projection -- abandoned after exhaustion
        status: abandoned
    acceptance:
      - PR-1 satisfies P1.1 layout requirement.
  - id: phase-2
    name: Validator
    punchlist:
      - id: P2.1
        text: validator entry point -- runtime trace required
        status: done
      - id: P2.2
        text: smoke runner harness -- local-dev only
        status: done
    acceptance:
      - production-tier: PR-3 satisfies validator entry point.
      - PR-4 satisfies P2.2 smoke harness.
  - id: phase-3
    name: Ghost
    punchlist:
      - id: P3.1-ghost
        text: ghost item with no merge event
        status: done
non_goals:
  - rewrite the per-PR validator
false_stop_conditions:
  - all PRs scored above 80
---

# Lane charter -- consistency fixture

Synthetic 4-PR lane used by tests/test_validate_lane_consistency.py.
