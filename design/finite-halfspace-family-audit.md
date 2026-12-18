# S03 follow-up: one signed low-albite gap-family certificate

## What this certifies

This is a private geometric experiment on the checked-in low-albite CIF
and signed conventional orientation **(1, 1, 1)**. The certificate is a
frozen in-memory record of version `private-finite-gap-family/1`. It is
not an ID, a serialization format, or a route for constructing publicly
classified surfaces. Existing v2 classification, snapshots and IDs do not
read it; the public albite stacking-order refusal remains in effect.

The inventory uses **resolved atomic-plane gaps**, not the public
0.3 Å layer clustering policy. It does not say that 26 experimentally
stable or physically realizable surface terminations exist. Each entry
says there is one unoccupied interval in the undeformed bulk geometry
along the declared signed normal. There is no ranking, slab relaxation,
chemistry model or cut-energy prediction.

## Frozen gap universe

Start with one complete primitive oblique stacking step in a single
signed frame: conventional Miller indices, primitive integer Miller
witness, proper rotation, oriented cell and actual ordered primitive
parent sites. The last step row has normal projection (d>0); lateral
periodicity uses the first two rows and their physical Gram metric.
An oriented fractional coordinate along the last row is therefore
(z/d). Record all projected occupied phases modulo one primitive step,
anchored at the occupied plane that the slab builder puts at zero.

One normalized midpoint per gap is sufficient: moving the boundary
within one open interval crosses no atom and leaves the finite selected
stack and rooted half-space unchanged up to origin. The last open
interval ends at the first plane in the next period. The private policy
requires every occupied phase to be individually resolved, so it
**refuses** coincident or numerically inseparable planes and ambiguous
periodic seams instead of inventing grouping rules. The stored seam
scale comes from the finite cut writer. An 8-ulp-at-one roundoff window
can restore the declared zero, but a second possible owner is refused,
and distinct planes must be more than twice the conservative phase
guard apart. The recorded phase guard is not the physical comparison
tolerance.

Independently, enumerate 3D Cartesian parent images in a half-open right
prism. Its Cartesian atom heights agree with all 26 gap brackets and
midpoints, including the last gap through the periodic seam. The
smallest gap is about 0.0022838 Å. At every midpoint compare both
recorded directed roots with three explicitly tiled primitive parent
steps, checking species, atom images and Cartesian-depth order. This does
not reuse the public layer-cluster enumeration or the private cut tags.
All 52 recorded roots meet that oracle for the frozen signed orientation.

## Reciprocal comparisons and partitions

The certificate declares a unique finite group of integral unimodular,
exact isometries of the recorded surface metric, with identity and
inverses present. For this audited albite case it is **identity-only**.
Completeness here means every gap and every comparison under that
declared group; the certificate does not discover crystallographic
operations or claim another group's completeness. The independent
species-depth signature oracle in this fixture excludes every distinct
gap pair regardless of lateral operation: the minimum difference in
the sorted species-resolved depth lists across the pairs exceeds
0.2284 Å for either direction.

Use the same frozen gap order for the upper face reading inward along
(-z) and lower face reading inward along (+z). For every unordered
pair and each declared operation, evaluate the operation from the first
gap to the second and its inverse on the reversed gap order. This
accounts for **325 pairs per face, 650 reciprocal records, 1,300
directional decisions** at (10^{-6}) Å lateral and inward-depth
tolerance. The 26 reflexive pairs per face follow from the exact
identity shift and unmodified atom map, so they are not repeated in
the ledger. With other declared groups the record contains every
operation, not just the first successful one.

A positive report must give a species/depth-preserving complete
bijection and a single exact rational/radical shift. Replay its
assigned edges under the same exact physical metric using bounded
periodic image lifts. Also replay the *implied inverse* of each
reported witness, with translation (-R^{-1} s) and inverse atom
permutation. The two searches can return different valid witnesses;
validity is stronger than requiring numerically equal shifts and does
not reject alternate symmetry-equivalent bijections. A disagreement,
unresolved comparison, invalid witness or exhausted budget returns no
certificate at all.

A directed adjacency relation is partitioned only when it is already a
union of disjoint cliques, as shown by identical closed neighborhoods
of all matched vertices. A nontransitive tolerance chain returns no
partition; connected components are **not** accepted as classes.
Top and bottom are reported in that order and never exchanged. The
intersection of the two certified relations reports equivalences
between separately evaluated **ordered observations**. It does not
prove there exists one joint operation and one shift matching a
two-sided slab. A stronger claim would require a joint witness.

All 650 albite comparisons rule out a match under the declared group,
so all 26 gaps are singletons in each directed observation and in the
ordered intersection. The Mg hcp (001) control with identity and
in-plane inversion has two gaps grouped in each direction, consistent
with public v2 on this control; its valid reciprocal positive witnesses
exercise the full validation code. An actual periodically spaced Cu
fixture demonstrates the non-clique rejection. Additional tests
exercise unresolved seams, candidate/pair/lift/replay caps, invalid
declared operation sets, and corrupted or contradictory witnesses.

**Still out of scope:** public routing or fallback, canonical
termination identities and persistence, general coincident-plane or
layer policy, discovering operation groups, cross-parent equivalence,
latent whole-slab matching and release qualification.
