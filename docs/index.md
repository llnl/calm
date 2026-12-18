---
hide:
  - navigation
  - toc
description: Construct periodic coherent interfaces from two crystal surfaces and compare the lattice mismatch and atom count of possible cells.
---

<div class="calm-intro" markdown>

# Coherent interfaces between crystals

<p class="calm-lede">A periodic coherent interface between two chosen crystal surfaces requires two independent in-plane translations. Each must reproduce the atomic arrangement on both sides.</p>

The orientations set the surface lattices, and the terminations determine
which atomic planes meet. Integer combinations of each surface’s lattice
vectors define possible supercells. A larger repeat can reduce the strain
needed to fit two supercells together, but the extra atoms make calculations
more expensive.

A coherent model is useful for comparing atomic arrangements at a
prescribed strain. It excludes mismatch relief by misfit dislocations.

CALM is a Python library for constructing these models. You supply bulk
crystal structures and choose the orientations, slab thicknesses and
terminations. CALM searches for pairs of supercells and ways to match
their in-plane vectors. It returns geometric candidates ranked by size
and mismatch within your limits on supercell index, atom count and strain.

Building a candidate gives **unrelaxed coordinates**. Relaxation requires
a model of the interatomic forces. Comparing interfacial energies also
requires consistent reference states. The geometric ranking cannot
identify the preferred termination or establish
[thermodynamic stability](reference/supported-scope.md).

## A match for LiF and Li₂O

These two square matches use the same LiF(100) and Li₂O(100) slabs.
Matching five LiF surface cells to four Li₂O cells reduces the mismatch
nearly sevenfold. The last column gives the **maximum absolute principal
logarithmic mismatch before strain partitioning**.

| LiF cells | Li₂O cells | Atoms | Mismatch |
| ---: | ---: | ---: | ---: |
| 1 | 1 | 20 | 0.131 |
| 5 | 4 | 88 | 0.019 |

<a id="whats-in-the-cell"></a>

In the 88-atom model, [sharing the mismatch equally](understand/strain-registry.md#why-the-midpoint-is-geometric)
gives in-plane logarithmic strains of +0.00958 in LiF and −0.00958
in Li₂O. The relative lateral position of the slabs, or
[registry](understand/strain-registry.md#follow-an-oxygen-across-the-boundary),
can still vary at fixed strain.

[Install CALM](install.md) and [build the 88-atom bicrystal](learn/first-interface.md),
or [compare candidates](learn/compare-candidates.md) over a wider range of cell sizes.

[Theory overview](understand/overview.md) · [Worked LiF/Li₂O derivation](understand/index.md) · [Surface terminations](use/surfaces.md) · [Saving results](use/projects.md) · [Python API](reference/public-api.md)

</div>
