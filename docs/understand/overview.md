# Theory of coherent interfaces

A periodic coherent interface has two independent in-plane translations
common to both crystals. The model accommodates lattice mismatch by
deforming the crystals uniformly in the plane. It excludes mismatch
relief by misfit dislocations.

## Surface lattices and terminations

The orientation of a cut determines the surface lattice. The position of
the cut determines which atomic planes terminate the slab. Two
[terminations](surface-models.md) can therefore have the same in-plane
periodicity and different chemical contacts. For a molecular crystal,
[checking which declared bonds cross the cut](molecular-cuts.md) requires
additional information about connectivity.

Two independent integer combinations of the primitive translations
define a [surface supercell](surface-supercells.md). Writing their
coefficients as columns gives a two-by-two matrix. The absolute value
of its determinant counts the primitive cells in that repeat.

## Correspondence and coherent strain

A [lattice correspondence](coherent-matching.md) pairs the translations
of two unstrained supercells. Let \(S_A\) and \(S_B\) contain the
in-plane coordinates of those vectors as columns in the paired order.
The logarithms of the singular
values of \(S_B S_A^{-1}\) measure the principal mismatch before either
slab is strained. In an [oblique cell](oblique-matching.md), a change of
angle can contribute substantially even when the edge lengths agree.

For a chosen common basis \(X\), the in-plane deformation maps
\(F_A\) and \(F_B\) satisfy

\[
F_A S_A = F_B S_B = X.
\]

The choice of \(X\) determines how the slabs
[share the mismatch](strain-registry.md). Holding A at its bulk spacing,
for example, assigns the entire mismatch to B.

## Registry and energy comparisons

At fixed \(X\), translating B parallel to A changes the atomic registry
without changing either strain. A translation by a whole cell vector
restores the same registry.

A periodic bicrystal has two contacts. If they differ chemically, a
single total energy and consistent bulk references can constrain their
combined excess energy. Assigning an [interfacial energy](energetics.md)
to each contact requires additional information.

The [worked derivation for LiF(100)/Li₂O(100)](index.md) shows why five
surface cells of LiF match four of Li₂O more closely than a one-to-one
pairing and how the two slabs share the remaining mismatch.
