---
name: calm-science
description: Review or qualify CALM scientific changes involving surfaces, lattice matches, exact builds, strain, registry, relaxation and energy references.
---

# Verify scientific meaning

From the checkout root, use `sphinx-manual/source/conventions.rst` and the
relevant kernel. Choose the affected rows. The suite names below work with
`python engineering/qualification/agent_checks.py --dry-run SUITE`.
For advisory reviews inspect evidence and suggest the smallest missing check.

| Change | Evidence to compare | Suite |
| --- | --- | --- |
| Bulk or surface | ASE row versus CALM column cell, transforms, handedness, original atom order, top and bottom labels, shift and composition | surfaces |
| Enumeration | Finite bounds, admitted versus retained counts, coupled integer maps, symmetry, ordered side identity, source provenance, ranks, ties and Pareto population | matching |
| Construction | Exact chosen occurrence, non-Pareto case, normal separation at both contacts, atom membership, periodic registry and strain endpoints | build |
| Relaxation or energy | Terminal state, convergence, calculator identity, reference formula, composition, area, multiplicity, sign and units | energy |

Use independent expectations. For a matching change inspect
`tests/fixtures/material/m02d_reduced_b05.json` and the associated test.
Compare canonical correspondences before floating-point metrics. A matching
candidate count alone misses changed ordering, selection and build geometry.

The v1.0.0 vacuum-bearing build is historical evidence. Verify the current
periodic bicrystal analytically with both gaps. Equal gaps do not establish
equivalent chemistry. Keep reference energies and raw totals distinct.
Report the first divergent stage, affected inputs, magnitude, tolerance source
and remaining scientific uncertainty. Never regenerate a baseline to fit a result.
