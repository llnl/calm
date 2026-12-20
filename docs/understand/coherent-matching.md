# Coherent lattice matching

<p class="calm-lede">A lattice correspondence pairs two independent translations of one surface supercell with two translations of the other. The deformation between the paired bases determines the principal logarithmic mismatch. Supercells with the same areas and atom counts can require very different deformations.</p>

## From two supercells to a correspondence

First pair one translation on side A, of length \(L_A\), with one on
side B, of length \(L_B\). Align them by a rigid rotation. The stretch
from A to B is \(\lambda=L_B/L_A\) and its logarithmic mismatch is
\(\varepsilon=\ln\lambda\). This number is dimensionless. Reversing the
comparison reverses its sign. Positive values mean extension from A to B.

For the [square surface repeats](surface-supercells.md#integer-supercells)
of LiF and Li₂O, \(L_A=6.4565\) Å and \(L_B=6.5813\) Å. The ratio
is about 1.01934, giving \(\varepsilon\simeq+0.01916\) using unrounded
lengths. The second perpendicular pair has the same ratio. Neither
slab has yet been strained.

Now consider LiF(100) and Li₂O(100) slabs four stacking steps thick. Five
primitive surface cells of LiF and four of Li₂O give 88 atoms whether
the paired supercells are squares or long rectangles. The maximum
absolute principal logarithmic mismatch before strain partitioning is
0.01916 for the squares and 0.13073 for the rectangles.

The table gives edge lengths in units of each crystal’s
[surface spacing](surface-models.md#count-the-occupied-planes),
\(s_A=2.8874\) Å for LiF and \(s_B=3.2907\) Å for Li₂O. The ratios
compare the physical lengths.

| Pair of cells | LiF edges | Li₂O edges | Ratios of B to A |
| --- | --- | --- | --- |
| Tilted square and square | \(\sqrt5,\sqrt5\) | \(2,2\) | 1.01934, 1.01934 |
| Two long rectangles | \(1,5\) | \(1,4\) | 1.13966, 0.91173 |

In both rows we pair perpendicular edges in the order shown. For these
cells the ratios are the principal stretches. Their **product** is the
same. Their **individual values** determine whether a given strain limit
can be met. With a tighter limit of 0.03 only the square would qualify.

### One direction is insufficient

Consider a 2 by 3 Å rectangle. Keep the lower edge fixed and translate
the upper edge by 2 Å to the right. Both the area and the horizontal
edge length stay fixed. The two originally equal diagonals, each
\(\sqrt{13}\) Å long, now measure 5 and 3 Å. A single length ratio
cannot describe this shear.

<figure class="calm-figure" markdown>

[![Two diagonals with equal initial lengths separate into a longer solid diagonal and a shorter dashed one when the rectangle shears.](../assets/figures/concepts/shear-diagonals.svg)](../assets/figures/concepts/shear-diagonals.svg)

<figcaption>Shifting the top edge 2 Å to the right preserves the area and changes the lengths of the diagonals.</figcaption>
</figure>

Pair the horizontal edges first and the upward edges second. Each
column below gives the Cartesian components of one edge in Å. The
dimensionless map \(F\) takes vectors on A to their partners on B.

\[
S_A=\begin{pmatrix}2&0\\0&3\end{pmatrix},\quad
S_B=\begin{pmatrix}2&2\\0&3\end{pmatrix},\quad
F=S_BS_A^{-1}=\begin{pmatrix}1&2/3\\0&1\end{pmatrix}.
\]

## Principal logarithmic strains

For any two nonsingular paired bases, define the metric on each side
by \(G_i=S_i^{\mathsf T}S_i\), for \(i=A,B\). Its entries are dot
products in Å². Rotating either crystal rigidly leaves its metric
unchanged. Aligning the first vector with the horizontal axis fixes a
choice of frame (a rotation gauge). This operation contributes no strain.

For a nonzero Cartesian vector \(x\), the squared length ratio is
\(x^{\mathsf T}F^{\mathsf T}Fx/(x^{\mathsf T}x)\). Its extremes are the
eigenvalues of \(F^{\mathsf T}F\), the squared singular values of \(F\).
The same extremes follow from the two metrics. To see this, write
\(S_A=Q\mathbf G_A^{1/2}\) with \(Q\) orthogonal. Then
\(F^{\mathsf T}F=Q\mathbf M Q^{\mathsf T}\) with

\[
\mathbf M
=
\mathbf G_A^{-1/2}\mathbf G_B\mathbf G_A^{-1/2}.
\]

Because \(\mathbf M\) is symmetric positive definite, it has positive eigenvalues \(\mu_1\) and \(\mu_2\). The corresponding principal stretches and Hencky strains are

\[
\lambda_i=\sqrt{\mu_i},
\qquad
\varepsilon_i=\ln\lambda_i
=\frac12\ln\mu_i.
\]

A shared invertible right factor cancels in \(S_BS_A^{-1}\).
The principal strains therefore survive a simultaneous relabeling of
the paired vectors. CALM reports the largest absolute principal strain

\[
\varepsilon_{\max}
=
\max(|\varepsilon_1|,|\varepsilon_2|),
\]

which is the quantity constrained by `max_principal_strain`. The bound applies to the full mismatch before the two sides [share the strain](strain-registry.md).

For the sheared rectangle, \(F^{\mathsf T}F\) has determinant 1 and
trace \(22/9\), so its eigenvalues are \((11\pm2\sqrt{10})/9\).
The sheared pairing has columns \((1,0)\) and \((1,1)\)
in B’s original rectangular basis. Its second edge has length \(\sqrt{13}\) Å. Its
log length change is only \(\ln(\sqrt{13}/3)\approx0.184\), yet the
principal strains are \(\pm0.32745\). The angle change explains why the
two separate length tests miss the violation at 0.30. For an actual
LiF/Li₂O candidate, [sweep the direction of a unit vector](oblique-matching.md#find-the-principal-directions)
to see where the two extreme strains occur.

CALM also reports a dimensionless affine-invariant cell distance

\[
d_{\mathrm{cell}}
=
2\sqrt{\varepsilon_1^2+\varepsilon_2^2},
\]

with an area component

\[
d_{\mathrm{area}}
=
\sqrt{2}\,|\varepsilon_1+\varepsilon_2|
\]

and a shape component

\[
d_{\mathrm{shape}}
=
\sqrt{d_{\mathrm{cell}}^2-d_{\mathrm{area}}^2}.
\]

Expanding the squares gives
\(d_{\mathrm{shape}}=\sqrt2\,|\varepsilon_1-\varepsilon_2|\).
The sum measures area change, the difference measures unequal stretch.
For the 2 by 3 Å sheared rectangle, the two strains cancel,
so `d_area = 0`.

### Two ways to build 88 atoms

The following check uses `a`, `b` and `search` from the
[slab and search calculations](index.md#cut-the-two-crystals) to compute
the singular values independently for both 5∶4 matches.
The surface bases below have column vectors after transposing the ASE
cells. Rigid rotations on either side leave the singular values unchanged.

```python
import numpy as np

for pair in search.candidates:
    if (pair.k_a, pair.k_b) != (5, 4):
        continue
    sa = a.to_ase().cell.array[:2, :2].T @ pair.supercell_a
    sb = b.to_ase().cell.array[:2, :2].T @ pair.supercell_b
    stretches = np.linalg.svd(sb @ np.linalg.inv(sa), compute_uv=False)
    eps = np.sort(np.log(stretches))
    assert np.allclose(eps, np.sort(pair.principal_strains))
    print(f"{eps[0]:+.5f} {eps[1]:+.5f}", f"{pair.d_cell:.5f}", pair.is_pareto)
```

```text
+0.01916 +0.01916 0.05418 True
-0.09242 +0.13073 0.32019 False
```

Both rows give `d_area = 0.05418`. In the square the entire mismatch
comes from the area change, so `d_shape` vanishes. In the rectangle
`d_shape = 0.31557`. Selecting by indices or by atom count would leave
the choice ambiguous.

<figure class="calm-figure" markdown>

[![The square and rectangle have equal area mismatch of 0.05418. Only the rectangle has a shape mismatch, raising its cell distance to 0.32019.](../assets/figures/understand/equal-count-mismatch.svg)](../assets/figures/understand/equal-count-mismatch.svg)
  <figcaption>Both pairs use five LiF and four Li₂O primitive cells. The longer direction of the rectangle runs horizontally. The strains map LiF onto Li₂O before strain sharing. Each bar uses the same dimensionless range from 0 to 0.35.</figcaption>
</figure>

The outlines almost coincide for the square. For the rectangle the
horizontal contraction partially cancels the vertical extension in
the area change. Both contribute to the cell distance. The bars show the relation
\(d_{\mathrm{cell}}^2=d_{\mathrm{area}}^2+d_{\mathrm{shape}}^2\).

## Which pairs the search tests

### Finite enumeration

Search bounds apply to the source indices and conditioning of the reduced shapes. A symmetry group that passes a preliminary screen still requires tests of individual member pairs. CALM tests determinant +1 correspondences. After removing a shared repeat, it checks the primitive atom count and the mismatch of the construction cells. Completeness applies within these choices of slabs, symmetries and numerical bounds. Comparisons near a threshold depend on floating-point precision.

The [worked search](index.md#how-the-search-works) uses
`max_supercell_index=12` and a strain limit of \(\eta=0.15\).
At this index limit, [supercell enumeration](surface-supercells.md#enumerating-sublattices)
gives 127 forms per side. First consider only the two indices \(k_A,k_B\).
Write \(A_A,A_B\) for the two unstrained areas. Their ratio is the product of the stretches, so

\[
\ln\frac{A_B}{A_A}
=\ln\frac{k_B s_B^2}{k_A s_A^2}
=\varepsilon_1+\varepsilon_2.
\]

If both absolute strains are at most \(\eta\), the absolute sum is at
most \(2\eta\). For \(k_A=5\) the allowable B indices satisfy

\[
5\frac{s_A^2}{s_B^2} e^{-0.30}\le k_B
\le 5\frac{s_A^2}{s_B^2} e^{0.30}.
\]

Only 3, 4 and 5 survive. Over the whole search, 40 of the \(12^2\)
index pairs pass this necessary test. Weighting each pair by the
number of forms on each side leaves 6,632 of 16,129 possible HNF pairs.
CALM can also skip groups of symmetry-related cells if their representative
shapes admit no correspondence even when both orientations are allowed.

### Admissible vector pairings { #which-vectors-can-be-paired }

Let \(D_A,D_B\) be the two [reduced supercell bases](surface-supercells.md#gauss-reduction-of-the-fourth-pattern)
in Å. Hold \(D_A\) fixed. Every way to pair its columns with a basis
of the same B sublattice has the form \(D_B V_B\) with \(V_B\) integer
and unimodular. The search requires \(\det V_B=+1\) for these
right-handed bases. The paired bases are now \(S_A=D_A\) and
\(S_B=D_BV_B\). Write \(C_i=D_i^{\mathsf T}D_i\) for the metrics before
pairing. A coefficient vector \(v\) then has squared length
ratio

\[
\rho(v)^2=\frac{v^{\mathsf T}V_B^{\mathsf T}C_B V_Bv}
{v^{\mathsf T}C_Av},\qquad C_i=D_i^{\mathsf T}D_i.
\]

Every nonzero \(v\) must satisfy \(e^{-\eta}\le\rho(v)\le e^\eta\).
Equivalently, using \(\preceq\) for an inequality of quadratic forms,

\[
e^{-2\eta}C_A\preceq V_B^{\mathsf T}C_B V_B\preceq e^{2\eta}C_A.
\]

For unit coordinate vector \(e_j\) and column \(u_j=V_Be_j\) we can take \(v=e_j\). This confines \(u_j\)
to a band between two ellipses. To bound a component \(i\), write it
as the dot product of \(C_B^{-1/2}e_i\) and \(C_B^{1/2}u_j\).
Cauchy–Schwarz gives a finite search box,

\[
|(V_B)_{ij}|\le e^\eta\sqrt{(C_A)_{jj}(C_B^{-1})_{ii}}.
\]

CALM enumerates integers inside these bounds with numerical slack, tests
the column lengths and determinant, then checks both principal strains.
If the required range exceeds a safety limit, `calm.IncompleteSearchError`
distinguishes that failure from a completed search with zero matches.

For the square pair, \(C_A=5s_A^2I\) and \(C_B=4s_B^2I\). The band
reduces to \(0.7130\le u_j^{\mathsf T}u_j\le1.2991\). Its only integer
squared length is 1. Each column has four choices, \(\pm e_1,\pm e_2\).
Of the 16 ordered pairs, four have determinant +1. All four pass.
Let \(N_A,N_B\) be the reduced integer maps from the primitive nets,
and \(K_A,K_B\) the maps after pairing. Here \(N_A\) has columns
\((2,1)^{\mathsf T},(-1,2)^{\mathsf T}\) and \(N_B=2I\).
The representative in `match` keeps \(K_A=N_A\) and uses \(V_B=-I\), so its B matrix is
\(K_B=N_B V_B=2I(-I)=-2I\). This half-turn accounts for the signs in the
[worked example](index.md#why-five-cells-match-four).

### When the column tests miss shear

Return to the shear example. Start with two
identical 2 by 3 Å rectangles. A column \((a,b)\) on B has squared
length \(4a^2+9b^2\) in Å². To pair it with an edge of length \(L\)
on A, its length must be between \(L e^{-\eta}\) and \(L e^\eta\).
Each integer point in the shaded band passes that test. Use \(L=2\) Å
for the first column and \(L=3\) Å for the second.

<figure class="calm-figure calm-steps" markdown>

[![Integer column coordinates for two identical rectangular cells. At a strain limit of 0.30 there are two possible first columns and eight possible second columns.](../assets/figures/understand/coupled-common-cell.svg)](../assets/figures/understand/coupled-common-cell.svg)
  <figcaption>The horizontal coordinate is a and the vertical coordinate is b. The counts below use orientation-preserving maps before symmetry reduction. The two bands screen integer columns separately. Only complete pairs with determinant +1 and both principal strains within the limit pass.</figcaption>
</figure>

Print and the linked SVG show the default state.

At \(\eta=0.30\), 16 pairs pass the column bounds. Six have determinant
+1, but only two survive the full strain test. Raise the limit to 0.33.
The same six pairs reach that test and now all six pass. The four newly
admitted pairs shear the rectangle. The large limits here make the
successive filters visible.

## Equivalent matches { #which-matches-count-once }

Stack \(K_A\) above \(K_B\) to obtain a matrix \(M\) with four rows and two columns. Every
column now specifies one translation on **each** side. For the square,

\[
M=\begin{pmatrix}
2&-1\\1&2\\-2&0\\0&-2
\end{pmatrix}.
\]

### Common repetitions

Multiplying \(M\) on the right by \(R=\operatorname{diag}(2,1)\)
doubles the first translation on both slabs. The indices become 10 and
8. The paired deformation stays exactly the same, but building the
unreduced cell would cost 176 atoms.

CALM recovers the full integer lattice in the rational span of the two
columns (lattice saturation). For a rank-two matrix, the repeat index is
the greatest common divisor of the absolute determinants of all six
two-row submatrices. To see why, integer row and column operations with
unimodular matrices preserve that gcd. Each new minor is an integer
combination of the old ones, and the inverse operation gives the reverse
inclusion. In Smith normal form only one minor survives, the product
of the two diagonal entries, which is the index in the saturated lattice.

For \(M\) the two block determinants 5 and 4 already force the gcd to
be one. For \(MR\) every minor doubles, so the gcd is two. Looking at
the block determinants alone would not suffice in general. The mixed
minors test whether the two repeats use the same directions.

### Symmetry of the ordered pair

For saturated pairs the equivalence relation is

\[
M'=\begin{pmatrix}W_A&0\\0&W_B\end{pmatrix} M U_c.
\]

\(W_A,W_B\) act independently by allowed symmetries of the decorated
surfaces. \(U_c\) is **one shared** unimodular change of basis.
Changing only B can instead change the strains. The search keeps A and
B ordered. `surface_symmetry_mode="identity_only"` disables nontrivial
surface operations. Physical atom placement must preserve handedness.

A mirror preserving the decorated slab and positive normal can enter identification. Between positive-determinant descriptions both slab actions must have the same determinant sign. Two mirrors require a shared basis reversal. No motif is reflected during placement.

In this run, 1,392 accepted correspondences yield 1,024 distinct
primitive matrices, 792 classes after shared basis changes and 60
matches after surface symmetry. The square alone accounts for 32
descriptions. You can check the counting against the search result.

```python
print(search.n_accepted_correspondences, search.n_admitted, search.n_retained)
print(match.source_provenance["source_count"], match.source_provenance["repeat_indices"])
```

```text
1392 60 60
32 [1, 2]
```

### Equal metrics and distinct crystal directions

Take two square nets with unit spacing and source maps

\[
C_1=\begin{pmatrix}2&-1\\1&2\end{pmatrix},\qquad
C_2=\begin{pmatrix}1&-2\\2&1\end{pmatrix}.
\]

<figure class="calm-figure" markdown>

[![Every site coincides for the aligned pair. Turning B clockwise leaves one coincidence per five sites.](../assets/figures/understand/square-coincidence.svg)](../assets/figures/understand/square-coincidence.svg)
  <figcaption>Both source cells have metric 5I and zero mismatch. With A fixed, the aligned pair repeats the primitive relationship five times. Placing B clockwise by 36.87° gives a distinct Σ5 relationship. The arrows track crystal directions before the final Cartesian alignment.</figcaption>
</figure>

Stacking \(C_1\) over itself gives absolute minors 5, 0, 5, 5, 0, 5.
Stacking it over \(C_2\) gives 5, 3, 4, 4, 3, 5.
Both square source metrics are 5I. The six minors give repeat factors 5 and 1, leaving (1,1) and (5,5). For these columns \(C_2C_1^{-1}\) maps A to B by +36.87°. With A fixed, placing B on A requires −36.87°. A symmetry-equivalent representative can have a different angle.
For the Σ5 pairing the source first columns turn by −26.565° and −63.435° to reach +x.
Even when the outlines coincide, the primitive directions differ by 36.87°.

### From pairing to build { #from-pairing-to-build }

The correspondence \(V_B\) acts on B alone. Stack \(N_A\) above
\(N_B V_B\), remove shared repetitions and identify equivalent descriptions
as above. The canonical key identifies the class. Its columns need not be
right-handed construction vectors.

CALM reduces the midpoint metric of the jointly primitive cells and applies
one determinant +1 integer basis change to both blocks. This choice leaves
the strain partition free. Take the maps and rotations from the same candidate.

| Stage | Operation | Retained information |
|---|---|---|
| Slab | Signed normal to +z, chosen shortest translation to +x | `surface.transforms["R_conv_to_slab"]` |
| Source | \(QPN\) | `source_provenance` records the integer maps and correspondence |
| Build | \(S_{i,0}=R_i P_i K_i\) | `supercell_a`, `supercell_b` and `rotation_a`, `rotation_b` |
| Common cell | \(F_i S_{i,0}=X\) | The in-plane ASE rows are \(X^{\mathsf T}\) |

The first **build** vector now points along +x. It can differ from the
shortest source vector. The returned B map already includes the correspondence.
Apply neither the source rotation nor the correspondence a second time.
[Recover the original directions](index.md#recover-crystal-directions) or
[calculate the aligned oblique bases](oblique-matching.md#what-the-edges-miss).

## Pareto dominance

The two objectives are the estimated interface atom count
`n_atoms_estimate` and the dimensionless distance `d_cell`. CALM
compares distances rounded to twelve decimal places, with ties rounded
to even. Candidate \(x\) dominates candidate \(y\) when

\[
N_x\le N_y,
\qquad
d_x\le d_y,
\]

with a strict improvement in at least one objective. A Pareto candidate is not dominated by any other admitted candidate.

<figure class="calm-figure calm-steps" markdown>

[![All 60 LiF and Li₂O matches. Two share an atom count of 88. The square has a lower cell distance than the rectangle and every larger model.](../assets/figures/understand/pareto-strain-size.svg)](../assets/figures/understand/pareto-strain-size.svg)
  <figcaption>The dashed line tracks the smallest distance seen so far. At 88 atoms the square dominates the circled rectangle at the same cost. The 20-atom model stays on the front because it is cheaper. Some points coincide.</figcaption>
</figure>

Print and the linked SVG show the default state.

CALM assigns `is_pareto` across the full admitted population before
ranking and truncation. Equal points do not dominate one another.
Changing bounds can change the front. In the
[comparison tutorial](../learn/compare-candidates.md) the index cap
rises to 20 and the atom cap to 1,500. That separate search returns 429
matches, including two distinct 224-atom matches at the same point on
its front. Filtering a table preserves the original membership.

## Ranking and retention

For positive strain limit \(\eta\) and atom cap \(N_{\max}>N_0\), where \(N_0\)
is the sum of the two input slab atom counts, the largest possible cell distance is \(2\sqrt2\,\eta\), attained
when both absolute principal strains reach the limit. Scaling the
distance by that bound and the logarithmic size increase by its
corresponding maximum gives the score

\[
s=w\frac{d_{\mathrm{cell}}}{2\sqrt{2}\,\eta}
 +(1-w)\frac{\ln(N/N_0)}{\ln(N_{\max}/N_0)}.
\]

Here \(w\) is `mismatch_weight`. At \(w=0\)
only size enters the score. At \(w=1\) only mismatch enters it.
CALM starts a band at the lowest remaining score \(s_0\) and takes all
classes with \(s-s_0\leq\tau\), where \(\tau=64\,2^{-52}\). Within each
band it groups cell distances from the lowest remaining \(d_0\) through
\(d_0+\tau\max(1,d_0)\), inclusive. It orders each group by atom count,
then by the exact canonical ordered primitive pair key. Each new group
starts at a fresh minimum. A chain of near ties cannot extend a group.

These comparisons preserve the raw scores, separate orientations and
Pareto membership. The order can still depend on floating-point arithmetic
near a boundary or change with the admitted population. `search.best` and
`top(n, by="score")` use recorded rank among retained candidates, even
after filtering. `where(score=...)` compares the raw values. Saved searches
keep their original occurrences. Fresh searches under the new ranking
policy have new request and occurrence IDs and can retain different
matches at a shortlist boundary. In a project query, use `order_by("rank")`
to recover the search order. An explicit `order_by("score")` sorts the
stored numbers and can put another orientation first.

The score is a geometric ordering, not an elastic energy. Low mismatch
does not imply favorable bonding or stability.

For the worked search \(N_0=20\), \(N_{\max}=1000\) and
\(2\sqrt2\,\eta=0.42426\). The two front members therefore have scores

\[
\begin{aligned}
s_{20}(w)&=0.87152\,w,\\
s_{88}(w)&=0.12771\,w+0.37873(1-w).
\end{aligned}
\]

Their order switches near \(w=0.3374\). The chosen \(w=0.5\) puts
the square first with 0.2532 against 0.4358. In particular, changing
the weight changes this ordering while leaving dominance unchanged.

Increasing the atom cap reduces the size penalty for a given model.
With `max_atoms=None`, CALM uses \(10^{12}\) for \(N_{\max}\) internally.
For example, repeat the worked search with `mismatch_weight=0.2`.
At `max_atoms=1000` the 20-atom match ranks first. At `max_atoms=None`
the 88-atom square ranks first. Both searches admit the same 60 matches.

`max_candidates` limits the returned list. CALM reserves space for the
front first, taking its best-ranked members if the front alone exceeds
the limit. It fills spare slots in rank order and returns the selected
set in rank order. Compare `search.n_admitted` with `search.n_retained`
before interpreting a plot as the whole search.

For the square match, [strain partitioning](strain-registry.md#the-metric-path)
determines how much of the full mismatch of 0.01916 each slab accommodates.

See [searches and candidates](../use/searches.md) to select a match and
[build and refine](../use/build-refine.md) to construct it.

## References

- A. Zur and T. C. McGill, “Lattice match: An application to heteroepitaxy,” *Journal of Applied Physics* **55**, 378–386 (1984), [doi:10.1063/1.333084](https://doi.org/10.1063/1.333084).
- P. Lazić, “CellMatch: Combining two unit cells into a common supercell with minimal strain,” *Computer Physics Communications* **197**, 324–334 (2015), [doi:10.1016/j.cpc.2015.06.020](https://doi.org/10.1016/j.cpc.2015.06.020).
- P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), [doi:10.1007/s00205-016-1007-x](https://doi.org/10.1007/s00205-016-1007-x).
- M. Ehrgott, *Multicriteria Optimization*, 2nd ed., Springer (2005), [doi:10.1007/3-540-27659-9](https://doi.org/10.1007/3-540-27659-9).
