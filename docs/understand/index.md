# From bulk crystals to a coherent interface

<p class="calm-lede">How can LiF and Li₂O share a periodic boundary when their surface spacings differ by 14%? Follow one pair of (100) faces from the cubic crystals to an 88-atom interface.</p>

<figure class="calm-figure calm-steps" data-interval="5600" markdown>

[![Cubic LiF and Li₂O cells with the (100) planes shaded. The sequence follows the two cuts, their integer repeats, alignment, strain and stacking.](../assets/figures/understand/lif-li2o-build.svg)](../assets/figures/understand/lif-li2o-build.svg)
  <figcaption><span class="calm-still">The shaded faces are perpendicular to the first crystal axis. Boundary sites also appear in neighboring cells. The example below follows these two crystals through the construction.</span><span class="calm-narration" aria-live="polite"></span></figcaption>
</figure>

A coherent interface needs two independent translations that repeat both
crystals along the contact. We will choose two surfaces, find a pair of
nearly equal squares on them and stretch those squares to the same size.
The animation shows how the model is built. The sphere sizes distinguish
elements, and the movements illustrate geometric operations.

Run the Python blocks in order after [installing CALM](../install.md).
They use the same inputs and search bounds as the [first tutorial](../learn/first-interface.md).
Everything stays in memory. You can check the geometry without a calculator
or project. Keep the session open to
[explore the individual algorithms](#explore-the-algorithms) in any order.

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
At index four, \(p=1,2,4\) give seven choices in total. Frame 4 shows these
two slices of the search. Across indices 1 through 12 there are 127 forms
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

The first two lines are the fourth and second patterns in their respective
rows in frame 4. The last line records two ways the search reached the
same match. A 10-to-8 pair repeats the 5-to-4 interface twice. CALM removes
the shared repetition and compares symmetry-equivalent pairs only once
when counting distinct matches.

## Why five cells match four

Area alone cannot select the right patterns. Consider the second LiF
pattern in frame 4. Its rectangular repeat is five cells wide and one
cell tall. The short edge is only 2.8874 Å. The shortest nonzero
translation of the selected Li₂O square is 6.5813 Å. Pairing that LiF
edge with **any** translation of this Li₂O square would exceed the
0.15 strain limit.

Now try the outlined LiF pattern instead.
The first LiF vector \((5,0)\) looks far too long. Keep the second vector
\((2,1)\), then subtract the first from twice the second to get
\((-1,2)\). This is the short basis found by Gauss reduction. Its vectors
are perpendicular and both have length \(\sqrt{5}\) in units of the LiF
surface spacing. The lattice points have stayed fixed.

<figure class="calm-figure" markdown>

[![LiF has a tilted square spanning two grid intervals to the right and one up. On Li₂O a two-by-two square has nearly the same edge length.](../assets/figures/understand/lif-li2o-supercells.svg)](../assets/figures/understand/lif-li2o-supercells.svg)
  <figcaption>Both surface grids have the same drawing scale. Starting at each dark dot, follow the two arrows to read the columns of the paired matrices.</figcaption>
</figure>

The [matching algorithm](coherent-matching.md) chooses which translations
to pair. In this representative both Li₂O edges reverse, a half-turn that
preserves handedness. The matrices used to build the model are

\[
K_A=\begin{pmatrix}2&-1\\1&2\end{pmatrix},
\qquad K_B=\begin{pmatrix}-2&0\\0&-2\end{pmatrix}.
\]

A rigid rotation aligns the edges. The two squares still have different
lengths, \(L_A=6.4565\) and \(L_B=6.5813\) Å. Both principal strains are therefore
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
strain of +0.00958 while Li₂O compresses by −0.00958. Frame 7 shows the
resulting contact planes viewed along the normal.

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

Read the last frame from left to right. Measuring between the outermost
planes of each slab gives 6.125 Å of LiF and 8.144 Å of Li₂O. The builder inserts
one gap inside the repeat and another across its boundary. The resulting
height is \(6.125+1.5+8.144+1.5=17.269\) Å. The pale plane belongs to
the next repeat and contributes no additional atoms to the count.

Both gaps are 1.5 Å because `periodic_gap` defaults to `gap`. At one
contact LiF faces oxygen. At the other it faces lithium. The area of
42.49 Å² is the area of **one** contact.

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

## Explore the algorithms

Each chapter picks up the same calculation. The right column lists
the variables to keep from the Python blocks on this page.

| Question | Variables |
| --- | --- |
| [Why do four steps give four LiF planes but eight Li₂O planes?](surface-models.md#the-100-square-in-both-crystals) | `lif`, `oxide`, `a`, `b` |
| [Which lithium neighbor does the bottom oxygen lose?](molecular-cuts.md#which-lithium-neighbor-survives) | `oxide`, `b` |
| [How does the fourth index-five pattern become a square?](surface-supercells.md#enumerating-sublattices) | `match` |
| [Why do two 88-atom matches have different strains?](coherent-matching.md#two-ways-to-build-88-atoms) | `a`, `b`, `search`, `match` |
| [What do the two cells look like at equal area?](strain-registry.md#same-area-different-atomic-arrangements) | `search`, `match` |
| [How much strain can a change of angle hide?](oblique-matching.md) | `a`, `b`, `search` |
| [Why subtract 20 LiF and 16 Li₂O formula units?](energetics.md#count-formula-units-on-each-side) | `interface` |
