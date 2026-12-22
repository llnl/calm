---
name: calm-milestone
description: Scope and verify an explicitly assigned CALM roadmap milestone, including P01. Skip routine fixes and lookups.
---

# Work from the assigned CALM contract

Resolve one authorized milestone or existing behavior first. Use repo-relative paths and only that contract section; do not load a whole roadmap by default.

| Assignment | Authority |
| --- | --- |
| P01–P11 | `design/project-redesign-roadmap.md` and its decision map to S01–S12 in `design/project-redesign.md` |
| M00–M09, earlier scientific fixtures or W01–W08 | `design/implementation-roadmap.md` and its referenced specifications |
| Already supported behavior | `public_api.md`, `engineering/architecture/current-public-contract.json`, implementation and tests |

1. Identify the requested outcome, permitted files, acceptance cases and current
   behavior. Use the user's explicit decisions to resolve older sketches.
   A proposal and a passing baseline test provide different evidence.
2. For design work, record decisions, trade-offs and observable acceptance
   criteria in the assigned design documents. For approved implementation,
   use a focused reproducer or existing check, then change the owning layer.
   For review, lead with concrete findings and file locations.
3. Keep the scientific comparison independent of the storage format. For P01
   compare disposable layouts against the current store before recommending
   a schema. The million-occurrence cases are stress scenarios. A proposal
   to benchmark them does not itself authorize a heavy run.
4. Tie each applicable acceptance case to a command, fixture or inspection and
   its actual outcome. Mark unverified cases explicitly. Identify the smallest
   remaining decision or next authorized milestone. End this slice at its evidence
checkpoint; the lead continues an authorized roadmap unless paused or blocked.
