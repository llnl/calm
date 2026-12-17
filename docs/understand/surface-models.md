# Surface models

<p class="calm-lede">
Understand how a crystallographic plane becomes a finite periodic slab, why one orientation can produce several terminations, and which parts of the model are exact geometry versus user-controlled approximation.
</p>

## Scientific question

A solid–solid interface model begins with two finite surface slabs. For each side, the modeling problem is:

> Which crystallographic plane, finite thickness, vacuum separation, and ordered surface termination represent the contact that will be joined?

A Miller index identifies a family of bulk lattice planes. It does **not** by itself define a unique atomistic surface. The same orientation can admit several cleavage positions, top/bottom termination pairs, slab thicknesses, and reconstructions.

## Physical interpretation

CALM separates the surface problem into three layers:

1. **Bulk crystallography** determines the plane family and its periodic in-plane translations.
2. **Finite-slab construction** chooses how much material is retained and how periodic images are separated normal to the surface.
3. **Termination selection** chooses the ordered atomic faces exposed at the top and bottom of the slab.

<figure class="calm-figure calm-figure--wide" markdown>
  <span class="calm-figure__scroll-hint">Scroll horizontally to inspect the complete figure.</span>

[![Three-stage diagram showing selection of a bulk Miller plane, recovery of the primitive periodic surface net, and construction of a finite slab with an explicit top termination, thickness, and vacuum.](../assets/figures/understand/surface-construction-workflow.svg)](../assets/figures/understand/surface-construction-workflow.svg)
  <figcaption>The plane and primitive surface net follow from the bulk lattice. Termination, thickness, vacuum, and centering are additional model choices.</figcaption>
</figure>

The result is an ideal periodic model. It is best interpreted as a controlled starting point for coherent matching and atomistic calculation—not as a prediction of an equilibrium surface.

## Definition

Let the bulk direct-lattice basis be the column matrix

\[
\mathbf A=
\begin{bmatrix}
\mathbf a_1 & \mathbf a_2 & \mathbf a_3
\end{bmatrix},
\]

and let the primitive Miller covector be

\[
\mathbf m=(h,k,l)^{\mathsf T}.
\]

An integer bulk translation \(\mathbf u\in\mathbb Z^3\) lies in the selected plane when it satisfies the Weiss zone law

\[
\mathbf m^{\mathsf T}\mathbf u=0.
\]

Two independent solutions \(\mathbf u\) and \(\mathbf v\) define periodic surface translations

\[
\mathbf s_1=\mathbf A\mathbf u,
\qquad
\mathbf s_2=\mathbf A\mathbf v.
\]

Their in-plane area is

\[
A_{hkl}=\|\mathbf s_1\times\mathbf s_2\|.
\]

CALM aligns the surface normal with the stacking axis. The finite slab
has a layer count or target thickness, an ordered pair of terminations,
optional vacuum and a deterministic origin and wrapping convention.

A termination is not just the species in the outermost plane. It is the periodic surface motif produced by a particular cleavage shift, including its ordered top and bottom faces.

### Bounded stacking search

A primitive stacking vector can be changed by integer multiples of the
two in-plane vectors without changing the layer step. CALM minimizes its
three-dimensional length within two integer steps in each direction from
the rounded continuous minimum. A winner on the search boundary raises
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

### From a periodic block to a finite slab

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

## How CALM uses it

`calm.generate_surfaces(material, miller=..., layers=..., vacuum=...)` returns
finite surface alternatives for one orientation. `SurfaceCollection.one()`
selects one exact model without requiring a saved project.

For normal interface assembly:

- side A contributes its **top** face;
- side B contributes its **bottom** face.

That convention makes contact chemistry explicit. Two surface records with the same Miller index but different cleavage shifts or ordered faces are different scientific inputs.

Useful inspection fields include:

- parent material;
- Miller index;
- layer count or physical thickness;
- vacuum;
- top and bottom termination labels;
- termination shift;
- periodic cell and atom count.

The [Surfaces and terminations](../use/surfaces.md) chapter shows how to enumerate, inspect, and select these models.

## What the user controls

### Orientation

Pass three exact integers in the standardized conventional basis.
CALM divides by their positive greatest common divisor, preserving the
sign of the normal. The all-zero triple is invalid. Both the reduced
conventional and primitive indices must fit the signed integer range
in both orientations, from \(-(2^{63}-1)\) through \(2^{63}-1\) on
64-bit builds. This is a representation limit. Large indices can still
exceed construction or classification limits.

Choose Miller indices that represent the scientific case of interest. CALM can construct a requested orientation; it does not decide which facet is stable, exposed, or experimentally prevalent. CALM does not infer the physically correct termination.

### Thickness

The slab should be thick enough that its interior approximates the intended bulk-like environment. Convergence must be checked for the calculator and observable of interest.

A layer count gives direct crystallographic control. A target physical thickness is useful when comparing orientations with different interplanar spacings.

### Vacuum

The ASE slab remains periodic along all three axes. With `vacuum=5`,
CALM adds 5 Å on each side, leaving 10 Å between the outermost atom
planes across the periodic boundary. Exporting a POSCAR preserves this
cell. ASE reads it back as periodic in all three directions.

When checking whether a molecule survived cleavage, allow images in the
surface plane and exclude images across the normal boundary. For a
periodic simulation, check convergence with increasing vacuum. Interactions
between images depend on the calculator, electrostatics and property of
interest.

### Termination enumeration

Enumerating terminations is appropriate when distinct cleavage shifts or ordered faces may change interface chemistry. Generating one reduced alternative is valid only when that restriction is deliberate.

### Contact-face assignment

Selecting a slab is not enough; confirm that the face used on side A or B is the intended one. Reversing the slab can change the contacting species and local motif without changing the Miller index.

## Assumptions and limitations

- CALM constructs ideal bulk-derived slabs. It does not predict reconstructions, adsorbates, vacancies, segregation, or charge compensation.
- Termination multiplicity is not a polarity analysis. CALM does not infer oxidation states, dipoles, or electrostatic stability.
- A finite slab may suppress long-period reconstructions and couple its two surfaces through an insufficiently thick interior.
- Vacuum removes direct periodic contact only approximately; calculator-specific long-range interactions may remain.
- A geometrically valid surface is not necessarily thermodynamically stable.
- Different bulk preparation states—unrelaxed, optimized, magnetic, charged, or otherwise constrained—produce different surface models.

These limitations should be treated as part of the model definition, not as post-processing details.

## Related workflow

- [Materials](../use/materials.md) prepares the bulk structures from which slabs are generated.
- [Surfaces and terminations](../use/surfaces.md) gives the operational workflow.
- [Molecular groups at a surface cut](molecular-cuts.md) shows how to check a carbonate group.
- [Surface cells and supercells](surface-supercells.md) explains how periodic surface cells are represented and enlarged.
- [Searches and candidates](../use/searches.md) uses two selected surfaces as the inputs to coherent matching.
- [Supported scope](../reference/supported-scope.md) summarizes the physical models CALM does and does not provide.

## References

- W. Sun and G. Ceder, “Efficient creation and convergence of surface slabs,” *Surface Science* **617**, 53–59 (2013), [doi:10.1016/j.susc.2013.05.016](https://doi.org/10.1016/j.susc.2013.05.016).
- A. H. Larsen *et al.*, “The Atomic Simulation Environment—A Python library for working with atoms,” *Journal of Physics: Condensed Matter* **29**, 273002 (2017), [doi:10.1088/1361-648X/aa680e](https://doi.org/10.1088/1361-648X/aa680e).
