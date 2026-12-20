---
hide:
  - navigation
  - toc
description: Construct periodic coherent interfaces from two crystal surfaces and compare the lattice mismatch and atom count of possible cells.
---

> Historical Markdown fixtures only. The maintained manual is in `sphinx-manual/source/`.

<div class="calm-intro" markdown>

# Coherent solid–solid interfaces

<p class="calm-lede">A periodic coherent interface between two chosen crystal surfaces requires two independent in-plane translations. Each must reproduce the atomic arrangement on both sides.</p>

The orientations set the surface lattices, and the terminations determine
which atomic planes meet. Integer combinations of each surface’s lattice
vectors define possible supercells. A larger repeat can reduce the strain
needed to fit two supercells together, but the extra atoms make calculations
more expensive.

<figure class="calm-figure" markdown>

[![Overlapping square and hexagonal primitive nets, candidate rectangular supercells, and a common periodic cell in which the two nets retain distinct interior sites.](assets/figures/concepts/coherent-supercell-matching.svg)](assets/figures/concepts/coherent-supercell-matching.svg)

</figure>

A coherent model isolates the effect of a shared in-plane lattice on
the atomic arrangement. It does not describe mismatch relief by misfit
dislocations.

CALM is a Python library for constructing these models. You supply bulk
crystal structures and choose the orientations, slab thicknesses and
terminations. CALM searches for pairs of supercells and ways to match
their in-plane vectors. It returns geometric candidates ranked by size
and mismatch within your limits on supercell index, atom count and strain.

Building a candidate gives **unrelaxed coordinates**. After geometric
matching, CALM can use machine-learning interatomic potentials (MLIPs)
through [Atomic Simulation Environment (ASE) calculators](reference/calculator-support.md#registered-provider-families).
The energies and forces let you compare in-plane translations,
[relax the atoms and evaluate adhesion](use/relax-evaluate.md).
Check that the potential describes the crystals, surfaces and contacts
of interest. Comparing interfacial energies requires consistent reference
states. The geometric ranking cannot identify the preferred termination
or establish [thermodynamic stability](reference/supported-scope.md).

## Using CALM

- [Install the science extra](install.md) and [build and export one geometry](use/build-refine.md#construct-one-candidate).
- [Build and save your first study](learn/first-interface.md) with the science and project extras. Reopen the chosen build without repeating the search.
- [Adjust strain sharing, registry or gap](use/build-refine.md#construct-one-candidate) for a selected match.
- [Diagnose an empty or incomplete search](use/searches.md#diagnose-an-empty-or-incomplete-search) or [check a geometry problem](reference/troubleshooting-geometry.md).
- [Read the theory](understand/overview.md) for the crystallographic assumptions and strain conventions.
- [Save and revisit results](use/projects.md).
- Consult the [Python API reference](reference/public-api.md) for inputs, settings, and returned objects.

</div>
