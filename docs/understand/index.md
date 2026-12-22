# From bulk crystals to a coherent interface

<p class="calm-lede">The primitive surface spacings of LiF(100) and Li₂O(100) differ by about 14%. This worked derivation shows how a rotated square of five LiF surface cells nearly coincides with four Li₂O cells and how the remaining mismatch is shared in an 88-atom bicrystal.</p>

The key comparison is between **edge lengths**. For primitive square
edges \(s_A\) and \(s_B\), the larger squares have edges \(\sqrt{5}\,s_A\)
and \(2s_B\). Their ratio is closer to one in both in-plane directions.
The derivation separates three operations: cutting the slabs, finding
two nearly matching in-plane repeats, and deforming and stacking the
slabs to make one periodic cell.

The numerical checks use the inputs and bounds of the
[first tutorial](../learn/first-interface.md). To reproduce them after
[installing CALM](../install.md), run the Python blocks in order in one
session. They need neither a project nor a calculator.

## Cut the two crystals

The conventional cubic cells have edge lengths of 4.0834 Å for LiF and
4.6537 Å for Li₂O. In both crystals the first cell vector points along
the normal to (100). CALM turns that normal upright in the slab frame.

```python
import calm

lif = calm.tutorial_structure("lif")
oxide = calm.tutorial_structure("li2o")
a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
    termination_top="LiF", termination_shift=0
)
b = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4).one(
    termination_bottom="O", termination_shift=1
)

for slab in (a, b):
    print(slab.n_atoms, slab.termination_bottom, slab.termination_top,
          round(slab.thickness, 3))
```

```text
8 LiF LiF 6.125
12 O Li₂ 8.144
```

Read each row from bottom to top. The last number is the distance in Å
between the outermost atomic planes. Four stacking steps produce four
mixed planes in LiF and eight alternating planes in Li₂O. The oxygen
plane at the bottom of B will meet the mixed plane at the top of A.
Choosing shift 0 on B would put lithium there instead.

<figure class="calm-figure" markdown>

[![Two cuts of the same Li₂O(100) crystal reverse which planes appear at the bottom and top of the slab.](../assets/figures/understand/surface-construction-workflow.svg)](../assets/figures/understand/surface-construction-workflow.svg)
  <figcaption>Compare the outermost planes. Shift 0 puts lithium at the bottom and shift 1 puts oxygen there. Both cuts retain the same in-plane lattice. The example uses shift 1 so the interior contact meets oxygen. Each shaded Li₂O cut contains eight planes in four stacking steps. Li₂ denotes two Li per primitive surface cell in that plane. Shift 1 puts O against A’s top and Li against the next A bottom.</figcaption>
</figure>

The [surface construction](surface-models.md) also finds two independent
translations in the plane. In these cubic crystals, each
translation runs along half a face diagonal. For a cubic edge \(a_0\),
its length is \(a_0/\sqrt{2}\). The two surface squares therefore have
edges of 2.8874 and 3.2907 Å. The latter is 14% longer. The corresponding
logarithmic strain is \(\ln(3.2907/2.8874)\approx0.131\).

## How the search works

Allow the one-to-one pairing to compete with larger repeats. An index
limit of 12 lets each crystal contribute up to 12 primitive surface cells.
The strain limit of 0.15 admits the small, highly mismatched pair so we
can see what a larger model buys us.

```python
search = calm.search_interfaces(
    a, b, max_principal_strain=0.15, max_supercell_index=12,
    max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
)
print(search.n_admitted, search.n_retained, len(search.pareto))
match = search.top(1)[0]
print(match.k_a, match.k_b, match.n_atoms_estimate)
```

```text
60 60 2
5 4 88
```

