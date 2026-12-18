# Finite slabs without a short perpendicular repeat

*Documentation draft for the experimental finite-cut workflow. It does not
describe a fallback in the released `generate_surfaces` API.*

## Start with the plane and the stacking step

Use a primitive bulk basis for this calculation. Write its cell as the matrix $B=[a\ b\ c]$, with lattice vectors in
its columns. For a signed Miller vector $\mathbf h=(h,k,l)^T$, increasing
$\mathbf h^T f$ points along the Cartesian normal $B^{-T}\mathbf h$, where $f$ is a
fractional position. Normalize this vector to obtain $\hat n$. The
integer pair $u_1,u_2$ spanning the in-plane translation lattice must
satisfy $\mathbf h^T u_i=0$; the corresponding Cartesian vectors are $Bu_i$.
If the indices were entered against a conventional cell, transform the
covector to the primitive basis and clear any denominators before finding
the integer kernel. The transformed indices must give the same signed
Cartesian normal. This uses the full translation lattice rather than the
conventional-cell grid.

A translation $t$ to the next equivalent stacking phase can be decomposed
into a normal step $d=\hat n\cdot t$ and an in-plane advance
$t_\parallel=t-d\hat n$. Even if $d>0$, the advance need not be zero.

## Distinguish two geometric questions

1. **Can the bulk be clipped to a finite slab?** Choose a cut inside an
   atom-plane gap and a thickness of $N$ whole stacking steps. Retain bulk
   sites in the resulting half-open interval of projected heights and
   tile them in the plane. For a gap-to-gap construction the plane
   separation is $Nd$; the span between the outermost retained atoms is
   usually smaller. Do not replace a selected cut with a nearby one.
2. **Does the bulk have a short perpendicular repeat?** Such a repeat
   requires an integer $m>0$ for which $m t_\parallel$ belongs to the
   in-plane translation lattice. A bounded search may not establish any such
   $m$. That does not invalidate the finite slab and does not demonstrate
   that the real material is incommensurate.

A finite slab can be placed in a simulation box whose third vector is
normal to the slab. This changes the choice of periodic image boundary,
not the retained Cartesian geometry. It is not an affine shear of the bulk.
Keep the original oblique translation in the evidence.

## Build a coherent interface from the selected finite slabs

Choose and record both cuts and the integer in-plane supercells. Apply the
specified strain partition to bring the two in-plane bases to the same
basis. Then apply the in-plane registry and place the second slab with the
requested normal gap. In a fully periodic cell there is a second gap between
the top of slab B and the periodic image of the bottom of slab A. Report both
gaps in their ordered A→B and B→A roles. These are separations between the
outer atomic planes, not bond lengths, adhesion or predictions of stability.

Two checked lengths are not enough to validate a build. Check retained
species and projected depths from independent parent-image clipping, as
well as the chosen in-plane mapping, handedness, matching strain, atom
membership and both periodic contacts. A geometric cut does not guarantee
an intact molecular motif or a chemically favorable termination.

### Development example: albite and anorthite

This calculation-free demonstration uses the ordered crystal structures
[low albite (COD 9001630)](https://www.crystallography.net/cod/9001630.html)
and [anorthite (COD 1000034)](https://www.crystallography.net/cod/1000034.html).
In the original CIF settings the signed cuts are albite (201) and
anorthite (101). In CALM's standardized settings the same directions are
(1, 1, 1) and (−1, 0, −2), respectively. The selected in-plane repeat has
indices 2 and 1 and contains 52 albite sites and 104 anorthite sites.
The unpartitioned principal Hencky mismatch is −2.19% and +2.12%.
An equal strain partition leaves each side at no more than 1.10% absolute
principal strain. The imposed 1.7 Å and 3.3 Å gaps are Si→O and O→Na,
respectively. A particular geometric match is not a prediction of an
epitaxial relation or equilibrium separation.

## Keep results and reproduction separate

Opening a stored geometry should recover the verified saved atoms, lattice,
identity and contact evidence without rerunning a search. Reproducing a
recipe is separate: check the input structure hashes, frame, selected cut,
integer matching maps, tolerances, registry and both gaps. A missing or
different source can prevent exact reproduction without invalidating an
intact saved result. A file with changed result bytes or contradictory
scientific evidence cannot be accepted as that result.

Do not assign existing classified-termination IDs to this path. Until
explicit finite-cut support is exposed, an unresolved short stacking
repeat still produces the existing public error; the developmental
artifact is not a supported CALM Project.

## Proposed static schematic

Use one side view of the same tilted stacking repeat twice. At left, mark
the signed normal, show one diagonal translation decomposed into its
normal and lateral components, and draw the two horizontal cut planes.
At right, repeat the **identical** retained atomic sites in a box with a
normal third vector; put unused parent sites in light gray. Use open/filled
site marks and solid/dashed lines for the distinction, not color alone.
An optional short second graphic should show A→B and B→A contacts in the
periodic stack with the neighboring cell drawn faintly. Do not depict a
failed closure search by changing the atomic positions.
