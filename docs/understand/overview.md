# Theory of coherent interfaces

To model a coherent interface, first choose which faces of the two
crystals will meet. Then find a pair of surface cells that can be made
to share the same in-plane repeat. A repeat has two independent
translations; applying either translation must reproduce the atomic
arrangement on **both** sides.

The strain needed to make those translations agree is part of the
model. A coherent cell does not describe mismatch relief by misfit
dislocations.

## Surface lattices and terminations

The signed Miller indices specify a plane normal in the reciprocal
basis of the standardized conventional cell. For cubic Li₂O, (100)
points along [100]. The positive normal defines the top of a slab.
Reversing the signs exchanges the directions called top and bottom.

Slide the cut along that normal without changing the orientation.
The in-plane repeat stays fixed. The cut can nevertheless expose a different atomic plane.
The identity and arrangement of the atoms at that face define its
[termination](surface-models.md). For a molecular crystal, identifying
[which declared bonds cross the cut](molecular-cuts.md) also requires
connectivity information.

For example, the two cuts of a four-step Li₂O(100) slab expose O or Li
on the bottom. The same pair of primitive translations reproduces
every plane in either slab. Every in-plane lattice translation is an
integer combination of this pair. Two independent combinations define a
[surface supercell](surface-supercells.md). For example, doubling one
vector while leaving the other unchanged doubles both the area and the
number of primitive repeats. More generally, that count is the
absolute determinant of the two-by-two integer matrix whose columns
give the combinations. Only a count greater than one enlarges the cell.
For the square LiF repeat with columns
\( (2,1)^{\mathsf T}\) and \( (-1,2)^{\mathsf T}\) in primitive grid
units, that count is \(2\times2-(-1)\times1=5\). The new boundary
encloses five copies of each atomic plane’s motif. No bonds have been
stretched by this choice of repeat.

## Correspondence and coherent strain

### Pair the vectors before measuring mismatch

After choosing one supercell from each side, CALM searches for admissible pairings of their vectors. That pairing is the
[lattice correspondence](coherent-matching.md). Choosing different
vectors of the same supercell lattice can give different
correspondences without changing the number of atoms.

Now compare the two **unstrained** cells. If paired edges are
perpendicular in both cells, their length ratios give the stretches
along those directions. If the angles differ, checking edge lengths
alone can miss substantial changes in other directions. The same is
true of comparing cell areas alone.

<figure class="calm-figure" markdown>

[![A 2 × 3 Å rectangle shears at fixed area. One diagonal grows from 3.61 to 5.00 Å while the other contracts to 3.00 Å.](../assets/figures/concepts/shear-diagonals.svg)](../assets/figures/concepts/shear-diagonals.svg)

<figcaption>Both cells are drawn at the same scale. The dashed outline shows the original rectangle.</figcaption>
</figure>

For a general pair, store the two vectors as columns of \(S_A\) and
\(S_B\), in the paired order. The map \(S_B S_A^{-1}\) sends every
in-plane vector in A to its counterpart in B. Its largest and
smallest singular values give the largest and smallest length ratios
over **all** directions. CALM takes their natural logarithms to
describe principal mismatch: positive for extension, negative for
compression. The [worked shear example](oblique-matching.md) shows how
to find those directions.

### Which pairings count once?

CALM [groups equivalent pairings](coherent-matching.md#which-matches-count-once)
and ranks distinct matches by size and mismatch. Choose one match to build.
Varying strain sharing, gaps or registry then gives different atomic structures.

| Scientific decision | Result |
|---|---|
| [Choose the ordered faces](surface-models.md) | Two oriented, terminated slabs |
| [Bound the repeats](surface-supercells.md) | Integer maps of the surface translations |
| [Limit mismatch](coherent-matching.md#which-vectors-can-be-paired) | Compatible vector pairings |
| [Choose a distinct match](coherent-matching.md#ranking-and-retention) | Paired build vectors and rotations |
| [Share strain and set gaps](strain-registry.md) | A periodic atomic configuration |
| [Optionally sample registry](strain-registry.md#following-one-walk) | A trace and the lowest successful sample |

One search covers steps 2–4. Symmetry can screen groups before individual
pairings are tested. Construction can end before any calculator is needed.

### Choose the common cell

Mismatch does not say how much either slab will deform. To determine
that, choose the common pair of vectors and write them as the columns
of \(X\). The maps \(F_A\) and \(F_B\) that deform the individual slabs
must satisfy

\[
F_A S_A = F_B S_B = X.
\]

If \(X=S_A\), A keeps its original in-plane spacing and B carries all
the mismatch. Choosing an intermediate \(X\) lets the slabs
[share the strain](strain-registry.md#sharing-the-mismatch). An equal
geometric share need not minimize elastic energy: thickness and
stiffness matter too.

## Registry and energy comparisons

### Move one slab within the same repeat

Once the cells agree, slide one slab parallel to the interface without
changing its cell vectors. This changes which atoms sit across from
one another, not the strain. The relative translation is the
[registry](strain-registry.md#registry-coordinates). Translating by one
whole common cell vector reproduces the same periodic arrangement.

<figure class="calm-figure" markdown>

[![Teal dots remain fixed. Rust rings move a quarter-cell to the right, with one wrapping to the left edge. Moving them another whole cell yields the same arrangement.](../assets/figures/concepts/registry-period.svg)](../assets/figures/concepts/registry-period.svg)

<figcaption>Top view of two idealized contacting planes, drawn in the same common cell.</figcaption>
</figure>

### Decide what energy can be assigned

A periodic bicrystal stacked without vacuum has two contacts: one
inside the repeat and one across its boundary. With consistent bulk
references, a single total energy constrains their combined excess.
If the two contacts differ, assigning an
[interfacial energy](energetics.md) to each requires additional
information. The geometric search alone does not rank interfaces by
their energy or predict their stability.

The [worked derivation for LiF(100)/Li₂O(100)](index.md) follows these
steps for a specific pair, from choosing the surface repeats to
identifying the two periodic contacts.
