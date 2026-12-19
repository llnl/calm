---
name: calm-quality
description: Assess CALM regression coverage and acceptance evidence independently, including numerical oracles, partial failures, persistence recovery and reproducibility.
---

# Test whether the evidence distinguishes a regression

For each consequential claim identify the expected result, the test that
observes it and the run that exercised the assertion. Read the relevant
milestone in `design/project-redesign-roadmap.md` or
`design/implementation-roadmap.md`. Match evidence to the actual revision,
inputs, dependency versions and settings.

Choose a plausible defect and check whether a test could pass despite it.

| Boundary | Example counterexample |
| --- | --- |
| Geometry and selection | Counts agree after swapping contact faces or building the wrong tied candidate. Compare the exact correspondence and ordered atom membership. |
| Numerical results | Both paths use the same faulty normalization. Look for an analytical case, independent fixture, units, sign and tolerance source. |
| Persistence | An immediate read passes from memory after a partial write. Verify rollback and retrieval from a fresh process with shared dependencies. |
| Recovery | An unchanged retry duplicates an attempt, or a changed calculator reuses stale output. Check both cases separately. |
| Optional dependencies | A backend-dependent test skips or exercises a fallback. Identify what actually executed and what remains unverified. |

Start from the relevant tests and `engineering/qualification/agent_checks.py`
groups. Use the broader qualification matrix only within the assigned scope.
Advisory reviewers assess supplied evidence and request the smallest missing
check from the lead. Report failures, skips and absent evidence separately.
Never change fixtures, relax tolerances or count an unexecuted test as proof.