CALM admitted 60 distinct matches and returned all 60. Two lie on the
[Pareto front](coherent-matching.md#pareto-dominance). The first by score
uses five LiF cells and four Li₂O cells. Here is how those integers become
a pair of squares.

### Enumerate the possible repeats

A surface cell has infinitely many choices of basis. CALM enumerates each
sublattice once in [Hermite normal form](surface-supercells.md#enumerating-sublattices).
With vectors as columns, the matrices at index \(k\) have the form

\[
\begin{gathered}
H=\begin{pmatrix}p&r\\0&q\end{pmatrix},\qquad pq=k,\\
p,q>0,\quad 0\le r<p.
\end{gathered}
\]

At index five, \(p=1\) gives one choice and \(p=5\) gives five more.
At index four, \(p=1,2,4\) give seven choices in total. Across indices 1
through 12 there are 127 forms
per side before accounting for symmetry. The
[area test](coherent-matching.md#finite-enumeration) alone cuts the
16,129 possible pairs down to 6,632.

The selected match records the following representatives. You can inspect
them without rerunning the search.

```python
source = match.source_provenance
print(source["representative_source_H_A"])
print(source["representative_source_H_B"])
print(source["source_index_pairs"])
```

```text
[[5, 2], [0, 1]]
[[2, 0], [0, 2]]
[[5, 4], [10, 8]]
```

The first two lines give the integer matrices for the selected LiF and
Li₂O repeats, respectively. The last line lists two source index pairs, (5,4) and (10,8), among 32 descriptions of the selected square match. The 10∶8 pair repeats the 5∶4 cell twice. CALM removes
the shared repetition and compares symmetry-equivalent pairs only once
when counting distinct matches.

## Why five cells match four

Area alone cannot select the right patterns. A five-by-one rectangle
and a tilted square can each contain five primitive LiF surface cells.
First consider the rectangle. The short edge is only 2.8874 Å. The shortest nonzero
translation of the selected Li₂O square is 6.5813 Å. Pairing that LiF
edge with **any** translation of this Li₂O square would exceed the
0.15 strain limit.

Now consider the LiF repeat with vectors \((5,0)\) and \((2,1)\).
The first LiF vector \((5,0)\) looks far too long. Keep the second vector
\((2,1)\), then subtract the first from twice the second to get
\((-1,2)\). This is the short basis found by Gauss reduction. Its vectors
are perpendicular and both have length \(\sqrt{5}\) in units of the LiF
surface spacing. The lattice points have stayed fixed.

<figure class="calm-figure" markdown>

[![LiF has a tilted square spanning two grid intervals to the right and one up. On Li₂O a two-by-two square has nearly the same edge length.](../assets/figures/understand/lif-li2o-supercells.svg)](../assets/figures/understand/lif-li2o-supercells.svg)
  <figcaption>Both surface grids have the same drawing scale. Gold rings follow the same sites. Starting at each dark dot, follow the two arrows to read the columns of the paired matrices. The first paired vectors turn onto +x. Every site turns with its cell. The lengths remain 6.4565 and 6.5813 Å until strain is applied.</figcaption>
</figure>

The [matching algorithm](coherent-matching.md) chooses which translations
to pair. In this representative both Li₂O edges reverse, a half-turn that
preserves handedness. The matrices used to build the model are

\[
K_A=\begin{pmatrix}2&-1\\1&2\end{pmatrix},
\qquad K_B=\begin{pmatrix}-2&0\\0&-2\end{pmatrix}.
\]

CALM turns each slab and its repeat together until the first paired vector points along +x. LiF turns clockwise by 26.565° and Li₂O turns by 180° in their slab frames. The lengths remain \(L_A=6.4565\) and \(L_B=6.5813\) Å. Both principal strains are therefore
\(\ln(L_B/L_A)\approx0.01916\) using the unrounded lengths.
This shortcut works because the cells are square. Equal areas alone can
hide a [large shear](coherent-matching.md#principal-logarithmic-strains).
For an example from this same search, the
[oblique 136-atom pair](oblique-matching.md) has two closely matched
edge lengths and an 11.31° change in the angle between them.
[Compare the two cells as they share the strain](oblique-matching.md#compare-the-square-and-oblique-cells),
then [slide the oxide across each contact](oblique-matching.md#move-the-oxide-across-both-cells).

Compare the two nondominated candidates directly.

```python
for pair in sorted(search.pareto, key=lambda c: c.n_atoms_estimate):
    print(pair.n_atoms_estimate, f"{pair.max_principal_strain:.5f}",
          f"{pair.score:.4f}")
```

```text
20 0.13073 0.4358
88 0.01916 0.2532
```

| Pairing | LiF area (Å²) | Li₂O area (Å²) | Max. abs. log strain | Atoms | Score |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 ∶ 1 | 8.34 | 10.83 | 0.13073 | 20 | 0.4358 |
| 5 ∶ 4 | 41.69 | 43.31 | 0.01916 | 88 | 0.2532 |

The smaller model costs fewer atoms. The larger model requires less
strain. Both survive the Pareto comparison. With equal weight on normalized
size and mismatch, the larger model has the lower [score](coherent-matching.md#ranking-and-retention).
Its atom count is \(5\times8+4\times12=88\). A
[second 88-atom match](coherent-matching.md#two-ways-to-build-88-atoms)
uses two rectangles. It falls off the front because the square achieves
a smaller mismatch for the same cost.

## Share the strain and stack the slabs

Use the same selected occurrence. At `alpha=0.5`, CALM chooses the
[geometric midpoint](strain-registry.md#the-metric-path). For two squares
the common edge is \(\sqrt{L_A L_B}=6.5186\) Å. LiF stretches by a log
strain of +0.00958 while Li₂O compresses by −0.00958. This fixes the
two in-plane vectors; it does not set the separation between the slabs.

```python
interface = match.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
assert interface.candidate.occurrence_id == match.occurrence_id

atoms = interface.to_ase()
print(interface.stage, interface.n_atoms, round(interface.area_A2, 2))
print(atoms.cell.lengths().round(4).tolist())
print(interface.gap, interface.periodic_gap)
```

```text
built 88 42.49
[6.5186, 6.5186, 17.2691]
1.5 1.5
```

<figure class="calm-figure" markdown>

[![Side view of the stacked slabs showing the oxygen contact inside the cell and the lithium contact across the boundary.](../assets/figures/tutorials/first-interface-contacts.svg)](../assets/figures/tutorials/first-interface-contacts.svg)
  <figcaption>The stacking normal points up in both projections. The left view spans the interior gap and the right view spans the periodic gap. Each window shows four planes.</figcaption>
</figure>

Measuring between the outermost planes of each slab gives 6.125 Å of LiF and 8.144 Å of Li₂O. The builder inserts
one gap inside the repeat and another across its boundary. The resulting
height is \(6.125+1.5+8.144+1.5=17.269\) Å. The upper LiF block on the right belongs to
the next repeat and contributes no additional atoms to the count.

Both gaps are 1.5 Å because `periodic_gap` defaults to `gap`. At one
contact LiF faces oxygen. At the other it faces lithium. The area of
42.49 Å² is the area of **one** contact.

### Recover crystal directions

Let \(R_0\) be the conventional-to-slab rotation and \(R\) the candidate
rotation extended along z. Before strain the first build direction in
conventional axes is \(R_0^{\mathsf T}R^{\mathsf T}(1,0,0)^{\mathsf T}\).
For the [square match](#how-the-search-works) these cubic directions
are LiF [0 1 3] and Li₂O [0 −1 −1].

```python
import numpy as np

match = interface.candidate
for slab, rotation in ((match.surface_a, match.rotation_a), (match.surface_b, match.rotation_b)):
    R0 = np.asarray(slab.transforms["R_conv_to_slab"])
    R = np.eye(3)
    R[:2, :2] = rotation
    print((R0.T @ R.T @ [1., 0., 0.]).round(6).tolist())
```

```text
[0.0, 0.316228, 0.948683]
[0.0, -0.707107, -0.707107]
```

A physical construction shear \(D\) moves the sites. Relabelling an
integer basis or replacing a boundary vector alone does not. In aligned
axes the total homogeneous deformation is \(F_t=F_{\rm int}RDR^{\mathsf T}\).
A later cell deformation multiplies on the left. A material line follows
\(v_b=F_t RR_0v_0\). Express the **current** line in conventional axes with
\(R_0^{\mathsf T}R^{\mathsf T}v_b\). To recover its **parent**, first undo
the deformation with \(F_t^{-1}\). Normals transform by inverse transpose.
Ionic relaxation can also introduce nonaffine displacements.

For ASE row arrays a Cartesian map multiplies on the right by its transpose.
Track corresponding periodic images and subtract the block translation
when comparing positions. See [surface axes](../reference/units-conventions.md#surface-and-interface-axes).

## From a match to an energy

The positions in `atoms` are unrelaxed. The integer search establishes
geometric compatibility. It cannot tell us whether this termination or
[registry](strain-registry.md#registry-coordinates) is energetically favored.
[Slide the square and oblique cells across their GRACE energy maps](energetics.md#registry-energy-landscapes)
to compare changes in energy at fixed strain. Dividing by twice the
area gives a mean over the two chemically distinct contacts.

To inspect the coordinates in a viewer, [export the first interface](../learn/first-interface.md#build-and-export-one-candidate).
For a calculation with a potential, see the [Cu/Ni example](../learn/refine-relax-evaluate.md)
and [energy references](energetics.md#a-calculated-energy-cycle). If the bulk contains molecular
groups, check [bonds across the cut](molecular-cuts.md) before matching.
The [units and conventions](../reference/units-conventions.md) and
[Python API](../reference/public-api.md) cover the coordinate layout
and returned quantities.

## Related derivations { #explore-the-algorithms }

The [Theory overview](overview.md) connects the methods used here.
For the optional Python checks in each chapter, the table lists the
variables defined in this derivation.

| Topic | Variables |
| --- | --- |
| [Stacking steps and occupied planes](surface-models.md#the-100-square-in-both-crystals) | `lif`, `oxide`, `a`, `b` |
| [Neighbor images at the oxygen termination](molecular-cuts.md#which-lithium-neighbor-survives) | `oxide`, `b` |
| [Reduction of an index-five supercell](surface-supercells.md#enumerating-sublattices) | `match` |
| [Two 88-atom correspondences with different strains](coherent-matching.md#two-ways-to-build-88-atoms) | `a`, `b`, `search`, `match` |
| [Atomic arrangements at equal area](strain-registry.md#same-area-different-atomic-arrangements) | `search`, `match` |
| [Principal strain in an oblique cell](oblique-matching.md) | `a`, `b`, `search`, `match` |
| [Formula-unit counts for bulk references](energetics.md#count-formula-units-on-each-side) | `interface` |
