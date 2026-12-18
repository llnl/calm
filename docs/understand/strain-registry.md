# Strain partitioning and registry

<p class="calm-lede">A lattice correspondence determines the mismatch between two unstrained supercells. Choosing a common in-plane cell fixes the deformation of each crystal. The relative in-plane translation of the slabs, called the registry, remains an independent geometric degree of freedom.</p>

## Sharing the mismatch

In the [square correspondence](coherent-matching.md#which-vectors-can-be-paired),
five LiF(100) surface cells form a square of edge \(L_A=6.4565\,\mathrm{Å}\).
Four Li₂O(100) cells form a square of edge \(L_B=6.5813\,\mathrm{Å}\). The integer
maps from the primitive surface bases to these unstrained supercells are

\[
K_A=\begin{pmatrix}2&-1\\1&2\end{pmatrix},
\qquad K_B=-2I.
\]

CALM rotates the paired bases so that their first vectors point along
positive \(x\). The rotations are

\[
R_A=\frac{1}{\sqrt5}\begin{pmatrix}2&1\\-1&2\end{pmatrix},
\qquad R_B=-I.
\]

Both determinants are +1. Since \(R_A K_A=\sqrt5 I\) and
\(R_B K_B=2I\), the aligned cells are \(S_A=L_A I\) and \(S_B=L_B I\).
The rotations remove the tilt and half-turn without changing a length.

For a film on a thick substrate, a common choice is to keep the substrate
at its bulk lattice spacing. With `strain_partition="both"`, `alpha=0`
leaves A unstrained in the plane and `alpha=1` leaves B unstrained.
At intermediate values in this example, LiF expands and Li₂O contracts.

<figure class="calm-figure calm-steps" data-interval="380" markdown>

[![Signed log strains of LiF and Li₂O versus alpha for the five-to-four match. At alpha one half they are plus and minus 0.00958.](../assets/figures/understand/strain-partition-path.svg)](../assets/figures/understand/strain-partition-path.svg)
  <figcaption>The circle tracks LiF and the diamond tracks Li₂O. Each position uses the deformation of a built interface. The edge grows from 6.456 to 6.581 Å. Each strain varies linearly with α even though the length varies exponentially.</figcaption>
</figure>

### The metric path

Let \(\mathbf S_A\) and \(\mathbf S_B\) be the matched candidate bases, with metrics

\[
\mathbf G_A=\mathbf S_A^{\mathsf T}\mathbf S_A,
\qquad
\mathbf G_B=\mathbf S_B^{\mathsf T}\mathbf S_B.
\]

In coordinates where A has unit metric, the metric of B is
\(M=G_A^{-1/2}G_BG_A^{-1/2}\). Its eigenvalues are the squared
[principal stretches](coherent-matching.md#principal-logarithmic-strains).
If \(M=V\operatorname{diag}(\mu_i)V^{\mathsf T}\), advancing a fraction
\(\alpha\) of each log strain means replacing each \(\mu_i\) by
\(\exp(\alpha\ln\mu_i)=\mu_i^\alpha\). Transforming back gives the
affine-invariant geodesic on positive-definite metrics for
\(0\le\alpha\le1\),

\[
\mathbf G(\alpha)=\mathbf G_A^{1/2} M^\alpha \mathbf G_A^{1/2}.
\]

The metric fixes the edge lengths and angle but allows an overall
rotation. CALM fixes the first edge along \(+x\) using the upper Cholesky
factor \(\mathbf X\) with positive diagonal, so that

\[
\mathbf X(\alpha)^{\mathsf T}\mathbf X(\alpha)=\mathbf G(\alpha).
\]

The two in-plane deformation maps are then

\[
\begin{aligned}
\mathbf F_A(\alpha)&=\mathbf X(\alpha)\mathbf S_A^{-1},\\
\mathbf F_B(\alpha)&=\mathbf X(\alpha)\mathbf S_B^{-1}.
\end{aligned}
\]

Both maps satisfy \(F_A S_A=F_B S_B=X\). At `alpha=0`, the target
metric is \(G_A\), so A has zero in-plane stretch. At `alpha=1`, B has
zero stretch.

### Why the midpoint is geometric

For the two squares, \(M=(L_B/L_A)^2 I\). Taking its power and the
positive square root reduces the entire construction to

\[
\begin{aligned}
L(\alpha)&=L_A\exp(\alpha\varepsilon),\\
\varepsilon&=\ln(L_B/L_A)=0.019156\ldots
\end{aligned}
\]

The two signed log strains are
\(\ln(L/L_A)=\alpha\varepsilon\) and
\(\ln(L/L_B)=-(1-\alpha)\varepsilon\).
At \(\alpha=1/2\) the common length is \(\sqrt{L_A L_B}=6.5186\) Å.
The strains are \(+0.00958\) and \(-0.00958\). This is a geometric midpoint in
metric space. It is not automatically the elastic-energy minimum because
the slabs can differ in thickness and stiffness.

Taking determinants gives a result valid even for skew cells. Since
area is the square root of the metric determinant,

\[
A(\alpha)=A_A^{1-\alpha}A_B^\alpha.
\]

### Same area, different atomic arrangements

The [two 88-atom matches](coherent-matching.md#two-ways-to-build-88-atoms)
have the same \(A_A,A_B\). Their areas must therefore agree at **every**
partition. The midpoint check below uses `search` from the
[worked derivation](index.md#how-the-search-works).

```python
for pair in search.candidates:
    if (pair.k_a, pair.k_b) == (5, 4):
        model = pair.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
        assert model.candidate.occurrence_id == pair.occurrence_id
        lengths = model.to_ase().cell.lengths()
        print(lengths[:2].round(4).tolist(), f"{model.area_A2:.4f}")
```

```text
[6.5186, 6.5186] 42.4922
[3.0825, 13.7852] 42.4922
```

<figure class="calm-figure calm-steps" data-interval="3200" markdown>

[![Contact planes in the square and rectangular LiF and Li₂O cells at equal strain partition. Each contains five Li sites, five F sites and four O sites per repeat.](../assets/figures/understand/lif-li2o-pairings.svg)](../assets/figures/understand/lif-li2o-pairings.svg)
  <figcaption><span class="calm-still">Both cells enclose 42.4922 Å² at the midpoint. The rectangle is turned clockwise by 90° for display. Points on opposite edges are periodic copies. Rings show the oxide plane 1.5 Å above LiF.</span><span class="calm-narration" aria-live="polite"></span></figcaption>
</figure>

In the rectangle the LiF short edge stretches and its long edge
contracts. In the square both stretch.

The [oblique example](oblique-matching.md#share-the-shear-between-the-slabs)
uses a third shape from this search. Neither principal direction follows
a cell edge. [Move the square and oblique cells through the same values
of α](oblique-matching.md#compare-the-square-and-oblique-cells) to see
how the angle and the two principal strains change together.

## Two gaps per repeat

The builder applies the in-plane maps to every site, leaving normal
coordinates unchanged. It removes the isolated slabs' vacuum and
translates the two blocks. For original normal coordinates \(z_i\), the
new positions are

\[
\begin{aligned}
z'_{A,i}&=z_{A,i}-\min z_A,\\
z'_{B,i}&=z_{B,i}-\min z_B+h_A+g.
\end{aligned}
\]

With normal atom spans \(h_A,h_B\), the repeat height becomes

\[
c=h_A+g+h_B+g_{\rm periodic}.
\]

`gap` separates A's top plane from B's bottom plane. `periodic_gap`
separates B's top plane from A's bottom plane in the next image. It
defaults to `gap`. For the [first interface](../learn/first-interface.md),
\(6.125+1.5+8.144+1.5=17.269\) Å. Either gap can be set independently.
These spacings are projections onto the normal. A lateral offset changes
the nearest interatomic distance even at fixed spacing.

## Registry coordinates

Let the common basis be \(\mathbf X=[\mathbf x_1\ \mathbf x_2]\). A fractional registry coordinate

\[
\mathbf q=(q_1,q_2)^{\mathsf T},
\qquad
\mathbf q\in[0,1)^2,
\]

defines the rigid translation

\[
\mathbf t=\mathbf X\mathbf q.
\]

The builder translates B while holding A fixed. Fractional coordinates
are periodic,

\[
\mathbf q
\sim
\mathbf q+
\begin{pmatrix}m\\n\end{pmatrix},
\qquad
m,n\in\mathbb Z.
\]

Therefore opposite edges of the unit square represent the same registry state.

### Follow an oxygen across the boundary

Take a site at fractional position \(f\) in the primitive surface cell
and one of its integer copies \(n\). In a supercell with integer map
\(K\) its fractional coordinate is \(K^{-1}(f+n)\). Multiplying by
the supercell basis \(SK\) recovers the position \(S(f+n)\) in the
primitive basis \(S\). Applying the same linear map to the cell
and its sites preserves those fractions. For side B, add \(q\) and
reduce each component modulo one.

The bottom oxygen in the Li₂O slab has \(f=(1/2,1/2)^{\mathsf T}\). With
\(K_B=-2I\) its four images have each coordinate equal to \(1/4\) or
\(3/4\). Translating Li₂O by a quarter of the first cell vector moves
these sites by \(6.5186/4=1.6297\) Å. Their first coordinates become
\(1/2\) and 0 as the sites at \(3/4\) cross the periodic boundary.
The slider varies this shift while holding LiF and the cell fixed.

<figure class="calm-figure calm-registry" markdown>

[![LiF(100) and Li₂O(100) viewed down the surface normal. Small Li dots and larger F dots form a tilted net. Oxygen rings form a square net. The outline marks one common cell.](../assets/figures/site/lif-li2o-registry.svg)](../assets/figures/site/lif-li2o-registry.svg)

<div class="registry-controls" hidden>
  <button type="button">Play</button>
  <label for="registry-x">Shift Li₂O</label>
  <input id="registry-x" type="range" min="0" max="1" step="0.01" value="0">
  <output for="registry-x">0.00</output>
</div>
<figcaption>The square outlines one repeat of the 88-atom cell viewed along the surface normal. Rings mark oxygen in the bottom plane of Li₂O above lithium and fluorine in the top plane of LiF. A shift of one cell width restores the original registry.</figcaption>
</figure>

<details markdown="1">
<summary>Build the square match in Python</summary>

This setup runs without a calculator or project. If you already have
`match` from the [worked derivation](index.md#how-the-search-works),
continue with the oxygen coordinates below.

```python
import calm

a = calm.generate_surfaces(
    calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
).one(termination_top="LiF", termination_shift=0)
b = calm.generate_surfaces(
    calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
).one(termination_bottom="O", termination_shift=1)

search = calm.search_interfaces(a, b, max_principal_strain=0.15)
match = search.top(1)[0]
interface = match.build(alpha=0.5, gap=1.5)
print(interface.n_atoms, round(interface.area_A2, 2))
```

The output `88 42.49` gives the atom count and the area of one contact
in Å². The two initial gaps are both 1.5 Å.

</details>

Compare a quarter-cell shift with the same shift plus one full period.

```python
import numpy as np

for q1 in (0.0, 0.25, 1.25):
    shifted = match.build(alpha=0.5, gap=1.5, translation=(q1, 0.0))
    cell = shifted.to_ase()
    oxygen = cell.numbers == 8
    z = cell.positions[:, 2]
    bottom = oxygen & np.isclose(z, z[oxygen].min())
    x = cell.get_scaled_positions()[bottom, 0]
    print(shifted.translation, np.unique(x.round(6) % 1).tolist())
```

```text
(0.0, 0.0) [0.25, 0.75]
(0.25, 0.0) [0.0, 0.5]
(0.25, 0.0) [0.0, 0.5]
```

[Move Li₂O across the square and oblique cells together](oblique-matching.md#move-the-oxide-across-both-cells).
Try half of each cell vector in turn. The oxygen pattern repeats after
a half-step along either vector in the square, and only along the first
vector in the oblique cell. The [energy maps](energetics.md#registry-energy-landscapes)
show why the two energies can still repeat together.

Both contacts change together. Measured from the lower to the upper
block, the interior shift is \(+Xq\) and the change across the periodic
boundary is \(-Xq\). A single translation cannot tune them independently.

## Strain scans

`calm.scan_strain_partition()` evaluates a sorted grid of distinct
`alphas` with a calculator. The two objectives answer different questions.

- `potential_energy_density_eV_per_A2` divides the raw total energy by
  the area at that sample. Both numerator and denominator can change.
- `gamma_eV_per_A2` subtracts compatible strained-bulk references at
  **each** sample. Specify `interface_excess_strained_bulk`, the realized
  area and `n_interfaces=2` in the energy convention.

For the square, \(A(\alpha)=A_A e^{2\alpha\varepsilon}\). Adding
a constant \(C\) to every raw total would change each raw density by
\(C/A(\alpha)\), which varies with \(\alpha\). A consistent per-element
energy offset cancels in a composition-balanced
[strained-bulk subtraction](energetics.md#strained-bulk-interface-excess-energy).
This is one reason the two objectives can select different samples.

Inspect the sample statuses and the selected interface. An endpoint
minimum may call for finer sampling near that endpoint.

## Metropolis registry search

`calm.search_registry()` holds the cell, strain partition, compositions
and both gaps fixed. Each proposal adds a Gaussian displacement in
fractional coordinates and wraps the result into the unit square,

\[
q'=(q+\sigma\xi)\bmod 1,\qquad \xi\sim\mathcal N(0,I_2).
\]

The proposal scale \(\sigma=0.08\) corresponds to a standard deviation
of 0.5215 Å per Cartesian component in the midpoint square before
wrapping. In a general cell the Cartesian covariance is
\(\sigma^2XX^{\mathsf T}\). The same fractional setting therefore
gives longer moves along the rectangle's long edge.

For a successful evaluation let \(\Delta\) be the change in unrelaxed
total energy per area. With \(\tau=0.03\) eV/Å² the acceptance
probability is

\[
p=\min\{1,\exp(-\Delta/\tau)\}.
\]

Downhill and equal-energy moves are accepted. For an uphill move CALM
draws \(u\) uniformly on \([0,1)\) and checks \(\ln u<-\Delta/\tau\).
Because the area is fixed, the exponent is
\(-[E(q')-E(q)]/(A\tau)\). For the 88-atom square an increase of
\(A\tau=1.275\) eV would pass with probability \(e^{-1}\). This
example follows from \(\tau\) and the area alone. It requires no
LiF/Li₂O energy evaluation.

This fixed scale controls uphill moves. It has units of energy per
area, so it cannot be interpreted as a material temperature in kelvin.
The default is 500 proposals with a fractional step scale of 0.08.
`RegistrySettings` lets you change `steps`, `translation_step` and `seed`.

CALM combines the seed with the physical build, starting translation,
calculator and settings to seed PCG64. Isolated slab padding plays no
role. The search returns the best sampled state, which can differ from
the final accepted state. A finite walk may miss other minima, and the
best unrelaxed registry may change after atomic relaxation.

### Following one walk

For an evaluated sequence, the [Cu/Ni tutorial](../learn/refine-relax-evaluate.md)
uses ASE EMT, seed
20260801 and 16 proposals from \((0.20,0.35)\). The left panel shows
fractional coordinates, with \(q_1\) increasing to the right and \(q_2\)
upward. The right panel follows the energy per area of the current state.

<figure class="calm-figure calm-steps" data-interval="1050" markdown>

[![Replay of a 16-step Metropolis walk. Steps 6 and 11 are rejected, step 10 crosses the left edge, and step 14 has the lowest energy density.](../assets/figures/understand/registry-translation-torus.svg)](../assets/figures/understand/registry-translation-torus.svg)
  <figcaption>Crosses mark rejected proposals. The line stays at the previous energy when a move fails the acceptance test. The current state is ringed when it is also the best. Lines join observations and do not estimate energies between them.</figcaption>
</figure>

- **Step 6.** The proposed energy density rises from 0.16759 to 0.17987 eV/Å².
  The acceptance probability is 0.664. The uniform draw of 0.878 exceeds it,
  so the walk stays at step 5.
- **Step 10.** A small negative move takes \(q_1\) from 0.0011 to 0.9591
  through the periodic boundary.
- **Steps 14 and 16.** Their densities are 0.1518050 and 0.1518056 eV/Å².
  CALM returns the geometry from step 14 for relaxation. This numerical
  distinction says little about physical stability.

Try [the Cu/Ni calculation](../learn/refine-relax-evaluate.md) or see
[build and refine](../use/build-refine.md) for the calls and result checks.

## References

- M. Moakher, “A differential geometric approach to the geometric mean of symmetric positive-definite matrices,” *SIAM Journal on Matrix Analysis and Applications* **26**, 735–747 (2005), [doi:10.1137/S0895479803436937](https://doi.org/10.1137/S0895479803436937).
- P. Neff, B. Eidel, and R. J. Martin, “Geometry of logarithmic strain measures in solid mechanics,” *Archive for Rational Mechanics and Analysis* **222**, 507–572 (2016), [doi:10.1007/s00205-016-1007-x](https://doi.org/10.1007/s00205-016-1007-x).
- N. Metropolis *et al.*, “Equation of state calculations by fast computing machines,” *Journal of Chemical Physics* **21**, 1087–1092 (1953), [doi:10.1063/1.1699114](https://doi.org/10.1063/1.1699114).
