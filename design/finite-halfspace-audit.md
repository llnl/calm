# Finite half-space comparison audit (S03)

This private prototype does not assign an ID or change `generate_surfaces`.
It can compare directed cuts without finding a short perpendicular repeat.
It is not an automatic fallback for v2.

## Finite representation

Let `U = [a b]` contain the two surface vectors and `t` be one bulk
stacking translation. With `G = UᵀU`, record the in-plane fractional
advance `s = G⁻¹Uᵀt` and normal advance squared
`d² = tᵀt − (Uᵀt)ᵀs` in the exact rational metric of the stored primitive
parent basis. Replacing `t` with `t + U n` for integer `n` does not change
`s` on the surface torus. The upper face reads inward with `−s` and the
lower face reads inward with `+s`.

Record species, fractional position and inward depth for every atom in
one full step, rooted at its outermost actual site. In step `k`, add `k s`
in plane and `k d` in depth. For the primitive plane repeat, any additional
fractional translation that preserves the complete decorated motif would
also preserve the full bulk and contradict primitivity. The argument does
not apply to larger nets or incomplete motifs. The prototype requires
a signed, unsheared unit-index step from the existing primitive builder,
and checks the parent species multiset.

A comparison takes one supplied in-plane operation preserving the signed
normal. It checks the normal step squared and transformed advance exactly
on stored values because a small period error could accumulate without
bound. Atom assignments preserve species and separate bounds in Å
for inward depths and shortest periodic lateral distances. Neither
rounded hash buckets nor separately fitted layer shifts certify a match.

## Lateral metric and witness

In a common fractional chart, a compatible source/target atom pair
permits all shifts within `ε` of the relative position, modulo lattice
translations. The physical residual is
`min_{n∈Z²} sqrt((u+n)ᵀG(u+n))`, not a componentwise wrapped distance.
The procedure certifies one shift permitting one perfect atom bijection.

Pick an anchor atom with the fewest candidate partners. Every assignment
includes one of these pairs, so inspect one chart around each partner's
shift. Use the closed anchor disk of radius `ε` as the local domain.
If another disk intersects it, the displacement of its center has
squared metric length at most `4 ε²`. For every component, the bound
`|v_i|² ≤ (G⁻¹)_ii vᵀGv` gives a finite interval of integers to check.
Conservatively bound each interval with integer square roots, traverse
lazily, and retain only centers whose **exact** metric distance passes.
Several lifts of one atom pair contribute to the same graph edge.

If a finite collection of equal-radius closed disks has common
intersection, that intersection either contains a center or has a
boundary point shared by two distinct supporting circles (including
tangency). Thus enumerating the lifted centers and pairwise boundary
intersections, subject to the anchor disk, is sufficient. For centers
`a,b`, set `m=(a+b)/2`, `v=b−a`, and `q=J G v`, where `J` rotates by
a quarter turn in chart coordinates. Then `vᵀGq=0` and
`qᵀGq=det(G) vᵀGv`. Each intersection is
`m ± q sqrt((ε²−vᵀGv/4)/(det(G) vᵀGv))`. Duplicates are removed first;
tangent circles give one midpoint. Substituting a candidate into a
disk yields the sign of a rational `x + y sqrt(z)`: when the terms
disagree in sign, compare their squares to decide inclusion. This
checks the exact closed boundary without rounding the witness.
Return the algebraic shift modulo integers and the index of the paired
target atom in source order.

Exact metric isometries give the same completed result in either
direction and after unimodular rebasing. For a near-isometry due to
stored-metric roundoff, pull both metrics into one chart and form their
average. Exact quadratic-form comparisons check that both lie between
`(1−64·2⁻⁵²)Gavg` and `(1+64·2⁻⁵²)Gavg`. The bounds preserve
congruence and reversal. A witness for the upper bound proves MATCH
for both metrics; exhaustion under the lower bound proves NO_MATCH
for both. When the bounds do not settle the question, return UNRESOLVED.
A map outside the isometry envelope is rejected as a supplied map,
not as proof against other operations. Site/tolerance floats are treated
as exact stored numbers, not as exact physical observations.

**Budget:** the solver caps input pairs, center/center-pair trials,
and total lift or disk-inclusion probes across both envelope searches.
It reports UNRESOLVED if a cap interrupts the decision. A trial can
still solve a cubic assignment in the motif atom count, and lifting
cost can increase for heavily skewed unreduced gauges. Caps do not
prove large-motif performance. Decisions below the caps do not depend
on the perpendicular stacking order. Budget-limited outcomes can
depend on basis and order. The tolerance relation is not transitive
and does not define canonical termination classes.

## Evidence and limits

- In both inward directions, seven selected commensurate fcc, diamond,
  hcp, wurtzite, antifluorite, quartz and rutile cases agree with v2.
  Existing public identity and construction code remains unchanged.
- Five signed low-albite orientations match direct Cartesian primitive
  image enumeration over four directed steps. Their existing public
  stacking-order refusal remains unchanged; this prototype does not
  provide public fallback or new IDs.
- For the NaCl rumpling counterexample, v2's layer means erase the reversal
  of the outermost species. The private comparison does not merge the
  roots, proving the two semantics differ even in a commensurate case.
- The former hexagonal counterexample now gives the same physical decision
  in both directions. Exact tangent, one-ULP rejection, near-metric
  ambiguity, three disks with pairwise but no common overlap, skew
  minimum images, Hall deficiency, work limits and exact rebase
  metamorphism are tested. An independent exact minimum-disk oracle
  first enumerates compatible permutations and lifts, then minimizes via
  one-point, diameter and circumcenter supports for 100 seeded motifs in
  five operation/rebase/reversal variants. It validates returned witnesses
  independently.

**S04 remains separate:** do not route public classification through this
audit. A future versioned identity still needs a class-level policy,
reproducible snapshots, comparison against the legacy decorated
terminations, and qualification across alternate lattice gauges. Neither
a pairwise MATCH nor a successful regression suite authorizes that change.
