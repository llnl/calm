# Surface models

<p class="calm-lede">A Miller index identifies a family of bulk lattice planes. Sliding a cut between successive planes can expose different atoms even though the surface lattice stays the same.</p>

In the cubic [LiF/Li₂O example](index.md#cut-the-two-crystals), the
signed (100) normal points along [100], from the bottom face to the
top. A stacking step advances from one bulk lattice plane to the next
equivalent one. The atomic basis can put several occupied planes in
one step. Four steps give four planes in LiF and eight in Li₂O.

<figure class="calm-figure" markdown>

[![The same nine Li₂O(100) planes seen edge-on. Shifting the pair of cuts up one plane removes the lowest Li layer and includes the highest. Shift 0 has a lithium plane below and oxygen above. Shift 1 has oxygen below and lithium above.](../assets/figures/understand/surface-construction-workflow.svg)](../assets/figures/understand/surface-construction-workflow.svg)
  <figcaption>Pale sites fall outside the cut. Each dashed line bisects a gap between planes in the bulk. Looking along the second in-plane vector, the two lithium sites per surface cell alternate with one oxygen site. The tutorial uses shift 1. Each shaded Li₂O cut contains eight planes in four stacking steps. Li₂ denotes two Li per primitive surface cell in that plane. Shift 1 puts O against A’s top and Li against the next A bottom.</figcaption>
</figure>

## Distinct terminations

CALM groups sites by height, retaining species and lateral positions.
It considers cuts midway between successive layers, including the last
layer and the first in the next image. It compares the decorated sequences
seen from each face under the allowed symmetry operations, preserving
the order of top and bottom. The returned `termination_shift` is a discrete
index. Two planes with the same outermost species can have different
subsurface arrangements.

The symmetry classification tracks the lateral shift accumulated over
stacking steps. If CALM cannot establish a repeat within its bound, see
[stacking search limits](../use/surfaces.md). For molecules, also check
[which bonds survive the cut](molecular-cuts.md).

`calm.generate_surfaces()` returns a collection. Use `.one(...)` with enough
information to select a single slab. At the interior contact, side A
contributes its **top** face and side B contributes its **bottom** face.
The other faces meet across the periodic boundary. CALM does not infer
the physically correct termination.

## Translations in the Miller plane

Enter `miller` as three integers in the standardized conventional basis.
CALM reduces the indices by their positive greatest common divisor and
transforms the plane into the primitive bulk basis. Reversing all signs
reverses the normal. The zero triple has no normal.

Write the signed conventional indices as a column \(h\). In
conventional fractional coordinates \(y\), planes of constant height
satisfy \(h^{\mathsf T}y=\mathrm{constant}\). To find the primitive
translations, express that condition in primitive coordinates.
Let \(C\) and \(P\) contain the conventional and primitive cell vectors
as columns, with \(C=PT\). A point with primitive fractional coordinates
\(x\) has conventional coordinates \(T^{-1}x\). Substitution in the plane
equation gives

\[
h^{\mathsf T}T^{-1}x=(T^{-\mathsf T}h)^{\mathsf T}x.
\]

This is why the Miller indices transform by the inverse transpose. CALM
clears denominators and divides out the common integer factor to obtain
the primitive covector \(\mathbf m\). The direction of the normal survives
this rescaling. The spacing of equivalent lattice planes can change.

### The (100) square in both crystals

Both conventional cells are face centered. For cubic edge \(a_0\), the
primitive axes in these two inputs are

\[
P=\frac{a_0}{2}
\begin{pmatrix}0&1&1\\1&0&1\\1&1&0\end{pmatrix}.
\]

Since \(C=a_0 I\), the conventional normal \(h=(1,0,0)^{\mathsf T}\)
becomes \((0,1/2,1/2)^{\mathsf T}\) and hence
\(\mathbf m=(0,1,1)^{\mathsf T}\). A primitive integer translation
\(\mathbf u\) lies in the surface when it obeys the Weiss zone law

\[
\mathbf m^{\mathsf T}\mathbf u=0.
\]

Here the last two entries must sum to zero. The columns
\(u=(1,0,0)^{\mathsf T}\) and \(v=(0,1,-1)^{\mathsf T}\) generate **every**
solution \((i,j,-j)^{\mathsf T}=iu+jv\). In Cartesian coordinates,

\[
\begin{aligned}
Pu&=\tfrac{a_0}{2}(0,1,1)^{\mathsf T},\\
Pv&=\tfrac{a_0}{2}(0,-1,1)^{\mathsf T}.
\end{aligned}
\]

These half diagonals are perpendicular. Their cross product points
along positive \([100]\) and has magnitude \(a_0^2/2\). Using the full
conventional face would count the primitive surface cell twice.

<figure class="calm-figure" markdown>

[![An arrow points along [100] out of the highlighted LiF face. In the face view two half-diagonals from F to F enclose a primitive square around a Li site.](../assets/figures/understand/lif-100-plane.svg)](../assets/figures/understand/lif-100-plane.svg)
  <figcaption>The face view looks toward the crystal from the positive [100] side. The two arrows start on the same fluorine site. Translating by either vector reproduces both the Li and F sublattices. Boundary sites include periodic images.</figcaption>
</figure>

For general indices CALM uses Bézout identities to find \(u,v,w\) with
\(u\times v=\mathbf m\) and \(\mathbf m^{\mathsf T}w=1\).
Then \(\det[u\ v\ w]=(u\times v)^{\mathsf T}w=1\). Consequently any
integer translation can be written as \(t=i u+j v+k w\) with
integer \(i,j,k\). Since \(\mathbf m^{\mathsf T}t=k\), the translation
lies in the surface precisely when \(k=0\). This shows that \(u,v\)
span the whole in-plane translation lattice, not just a sublattice.

These two translations exhibit the surface lattice. Several directions can be equally short. Use the [recorded rotation](index.md#recover-crystal-directions) to identify the chosen axes.

### Rotate the slab without straining it

[Gauss reduction](surface-supercells.md#gauss-reduction-of-the-fourth-pattern)
changes which two lattice vectors represent the same plane. After
choosing the vectors, CALM fixes their orientation in Cartesian
coordinates. Let \(\hat z\) be the Cartesian unit normal in the signed
Miller direction, and let \(\hat x\) point along the first reduced
in-plane vector. Set \(\hat y=\hat z\times\hat x\). Dotting a Cartesian
position with these three unit vectors gives its slab coordinates.

This is a proper rotation: the frame is orthonormal and right-handed.
It takes the first surface vector to positive \(x\) and the signed
normal to positive \(z\). It preserves lengths, angles and handedness.
A shape comparison can treat some reflected bases as equivalent;
reflecting an atomic motif is not an allowed substitute for rotating
it into the slab frame. The later [common-cell deformation](strain-registry.md#the-metric-path)
changes the lattice when the surfaces have a mismatch.

## Stacking and cleavage

### One step along the normal

The unit normal is \(\hat n=P^{-\mathsf T}\mathbf m/
\|P^{-\mathsf T}\mathbf m\|\). Every choice of \(w\) above advances by

\[
d=\hat n^{\mathsf T}Pw
=\frac{1}{\|P^{-\mathsf T}\mathbf m\|}
=\frac{|\det P|}{\|Pu\times Pv\|}.
\]

In our two crystals \(d=a_0/2\). For example, \(w=(0,0,1)^{\mathsf T}\)
advances by half the cubic edge and shifts laterally by half an edge.
After two steps \(2Pw-Pu+Pv=(a_0,0,0)^{\mathsf T}\) restores the
original lateral registry. The four-step bulk block is \(2a_0\) tall.

### From a periodic block to a finite slab

**Perpendicular closure** requires a bulk translation exactly parallel
to the normal. After a chosen number of steps, the accumulated lateral
shift must be an integer combination of the surface translations. In
the (100) example a single step misses that condition and two satisfy it.
A **finite slab** only requires selecting the sites between two cuts.
Its top need not continue into an identical bulk layer above it.

In FCC (111), successive atomic planes occupy different lateral positions
in an ABC sequence. A two-layer block needs a sideways translation to
continue that sequence in the bulk. CALM uses the full stacking vector
when choosing which periodic images belong to the cut. It then sets the
slab's third vector along the surface normal, preserving the lateral
offsets of the selected atoms without shearing them.

With `vacuum=0`, the slab retains the normal height of the block. Repeating
that standalone cell along the normal can change the stacking across its
boundary, so use the original bulk for bulk calculations.

During matching, CALM checks symmetry on a temporary copy with the slab
in the middle third of the cell. The gap to the next copy exceeds the
slab thickness, which prevents a symmetry operation from exchanging
layers through the periodic boundary. This check leaves the generated
slab and the final bicrystal dimensions unchanged.

### Count the occupied planes

Measure heights from the first occupied plane after the cut. Each LiF
step contains one mixed Li–F plane. With shift 1, each Li₂O step begins
with one O and has two Li halfway to the next O plane. With \(L\)
steps, the last plane sits at \((L-1)d\) in LiF and
\((L-1)d+d/2\) in this oxide. Thus removing the unused part of the
last step gives different atom spans.

| Quantity | LiF | Li₂O |
| --- | ---: | ---: |
| Square edge (Å) | 2.8874 | 3.2907 |
| Area (Å²) | 8.3372 | 10.8285 |
| Plane spacing (Å) | 2.0417 | 1.1634 |
| Occupied span (Å) | 6.1251 | 8.1440 |

Check the planes directly on `a` and `b` from the
[cutting step](index.md#cut-the-two-crystals). Rounding here groups
heights that agree to the displayed precision.

```python
import numpy as np

for slab in (a, b):
    z = slab.to_ase().positions[:, 2]
    planes, counts = np.unique((z - z.min()).round(4), return_counts=True)
    print(slab.transforms["miller_primitive"], counts.tolist(), planes[-1])
```

```text
[0, 1, 1] [2, 2, 2, 2] 6.1251
[0, 1, 1] [1, 2, 1, 2, 1, 2, 1, 2] 8.144
```

## Slab thickness and vacuum

Instead of specifying `layers`, suppose we need a minimum atom span
\(t=8\) Å. For a particular cut let \(h_1\) be the span within one
step. Solving \(h_1+(L-1)d\ge t\) for the smallest positive integer
\(L\) gives, away from the numerical tolerance,

\[
L=1+\max\left(0,\left\lceil\frac{t-h_1}{d}\right\rceil\right).
\]

For LiF, \(h_1=0\). For Li₂O, \(h_1=d/2\). The two crystals now
need different step counts. CALM checks the realized span and uses a
common count sufficient for the cuts generated together for each bulk.

```python
for crystal, shift in ((lif, 0), (oxide, 1)):
    thick = calm.generate_surfaces(crystal, miller=(1, 0, 0), thickness=8.0)
    slab = thick.one(termination_shift=shift)
    print(slab.layers, f"{slab.thickness:.4f}", slab.n_atoms)
```

```text
5 8.1669 10
4 8.1440 12
```

An 8 Å target would increase the five-to-four model to
\(5(10)+4(12)=98\) atoms. Keep `a` and `b` at four steps for the
88-atom example. Adding vacuum never increases the occupied span.

The ASE slab remains periodic along all three axes. With `vacuum=5`,
CALM adds 5 Å on each side, leaving 10 Å between the outermost atom
planes across the periodic boundary. Exporting a POSCAR preserves this
cell. ASE reads it back as periodic in all three directions.

When checking whether a molecule survived cleavage, allow images in the
surface plane and exclude images across the normal boundary. For a
periodic simulation, check convergence with increasing vacuum. Interactions
between images depend on the calculator, electrostatics and property of
interest.

The [bicrystal builder](strain-registry.md#two-gaps-per-repeat) sets
both gaps independently of that vacuum. Check thickness convergence
separately. These ideal bulk-derived slabs omit reconstructions, vacancies,
adsorbates and charge compensation. An allowed cut is not necessarily
thermodynamically stable.

The [image test](molecular-cuts.md#which-lithium-neighbor-survives) follows
one oxygen across the two possible cuts. For matching, carry the two square
bases and their 8- and 12-atom motifs into
[supercell enumeration](surface-supercells.md#enumerating-sublattices).

## Limits of the lattice searches

### Bounded stacking search

Let \(D=[Pu\ Pv]\) and \(c=Pw\). Within the family \(c+Dz\) with
\(z\in\mathbb Z^2\), all normal advances are equal. Minimizing the squared
length over **real** coefficients gives the normal equations

\[
(D^{\mathsf T}D)z_*=-D^{\mathsf T}c.
\]

CALM checks integer pairs within two steps in each direction from the
rounded minimum and chooses a shortest vector in this window. A winner on the search boundary raises
an error. Even an interior winner can have a shorter equivalent outside
the square for a skew basis. This choice represents the lattice and
introduces no physical shear.

### Bounded c-tilt search

In the periodic bulk block used to identify terminations, CALM minimizes
the lateral projection of the third cell vector. This search extends six
integer steps on each side of the rounded continuous solution. Adding in-plane vectors leaves
the normal component unchanged. CALM can therefore compare full squared
lengths exactly in the primitive lattice before rotation. For an exact tie,
CALM keeps the historical choice of slab origin by comparing the normalized
in-plane projections in the rotated frame, then favoring smaller integer
coefficients. A minimum on the boundary is rejected. A larger
search can yield a smaller tilt even when the six-step minimum is interior.

## References

- W. Sun and G. Ceder, “Efficient creation and convergence of surface slabs,” *Surface Science* **617**, 53–59 (2013), [doi:10.1016/j.susc.2013.05.016](https://doi.org/10.1016/j.susc.2013.05.016).
- A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), [doi:10.1088/1361-648X/aa680e](https://doi.org/10.1088/1361-648X/aa680e).
