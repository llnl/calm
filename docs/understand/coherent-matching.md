# Coherent lattice matching

<p class="calm-lede">A lattice correspondence pairs two independent translations of one surface supercell with two translations of the other. The deformation between the paired bases determines the principal logarithmic mismatch. Supercells with the same areas and atom counts can require very different deformations.</p>

## From two supercells to a correspondence

Consider LiF(100) and Li₂O(100) slabs four stacking steps thick. Five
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

### Finite enumeration

The [worked search](index.md#how-the-search-works) uses
`max_supercell_index=12` and a strain limit of \(\eta=0.15\).
At this index limit, [supercell enumeration](surface-supercells.md#enumerating-sublattices)
gives 127 forms per side. First consider only the two indices \(k_A,k_B\).
The ratio of unstrained areas is the product of the stretches, so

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

### Which vectors can be paired?

Let \(D_A,D_B\) be the two [reduced supercell bases](surface-supercells.md#gauss-reduction-of-the-fourth-pattern)
in Å. Hold \(D_A\) fixed. Every way to pair its columns with a basis
of the same B sublattice has the form \(D_B U\) with \(U\) integer
and unimodular. The default search requires \(\det U=+1\) for these
right-handed bases. A coefficient vector \(v\) then has squared length
ratio

\[
\rho(v)^2=\frac{v^{\mathsf T}U^{\mathsf T}C_B Uv}
{v^{\mathsf T}C_Av},\qquad C_i=D_i^{\mathsf T}D_i.
\]

Every nonzero \(v\) must satisfy \(e^{-\eta}\le\rho(v)\le e^\eta\).
Equivalently, using \(\preceq\) for an inequality of quadratic forms,

\[
e^{-2\eta}C_A\preceq U^{\mathsf T}C_B U\preceq e^{2\eta}C_A.
\]

For column \(u_j=Ue_j\) we can take \(v=e_j\). This confines \(u_j\)
to a band between two ellipses. To bound a component \(i\), write it
as the dot product of \(C_B^{-1/2}e_i\) and \(C_B^{1/2}u_j\).
Cauchy–Schwarz gives a finite search box,

\[
|U_{ij}|\le e^\eta\sqrt{(C_A)_{jj}(C_B^{-1})_{ii}}.
\]

CALM enumerates integers inside these bounds with numerical slack, tests
the column lengths and determinant, then checks both principal strains.
If the required range exceeds a safety limit, `calm.IncompleteSearchError`
distinguishes that failure from a completed search with zero matches.

For the square pair, \(C_A=5s_A^2I\) and \(C_B=4s_B^2I\). The band
reduces to \(0.7130\le u_j^{\mathsf T}u_j\le1.2991\). Its only integer
squared length is 1. Each column has four choices, \(\pm e_1,\pm e_2\).
Of the 16 ordered pairs, four have determinant +1. All four pass.
The representative in `match` keeps \(K_A=N_A\) and uses \(U=-I\), so its B matrix is
\(K_B=N_B U=2I(-I)=-2I\). This half-turn accounts for the signs in the
[worked example](index.md#why-five-cells-match-four).

### When the column tests miss shear

The square pair left no room for shear. For a counterexample, take two
identical 2 by 3 Å rectangles. A column \((a,b)\) on B has squared
length \(4a^2+9b^2\) in Å². To pair it with an edge of length \(L\)
on A, its length must be between \(L e^{-\eta}\) and \(L e^\eta\).
Each integer point in the shaded band passes that test. Use \(L=2\) Å
for the first column and \(L=3\) Å for the second.

<figure class="calm-figure calm-steps" data-interval="950" markdown>

[![Integer column coordinates for two identical rectangular cells. At a strain limit of 0.30 there are two possible first columns and eight possible second columns.](../assets/figures/understand/coupled-common-cell.svg)](../assets/figures/understand/coupled-common-cell.svg)
  <figcaption>The horizontal coordinate is a and the vertical coordinate is b. The two bands show the allowed lengths. The counts below use orientation-preserving maps before symmetry reduction.</figcaption>
</figure>

At \(\eta=0.30\), 16 pairs pass the column bounds. Six have determinant
+1, but only two survive the full strain test. Raise the limit to 0.33.
The same six pairs reach that test and now all six pass. The four newly
admitted pairs shear the rectangle. The large limits here make the
successive filters visible.

## Principal logarithmic strains

Return to the actual paired bases \(S_A=D_A\) and \(S_B=D_BU\).
The paired Gram matrices are \(\mathbf G_A=C_A\) and
\(\mathbf G_B=U^{\mathsf T}C_BU\).
The deformation taking one to the other is \(F=S_BS_A^{-1}\).
Its singular values are the extreme length ratios. To see this, write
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

<figure class="calm-figure calm-steps" data-interval="1800" markdown>

[![The 2 by 3 Å rectangle becomes a 3 by 2 Å rectangle after exchanging edges and aligning the first vector. Its log strains are minus and plus 0.4055.](../assets/figures/understand/coherent-misfit-principal-strain.svg)](../assets/figures/understand/coherent-misfit-principal-strain.svg)
  <figcaption>The dashed outline is the original cell. The arrows give the paired cell after a rigid rotation aligns its first edge. All three pairings preserve area. Only the aligned pairing passes the 0.30 limit.</figcaption>
</figure>

For example, the sheared pairing has columns \((1,0)\) and \((1,1)\)
in B's lattice basis. Its second edge has length \(\sqrt{13}\) Å. Its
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
For the 2 by 3 Å rectangle with exchanged edges, the two strains cancel,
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

## Which matches count once?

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
M'=\begin{pmatrix}P_A&0\\0&P_B\end{pmatrix} M V.
\]

\(P_A,P_B\) act independently by allowed symmetries of the decorated
surfaces. \(V\) is **one shared** unimodular change of basis.
Changing only B can instead change the strains. The default keeps A and
B ordered. `surface_symmetry_mode="identity_only"` disables nontrivial
surface operations. Physical atom placement must preserve handedness.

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

<figure class="calm-figure calm-steps" data-interval="850" markdown>

[![All 60 LiF and Li₂O matches. Two share an atom count of 88. The square has a lower cell distance than the rectangle and every larger model.](../assets/figures/understand/pareto-strain-size.svg)](../assets/figures/understand/pareto-strain-size.svg)
  <figcaption>The dashed line tracks the smallest distance seen so far. At 88 atoms the square dominates the circled rectangle at the same cost. The 20-atom model stays on the front because it is cheaper. Some points coincide.</figcaption>
</figure>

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

Here \(w\) is `mismatch_weight`. Smaller scores rank first. At zero
weight only size matters, and at unit weight only mismatch matters.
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
Changing the atom cap also changes the size normalization.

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
